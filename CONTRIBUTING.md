# Contributing

Contributions to LITTORAL are welcome. Open an issue to discuss a substantial change, then submit a pull request with a clear summary, relevant evidence, and any user-facing documentation updates.

## Development setup

Use the [run locally](README.md#run-locally) instructions to install dependencies and start the application. Create a branch for your change:

```bash
git switch -c describe-your-change
```

Before submitting a pull request, run the checks relevant to the files you changed:

```bash
uv run --frozen ruff check scripts tests
make test
pnpm --filter littoral-atlas lint
pnpm --filter littoral-edge exec tsc -p tsconfig.json
make build
```

The Python data validation command is `make validate-data`; it requires the acquired source files. CI runs the Python lint and tests, source-data validation, frontend lint and static build, Worker type check, and Rust formatting, tests, Clippy, and build checks.

## Data and scientific changes

Keep raw source records and their provenance intact. Document source versions, access dates, licenses, units, temporal coverage, and transformations for new data. Do not present model output as observation, imply accuracy without independent validation, or fill missing spatial fields with invented values. Review [data licensing](docs/data-licensing.md) before adding or redistributing a dataset.

Do not include credentials, private data, downloaded caches, or generated build output in a contribution. Use `.env.example` to identify supported local configuration; submit no populated environment files.

## Issues and pull requests

Use the issue templates to report reproducible problems or propose changes. Pull requests should explain the behavior change, note relevant data or scientific implications, and state which checks were run. Link related issues when applicable.
