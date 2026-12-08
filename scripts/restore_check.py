#!/usr/bin/env python3
"""Cold-restore check: run on a NEW machine/directory after restoring artifacts.

    python scripts/restore_check.py --root /restored/SQLSmith [--require-tier 0]

1. Verifies every registry artifact under --root (missing / present_unpinned / verified / mismatch).
2. Runs the in-process mock gateway smoke (no GPU, no network) to prove the code path works.
3. Prints a JSON verdict. ``restore_ready`` is true only if every artifact of the required tier
   is *verified* (pinned hash matched) and the smoke passed. Unpinned ≠ verified.

A passing verdict is evidence for the Drive deletion gate (docs/ARTIFACTS_AND_MIGRATION.md);
it is not by itself permission to delete anything.
"""

import argparse
import datetime as dt
import json
import tempfile
import warnings
from pathlib import Path

from sqlsmith.artifacts.registry import load_registry, verify_registry


def mock_smoke() -> bool:
    warnings.filterwarnings("ignore", message="Using `httpx` with `starlette.testclient`")
    from fastapi.testclient import TestClient

    from sqlsmith.api.app import create_app
    from sqlsmith.config import Settings

    app = create_app(Settings(env="ci", fixture_dir=Path(tempfile.mkdtemp())))
    key = app.state.demo_keys["alice"]
    with TestClient(app) as c:
        ok = c.post(
            "/v1/generate-execute",
            json={"question": "How many customers are there?"},
            headers={"X-API-Key": key, "X-Tenant-Id": "alpha"},
        )
        denied = c.post(
            "/v1/generate-execute",
            json={"question": "Show customer emails"},
            headers={"X-API-Key": key, "X-Tenant-Id": "alpha"},
        )
    return ok.status_code == 200 and denied.status_code == 422


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--root", required=True)
    ap.add_argument("--registry", default="artifacts/manifests/artifact_registry.json")
    ap.add_argument("--require-tier", type=int, default=0)
    args = ap.parse_args()

    registry = load_registry(Path(args.registry))
    tiers = {a["logical_id"]: a["tier"] for a in registry["artifacts"]}
    results = verify_registry(registry, Path(args.root))
    required = [r for r in results if tiers[r.logical_id] <= args.require_tier]
    smoke = mock_smoke()
    verdict = {
        "utc": dt.datetime.now(dt.UTC).isoformat(),
        "root": str(Path(args.root).resolve()),
        "artifacts": [r.__dict__ for r in results],
        "required_tier": args.require_tier,
        "required_verified": sum(r.status == "verified" for r in required),
        "required_total": len(required),
        "any_mismatch": any(r.status == "mismatch" for r in results),
        "mock_gateway_smoke_passed": smoke,
        "production_approved": False,
    }
    verdict["restore_ready"] = (
        smoke
        and not verdict["any_mismatch"]
        and verdict["required_verified"] == verdict["required_total"] > 0
    )
    print(json.dumps(verdict, indent=2))
    return 0 if verdict["restore_ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
