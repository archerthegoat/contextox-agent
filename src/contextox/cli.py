"""Local CLI entrypoints (`cantir` and `contextox`) for Cantir v2.

Permitted CLI scope:
- `doctor`: local readiness checks (Python, SQLite, DuckDB, MCP, dsh binary & sdk/web Lockdown Patch, skills)
- `start`: launch local Cantir Workbench strictly bound to `127.0.0.1`
  - default `--mode dsh-web`: Lazy 3-BU OS-Isolated `dsh --profile web` Host + Pure-Stdlib
    Loopback HTTP/WebSocket Prefix Proxy + Internal FastAPI Control Plane & MCP Gateway
  - `--mode legacy-spa`: Legacy standalone FastAPI serving `web/dist`
- `data seed`: deterministically generate the 505,600-row dirty Qinglan Outdoor dataset
- `openapi`: emit canonical OpenAPI JSON schema for TypeScript contract generation
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
import signal
import socket
import sys
import tempfile
from typing import Sequence

import uvicorn

from contextox import __version__
from contextox.api import LOOPBACK_HOST, build_doctor_report, create_app
from contextox.credentials import (
    EnvFileError,
    load_env_file,
    provider_base_url,
    provider_key_safe,
)
from contextox.data_seed import DEFAULT_OUTPUT_DIR, seed_finance_ecom_v2
from contextox.local_install import InstanceAlreadyRunning, data_directory, own_instance
from contextox.proxy import LoopbackReverseProxy
from contextox.runtime import (
    DEFAULT_WEB_MODEL,
    DEFAULT_WEB_REASONING_EFFORT,
    DshWebPool,
)


def _allocate_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((LOOPBACK_HOST, 0))
        return int(sock.getsockname()[1])


class DshWebStack:
    """Lifecycle manager combining internal FastAPI, lazy 3-BU `DshWebPool`, and front-door HTTP/WS proxy."""

    def __init__(
        self,
        *,
        data_dir: Path,
        front_port: int = 8765,
        static_dir: Path | None = None,
        skill_dir: Path | None = None,
        plugin_entry_path: Path | None = None,
        default_model: str = DEFAULT_WEB_MODEL,
        reasoning_effort: str = DEFAULT_WEB_REASONING_EFFORT,
        log_level: str = "info",
    ) -> None:
        self.data_dir = Path(data_dir).expanduser().resolve()
        self.front_port = int(front_port)
        self.internal_api_port = _allocate_loopback_port()
        self.default_model = default_model
        self.reasoning_effort = reasoning_effort
        self.log_level = log_level

        self.app = create_app(
            data_dir=self.data_dir,
            port=self.front_port,
            static_dir=static_dir,
            skill_dir=skill_dir,
            default_model=default_model,
            reasoning_effort=reasoning_effort,
        )
        self.dsh_web_pool = DshWebPool(
            data_dir=self.data_dir,
            store=self.app.state.store,
            policy=self.app.state.policy,
            front_port=self.front_port,
            mcp_base_url=f"http://{LOOPBACK_HOST}:{self.front_port}",
            api_base_url=f"http://{LOOPBACK_HOST}:{self.front_port}/api",
            skill_dir=self.app.state.skill_dir,
            plugin_entry_path=plugin_entry_path,
            default_model=default_model,
            reasoning_effort=reasoning_effort,
            api_key_provider=provider_key_safe,
            base_url_provider=provider_base_url,
        )
        self.app.state.dsh_web_pool = self.dsh_web_pool

        async def _resolve_default_ws_id() -> str:
            ws = await asyncio.to_thread(self.app.state.ensure_default_workspace, auto_seed=True)
            return ws.workspace_id

        self.proxy = LoopbackReverseProxy(
            host=LOOPBACK_HOST,
            port=self.front_port,
            internal_api_port=self.internal_api_port,
            dsh_web_pool=self.dsh_web_pool,
            workspace_id_resolver=_resolve_default_ws_id,
        )
        self._uvicorn_server: uvicorn.Server | None = None
        self._uvicorn_task: asyncio.Task[None] | None = None
        self._actual_front_port: int = self.front_port

    @property
    def actual_front_port(self) -> int:
        return self._actual_front_port

    async def start(self) -> int:
        """Start internal FastAPI Uvicorn + front-door HTTP/WS proxy; return bound front port."""
        config = uvicorn.Config(
            self.app,
            host=LOOPBACK_HOST,
            port=self.internal_api_port,
            log_level=self.log_level,
            access_log=(self.log_level in ("debug", "info")),
        )
        server = uvicorn.Server(config)
        # We manage signals cleanly at the stack level.
        server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
        self._uvicorn_server = server
        self._uvicorn_task = asyncio.create_task(server.serve())

        # Wait for internal Uvicorn listener readiness (fail fast if startup crashes).
        for _ in range(200):
            if server.started:
                break
            if self._uvicorn_task.done():
                exc = self._uvicorn_task.exception()
                raise RuntimeError(f"Internal FastAPI server exited during startup: {exc}")
            await asyncio.sleep(0.05)
        if not server.started:
            raise RuntimeError("Timed out waiting for internal FastAPI server startup.")

        bound_port = await self.proxy.start()
        self._actual_front_port = bound_port
        self.app.state.front_port = bound_port
        return bound_port

    async def stop(self) -> None:
        """Gracefully stop proxy, reap all `dsh --profile web` subprocesses, and stop internal FastAPI."""
        await self.proxy.stop()
        await asyncio.to_thread(self.dsh_web_pool.shutdown_all)
        if self._uvicorn_server is not None:
            self._uvicorn_server.should_exit = True
        if self._uvicorn_task is not None:
            try:
                await asyncio.wait_for(self._uvicorn_task, timeout=5.0)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                self._uvicorn_task.cancel()
            self._uvicorn_task = None


async def _serve_dsh_web_forever(stack: DshWebStack) -> int:
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    bound_port = await stack.start()
    print(f"Cantir (dsh-web mode) listening on http://{LOOPBACK_HOST}:{bound_port}/")
    print(f"  Native Cantir   : http://{LOOPBACK_HOST}:{bound_port}/ (redirects to /bu/federation/)")
    print(f"  Federation Exec : http://{LOOPBACK_HOST}:{bound_port}/bu/federation/")
    print(f"  Finance BU      : http://{LOOPBACK_HOST}:{bound_port}/bu/finance/")
    print(f"  E-commerce BU   : http://{LOOPBACK_HOST}:{bound_port}/bu/ecommerce/")
    print(f"  Control Plane   : http://{LOOPBACK_HOST}:{bound_port}/api/cantir/bootstrap")
    print(f"  Default Model   : {stack.default_model} (reasoning_effort={stack.reasoning_effort})")
    sys.stdout.flush()

    try:
        await stop_event.wait()
    finally:
        await stack.stop()
    return 0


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
            if args.mode == "legacy-spa":
                app = create_app(
                    data_dir=target_dir,
                    port=args.port,
                    static_dir=static_dir,
                    default_model=args.model,
                )
                print(f"Cantir Workbench (legacy-spa) listening on http://{LOOPBACK_HOST}:{args.port}")
                uvicorn.run(
                    app,
                    host=LOOPBACK_HOST,
                    port=args.port,
                    log_level=args.log_level,
                )
                return 0

            stack = DshWebStack(
                data_dir=target_dir,
                front_port=args.port,
                static_dir=static_dir,
                default_model=args.model,
                log_level=args.log_level,
            )
            try:
                return asyncio.run(_serve_dsh_web_forever(stack))
            except KeyboardInterrupt:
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
    p_start.add_argument(
        "--mode",
        type=str,
        default="dsh-web",
        choices=["dsh-web", "legacy-spa"],
        help="Runtime UI mode: 'dsh-web' (default, 3-BU isolated dsh web proxy) or 'legacy-spa'.",
    )
    p_start.add_argument(
        "--model",
        type=str,
        default=DEFAULT_WEB_MODEL,
        help=f"Default DeepSeek model ID for dsh sessions (default: {DEFAULT_WEB_MODEL}).",
    )
    p_start.add_argument("--data-dir", type=str, default=None, help="Override local Cantir data directory.")
    p_start.add_argument("--static-dir", type=str, default=None, help="Override static SPA directory (legacy-spa).")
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
