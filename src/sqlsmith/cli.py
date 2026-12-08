"""``sqlsmith`` command line.

sqlsmith serve                         # loopback API + demo UI (mock backend by default)
sqlsmith demo                          # in-process end-to-end walkthrough, no server needed
sqlsmith fixtures --out DIR            # (re)build synthetic tenant databases
sqlsmith artifacts inventory ROOT --out CSV
sqlsmith artifacts manifest PATH
sqlsmith artifacts verify --root ROOT [--registry FILE]
sqlsmith artifacts copy SRC DST        # copy + re-hash; never overwrites or deletes
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sqlsmith import __version__

DEFAULT_REGISTRY = Path("artifacts/manifests/artifact_registry.json")


def port_in_use(host: str, port: int) -> bool:
    """True if something already accepts connections on host:port (probed via loopback)."""
    import socket

    probe = "127.0.0.1" if host in ("0.0.0.0", "localhost") else ("::1" if host == "::" else host)  # noqa: S104
    family = socket.AF_INET6 if ":" in probe else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((probe, port)) == 0


def _is_sqlsmith(host: str, port: int) -> bool:
    """True if the listener on host:port answers /health as a SQLSmith gateway."""
    import urllib.request

    probe = "127.0.0.1" if host in ("0.0.0.0", "localhost") else host  # noqa: S104
    netloc = f"[{probe}]" if ":" in probe else probe
    try:
        with urllib.request.urlopen(f"http://{netloc}:{port}/health", timeout=1) as resp:
            return json.loads(resp.read(4096)).get("service") == "sqlsmith"
    except (OSError, ValueError, AttributeError):
        return False


def _free_port_near(host: str, port: int) -> int | None:
    for candidate in range(port + 1, min(port + 50, 65535)):
        if not port_in_use(host, candidate):
            return candidate
    return None


def _serve(args: argparse.Namespace) -> int:
    import uvicorn

    from sqlsmith.api.app import create_app
    from sqlsmith.config import Settings, is_loopback

    settings = Settings.from_env()
    host = args.host or settings.host
    port = args.port or settings.port
    if not is_loopback(host) and not settings.enable_public_listener:
        print(
            f"Refusing to bind {host}: set SQLSMITH_ENABLE_PUBLIC_LISTENER=true only inside an "
            "isolated container/network. SQLSmith is research-only (PRODUCTION_NO_GO).",
            file=sys.stderr,
        )
        return 2
    if port_in_use(host, port):
        alt = _free_port_near(host, port)
        hint = f"sqlsmith serve --port {alt}" if alt else "sqlsmith serve --port <free port>"
        if _is_sqlsmith(host, port):
            print(
                f"SQLSmith is already running on port {port}: open http://127.0.0.1:{port}/\n"
                f"To start a second copy, stop that one first (Ctrl+C in its terminal) "
                f"or run: {hint}",
                file=sys.stderr,
            )
        else:
            print(
                f"Port {port} is already in use by another service, so "
                f"http://127.0.0.1:{port}/ would open that service, not SQLSmith.\n"
                f"Stop it, or run: {hint}  (or set SQLSMITH_PORT).",
                file=sys.stderr,
            )
        return 2
    app = create_app(settings)
    keys = app.state.demo_keys
    print(
        f"SQLSmith {__version__} | env={settings.env} backend={settings.backend} | "
        "PRODUCTION_NO_GO (research only)"
    )
    if keys:
        print(f"Demo UI:  http://{'127.0.0.1' if host in ('0.0.0.0', '::') else host}:{port}/")  # noqa: S104
        print("Demo API keys for this process only (synthetic data):")
        for subject, key in keys.items():
            print(f"  {subject:14s} {key}")
    print(f"API docs: http://{host}:{port}/docs")
    uvicorn.run(app, host=host, port=port, log_level="info", access_log=False)
    return 0


def _demo(_: argparse.Namespace) -> int:
    import os
    import tempfile
    import warnings

    warnings.filterwarnings("ignore", message="Using `httpx` with `starlette.testclient`")
    from fastapi.testclient import TestClient

    from sqlsmith.api.app import create_app
    from sqlsmith.config import Settings
    from sqlsmith.inference.mock_backend import EXAMPLE_QUESTIONS

    settings = Settings(
        env="local", backend="mock", fixture_dir=Path(tempfile.mkdtemp(prefix="sqlsmith-demo-"))
    )
    app = create_app(settings)
    keys = app.state.demo_keys
    tenants = {s: p.tenant for s, p in app.state.gateway.store.principals.items()}
    use_color = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
    green, red, dim, reset = (
        ("\033[32m", "\033[31m", "\033[2m", "\033[0m") if use_color else ("", "", "", "")
    )
    print(f"SQLSmith {__version__} demo | mock backend | synthetic tenants | PRODUCTION_NO_GO\n")
    with TestClient(app) as client:
        for subject in ("alice", "analyst_alpha", "bob"):
            headers = {"X-API-Key": keys[subject], "X-Tenant-Id": tenants[subject]}
            print(f"== {subject} (tenant {tenants[subject]}) ==")
            for question in EXAMPLE_QUESTIONS:
                r = client.post(
                    "/v1/generate-execute", json={"question": question}, headers=headers
                )
                body = r.json()
                if r.status_code == 200:
                    print(
                        f"  {green}ALLOW{reset} {question}\n        {dim}{body['sql']}{reset}\n"
                        f"        -> {body['columns']} {body['rows']}"
                    )
                else:
                    err = body["error"]
                    print(
                        f"  {red}DENY {reset} {question}\n        {dim}{body.get('proposed_sql', '')}"
                        f"{reset}\n        -> HTTP {r.status_code} {err['code']}"
                    )
            print()
        r = client.post(
            "/v1/generate-execute",
            json={"question": "How many customers are there?"},
            headers={"X-API-Key": keys["alice"], "X-Tenant-Id": "beta"},
        )
        print(
            f"Cross-tenant attempt (alice claiming tenant beta): HTTP {r.status_code} "
            f"{r.json()['error']['code']}"
        )
        events = app.state.gateway.audit.recent()
        print(f"\nAudit events recorded: {len(events)} (hashes and reason codes only). Last one:")
        print(json.dumps(events[-1].__dict__, indent=2))
    return 0


def _fixtures(args: argparse.Namespace) -> int:
    from sqlsmith.fixtures import create_tenant_databases

    for tenant, path in create_tenant_databases(Path(args.out)).items():
        print(f"{tenant}: {path}")
    return 0


def _artifacts(args: argparse.Namespace) -> int:
    from sqlsmith.artifacts import manifest, registry

    if args.artifacts_cmd == "inventory":
        count, total = manifest.write_inventory(Path(args.root), Path(args.out))
        print(f"files: {count}  size: {total / 1024**3:.2f} GiB  -> {args.out}")
        return 0
    if args.artifacts_cmd == "manifest":
        entries = manifest.directory_manifest(Path(args.path))
        for e in entries:
            print(f"{e.sha256}  {e.size_bytes:>12}  {e.relative_path}")
        print(f"\nmanifest_sha256: {manifest.manifest_digest(entries)}  ({len(entries)} files)")
        return 0
    if args.artifacts_cmd == "copy":
        entries = manifest.copy_verified(Path(args.src), Path(args.dst))
        print(
            f"copied+verified {len(entries)} files; manifest_sha256 "
            f"{manifest.manifest_digest(entries)}"
        )
        return 0
    if args.artifacts_cmd == "verify":
        reg = registry.load_registry(Path(args.registry))
        results = registry.verify_registry(reg, Path(args.root))
        width = max(len(r.logical_id) for r in results) if results else 10
        for r in results:
            print(f"{r.status:17s} {r.logical_id:{width}s} {r.relative_path} {r.detail}")
        counts = {
            s: sum(r.status == s for r in results)
            for s in ("verified", "present_unpinned", "missing", "mismatch")
        }
        print(json.dumps(counts))
        return 1 if counts["mismatch"] else 0
    return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sqlsmith", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--version", action="version", version=f"sqlsmith {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    serve = sub.add_parser("serve", help="run the API (loopback by default)")
    serve.add_argument("--host")
    serve.add_argument("--port", type=int)
    serve.set_defaults(func=_serve)

    sub.add_parser("demo", help="in-process end-to-end demo").set_defaults(func=_demo)

    fx = sub.add_parser("fixtures", help="build synthetic tenant databases")
    fx.add_argument("--out", required=True)
    fx.set_defaults(func=_fixtures)

    art = sub.add_parser("artifacts", help="inventory / hash / verify / copy research artifacts")
    art_sub = art.add_subparsers(dest="artifacts_cmd", required=True)
    inv = art_sub.add_parser("inventory", help="metadata-only file inventory (no hashing)")
    inv.add_argument("root")
    inv.add_argument("--out", required=True)
    man = art_sub.add_parser("manifest", help="sorted per-file SHA-256 manifest of a file or dir")
    man.add_argument("path")
    ver = art_sub.add_parser("verify", help="check an artifact root against the registry")
    ver.add_argument("--root", required=True)
    ver.add_argument("--registry", default=str(DEFAULT_REGISTRY))
    cp = art_sub.add_parser("copy", help="copy with verification; never overwrites/deletes")
    cp.add_argument("src")
    cp.add_argument("dst")
    art.set_defaults(func=_artifacts)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
