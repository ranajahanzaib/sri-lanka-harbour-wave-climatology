use std::{
    path::{Path as FilePath, PathBuf},
    sync::Arc,
    time::Duration,
};

use axum::{
    Json, Router,
    extract::{Path, Query, State},
    http::{HeaderValue, Request, StatusCode, header},
    middleware::{self, Next},
    response::{IntoResponse, Response},
    routing::get,
};
use duckdb::{Connection, params};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use tokio::sync::Semaphore;

const MAX_ROWS: usize = 5_000;
const QUERY_TIMEOUT: Duration = Duration::from_secs(15);

#[derive(Clone)]
struct AppState {
    root: PathBuf,
    dataset_version: Arc<String>,
    permits: Arc<Semaphore>,
}

#[derive(Debug, Serialize)]
struct ApiError {
    error: String,
    message: String,
}

impl ApiError {
    fn bad_request(message: impl Into<String>) -> Self {
        Self {
            error: "bad_request".into(),
            message: message.into(),
        }
    }

    fn internal(message: impl Into<String>) -> Self {
        Self {
            error: "internal_error".into(),
            message: message.into(),
        }
    }
}

impl IntoResponse for ApiError {
    fn into_response(self) -> Response {
        let status = match self.error.as_str() {
            "bad_request" => StatusCode::BAD_REQUEST,
            "response_too_large" => StatusCode::PAYLOAD_TOO_LARGE,
            "query_timeout" => StatusCode::GATEWAY_TIMEOUT,
            _ => StatusCode::INTERNAL_SERVER_ERROR,
        };
        (status, Json(self)).into_response()
    }
}

#[derive(Debug, Deserialize)]
struct SeriesQuery {
    source: Option<String>,
    start: Option<String>,
    end: Option<String>,
    snapshot: Option<String>,
    lead_days: Option<i64>,
}

#[derive(Debug, Deserialize)]
struct SourceQuery {
    source: Option<String>,
}

#[derive(Debug, Deserialize)]
struct ExceedanceQuery {
    source: Option<String>,
    threshold: f64,
}

fn normalize_source(source: Option<&str>) -> Result<&'static str, ApiError> {
    match source.unwrap_or("marine_reanalysis") {
        "marine_reanalysis" => Ok("marine_reanalysis"),
        "marine_recent" => Ok("marine_recent"),
        "marine_forecasts" => Ok("marine_forecasts"),
        _ => Err(ApiError::bad_request(
            "source must be marine_reanalysis, marine_recent, or marine_forecasts",
        )),
    }
}

fn source_glob(root: &FilePath, source: &str) -> String {
    root.join("data/raw/huggingface/data")
        .join(source)
        .join("year=*")
        .join("marine.parquet")
        .to_string_lossy()
        .replace('\\', "\\\\")
        .replace('\'', "''")
}

fn valid_site_id(site_id: &str) -> bool {
    !site_id.is_empty()
        && site_id.len() <= 64
        && site_id
            .chars()
            .all(|ch| ch.is_ascii_alphanumeric() || ch == '-' || ch == '_')
}

fn validate_range(start: Option<&str>, end: Option<&str>) -> Result<(), ApiError> {
    let parse = |value: &str| {
        if value.len() != 10 || chrono_date_valid(value).is_none() {
            return Err(ApiError::bad_request("dates must use YYYY-MM-DD"));
        }
        Ok(())
    };
    if let (Some(start), Some(end)) = (start, end) {
        parse(start)?;
        parse(end)?;
        if start > end {
            return Err(ApiError::bad_request(
                "start date must not be after end date",
            ));
        }
        let start_date = chrono_date_valid(start).expect("validated above");
        let end_date = chrono_date_valid(end).expect("validated above");
        if end_date.0 > start_date.0 + 10
            || (end_date.0 == start_date.0 + 10
                && (end_date.1, end_date.2) > (start_date.1, start_date.2))
        {
            return Err(ApiError::bad_request(
                "date range is limited to ten years per request",
            ));
        }
    } else {
        if let Some(start) = start {
            parse(start)?;
        }
        if let Some(end) = end {
            parse(end)?;
        }
    }
    Ok(())
}

