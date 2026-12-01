# Deployment

The frontend is a Next.js static export for Cloudflare Pages. A separate edge Worker reads versioned assets from R2 and exposes a cacheable asset API. The Rust Axum/DuckDB query origin is a separate process and is not deployed by the Worker. Local commands are `make dev` for the web app at `localhost:3000`, `make dev-api` for the query API at `localhost:8080`, and `make dev-edge` for the Worker at `localhost:8787`. Docker Compose runs the API with the checkout mounted read-only. Wrangler uses local R2 emulation by default; it connects to a remote bucket only when remote mode is explicitly enabled.

## Provisioning

Install dependencies with `make setup`. Authenticate Wrangler with `pnpm --filter littoral-edge exec wrangler login`, then create the R2 bucket once:

```bash
pnpm --filter littoral-edge exec wrangler r2 bucket create littoral-data
```

Set `LITTORAL_EDGE_BASE_URL` to the public Worker URL and `CLOUDFLARE_PAGES_PROJECT` to an existing Pages project. For a static build that loads data from R2, the same Worker URL is compiled into the frontend through `NEXT_PUBLIC_LITTORAL_API_BASE_URL`.

## Publish data separately

Validate and generate a dataset version before publishing:

```bash
make validate-data
make publish-data DRY_RUN=1
make publish-data
```

The publisher writes immutable assets below `versions/<version>/`, uploads a per-version manifest, and advances `current/manifest.json` last. The Worker reads only allowlisted assets and supports ETags, byte ranges, immutable asset caching, and a short-lived manifest response. Processing a new dataset invalidates the local publication marker. Previously uploaded immutable versions remain addressable by version, but there is no dedicated rollback command or retention policy.

## Deploy app and Worker

After Pages and R2 resources exist and a matching data version has been published, run:

```bash
make deploy CLOUDFLARE_PAGES_PROJECT=<project> LITTORAL_EDGE_BASE_URL=<worker-url>
```

This deploys the Worker and then builds/deploys the static frontend. It requires a Wrangler login or protected Cloudflare CI credentials. No remote deployment has been performed from this workspace.

Keep Copernicus, CDS, and R2 credentials out of `web/`, `web/public/`, and `NEXT_PUBLIC_*` variables. Configure credential-dependent jobs and CI secrets only in protected server-side environments. R2 publication is separate from application deployment.

## Deployment scope

The Axum API has bounded series responses, a concurrency limit, parameter validation, source allowlisting, a response deadline, and a documented OpenAPI subset. A hosted query origin, authentication, rate limiting, and cancellation of in-progress native DuckDB work are outside its current scope. Scheduled ingestion and environment-specific CI deployment are not configured. The Worker provides versioned asset delivery, not analysis queries. Remote deployment and edge-cache behavior have not been verified from this checkout.
