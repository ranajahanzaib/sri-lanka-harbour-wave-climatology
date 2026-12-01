.PHONY: setup dev dev-api dev-edge fetch-data fetch-standard fetch-full process-data validate-data discover-waverys fetch-waverys fetch-era5 build test benchmark publish-data deploy

setup:
	pnpm install
	uv sync
	cargo fetch --locked

dev:
	pnpm dev

dev-api:
	cargo run --workspace --bin littoral-api

dev-edge:
	pnpm --filter littoral-edge dev

PROFILE ?= small

fetch-data:
	uv run python scripts/fetch_data.py --profile "$(PROFILE)"

fetch-standard:
	$(MAKE) fetch-data PROFILE=standard

fetch-full:
	$(MAKE) fetch-data PROFILE=full

process-data:
	uv run python scripts/process_data.py --profile "$(PROFILE)"

validate-data:
	uv run python scripts/process_data.py --validate --profile "$(PROFILE)"

discover-waverys:
	uv run python scripts/discover_waverys.py

fetch-waverys:
	uv run python scripts/fetch_waverys.py

fetch-era5:
	@test -n "$(YEAR)" -a -n "$(MONTH)" || (echo 'Set YEAR and MONTH'; exit 2)
	uv run python scripts/fetch_era5.py --year "$(YEAR)" --month "$(MONTH)"

publish-data:
	uv run python scripts/publish_r2.py $(if $(DRY_RUN),--dry-run,)

build:
	pnpm build
	cargo check --workspace

test:
	uv run python -m unittest discover -s tests
	cargo test --workspace

benchmark:
	uv run python scripts/benchmark.py

deploy:
	@test -n "$(CLOUDFLARE_PAGES_PROJECT)" || (echo 'Set CLOUDFLARE_PAGES_PROJECT; see docs/deployment.md'; exit 2)
	@test -n "$(LITTORAL_EDGE_BASE_URL)" || (echo 'Set LITTORAL_EDGE_BASE_URL to the deployed Worker URL'; exit 2)
	@test -f data/manifests/current-manifest.json -a -f data/manifests/r2-published.json || (echo 'Publish a dataset version first with make publish-data'; exit 2)
	@python3 -c 'import json,pathlib,sys; a=json.loads(pathlib.Path("data/manifests/current-manifest.json").read_text()); b=json.loads(pathlib.Path("data/manifests/r2-published.json").read_text()); sys.exit(0 if a["version"]==b["version"] else "published version does not match current dataset")'
	pnpm --filter littoral-edge deploy
	NEXT_PUBLIC_LITTORAL_API_BASE_URL="$(LITTORAL_EDGE_BASE_URL)" CLOUDFLARE_PAGES_PROJECT="$(CLOUDFLARE_PAGES_PROJECT)" pnpm --filter littoral-atlas pages:deploy