fn chrono_date_valid(value: &str) -> Option<(i32, u32, u32)> {
    let mut parts = value.split('-');
    let year: i32 = parts.next()?.parse().ok()?;
    let month: u32 = parts.next()?.parse().ok()?;
    let day: u32 = parts.next()?.parse().ok()?;
    if parts.next().is_some() || year < 1 || !(1..=12).contains(&month) {
        return None;
    }
    let leap = year % 4 == 0 && (year % 100 != 0 || year % 400 == 0);
    let days = [
        31,
        if leap { 29 } else { 28 },
        31,
        30,
        31,
        30,
        31,
        31,
        30,
        31,
        30,
        31,
    ];
    (1..=days[(month - 1) as usize])
        .contains(&day)
        .then_some((year, month, day))
}

async fn cors(request: Request<axum::body::Body>, next: Next) -> Response {
    if request.method() == axum::http::Method::OPTIONS {
        let mut response = StatusCode::NO_CONTENT.into_response();
        apply_headers(response.headers_mut());
        return response;
    }
    let mut response = next.run(request).await;
    apply_headers(response.headers_mut());
    response
}

fn apply_headers(headers: &mut axum::http::HeaderMap) {
    headers.insert(
        header::ACCESS_CONTROL_ALLOW_ORIGIN,
        HeaderValue::from_static("*"),
    );
    headers.insert(
        header::ACCESS_CONTROL_ALLOW_METHODS,
        HeaderValue::from_static("GET, HEAD, OPTIONS"),
    );
    headers.insert(
        header::ACCESS_CONTROL_ALLOW_HEADERS,
        HeaderValue::from_static("Content-Type, If-None-Match"),
    );
    headers.insert(header::CACHE_CONTROL, HeaderValue::from_static("no-store"));
    headers.insert(
        header::X_CONTENT_TYPE_OPTIONS,
        HeaderValue::from_static("nosniff"),
    );
}

async fn health() -> Json<Value> {
    Json(json!({"status":"ok", "service":"littoral-api", "mode":"read-only-parquet"}))
}

async fn datasets(State(state): State<AppState>) -> Result<Json<Value>, ApiError> {
    let path = state.root.join("data/manifests/dataset-audit.json");
    let bytes = tokio::fs::read(path)
        .await
        .map_err(|err| ApiError::internal(format!("dataset audit unavailable: {err}")))?;
    let mut audit: Value = serde_json::from_slice(&bytes)
        .map_err(|err| ApiError::internal(format!("dataset audit is invalid JSON: {err}")))?;
    if let Some(object) = audit.as_object_mut() {
        object.insert("api_dataset_version".into(), json!(*state.dataset_version));
    }
    Ok(Json(audit))
}

async fn harbours(State(state): State<AppState>) -> Result<Json<Value>, ApiError> {
    let path = state.root.join("web/public/data/atlas.json");
    let bytes = tokio::fs::read(path)
        .await
        .map_err(|err| ApiError::internal(format!("atlas registry unavailable: {err}")))?;
    let atlas: Value = serde_json::from_slice(&bytes)
        .map_err(|err| ApiError::internal(format!("atlas payload is invalid JSON: {err}")))?;
    Ok(Json(
        json!({"dataset_version": *state.dataset_version, "sites": atlas.get("sites").cloned().unwrap_or(Value::Array(Vec::new()))}),
    ))
}

