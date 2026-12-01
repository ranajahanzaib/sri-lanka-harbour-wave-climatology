"""Upload immutable versioned atlas assets, then atomically advance the current manifest."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUCKET = "littoral-data"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--bucket", default=BUCKET)
    args = parser.parse_args()
    assets = {
        "atlas": ROOT / "web/public/data/atlas.json",
        "boundary": ROOT / "web/public/data/sri-lanka-boundary.geojson",
    }
    missing = [str(path) for path in assets.values() if not path.is_file()]
    if missing:
        raise SystemExit(f"Missing generated publication assets: {', '.join(missing)}")
    audit_path = ROOT / "data/manifests/dataset-audit.json"
    if not audit_path.is_file():
        raise SystemExit("Missing dataset audit; run `make process-data` first")
    audit = json.loads(audit_path.read_text())
    revision = audit.get("revision", "")
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise SystemExit("Dataset audit does not contain a pinned source revision")
    atlas_hash = sha256(assets["atlas"])
    version = f"r{revision[:12]}-{atlas_hash[:12]}"
    published = {
        "version": version,
        "created_at_utc": datetime.now(UTC).isoformat(),
        "source": audit.get("source"),
        "source_revision": revision,
        "profile": audit.get("profile"),
        "date_start": audit.get("date_start"),
        "date_end": audit.get("date_end"),
        "assets": {
            name: {"url": f"/v1/data/{version}/{path.name}", "bytes": path.stat().st_size, "sha256": sha256(path)}
            for name, path in assets.items()
        },
    }
    version_manifest = ROOT / "data/manifests" / f"published-{version}.json"
    version_manifest.write_text(json.dumps(published, indent=2) + "\n")
    plan = []
    for path in assets.values():
        key = f"versions/{version}/{path.name}"
        plan.append(["pnpm", "--filter", "littoral-edge", "exec", "wrangler", "r2", "object", "put", f"{args.bucket}/{key}", "--file", str(path)])
    plan.append(["pnpm", "--filter", "littoral-edge", "exec", "wrangler", "r2", "object", "put", f"{args.bucket}/versions/{version}/manifest.json", "--file", str(version_manifest)])
    current_manifest = ROOT / "data/manifests/current-manifest.json"
    current_manifest.write_text(json.dumps(published, separators=(",", ":")) + "\n")
    # This pointer is uploaded last; readers see either the old complete version or the new one.
    plan.append(["pnpm", "--filter", "littoral-edge", "exec", "wrangler", "r2", "object", "put", f"{args.bucket}/current/manifest.json", "--file", str(current_manifest)])
    if args.dry_run:
        print(json.dumps({"version": version, "publish_order": ["atlas", "boundary", "version manifest", "current pointer"], "commands": plan}, indent=2))
        return
    for command in plan:
        subprocess.run(command, cwd=ROOT, check=True)
    marker = ROOT / "data/manifests/r2-published.json"
    marker.write_text(json.dumps({"version": version, "bucket": args.bucket, "published_at_utc": datetime.now(UTC).isoformat()}, indent=2) + "\n")
    print(f"Published {version} to {args.bucket}; current manifest updated last.")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
