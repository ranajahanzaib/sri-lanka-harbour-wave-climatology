"use client";

import { REGION } from "@/config/region";
import {
  Activity,
  Anchor,
  ArrowDownToLine,
  ChevronDown,
  CircleHelp,
  Clock3,
  Compass,
  Layers3,
  Pause,
  Play,
  Radio,
  Waves,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";

type Site = {
  site_id: string;
  name: string;
  site_kind: string;
  lat_sea: string;
  lon_sea: string;
  coastal_sector: string;
  verification_status: string;
  coordinate_source_url: string;
};
type RecordRow = {
  site_id: string;
  name: string;
  date_local: string;
  model: string;
  snapshot_id: string;
  source_class: string;
  wave_height_max: number | null;
  wave_period_max: number | null;
  wave_direction_dominant: number | null;
  lat_sea: string;
  lon_sea: string;
  coastal_sector: string;
};
type Atlas = {
  manifest: {
    dataset: string;
    source: string;
    license: string;
    profile: string;
    revision: string;
    date_start: string;
    date_end: string;
    registry: { site_count: number; harbour_count: number };
    sources: Record<
      string,
      { rows: number; date_start: string; date_end: string; models: string[] }
    >;
  };
  sites: Site[];
  records: RecordRow[];
};
type Geometry = {
  type: "Polygon" | "MultiPolygon";
  coordinates: number[][][][] | number[][][];
};
type Geo = { features: { geometry: Geometry }[] };
const sourceNames: Record<string, string> = {
  marine_reanalysis: "Reanalysis",
  marine_recent: "Recent model",
  marine_forecasts: "Forecast",
};
const sections = [
  "Atlas",
  "Harbour profiles",
  "Seasonal view",
  "High-wave days",
  "Model agreement",
  "Methods",
];
const fmt = (n: number | null | undefined) =>
  n == null || !Number.isFinite(n) ? "—" : n.toFixed(2);
const quantile = (xs: number[], q: number) => {
  if (!xs.length) return null;
  const a = [...xs].sort((x, y) => x - y);
  const p = (a.length - 1) * q;
  const i = Math.floor(p);
  return a[i] + (a[Math.min(i + 1, a.length - 1)] - a[i]) * (p - i);
};
const leadDays = (r: RecordRow) =>
  (Date.parse(`${r.date_local}T00:00:00Z`) -
    Date.parse(`${r.snapshot_id}T00:00:00Z`)) /
  86_400_000;
const circular = (xs: number[]) => {
  if (!xs.length) return null;
  const r = xs.map((v) => (v * Math.PI) / 180);
  const x = r.reduce((s, a) => s + Math.sin(a), 0) / r.length;
  const y = r.reduce((s, a) => s + Math.cos(a), 0) / r.length;
  if (Math.hypot(x, y) < 0.05) return null;
  return ((Math.atan2(x, y) * 180) / Math.PI + 360) % 360;
};
const seasons = [
  { label: "First inter-monsoon", months: [2, 3] },
  { label: "Southwest monsoon", months: [4, 5, 6, 7, 8] },
  { label: "Second inter-monsoon", months: [9, 10] },
  { label: "Northeast monsoon", months: [11, 0, 1] },
];

export default function Home() {
  const [atlas, setAtlas] = useState<Atlas | null>(null);
  const [geo, setGeo] = useState<Geo | null>(null);
  const [section, setSection] = useState("Atlas");
  const [source, setSource] = useState("marine_reanalysis");
  const [siteId, setSiteId] = useState("");
  const [requestedDay, setDay] = useState("");
  const [snapshot, setSnapshot] = useState("latest");
  const [leadDay, setLeadDay] = useState(2);
  const [threshold, setThreshold] = useState(2);
  const [playing, setPlaying] = useState(false);
  const [tab, setTab] = useState("height");
  const [error, setError] = useState("");
  useEffect(() => {
    const apiBase = process.env.NEXT_PUBLIC_LITTORAL_API_BASE_URL?.replace(
      /\/$/,
      "",
    );
    const load = async () => {
      let atlasUrl = "/data/atlas.json";
      let boundaryUrl = "/data/sri-lanka-boundary.geojson";
      if (apiBase) {
        const response = await fetch(`${apiBase}/v1/manifest`);
        if (!response.ok)
          throw Error(
            `Published data manifest unavailable (${response.status})`,
          );
        const manifest = await response.json();
        atlasUrl = `${apiBase}${manifest.assets.atlas.url}`;
        boundaryUrl = `${apiBase}${manifest.assets.boundary.url}`;
      }
      const [atlasResponse, boundaryResponse] = await Promise.all([
        fetch(atlasUrl),
        fetch(boundaryUrl),
      ]);
      if (!atlasResponse.ok || !boundaryResponse.ok)
        throw Error("Atlas data or coastline boundary unavailable");
      return [
        await atlasResponse.json(),
        await boundaryResponse.json(),
      ] as const;
    };
    load()
      .then(([a, g]) => {
        const d = a as Atlas;
        setAtlas(d);
        setGeo(g as Geo);
        setSiteId(
          d.sites.find((s) => s.site_kind === "harbour")?.site_id ?? "",
        );
        const re = d.records
          .filter((r) => r.source_class === "marine_reanalysis")
          .map((r) => r.date_local)
          .sort();
        setDay(re.at(-1) ?? "");
      })
      .catch((e) => setError(e.message));
  }, []);

  const sourceRecords = useMemo(
    () => (atlas?.records ?? []).filter((r) => r.source_class === source),
    [atlas, source],
  );
  const dates = useMemo(
    () => [...new Set(sourceRecords.map((r) => r.date_local))].sort(),
    [sourceRecords],
  );
  const day = dates.includes(requestedDay)
    ? requestedDay
    : (dates.at(-1) ?? "");
  const dateRecords = useMemo(
    () => sourceRecords.filter((r) => r.date_local === day),
    [sourceRecords, day],
  );
  const selected = useMemo(() => {
    const rows = dateRecords.filter((r) => r.site_id === siteId);
    if (source !== "marine_forecasts") return rows;
    if (snapshot === "same-day")
      return rows.filter((r) => r.snapshot_id === r.date_local);
    if (snapshot === "fixed-lead")
      return rows.filter(
        (r) => Number.isFinite(leadDays(r)) && leadDays(r) === leadDay,
      );
    const grouped = new Map<string, RecordRow[]>();
    rows.forEach((r) =>
      grouped.set(r.model, [...(grouped.get(r.model) ?? []), r]),
    );
    return [...grouped.values()].flatMap((group) => {
      const sorted = [...group].sort((a, b) =>
        a.snapshot_id.localeCompare(b.snapshot_id),
      );
      return [snapshot === "earliest" ? sorted[0] : sorted.at(-1)!].filter(
        Boolean,
      );
    });
  }, [dateRecords, siteId, source, snapshot, leadDay]);
  const selectedValue = selected[0];
  const series = useMemo(
    () =>
      sourceRecords
        .filter((r) => r.site_id === siteId && r.wave_height_max != null)
        .sort((a, b) => a.date_local.localeCompare(b.date_local)),
    [sourceRecords, siteId],
  );
  const daily = useMemo(() => {
    if (source !== "marine_forecasts") return series;
    const grouped = new Map<string, RecordRow[]>();
    series.forEach((r) =>
      grouped.set(r.date_local, [...(grouped.get(r.date_local) ?? []), r]),
    );
    return [...grouped.values()].flatMap((g) => {
      const sorted = [...g].sort((a, b) =>
        a.snapshot_id.localeCompare(b.snapshot_id),
      );
      return [
        snapshot === "earliest"
          ? sorted[0]
          : snapshot === "same-day"
            ? sorted.find((r) => r.snapshot_id === r.date_local)
            : snapshot === "fixed-lead"
              ? sorted.find((r) => leadDays(r) === leadDay)
              : sorted.at(-1),
      ].filter((r): r is RecordRow => !!r);
    });
  }, [series, source, snapshot, leadDay]);
  const currentValues = dateRecords
    .filter((r) => r.wave_height_max != null)
    .map((r) => r.wave_height_max!);
  const heights = daily.map((r) => r.wave_height_max!).filter(Number.isFinite);
  const periods = daily
    .map((r) => r.wave_period_max)
    .filter((v): v is number => v != null && Number.isFinite(v));
  const mean = heights.length
    ? heights.reduce((s, n) => s + n, 0) / heights.length
    : null;
  const avgDirection = circular(
    daily
      .map((r) => r.wave_direction_dominant)
      .filter((v): v is number => v != null)
      .map((v) => v % 360),
  );
  const concentration = (() => {
    const ds = daily
      .map((r) => r.wave_direction_dominant)
      .filter((v): v is number => v != null)
      .map((v) => v % 360)
      .map((v) => (v * Math.PI) / 180);
    if (!ds.length) return null;
    return Math.hypot(
      ds.reduce((s, v) => s + Math.sin(v), 0) / ds.length,
      ds.reduce((s, v) => s + Math.cos(v), 0) / ds.length,
    );
  })();
  const latestBySite = useMemo(() => {
    const out = new Map<string, RecordRow>();
    dateRecords.forEach((r) => {
      const prev = out.get(r.site_id);
      if (
        source !== "marine_forecasts" || snapshot === "same-day"
          ? !prev
          : !prev ||
            (snapshot === "earliest"
              ? r.snapshot_id < prev.snapshot_id
              : r.snapshot_id > prev.snapshot_id)
      )
        out.set(r.site_id, r);
    });
    return out;
  }, [dateRecords, source, snapshot]);
  const compare = useMemo(() => {
    if (!atlas) return [];
    const a = atlas.records.filter(
      (r) => r.source_class === "marine_reanalysis",
    );
    const b = atlas.records.filter((r) => r.source_class === "marine_recent");
    const bmap = new Map(b.map((r) => [`${r.site_id}|${r.date_local}`, r]));
    return a.flatMap((r) => {
      const other = bmap.get(`${r.site_id}|${r.date_local}`);
      return other && r.wave_height_max != null && other.wave_height_max != null
        ? [
            {
              a: r.wave_height_max,
              b: other.wave_height_max,
              date: r.date_local,
            },
          ]
        : [];
    });
  }, [atlas]);
  const maxCompare = Math.max(...compare.flatMap((p) => [p.a, p.b]), 0.01);
  const highDays = useMemo(
    () =>
      [...daily]
        .filter((r) => (r.wave_height_max ?? -Infinity) >= threshold)
        .sort((a, b) => (b.wave_height_max ?? 0) - (a.wave_height_max ?? 0))
        .slice(0, 15),
    [daily, threshold],
  );
  const exportCsv = () => {
    const rows = daily;
    const csv = [
      "site_id,date_local,model,snapshot_id,source_class,wave_height_max,wave_period_max,wave_direction_dominant",
      ...rows.map((r) =>
        [
          r.site_id,
          r.date_local,
          r.model,
          r.snapshot_id,
          r.source_class,
          r.wave_height_max,
          r.wave_period_max,
          r.wave_direction_dominant,
        ]
          .map((x) => `"${String(x ?? "").replaceAll('"', '""')}"`)
          .join(","),
      ),
    ].join("\n");
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    link.download = `littoral-${siteId}-${source}.csv`;
    link.click();
    URL.revokeObjectURL(link.href);
  };
  const pickDay = (index: number) => {
    if (dates.length)
      setDay(dates[Math.max(0, Math.min(index, dates.length - 1))]);
  };
  useEffect(() => {
    if (!playing) return;
    const id = window.setInterval(() => {
      const i = dates.indexOf(day);
      setDay(dates[i >= dates.length - 1 ? 0 : i + 1] ?? "");
    }, 650);
    return () => window.clearInterval(id);
  }, [playing, dates, day]);

  if (!atlas || !geo)
    return (
      <main className="loading">
        <div className="brand-mark">
          <Waves size={22} />
        </div>
        <p>{error || "Opening the atlas…"}</p>
        <span>Loading source manifest and coastal geometry</span>
      </main>
    );
  const site = atlas.sites.find((s) => s.site_id === siteId);
  const plotValues = daily
    .map((r) => (tab === "height" ? r.wave_height_max : r.wave_period_max))
    .filter((v): v is number => v != null && Number.isFinite(v));
  const plotRows = daily.filter(
    (r) => (tab === "height" ? r.wave_height_max : r.wave_period_max) != null,
  );
  const chartPoints = plotValues.map((v, i) => ({
    x: plotValues.length < 2 ? 0 : (i / (plotValues.length - 1)) * 100,
    y: 100 - (v / Math.max(...plotValues, 0.01)) * 86,
    v,
    r: plotRows[i],
  }));
  const chartLine = chartPoints.map((p) => `${p.x},${p.y}`).join(" ");
  const [minH, maxH] = [
    Math.min(...(currentValues.length ? currentValues : [0])),
    Math.max(...(currentValues.length ? currentValues : [1])),
  ];
  const project = (lon: number, lat: number) => ({
    x: 32 + ((lon - REGION.west) / (REGION.east - REGION.west)) * 720,
    y: 26 + ((REGION.north - lat) / (REGION.north - REGION.south)) * 440,
  });
  const paths: string[] = [];
  for (const feature of geo.features) {
    const polys =
      feature.geometry.type === "Polygon"
        ? [feature.geometry.coordinates as number[][][]]
        : (feature.geometry.coordinates as number[][][][]);
    for (const poly of polys)
      for (const ring of poly)
        paths.push(
          ring
            .map(
              ([lon, lat], i) =>
                `${i ? "L" : "M"}${project(lon, lat).x.toFixed(1)},${project(lon, lat).y.toFixed(1)}`,
            )
            .join(" ") + " Z",
        );
  }
  const sitePoint = site
    ? project(Number(site.lon_sea), Number(site.lat_sea))
    : null;
  const longitudeTicks = Array.from(
    { length: 5 },
    (_, i) => REGION.west + ((REGION.east - REGION.west) * i) / 4,
  );

  return (
    <main className="app-shell">
      <aside className="rail">
        <div className="rail-logo">
          <Waves size={21} />
        </div>
        <div className="rail-rule" />
        <button
          className="rail-icon active"
          title="Atlas"
          onClick={() => setSection("Atlas")}
        >
          <Compass size={18} />
        </button>
        <button
          className="rail-icon"
          title="Harbour profiles"
          onClick={() => setSection("Harbour profiles")}
        >
          <Anchor size={18} />
        </button>
        <button
          className="rail-icon"
          title="Seasonal view"
          onClick={() => setSection("Seasonal view")}
        >
          <Activity size={18} />
        </button>
        <div className="rail-spacer" />
        <span className="rail-coord">
          6.9°N
          <br />
          80.4°E
        </span>
        <button
          className="rail-icon"
          title="Methods"
          onClick={() => setSection("Methods")}
        >
          <CircleHelp size={18} />
        </button>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <div className="wordmark">
            <span className="wordmark-icon">
              <Waves size={16} />
            </span>
            <span>LITTORAL</span>
            <i>/</i>
            <span className="product-name">SRI LANKA WAVE ATLAS</span>
          </div>
          <div className="top-meta">
            <span className="live-dot" /> <span>RESEARCH MODE</span>
            <b className="divider" />
            <span className="clock">
              <Clock3 size={13} /> {day || "—"}
            </span>
          </div>
        </header>
        <div className="page-heading">
          <div>
            <div className="eyebrow">INDIAN OCEAN · SRI LANKA</div>
            <h1>
              Wave environment <em>atlas</em>
            </h1>
            <p>Explore the changing character of Sri Lanka’s coastal waters.</p>
          </div>
          <button className="export-button" onClick={exportCsv}>
            <ArrowDownToLine size={15} /> Export selected series
          </button>
        </div>
        <nav className="section-tabs" aria-label="Atlas sections">
          {sections.map((s) => (
            <button
              key={s}
              className={section === s ? "section-tab current" : "section-tab"}
              onClick={() => setSection(s)}
            >
              {s}
              {s === "Methods" && <span className="quiet-mark">↗</span>}
            </button>
          ))}
        </nav>
        <section className="control-row">
          <label className="control-field">
            <span>DATA SOURCE</span>
            <div className="select-wrap">
              <select
                value={source}
                onChange={(e) => {
                  setSource(e.target.value);
                  setPlaying(false);
                }}
              >
                <option value="marine_reanalysis">
                  ERA5 ocean · reanalysis
                </option>
                <option value="marine_recent">ECMWF WAM · recent model</option>
                <option value="marine_forecasts">
                  ECMWF WAM · forecast snapshots
                </option>
              </select>
              <ChevronDown size={14} />
            </div>
          </label>
          <label className="control-field location-field">
            <span>SAMPLED LOCATION</span>
            <div className="select-wrap">
              <select
                value={siteId}
                onChange={(e) => setSiteId(e.target.value)}
              >
                {atlas.sites.map((s) => (
                  <option key={s.site_id} value={s.site_id}>
                    {s.name}
                    {s.site_kind !== "harbour" ? " · coastal area" : ""}
                  </option>
                ))}
              </select>
              <ChevronDown size={14} />
            </div>
          </label>
          <label className="control-field">
            <span>VALID DATE · LOCAL</span>
            <input
              type="date"
              value={day}
              min={dates[0]}
              max={dates.at(-1)}
              onChange={(e) => setDay(e.target.value)}
            />
          </label>
          {source === "marine_forecasts" && (
            <label className="control-field policy-field">
              <span>SNAPSHOT POLICY</span>
              <div className="select-wrap">
                <select
                  value={snapshot}
                  onChange={(e) => setSnapshot(e.target.value)}
                >
                  <option value="latest">Latest available</option>
                  <option value="earliest">Earliest available</option>
                  <option value="same-day">Same-day snapshot</option>
                  <option value="fixed-lead">Fixed lead day</option>
                </select>
                <ChevronDown size={14} />
              </div>
            </label>
          )}
          {source === "marine_forecasts" && snapshot === "fixed-lead" && (
            <label className="control-field">
              <span>FORECAST LEAD · DAYS</span>
              <input
                type="number"
                min="0"
                step="1"
                value={leadDay}
                onChange={(e) => setLeadDay(Number(e.target.value))}
              />
            </label>
          )}
        </section>
        <div className="source-notice">
          <Radio size={14} />
          <span>
            {sourceNames[source]} ·{" "}
            {selectedValue?.model ?? sourceRecords[0]?.model ?? "—"}
          </span>
          <span className="notice-dot">•</span>
          <span>
            {source === "marine_forecasts"
              ? "Forecast values · snapshots remain distinct"
              : source === "marine_reanalysis"
                ? "Historical reanalysis · daily harbour estimates"
                : "Recent model values · daily harbour estimates"}
          </span>
          <span className="notice-spacer" />
          <span className="not-observed">MODELLED · NOT BUOY OBSERVATIONS</span>
        </div>
        {section === "Atlas" || section === "Harbour profiles" ? (
          <div className="main-grid">
            <section className="map-card panel">
              <div className="panel-heading">
                <div>
                  <span className="panel-index">01</span>
                  <h2>
                    {section === "Atlas"
                      ? "Harbour model samples"
                      : "Harbour sampling point"}
                  </h2>
                </div>
                <div className="map-tools">
                  <span>
                    <i className="legend-dot" />{" "}
                    {source === "marine_forecasts"
                      ? "Forecast snapshot"
                      : "Daily model value"}
                  </span>
                  <span className="layer-label">
                    <Layers3 size={14} /> Marker: height field
                  </span>
                </div>
              </div>
              <div className="map-frame">
                <div className="map-gridlines" />
                <span className="map-label label-india">INDIA</span>
                <span className="map-label label-bay">BAY OF BENGAL</span>
                <span className="map-label label-arabian">ARABIAN SEA</span>
                <span className="map-label label-equator">INDIAN OCEAN</span>
                <svg
                  className="map-svg"
                  viewBox="0 0 790 500"
                  role="img"
                  aria-label="Sri Lanka coastline and model sample locations"
                >
                  <defs>
                    <linearGradient id="land" x1="0" x2="1" y1="0" y2="1">
                      <stop offset="0" stopColor="#d9d3c2" />
                      <stop offset="1" stopColor="#a7af9b" />
                    </linearGradient>
                    <filter
                      id="islandGlow"
                      x="-100%"
                      y="-100%"
                      width="300%"
                      height="300%"
                    >
                      <feGaussianBlur stdDeviation="9" />
                    </filter>
                  </defs>
                  <g transform="translate(2 1)">
                    {paths.map((d, i) => (
                      <path d={d} key={i} className="land-shape" />
                    ))}
                    {atlas.sites.map((s) => {
                      const p = project(Number(s.lon_sea), Number(s.lat_sea));
                      const rec = latestBySite.get(s.site_id);
                      const v = rec?.wave_height_max ?? 0;
                      const spread = maxH - minH || 0.1;
                      const ratio = Math.max(
                        0,
                        Math.min(1, (v - minH) / spread),
                      );
                      return (
                        <g
                          key={s.site_id}
                          className={
                            s.site_id === siteId
                              ? "station selected"
                              : "station"
                          }
                          onClick={() => setSiteId(s.site_id)}
                          role="button"
                          tabIndex={0}
                          onKeyDown={(e) =>
                            e.key === "Enter" && setSiteId(s.site_id)
                          }
                          aria-label={`${s.name}: ${fmt(v)}`}
                        >
                          <circle
                            cx={p.x}
                            cy={p.y}
                            r={14 + ratio * 4}
                            className="station-halo"
                          />
                          <circle
                            cx={p.x}
                            cy={p.y}
                            r={5 + ratio * 2}
                            className="station-core"
                          />
                          <circle
                            cx={p.x}
                            cy={p.y}
                            r={13}
                            className="station-hit"
                          />
                          <title>
                            {s.name} ·{" "}
                            {rec
                              ? `${fmt(rec.wave_height_max)} (source value)`
                              : "no data"}
                          </title>
                        </g>
                      );
                    })}
                    {sitePoint && (
                      <circle
                        cx={sitePoint.x}
                        cy={sitePoint.y}
                        r="12"
                        className="selected-ring"
                      />
                    )}
                  </g>
                </svg>
                <div className="map-coordinates">
                  {longitudeTicks.map((x) => (
                    <span key={x}>{x.toFixed(1)}°E</span>
                  ))}
                </div>
                <div className="map-key">
                  <div>
                    <b className="key-small" />
                    <span>lower source value</span>
                  </div>
                  <div>
                    <b className="key-large" />
                    <span>higher source value</span>
                  </div>
                  <p>Marker radius scales to the values on this date.</p>
                </div>
                <div className="map-credit">
                  <a
                    href="https://www.geoboundaries.org/"
                    target="_blank"
                    rel="noreferrer"
                  >
                    Boundary: geoBoundaries gbOpen · source and licence ↗
                  </a>
                </div>
              </div>
              <div className="timeline">
                <div className="timeline-top">
                  <span>
                    <b>TIME MACHINE</b>
                    <span className="timeline-range">
                      {dates[0]} — {dates.at(-1)}
                    </span>
                  </span>
                  <div className="timeline-control">
                    <button
                      className="play-button"
                      onClick={() => setPlaying(!playing)}
                      aria-label={playing ? "Pause timeline" : "Play timeline"}
                    >
                      {playing ? <Pause size={14} /> : <Play size={14} />}
                    </button>
                    <span>{day}</span>
                    <span className="time-zone">LOCAL DATE</span>
                  </div>
                </div>
                <input
                  aria-label="Select date"
                  type="range"
                  min={0}
                  max={Math.max(dates.length - 1, 0)}
                  value={Math.max(dates.indexOf(day), 0)}
                  onChange={(e) => pickDay(Number(e.target.value))}
                />
                <div className="timeline-ticks">
                  <span>{dates[0]}</span>
                  <span>{dates[Math.floor(dates.length / 2)]}</span>
                  <span>{dates.at(-1)}</span>
                </div>
              </div>
            </section>
            <aside className="analysis-column">
              <section className="site-card panel">
                <div className="site-card-top">
                  <div>
                    <div className="eyebrow">
                      SELECTED SITE ·{" "}
                      {site?.coastal_sector?.toUpperCase() ?? "—"}
                    </div>
                    <h2>{site?.name ?? "—"}</h2>
                  </div>
                  <span className="site-verified">REGISTRY VERIFIED</span>
                </div>
                <div className="site-coordinates">
                  <span>
                    <i /> {site?.lat_sea}°N, {site?.lon_sea}°E
                  </span>
                  <a
                    href={site?.coordinate_source_url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Coordinate source ↗
                  </a>
                </div>
                <div className="metric-grid">
                  <div className="metric">
                    <span>
                      WAVE HEIGHT MAX{" "}
                      <b title="Field name is retained from source. The dataset does not fully specify aggregation semantics.">
                        ⓘ
                      </b>
                    </span>
                    <strong>{fmt(selectedValue?.wave_height_max)}</strong>
                    <small>source value · semantics as supplied</small>
                  </div>
                  <div className="metric">
                    <span>
                      WAVE PERIOD MAX{" "}
                      <b title="Source field wave_period_max; units and aggregation details not specified in the dataset card.">
                        ⓘ
                      </b>
                    </span>
                    <strong>{fmt(selectedValue?.wave_period_max)}</strong>
                    <small>source value · field name retained</small>
                  </div>
                  <div className="metric">
                    <span>
                      DIRECTIONAL MEAN{" "}
                      <b title="Circular mean over the selected site's available series. Source's from/to convention is not documented in the dataset card.">
                        ⓘ
                      </b>
                    </span>
                    <strong>
                      {avgDirection == null
                        ? "—"
                        : `${avgDirection.toFixed(0)}°`}
                    </strong>
                    <small>
                      {avgDirection == null
                        ? "no direction data"
                        : `circular mean · R ${concentration?.toFixed(2) ?? "—"}`}
                    </small>
                  </div>
                  <div className="metric">
                    <span>
                      VALID DAYS{" "}
                      <b title="Rows after applying the selected snapshot policy. Multiple forecast snapshots are not counted as separate days.">
                        ⓘ
                      </b>
                    </span>
                    <strong>{heights.length.toLocaleString()}</strong>
                    <small>available in selected source</small>
                  </div>
                </div>
                <div className="harbour-caveat">
                  <span>!</span>
                  <p>
                    Global model values near a harbour may not resolve harbour
                    entrances, breakwaters, sheltering or local refraction.
                  </p>
                </div>
              </section>
              <section className="chart-card panel">
                <div className="chart-title">
                  <div>
                    <span className="panel-index">02</span>
                    <h2>Daily series</h2>
                  </div>
                  <div className="segmented">
                    <button
                      className={tab === "height" ? "chosen" : ""}
                      onClick={() => setTab("height")}
                    >
                      Height
                    </button>
                    <button
                      className={tab === "period" ? "chosen" : ""}
                      onClick={() => setTab("period")}
                    >
                      Period
                    </button>
                  </div>
                </div>
                <div className="chart-subtitle">
                  <span>{site?.name}</span>
                  <span>
                    {sourceNames[source]} · {daily.length} policy-selected days
                  </span>
                </div>
                <div className="line-chart">
                  <div className="chart-y">
                    <span>high</span>
                    <span>—</span>
                    <span>low</span>
                  </div>
                  <svg
                    viewBox="0 0 100 100"
                    preserveAspectRatio="none"
                    aria-label={`Daily ${tab} series`}
                  >
                    <defs>
                      <linearGradient id="fill" x1="0" x2="0" y1="0" y2="1">
                        <stop
                          offset="0"
                          stopColor="#55d3c7"
                          stopOpacity=".28"
                        />
                        <stop offset="1" stopColor="#55d3c7" stopOpacity="0" />
                      </linearGradient>
                    </defs>
                    {chartPoints.length > 1 && (
                      <>
                        <polygon
                          points={`0,100 ${chartLine} 100,100`}
                          fill="url(#fill)"
                        />
                        <polyline
                          points={chartLine}
                          fill="none"
                          stroke="#51d1c5"
                          strokeWidth=".8"
                          vectorEffect="non-scaling-stroke"
                        />
                      </>
                    )}
                    {chartPoints.map((p) => (
                      <circle
                        key={p.r.date_local + p.r.snapshot_id}
                        cx={p.x}
                        cy={p.y}
                        r="1.05"
                        fill="#83e3d6"
                      >
                        <title>
                          {p.r.date_local}:{" "}
                          {fmt(
                            tab === "height"
                              ? p.r.wave_height_max
                              : p.r.wave_period_max,
                          )}
                        </title>
                      </circle>
                    ))}
                    {day && chartPoints.some((p) => p.r.date_local === day) && (
                      <line
                        x1={chartPoints.find((p) => p.r.date_local === day)?.x}
                        x2={chartPoints.find((p) => p.r.date_local === day)?.x}
                        y1="0"
                        y2="100"
                        stroke="#f0b96f"
                        strokeDasharray="2 3"
                        vectorEffect="non-scaling-stroke"
                      />
                    )}
                  </svg>
                  <div className="chart-x">
                    <span>{daily[0]?.date_local ?? "—"}</span>
                    <span>
                      {daily[Math.floor(daily.length / 2)]?.date_local ?? "—"}
                    </span>
                    <span>{daily.at(-1)?.date_local ?? "—"}</span>
                  </div>
                </div>
                <div className="chart-footer">
                  <span>
                    Mean{" "}
                    <b>
                      {fmt(
                        tab === "height"
                          ? mean
                          : periods.length
                            ? periods.reduce((s, n) => s + n, 0) /
                              periods.length
                            : null,
                      )}
                    </b>
                  </span>
                  <span>
                    P95{" "}
                    <b>
                      {fmt(
                        tab === "height"
                          ? quantile(heights, 0.95)
                          : quantile(periods, 0.95),
                      )}
                    </b>
                  </span>
                  <span>
                    Samples <b>{daily.length}</b>
                  </span>
                </div>
              </section>
            </aside>
          </div>
        ) : section === "Seasonal view" ? (
          <section className="module-card panel">
            <div className="module-head">
              <div>
                <span className="panel-index">03</span>
                <h2>Seasonal distribution</h2>
                <p>
                  Daily records grouped by the configured Sri Lankan seasonal
                  calendar.
                </p>
              </div>
              <span className="short-window">
                SHORT RECORD · NOT A CLIMATOLOGY
              </span>
            </div>
            <div className="season-grid">
              {seasons.map((season) => {
                const xs = daily
                  .filter((r) =>
                    season.months.includes(
                      new Date(`${r.date_local}T00:00:00Z`).getUTCMonth(),
                    ),
                  )
                  .map((r) => r.wave_height_max!)
                  .filter(Number.isFinite);
                const avg = xs.length
                  ? xs.reduce((s, x) => s + x, 0) / xs.length
                  : null;
                const p95 = quantile(xs, 0.95);
                return (
                  <article className="season-card" key={season.label}>
                    <div className="season-label">{season.label}</div>
                    <div className="season-value">{fmt(avg)}</div>
                    <div className="season-unit">source value · mean</div>
                    <div className="season-bar">
                      <i
                        style={{
                          width: `${avg == null ? 0 : Math.min(100, (avg / Math.max(mean ?? 1, 0.1)) * 58)}%`,
                        }}
                      />
                    </div>
                    <div className="season-foot">
                      <span>P95</span>
                      <b>{fmt(p95)}</b>
                      <span>Samples</span>
                      <b>{xs.length}</b>
                    </div>
                  </article>
                );
              })}
            </div>
            <p className="method-note">
              Season years use the calendar year in which each season begins;
              December belongs to the following Northeast monsoon season year.
              This two-year development subset is insufficient for
              climatological normals or robust seasonal inference.
            </p>
          </section>
        ) : section === "High-wave days" ? (
          <section className="module-card panel">
            <div className="module-head">
              <div>
                <span className="panel-index">04</span>
                <h2>Threshold explorer</h2>
                <p>
                  Explore dates whose source wave-height field meets your
                  threshold.
                </p>
              </div>
              <label className="threshold-control">
                THRESHOLD{" "}
                <input
                  type="number"
                  min="0"
                  step=".1"
                  value={threshold}
                  onChange={(e) => setThreshold(Number(e.target.value))}
                />
              </label>
            </div>
            <div className="event-warning">
              Daily records support elevated days only. These are not subdaily
              storm events; missing intervals are not bridged.
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>DATE · LOCAL</th>
                    <th>MODEL</th>
                    <th>SNAPSHOT</th>
                    <th>HEIGHT FIELD</th>
                    <th>PERIOD FIELD</th>
                  </tr>
                </thead>
                <tbody>
                  {highDays.map((r) => (
                    <tr key={`${r.date_local}-${r.snapshot_id}`}>
                      <td>
                        <button
                          className="date-link"
                          onClick={() => {
                            setDay(r.date_local);
                            setSection("Atlas");
                          }}
                        >
                          {r.date_local}
                        </button>
                      </td>
                      <td>{r.model}</td>
                      <td>{r.snapshot_id}</td>
                      <td>{fmt(r.wave_height_max)}</td>
                      <td>{fmt(r.wave_period_max)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {highDays.length === 0 && (
                <div className="empty-state">
                  No rows meet that threshold for the selected source and
                  snapshot policy.
                </div>
              )}
            </div>
          </section>
        ) : section === "Model agreement" ? (
          <section className="module-card panel">
            <div className="module-head">
              <div>
                <span className="panel-index">05</span>
                <h2>Model agreement</h2>
                <p>
                  Paired site-date rows present in the reanalysis and recent
                  model layers.
                </p>
              </div>
              <span className="short-window">NO OBSERVATION VALIDATION</span>
            </div>
            <div className="comparison-stats">
              <div>
                <span>Matched site-days</span>
                <b>{compare.length.toLocaleString()}</b>
              </div>
              <div>
                <span>
                  Mean signed difference <small>(recent − reanalysis)</small>
                </span>
                <b>
                  {compare.length
                    ? fmt(
                        compare.reduce((s, p) => s + p.b - p.a, 0) /
                          compare.length,
                      )
                    : "—"}
                </b>
              </div>
              <div>
                <span>Mean absolute difference</span>
                <b>
                  {compare.length
                    ? fmt(
                        compare.reduce((s, p) => s + Math.abs(p.b - p.a), 0) /
                          compare.length,
                      )
                    : "—"}
                </b>
              </div>
            </div>
            <div className="comparison-scatter">
              <svg viewBox="0 0 100 100" preserveAspectRatio="none">
                <line
                  x1="10"
                  y1="90"
                  x2="90"
                  y2="10"
                  stroke="#496779"
                  strokeDasharray="2 2"
                  vectorEffect="non-scaling-stroke"
                />
                {compare.slice(0, 1200).map((p, i) => {
                  const cx = 10 + (p.a / maxCompare) * 80;
                  const cy = 90 - (p.b / maxCompare) * 80;
                  return (
                    <line
                      key={i}
                      x1={cx}
                      y1={cy}
                      x2={cx + 0.001}
                      y2={cy}
                      stroke="#6bd4c8"
                      strokeWidth="5"
                      strokeLinecap="round"
                      vectorEffect="non-scaling-stroke"
                      opacity=".66"
                    />
                  );
                })}
              </svg>
              <span>ERA5 ocean · daily field</span>
              <b>↔</b>
              <span>ECMWF WAM · daily field</span>
            </div>
            <p className="method-note">
              These values describe model agreement, not accuracy. Both sources
              are model-derived; shared inputs, field definitions and
              aggregation details require further source-level verification
              before interpreting differences.
            </p>
          </section>
        ) : section === "Methods" ? (
          <section className="module-card panel methods-grid">
            <div className="module-head">
              <div>
                <span className="panel-index">06</span>
                <h2>Methods & provenance</h2>
                <p>
                  Every displayed value is traceable to its source layer and
                  sampling rules.
                </p>
              </div>
            </div>
            <div className="method-cards">
              <article>
                <span>01 / SOURCE</span>
                <h3>Sri Lankan Fisheries Weather and Marine Dataset</h3>
                <p>
                  Open-Meteo derived ERA5 and ECMWF values distributed as
                  local-day harbour summaries. Fields and snapshot IDs retained
                  as supplied. Source revision:{" "}
                  <code>{atlas.manifest.revision}</code>
                </p>
                <a
                  href={atlas.manifest.source}
                  target="_blank"
                  rel="noreferrer"
                >
                  Dataset card · CC BY 4.0 ↗
                </a>
              </article>
              <article>
                <span>02 / CIRCULAR DATA</span>
                <h3>Direction statistics</h3>
                <p>
                  Mean angle uses averaged sine and cosine components. Resultant
                  length R indicates concentration; a near-zero resultant makes
                  the mean direction unreliable. Source convention is not
                  documented in the dataset card.
                </p>
              </article>
              <article>
                <span>03 / SNAPSHOTS</span>
                <h3>One selected forecast per site-day</h3>
                <p>
                  Forecast source rows are kept separately by valid date and
                  snapshot ID. Latest, earliest, same-day and fixed lead-day
                  policies are explicit. Forecast snapshots are never counted as
                  independent historical days.
                </p>
              </article>
              <article>
                <span>04 / COASTAL EXTRACTION</span>
                <h3>Harbour point versus model grid</h3>
                <p>
                  Coordinates and verification labels come from the published
                  site registry. This dataset does not expose a gridded field or
                  sampled model-grid coordinates, so grid distance and coastal
                  extraction cannot be inferred here.
                </p>
              </article>
              <article>
                <span>05 / CLIMATOLOGY</span>
                <h3>Reference period and coverage</h3>
                <p>
                  Acquired development subset spans {atlas.manifest.date_start}{" "}
                  to {atlas.manifest.date_end}. It is not the 1991–2020
                  reference period. Means and percentiles shown are descriptive
                  of the available rows only.
                </p>
              </article>
              <article>
                <span>06 / SAFETY & LIMITATIONS</span>
                <h3>Research exploration only</h3>
                <p>
                  Coarse global model values near a harbour do not resolve
                  entrances, breakwaters, local refraction or sheltering. This
                  atlas is not a navigation or operational safety system.
                </p>
              </article>
            </div>
            <div className="data-attribution">
              <b>Data attribution</b>
              <span>
                {atlas.manifest.dataset} · {atlas.manifest.license} · upstream
                attribution to Open-Meteo (ERA5 and ECMWF) per dataset card.
              </span>
              <span>
                Boundary data:{" "}
                <a
                  href="https://www.geoboundaries.org/"
                  target="_blank"
                  rel="noreferrer"
                >
                  geoBoundaries gbOpen, Sri Lanka ADM0 · source and licence ↗
                </a>
                .
              </span>
            </div>
          </section>
        ) : null}
        <footer className="app-footer">
          <span>
            <b>LITTORAL</b> · SRI LANKA WAVE ATLAS
          </span>
          <span>SCIENTIFIC EXPLORATION · NOT FOR NAVIGATION</span>
          <span>
            <a href="/data/atlas.json">DATA MANIFEST</a>
            <i /> {atlas.manifest.date_start} — {atlas.manifest.date_end}
          </span>
        </footer>
      </div>
    </main>
  );
}