async fn series(
    State(state): State<AppState>,
    Path(site_id): Path<String>,
    Query(query): Query<SeriesQuery>,
) -> Result<Json<Value>, ApiError> {
    if !valid_site_id(&site_id) {
        return Err(ApiError::bad_request("invalid site id"));
    }
    let source = normalize_source(query.source.as_deref())?;
    validate_range(query.start.as_deref(), query.end.as_deref())?;
    let policy = query.snapshot.clone().unwrap_or_else(|| "latest".into());
    if !["latest", "earliest", "same-day", "fixed-lead", "all"].contains(&policy.as_str()) {
        return Err(ApiError::bad_request(
            "snapshot must be latest, earliest, same-day, fixed-lead, or all",
        ));
    }
    if policy == "fixed-lead" && query.lead_days.is_none() {
        return Err(ApiError::bad_request(
            "fixed-lead snapshot policy requires lead_days",
        ));
    }
    if query.lead_days.is_some_and(|lead| lead < 0) {
        return Err(ApiError::bad_request("lead_days cannot be negative"));
    }
    if policy != "fixed-lead" && query.lead_days.is_some() {
        return Err(ApiError::bad_request(
            "lead_days is only valid with fixed-lead policy",
        ));
    }
    let glob = source_glob(&state.root, source);
    let start = query.start.unwrap_or_else(|| "0001-01-01".to_string());
    let end = query.end.unwrap_or_else(|| "9999-12-31".to_string());
    let snapshot_clause = match policy.as_str() {
        "latest" => {
            "QUALIFY row_number() OVER(PARTITION BY site_id, model, date_local ORDER BY snapshot_id DESC) = 1"
        }
        "earliest" => {
            "QUALIFY row_number() OVER(PARTITION BY site_id, model, date_local ORDER BY snapshot_id ASC) = 1"
        }
        "same-day" => "AND snapshot_id = date_local",
        "fixed-lead" => {
            "AND date_diff('day', try_cast(snapshot_id AS DATE), try_cast(date_local AS DATE)) = ?"
        }
        _ => "",
    };
    let query_sql = format!(
        "SELECT site_id, date_local, model, snapshot_id, wave_height_max, wave_period_max, wave_direction_dominant FROM read_parquet('{glob}') WHERE site_id = ? AND date_local >= ? AND date_local <= ? {snapshot_clause} ORDER BY date_local, snapshot_id LIMIT {}",
        MAX_ROWS + 1
    );
    let site_for_response = site_id.clone();
    let policy_for_query = policy.clone();
    let permit = state
        .permits
        .clone()
        .acquire_owned()
        .await
        .map_err(|_| ApiError::internal("query service is shutting down"))?;
    let rows = tokio::time::timeout(QUERY_TIMEOUT, tokio::task::spawn_blocking(move || {
        let _permit = permit;
        let conn = Connection::open_in_memory().map_err(|err| err.to_string())?;
        let mut stmt = conn.prepare(&query_sql).map_err(|err| err.to_string())?;
        let mut result = if policy_for_query == "fixed-lead" {
            stmt.query(params![site_id, start, end, query.lead_days.unwrap_or_default()]).map_err(|err| err.to_string())?
        } else {
            stmt.query(params![site_id, start, end]).map_err(|err| err.to_string())?
        };
        let mut values = Vec::new();
        while let Some(row) = result.next().map_err(|err| err.to_string())? {
            values.push(json!({
                "site_id": row.get::<_, String>(0).map_err(|err| err.to_string())?,
                "date_local": row.get::<_, String>(1).map_err(|err| err.to_string())?,
                "model": row.get::<_, String>(2).map_err(|err| err.to_string())?,
                "snapshot_id": row.get::<_, String>(3).map_err(|err| err.to_string())?,
                "wave_height_max": row.get::<_, Option<f64>>(4).map_err(|err| err.to_string())?,
                "wave_period_max": row.get::<_, Option<f64>>(5).map_err(|err| err.to_string())?,
                "wave_direction_dominant": row.get::<_, Option<f64>>(6).map_err(|err| err.to_string())?
            }));
        }
        Ok::<_, String>(values)
    })).await.map_err(|_| ApiError { error: "query_timeout".into(), message: "query exceeded the 15 second execution window".into() })?
      .map_err(|err| ApiError::internal(format!("query task failed: {err}")))?
      .map_err(ApiError::internal)?;
    if rows.len() > MAX_ROWS {
        return Err(ApiError {
            error: "response_too_large".into(),
            message: format!("series exceeds the {MAX_ROWS} row limit; narrow the date range"),
        });
    }
    Ok(Json(
        json!({"dataset_version": *state.dataset_version, "site_id": site_for_response, "source": source, "snapshot_policy": policy, "row_count": rows.len(), "records": rows}),
    ))
}

