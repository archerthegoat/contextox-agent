"""Local CLI entrypoints (`cantir` and `contextox`) for Cantir v2.

Permitted CLI scope:
- `doctor`: local readiness checks (Python, SQLite, DuckDB, MCP, dsh binary & Lockdown Patch, skills)
- `start`: launch local FastAPI Workbench + Loopback MCP Gateway strictly bound to `127.0.0.1`
- `data seed`: deterministically generate the 505,600-row dirty Qinglan Outdoor dataset
- `openapi`: emit canonical OpenAPI JSON schema for TypeScript contract generation
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import tempfile
from typing import Sequence

import uvicorn

from contextox import __version__
from contextox.api import LOOPBACK_HOST, build_doctor_report, create_app
from contextox.credentials import EnvFileError, load_env_file
from contextox.data_seed import DEFAULT_OUTPUT_DIR, seed_finance_ecom_v2
from contextox.local_install import InstanceAlreadyRunning, data_directory, own_instance


def _cmd_doctor(args: argparse.Namespace) -> int:
    target_dir = Path(args.data_dir).expanduser().resolve() if args.data_dir else data_directory().resolve()
    report = build_doctor_report(data_dir=target_dir)
    if args.json:
        print(report.model_dump_json(indent=2))
    else:
        status_banner = "PASS" if report.ok else "FAIL"
        print(f"Cantir Doctor ({report.app_name} v{report.version}) — {status_banner}")
        print(f"  Bind Host : {report.bind_host}")
        print(f"  Data Dir  : {report.data_dir}")
        print(f"  Python    : {report.python_version}")
        for item in report.checks:
            marker = f"[{item.status}]"
            print(f"  {marker:8s} {item.label}: {item.detail}")
    return 0 if report.ok else 1


def _cmd_start(args: argparse.Namespace) -> int:
    if args.host != LOOPBACK_HOST:
        print(
            f"Refusing to bind to non-loopback host {args.host!r}; Cantir only binds to {LOOPBACK_HOST}.",
            file=sys.stderr,
        )
        return 2

    if args.env_file:
        try:
            load_env_file(Path(args.env_file))
        except EnvFileError as exc:
            print(f"Configuration error: {exc}", file=sys.stderr)
            return 2

    target_dir = Path(args.data_dir).expanduser().resolve() if args.data_dir else data_directory().resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    static_dir = Path(args.static_dir).expanduser().resolve() if args.static_dir else None

    try:
        with own_instance(target_dir, args.port):
            app = create_app(data_dir=target_dir, port=args.port, static_dir=static_dir)
            print(f"Cantir Workbench listening on http://{LOOPBACK_HOST}:{args.port}")
            uvicorn.run(
                app,
                host=LOOPBACK_HOST,
                port=args.port,
                log_level=args.log_level,
            )
            return 0
    except InstanceAlreadyRunning as exc:
        port_hint = f" on port {exc.port}" if exc.port else ""
        print(f"Another Cantir instance is already using {target_dir}{port_hint}.", file=sys.stderr)
        return 1


def _cmd_data_seed(args: argparse.Namespace) -> int:
    out_dir = Path(args.output).expanduser().resolve()
    manifest = seed_finance_ecom_v2(out_dir, seed=args.seed)
    print(manifest.model_dump_json(indent=2))
    return 0


def _cmd_openapi(args: argparse.Namespace) -> int:
    with tempfile.TemporaryDirectory(prefix="cantir_openapi_") as tmp_dir:
        app = create_app(data_dir=Path(tmp_dir))
        schema = app.openapi()
        encoded = json.dumps(schema, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        if args.output:
            out_path = Path(args.output).expanduser().resolve()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(encoded, encoding="utf-8")
        else:
            sys.stdout.write(encoded)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cantir",
        description="Cantir (ContextOx v2) — Local Cross-BU Federated Coordination Harness",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_doc = sub.add_parser("doctor", help="Check local Python, SQLite, DuckDB, MCP, and dsh Lockdown readiness.")
    p_doc.add_argument("--data-dir", type=str, default=None, help="Override local Cantir data directory.")
    p_doc.add_argument("--json", action="store_true", help="Emit structured JSON report.")
    p_doc.set_defaults(func=_cmd_doctor)

    p_start = sub.add_parser("start", help="Start the local Cantir Workbench and Loopback MCP Gateway.")
    p_start.add_argument("--host", type=str, default=LOOPBACK_HOST, help="Bind address (must be 127.0.0.1).")
    p_start.add_argument("--port", type=int, default=8765, help="Loopback TCP port (default: 8765).")
    p_start.add_argument("--data-dir", type=str, default=None, help="Override local Cantir data directory.")
    p_start.add_argument("--static-dir", type=str, default=None, help="Override static SPA directory.")
    p_start.add_argument("--env-file", type=str, default=None, help="Optional explicit env file for DEEPSEEK_API_KEY.")
    p_start.add_argument("--log-level", type=str, default="info", choices=["critical", "error", "warning", "info", "debug"])
    p_start.set_defaults(func=_cmd_start)

    p_data = sub.add_parser("data", help="Reproducible local dataset operations.")
    data_sub = p_data.add_subparsers(dest="data_command", required=True)
    p_seed = data_sub.add_parser("seed", help="Generate the deterministic 505,600-row Qinglan Outdoor v2 dataset.")
    p_seed.add_argument("--output", type=str, default=str(DEFAULT_OUTPUT_DIR), help="Target output directory.")
    p_seed.add_argument("--seed", type=int, default=42, help="Deterministic RNG seed (default: 42).")
    p_seed.set_defaults(func=_cmd_data_seed)

    p_openapi = sub.add_parser("openapi", help="Export canonical OpenAPI JSON schema.")
    p_openapi.add_argument("--output", type=str, default=None, help="Optional output file path.")
    p_openapi.set_defaults(func=_cmd_openapi)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