async fn climatology(
    State(state): State<AppState>,
    Path(site_id): Path<String>,
    Query(query): Query<SourceQuery>,
) -> Result<Json<Value>, ApiError> {
    if !valid_site_id(&site_id) {
        return Err(ApiError::bad_request("invalid site id"));
    }
    let source = normalize_source(query.source.as_deref())?;
    let glob = source_glob(&state.root, source);
    let site_for_query = site_id.clone();
    let permit = state
        .permits
        .clone()
        .acquire_owned()
        .await
        .map_err(|_| ApiError::internal("query service is shutting down"))?;
    let rows = tokio::time::timeout(QUERY_TIMEOUT, tokio::task::spawn_blocking(move || {
        let _permit = permit;
        let conn = Connection::open_in_memory().map_err(|err| err.to_string())?;
        let sql = format!("SELECT month(try_cast(date_local AS DATE)) AS month, count(wave_height_max), count(*), avg(wave_height_max), quantile_cont(wave_height_max, 0.5), quantile_cont(wave_height_max, 0.95), avg(wave_period_max) FROM (SELECT * FROM read_parquet('{glob}') WHERE site_id = ? QUALIFY row_number() OVER(PARTITION BY site_id, model, date_local ORDER BY snapshot_id DESC) = 1) GROUP BY month ORDER BY month");
        let mut stmt = conn.prepare(&sql).map_err(|err| err.to_string())?;
        let mut result = stmt.query(params![site_for_query]).map_err(|err| err.to_string())?;
        let mut values = Vec::new();
        while let Some(row) = result.next().map_err(|err| err.to_string())? {
            values.push(json!({
                "month": row.get::<_, i64>(0).map_err(|err| err.to_string())?,
                "valid_sample_count": row.get::<_, i64>(1).map_err(|err| err.to_string())?,
                "row_count": row.get::<_, i64>(2).map_err(|err| err.to_string())?,
                "mean_wave_height_source_value": row.get::<_, Option<f64>>(3).map_err(|err| err.to_string())?,
                "median_wave_height_source_value": row.get::<_, Option<f64>>(4).map_err(|err| err.to_string())?,
                "p95_wave_height_source_value": row.get::<_, Option<f64>>(5).map_err(|err| err.to_string())?,
                "mean_wave_period_source_value": row.get::<_, Option<f64>>(6).map_err(|err| err.to_string())?
            }));
        }
        Ok::<_, String>(values)
    })).await.map_err(|_| ApiError { error: "query_timeout".into(), message: "query exceeded the 15 second execution window".into() })?
      .map_err(|err| ApiError::internal(format!("query task failed: {err}")))?
      .map_err(ApiError::internal)?;
    Ok(Json(
        json!({"dataset_version": *state.dataset_version, "site_id": site_id, "source": source, "aggregation": "available daily source records grouped by calendar month; no long-term normal implied", "units": "source units not confirmed by upstream metadata", "months": rows}),
    ))
}

async fn exceedance(
    State(state): State<AppState>,
    Path(site_id): Path<String>,
    Query(query): Query<ExceedanceQuery>,
) -> Result<Json<Value>, ApiError> {
    if !valid_site_id(&site_id) {
        return Err(ApiError::bad_request("invalid site id"));
    }
    if !query.threshold.is_finite() {
        return Err(ApiError::bad_request("threshold must be finite"));
    }
    let source = normalize_source(query.source.as_deref())?;
    let glob = source_glob(&state.root, source);
    let site_for_query = site_id.clone();
    let permit = state
        .permits
        .clone()
        .acquire_owned()
        .await
        .map_err(|_| ApiError::internal("query service is shutting down"))?;
    let result = tokio::time::timeout(QUERY_TIMEOUT, tokio::task::spawn_blocking(move || {
        let _permit = permit;
        let conn = Connection::open_in_memory().map_err(|err| err.to_string())?;
        let sql = format!("SELECT count(wave_height_max), count(*) FILTER (WHERE wave_height_max >= ?) FROM (SELECT * FROM read_parquet('{glob}') WHERE site_id = ? QUALIFY row_number() OVER(PARTITION BY site_id, model, date_local ORDER BY snapshot_id DESC) = 1)");
        let mut stmt = conn.prepare(&sql).map_err(|err| err.to_string())?;
        let mut rows = stmt.query(params![query.threshold, site_for_query]).map_err(|err| err.to_string())?;
        let row = rows.next().map_err(|err| err.to_string())?.ok_or("query returned no aggregate row")?;
        Ok::<_, String>((row.get::<_, i64>(0).map_err(|err| err.to_string())?, row.get::<_, i64>(1).map_err(|err| err.to_string())?))
    })).await.map_err(|_| ApiError { error: "query_timeout".into(), message: "query exceeded the 15 second execution window".into() })?
      .map_err(|err| ApiError::internal(format!("query task failed: {err}")))?
      .map_err(ApiError::internal)?;
    let (valid_sample_count, exceedance_count) = result;
    Ok(Json(
        json!({"dataset_version": *state.dataset_version, "site_id": site_id, "source": source, "threshold_source_value": query.threshold, "comparison": ">=", "valid_sample_count": valid_sample_count, "exceedance_count": exceedance_count, "empirical_probability": if valid_sample_count > 0 { Some(exceedance_count as f64 / valid_sample_count as f64) } else { None }, "time_weighted": false}),
    ))
}

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let root = std::env::var_os("LITTORAL_PROJECT_ROOT")
        .map(PathBuf::from)
        .unwrap_or(std::env::current_dir()?);
    let audit_path = root.join("data/manifests/dataset-audit.json");
    let audit: Value = serde_json::from_slice(&tokio::fs::read(&audit_path).await?)?;
    let dataset_version = audit
        .get("revision")
        .and_then(Value::as_str)
        .unwrap_or("unversioned")
        .to_string();
    let state = AppState {
        root,
        dataset_version: Arc::new(dataset_version),
        permits: Arc::new(Semaphore::new(4)),
    };
    let app = Router::new()
        .route("/api/v1/health", get(health))
        .route("/api/v1/datasets", get(datasets))
        .route("/api/v1/harbours", get(harbours))
        .route("/api/v1/harbours/{site_id}/series", get(series))
        .route("/api/v1/harbours/{site_id}/climatology", get(climatology))
        .route("/api/v1/harbours/{site_id}/exceedance", get(exceedance))
        .layer(middleware::from_fn(cors))
        .with_state(state);
    let address = std::env::var("LITTORAL_API_BIND").unwrap_or_else(|_| "127.0.0.1:8080".into());
    let listener = tokio::net::TcpListener::bind(&address).await?;
    println!("LITTORAL Axum API listening at http://{address}");
    axum::serve(listener, app).await?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn source_allowlist_rejects_unknown_values() {
        assert_eq!(
            normalize_source(Some("marine_recent")).unwrap(),
            "marine_recent"
        );
        assert!(normalize_source(Some("../../secrets")).is_err());
    }

    #[test]
    fn site_id_is_constrained() {
        assert!(valid_site_id("trincomalee_1"));
        assert!(!valid_site_id("../secrets"));
        assert!(!valid_site_id(""));
    }

    #[test]
    fn date_range_validation_checks_calendar_and_size() {
        assert!(validate_range(Some("2024-02-29"), Some("2024-03-01")).is_ok());
        assert!(validate_range(Some("2025-02-29"), Some("2025-03-01")).is_err());
        assert!(validate_range(Some("2020-01-01"), Some("2030-01-01")).is_ok());
        assert!(validate_range(Some("2020-01-01"), Some("2031-01-01")).is_err());
        assert!(validate_range(Some("2026-02-01"), Some("2026-01-01")).is_err());
    }

    #[test]
    fn query_errors_map_to_their_http_statuses() {
        assert_eq!(
            ApiError::bad_request("bad").into_response().status(),
            StatusCode::BAD_REQUEST
        );
        assert_eq!(
            ApiError {
                error: "response_too_large".into(),
                message: "large".into()
            }
            .into_response()
            .status(),
            StatusCode::PAYLOAD_TOO_LARGE
        );
        assert_eq!(
            ApiError {
                error: "query_timeout".into(),
                message: "slow".into()
            }
            .into_response()
            .status(),
            StatusCode::GATEWAY_TIMEOUT
        );
    }
}
