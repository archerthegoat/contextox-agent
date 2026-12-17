"""Pure-stdlib `asyncio` loopback HTTP/1.1 + WebSocket prefix reverse proxy for Cantir v2.

Zero third-party WebSocket or proxy dependencies. Strictly binds to `127.0.0.1`.

Routing:
- `GET /` (or `HEAD /`) -> ensures default workspace exists, 302 redirects to `/bu/federation/`
- `/api`, `/api/*`, `/mcp`, `/mcp/*`, `/openapi.json`, `/docs*`, `/redoc*`
    -> forwarded verbatim to internal FastAPI + Loopback MCP Gateway (`127.0.0.1:<api_port>`)
- `/bu/{bu_slug}` (without trailing slash) -> 302 redirect to `/bu/{bu_slug}/`
- `/bu/{bu_slug}/{rest}` (HTTP + WebSocket `/bu/{bu_slug}/api/remote.mux`)
    -> lazily spawns isolated `dsh --profile web` for `bu_slug in {finance, ecommerce, federation}`,
       strips `/bu/{bu_slug}` prefix matching `dsh --public-url` prefix-stripping semantics,
       auto-bootstraps `dsh` HttpOnly auth cookie transparently (zero 401 screen), rewrites
       `Set-Cookie` `Path=/` -> `Path=/bu/{bu_slug}/` for strict per-BU cookie isolation,
       ensures `X-Frame-Options: SAMEORIGIN`, and pipes `101 Switching Protocols` WebSocket
       streams bidirectionally over raw TCP.
"""

from __future__ import annotations

import asyncio
import re
import time
from typing import Awaitable, Callable
from urllib.parse import parse_qs, urlsplit

from contextox.runtime import DshWebBootError, DshWebPool, SLUG_TO_BU_ID

LOOPBACK_HOST = "127.0.0.1"
_MAX_HEADER_BYTES = 64 * 1024
_STREAM_CHUNK_BYTES = 16 * 1024
_BU_PATH_RE = re.compile(r"^/bu/([a-z0-9_-]+)(/.*)?$")
_SET_COOKIE_ROOT_PATH_RE = re.compile(r"(;\s*Path=)/(?=(?:\s*;|\s*$))", re.IGNORECASE)
_CSP_FRAME_ANCESTORS_NONE_RE = re.compile(r"(frame-ancestors\s+)'none'", re.IGNORECASE)

_FASTAPI_PREFIXES: tuple[str, ...] = (
    "/api/",
    "/mcp/",
    "/docs/",
    "/redoc/",
)
_FASTAPI_EXACT: frozenset[str] = frozenset(
    {
        "/api",
        "/mcp",
        "/openapi.json",
        "/docs",
        "/redoc",
    }
)


def _is_fastapi_path(path: str) -> bool:
    return path in _FASTAPI_EXACT or any(path.startswith(prefix) for prefix in _FASTAPI_PREFIXES)


def _rewrite_set_cookie_path(header_value: str, bu_slug: str) -> str:
    """Scope upstream `dsh` auth cookies (`Path=/`) strictly to `/bu/{bu_slug}/`."""
    return _SET_COOKIE_ROOT_PATH_RE.sub(rf"\1/bu/{bu_slug}/", header_value)


def _rewrite_location_header(header_value: str, bu_slug: str) -> str:
    """Keep relative redirects (`./`) intact; prefix root-absolute redirects under `/bu/{bu_slug}`."""
    if header_value.startswith("/") and not header_value.startswith(f"/bu/{bu_slug}/"):
        return f"/bu/{bu_slug}{header_value}"
    return header_value


def _parse_header_block(raw_block: bytes) -> tuple[str, list[tuple[str, str]]]:
    text = raw_block.decode("latin-1")
    lines = text.split("\r\n")
    start_line = lines[0]
    headers: list[tuple[str, str]] = []
    for line in lines[1:]:
        if not line:
            continue
        if ":" not in line:
            continue
        name, value = line.split(":", 1)
        headers.append((name.strip(), value.strip()))
    return start_line, headers


def _header_value(headers: list[tuple[str, str]], name_lower: str) -> str | None:
    for name, value in headers:
        if name.lower() == name_lower:
            return value
    return None


def _header_values(headers: list[tuple[str, str]], name_lower: str) -> list[str]:
    return [value for name, value in headers if name.lower() == name_lower]


async def _read_http_head(reader: asyncio.StreamReader) -> bytes | None:
    """Read raw HTTP header block up to and including `\\r\\n\\r\\n`."""
    buf = bytearray()
    while True:
        chunk = await reader.readuntil(b"\r\n")
        buf.extend(chunk)
        if len(buf) > _MAX_HEADER_BYTES:
            raise ValueError("HTTP header block exceeds 64 KiB limit")
        if buf.endswith(b"\r\n\r\n"):
            return bytes(buf[:-4])
        if chunk == b"\r\n" and len(buf) == 2:
            return None


async def _send_simple_response(
    writer: asyncio.StreamWriter,
    status: int,
    reason: str,
    *,
    body: bytes = b"",
    content_type: str = "text/plain; charset=utf-8",
    extra_headers: list[tuple[str, str]] | None = None,
    head_only: bool = False,
) -> None:
    lines = [
        f"HTTP/1.1 {status} {reason}",
        f"Content-Type: {content_type}",
        f"Content-Length: {len(body)}",
        "Cache-Control: no-store",
        "Connection: close",
    ]
    if extra_headers:
        for k, v in extra_headers:
            lines.append(f"{k}: {v}")
    raw = ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1")
    if not head_only:
        raw += body
    writer.write(raw)
    await writer.drain()


async def _forward_request_body(
    client_reader: asyncio.StreamReader,
    up_writer: asyncio.StreamWriter,
    headers: list[tuple[str, str]],
) -> None:
    """Forward HTTP/1.1 request body (supports Content-Length and Transfer-Encoding: chunked)."""
    te = (_header_value(headers, "transfer-encoding") or "").lower()
    if "chunked" in te:
        while True:
            size_line = await client_reader.readuntil(b"\r\n")
            up_writer.write(size_line)
            size_hex = size_line.split(b";", 1)[0].strip()
            chunk_size = int(size_hex, 16)
            if chunk_size == 0:
                # Forward trailer lines up to final CRLF
                while True:
                    trailer = await client_reader.readuntil(b"\r\n")
                    up_writer.write(trailer)
                    if trailer == b"\r\n":
                        break
                await up_writer.drain()
                return
            remaining = chunk_size + 2  # payload + trailing CRLF
            while remaining > 0:
                data = await client_reader.read(min(_STREAM_CHUNK_BYTES, remaining))
                if not data:
                    raise EOFError("Unexpected EOF in chunked request body")
                up_writer.write(data)
                remaining -= len(data)
            await up_writer.drain()
        return

    cl_raw = _header_value(headers, "content-length")
    if cl_raw is not None:
        remaining = int(cl_raw)
        while remaining > 0:
            data = await client_reader.read(min(_STREAM_CHUNK_BYTES, remaining))
            if not data:
                raise EOFError("Unexpected EOF in request body")
            up_writer.write(data)
            remaining -= len(data)
        await up_writer.drain()


async def _pipe_raw_stream(
    src: asyncio.StreamReader,
    dst: asyncio.StreamWriter,
) -> None:
    """Bidirectional zero-copy-style TCP stream pipe used after HTTP 101 WebSocket upgrade."""
    try:
        while True:
            data = await src.read(_STREAM_CHUNK_BYTES)
            if not data:
                break
            dst.write(data)
            await dst.drain()
    except (ConnectionError, asyncio.CancelledError, OSError):
        pass
    finally:
        try:
            if dst.can_write_eof():
                dst.write_eof()
        except Exception:
            pass


class LoopbackReverseProxy:
    """Pure-stdlib `asyncio` HTTP/1.1 + WebSocket prefix reverse proxy strictly on `127.0.0.1`."""

    def __init__(
        self,
        *,
        host: str = LOOPBACK_HOST,
        port: int = 8765,
        internal_api_port: int,
        dsh_web_pool: DshWebPool,
        workspace_id_resolver: Callable[[], Awaitable[str]],
    ) -> None:
        if host != LOOPBACK_HOST:
            raise ValueError(f"LoopbackReverseProxy strictly requires host={LOOPBACK_HOST!r}, got {host!r}")
        self.host = host
        self.port = int(port)
        self.internal_api_port = int(internal_api_port)
        self.dsh_web_pool = dsh_web_pool
        self._workspace_id_resolver = workspace_id_resolver
        self._server: asyncio.AbstractServer | None = None
        self._actual_port: int = self.port
        self._active_tasks: set[asyncio.Task[None]] = set()
        self._boot_locks: dict[tuple[str, str], asyncio.Lock] = {}
        self._upstream_pool: dict[int, list[tuple[asyncio.StreamReader, asyncio.StreamWriter, float]]] = {}
        self._pool_max_per_port = 6
        self._pool_idle_ttl_sec = 20.0

    def _validate_loopback_host_and_origin(self, headers: list[tuple[str, str]]) -> tuple[str, str] | None:
        """Fail closed (403) on DNS-rebinding `Host` or cross-origin `Origin` BEFORE redirects or proxying."""
        host_val = (_header_value(headers, "host") or "").strip().lower()
        allowed_hosts = {f"{LOOPBACK_HOST}:{self._actual_port}", f"localhost:{self._actual_port}"}
        if self._actual_port == 80:
            allowed_hosts.update({LOOPBACK_HOST, "localhost"})
        if not host_val or host_val not in allowed_hosts:
            return (
                "untrusted_host",
                f"Untrusted Host header {host_val!r}; only loopback {LOOPBACK_HOST}:{self._actual_port} or localhost:{self._actual_port} allowed.",
            )
        origin_val = _header_value(headers, "origin")
        if origin_val is not None:
            cleaned = origin_val.strip()
            try:
                orig = urlsplit(cleaned)
            except Exception:
                return ("untrusted_origin", "Malformed Origin header rejected.")
            orig_port = orig.port if orig.port is not None else (80 if orig.scheme == "http" else None)
            if (
                orig.scheme != "http"
                or (orig.hostname or "").lower() not in (LOOPBACK_HOST, "localhost")
                or orig_port != self._actual_port
                or orig.path not in ("", "/")
                or orig.query
                or orig.fragment
            ):
                return ("untrusted_origin", f"Cross-origin request rejected: Origin {cleaned!r} is not loopback.")
        return None

    async def _acquire_upstream(self, port: int) -> tuple[asyncio.StreamReader, asyncio.StreamWriter, bool]:
        """Pop a live pooled HTTP/1.1 connection for `port` or open a new loopback TCP connection."""
        now = time.monotonic()
        bucket = self._upstream_pool.get(port)
        while bucket:
            reader, writer, ts = bucket.pop()
            if (now - ts) > self._pool_idle_ttl_sec or writer.is_closing() or reader.at_eof():
                try:
                    writer.close()
                except Exception:
                    pass
                continue
            return reader, writer, True
        reader, writer = await asyncio.open_connection(LOOPBACK_HOST, port)
        return reader, writer, False

    def _release_upstream(self, port: int, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if writer.is_closing() or reader.at_eof():
            try:
                writer.close()
            except Exception:
                pass
            return
        bucket = self._upstream_pool.setdefault(port, [])
        if len(bucket) >= self._pool_max_per_port:
            try:
                writer.close()
            except Exception:
                pass
            return
        bucket.append((reader, writer, time.monotonic()))

    async def _close_upstream_pool(self) -> None:
        all_conns = [item for bucket in self._upstream_pool.values() for item in bucket]
        self._upstream_pool.clear()
        for _reader, writer, _ts in all_conns:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass

    def _boot_lock(self, ws_id: str, bu_slug: str) -> asyncio.Lock:
        key = (ws_id, bu_slug)
        lock = self._boot_locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._boot_locks[key] = lock
        return lock

    def _resolve_referer_bu_slug(self, headers: list[tuple[str, str]]) -> str | None:
        """Extract a validated loopback BU slug from `Referer: http://127.0.0.1:<port>/bu/{slug}/...`."""
        referer = _header_value(headers, "referer")
        if not referer:
            return None
        try:
            ref = urlsplit(referer)
        except Exception:
            return None
        if ref.scheme != "http":
            return None
        if ref.hostname not in (LOOPBACK_HOST, "localhost"):
            return None
        if self._actual_port > 0 and ref.port != self._actual_port:
            return None
        ref_match = _BU_PATH_RE.match(ref.path or "")
        if not ref_match:
            return None
        ref_slug = ref_match.group(1)
        if ref_slug not in SLUG_TO_BU_ID:
            return None
        return ref_slug

    @property
    def actual_port(self) -> int:
        return self._actual_port

    async def start(self) -> int:
        """Start listening on `127.0.0.1:<port>` and return the bound TCP port."""
        self._server = await asyncio.start_server(
            self._dispatch_client,
            host=self.host,
            port=self.port,
        )
        sockets = self._server.sockets
        if sockets:
            self._actual_port = int(sockets[0].getsockname()[1])
        if self.dsh_web_pool.front_port == 0:
            self.dsh_web_pool.front_port = self._actual_port
            if self.dsh_web_pool.mcp_base_url.endswith(":0"):
                self.dsh_web_pool.mcp_base_url = f"http://{LOOPBACK_HOST}:{self._actual_port}"
            if self.dsh_web_pool.api_base_url.endswith(":0/api"):
                self.dsh_web_pool.api_base_url = f"http://{LOOPBACK_HOST}:{self._actual_port}/api"
        return self._actual_port

    async def stop(self) -> None:
        await self._close_upstream_pool()
        if self._server is not None:
            server = self._server
            self._server = None
            server.close()
            if hasattr(server, "close_clients"):
                server.close_clients()
            for task in list(self._active_tasks):
                task.cancel()
            if self._active_tasks:
                await asyncio.gather(*list(self._active_tasks), return_exceptions=True)
            try:
                await asyncio.wait_for(server.wait_closed(), timeout=2.0)
            except asyncio.TimeoutError:
                if hasattr(server, "abort_clients"):
                    server.abort_clients()

    async def _dispatch_client(
        self,
        client_reader: asyncio.StreamReader,
        client_writer: asyncio.StreamWriter,
    ) -> None:
        task = asyncio.current_task()
        if task is not None:
            self._active_tasks.add(task)
        try:
            await self._handle_client(client_reader, client_writer)
        finally:
            if task is not None:
                self._active_tasks.discard(task)

    async def _handle_client(
        self,
        client_reader: asyncio.StreamReader,
        client_writer: asyncio.StreamWriter,
    ) -> None:
        try:
            try:
                raw_head = await asyncio.wait_for(_read_http_head(client_reader), timeout=15.0)
            except (asyncio.IncompleteReadError, asyncio.TimeoutError, ConnectionError):
                return
            if not raw_head:
                return

            start_line, headers = _parse_header_block(raw_head)
            parts = start_line.split(" ")
            if len(parts) < 3:
                await _send_simple_response(client_writer, 400, "Bad Request", body=b"Malformed HTTP request line")
                return

            method, raw_target, http_version = parts[0].upper(), parts[1], parts[2]
            if (host_err := self._validate_loopback_host_and_origin(headers)) is not None:
                code, msg = host_err
                await _send_simple_response(
                    client_writer,
                    403,
                    "Forbidden",
                    body=f'{{"code":"{code}","message":"{msg}"}}'.encode("utf-8"),
                    content_type="application/json",
                    head_only=(method == "HEAD"),
                )
                return
            split = urlsplit(raw_target)
            path = split.path or "/"
            query = split.query

            # 1. Root `/` -> auto-bootstrap default workspace and redirect to native Federation `dsh --profile web`
            if path == "/" and method in ("GET", "HEAD"):
                await self._workspace_id_resolver()
                loc = "/bu/federation/" + (f"?{query}" if query else "")
                await _send_simple_response(
                    client_writer,
                    302,
                    "Found",
                    extra_headers=[("Location", loc)],
                    head_only=(method == "HEAD"),
                )
                return

            # 2. Internal FastAPI Control Plane & Loopback MCP Gateway
            if _is_fastapi_path(path):
                upstream_target = path if not query else f"{path}?{query}"
                await self._proxy_request(
                    client_reader=client_reader,
                    client_writer=client_writer,
                    method=method,
                    upstream_target=upstream_target,
                    http_version=http_version,
                    headers=headers,
                    upstream_port=self.internal_api_port,
                    bu_slug=None,
                    auth_token=None,
                    is_bu_root_nav=False,
                )
                return

            # 3. 3-BU OS-Isolated `dsh --profile web` prefix routes (`/bu/{finance|ecommerce|federation}/...`)
            bu_match = _BU_PATH_RE.match(path)
            if bu_match:
                bu_slug = bu_match.group(1)
                remainder = bu_match.group(2)
                if bu_slug not in SLUG_TO_BU_ID:
                    await _send_simple_response(
                        client_writer,
                        404,
                        "Not Found",
                        body=f'{{"code":"unknown_bu_scope","message":"Unknown BU scope: {bu_slug}"}}'.encode("utf-8"),
                        content_type="application/json",
                    )
                    return

                # Canonical trailing slash redirect so `<base href="./">` always resolves inside `/bu/{bu_slug}/`
                if remainder is None:
                    loc = f"/bu/{bu_slug}/" + (f"?{query}" if query else "")
                    await _send_simple_response(
                        client_writer,
                        302,
                        "Found",
                        extra_headers=[("Location", loc)],
                    )
                    return

                ws_id = await self._workspace_id_resolver()
                try:
                    async with self._boot_lock(ws_id, bu_slug):
                        inst = await self.dsh_web_pool.aensure_started(ws_id, bu_slug)
                except DshWebBootError as exc:
                    body = f'{{"code":"dsh_web_boot_failed","message":"{str(exc)}"}}'.encode("utf-8")
                    await _send_simple_response(
                        client_writer,
                        502,
                        "Bad Gateway",
                        body=body,
                        content_type="application/json",
                    )
                    return

                upstream_path = remainder or "/"
                query_params = parse_qs(query, keep_blank_values=True)
                has_token_query = "token" in query_params
                is_bu_root_nav = method in ("GET", "HEAD") and upstream_path == "/" and not has_token_query

                # Zero-login seamless cookie bootstrap on first visit to `/bu/{bu_slug}/`
                if is_bu_root_nav:
                    cookie_hdr = " ".join(_header_values(headers, "cookie"))
                    if "dsh-auth-" not in cookie_hdr:
                        await _send_simple_response(
                            client_writer,
                            302,
                            "Found",
                            extra_headers=[("Location", f"/bu/{bu_slug}/?token={inst.auth_token}")],
                        )
                        return

                upstream_target = upstream_path if not query else f"{upstream_path}?{query}"
                await self._proxy_request(
                    client_reader=client_reader,
                    client_writer=client_writer,
                    method=method,
                    upstream_target=upstream_target,
                    http_version=http_version,
                    headers=headers,
                    upstream_port=inst.port,
                    bu_slug=bu_slug,
                    auth_token=inst.auth_token,
                    is_bu_root_nav=is_bu_root_nav,
                )
                return

            # 4. Recover non-prefixed browser GET/HEAD navigations (e.g. `/settings`, `/sessions/...`)
            # when carrying a validated loopback `Referer: http://127.0.0.1:<port>/bu/{slug}/...`.
            if (
                method in ("GET", "HEAD")
                and path.startswith("/")
                and not path.startswith("//")
                and not path.startswith("/bu/")
                and ".." not in path.split("/")
            ):
                ref_slug = self._resolve_referer_bu_slug(headers)
                if ref_slug is not None:
                    loc = f"/bu/{ref_slug}{path}" + (f"?{query}" if query else "")
                    await _send_simple_response(
                        client_writer,
                        302,
                        "Found",
                        extra_headers=[("Location", loc)],
                    )
                    return

            # 5. Fail closed on unrecognized paths
            await _send_simple_response(
                client_writer,
                404,
                "Not Found",
                body=b'{"code":"not_found","message":"Route not found on Cantir loopback proxy."}',
                content_type="application/json",
            )
        except Exception:
            try:
                await _send_simple_response(
                    client_writer,
                    502,
                    "Bad Gateway",
                    body=b'{"code":"proxy_error","message":"Upstream proxy error."}',
                    content_type="application/json",
                )
            except Exception:
                pass
        finally:
            try:
                client_writer.close()
                await client_writer.wait_closed()
            except Exception:
                pass

    async def _proxy_request(
        self,
        *,
        client_reader: asyncio.StreamReader,
        client_writer: asyncio.StreamWriter,
        method: str,
        upstream_target: str,
        http_version: str,
        headers: list[tuple[str, str]],
        upstream_port: int,
        bu_slug: str | None,
        auth_token: str | None,
        is_bu_root_nav: bool,
    ) -> None:
        upgrade_hdr = (_header_value(headers, "upgrade") or "").lower()
        conn_hdr = (_header_value(headers, "connection") or "").lower()
        is_websocket = "websocket" in upgrade_hdr and "upgrade" in conn_hdr

        if is_websocket:
            up_reader, up_writer = await asyncio.open_connection(LOOPBACK_HOST, upstream_port)
            reused = False
        else:
            up_reader, up_writer, reused = await self._acquire_upstream(upstream_port)
        keep_upstream = False
        try:
            front_authority = f"{LOOPBACK_HOST}:{self._actual_port}"
            out_headers: list[tuple[str, str]] = []
            has_host = False
            for name, value in headers:
                low = name.lower()
                if low in ("proxy-connection", "keep-alive"):
                    continue
                if low == "connection":
                    if is_websocket:
                        out_headers.append((name, value))
                    continue
                if low == "host":
                    has_host = True
                    out_headers.append(("Host", front_authority if bu_slug else value))
                    continue
                out_headers.append((name, value))

            if not has_host:
                out_headers.append(("Host", front_authority))
            if not is_websocket:
                out_headers.append(("Connection", "keep-alive"))

            req_head_bytes = (
                "\r\n".join([f"{method} {upstream_target} {http_version}", *(f"{k}: {v}" for k, v in out_headers)])
                + "\r\n\r\n"
            ).encode("latin-1")

            async def _send_and_read_head() -> bytes | None:
                up_writer.write(req_head_bytes)
                await up_writer.drain()
                if not is_websocket:
                    await _forward_request_body(client_reader, up_writer, headers)
                return await _read_http_head(up_reader)

            try:
                raw_resp_head = await _send_and_read_head()
            except (asyncio.IncompleteReadError, ConnectionError, OSError):
                if reused and method in ("GET", "HEAD") and not _header_value(headers, "content-length") and not _header_value(headers, "transfer-encoding"):
                    try:
                        up_writer.close()
                    except Exception:
                        pass
                    up_reader, up_writer = await asyncio.open_connection(LOOPBACK_HOST, upstream_port)
                    reused = False
                    raw_resp_head = await _send_and_read_head()
                else:
                    raise

            if not raw_resp_head:
                await _send_simple_response(client_writer, 502, "Bad Gateway", body=b"Empty upstream response")
                return

            resp_status_line, resp_headers = _parse_header_block(raw_resp_head)
            resp_parts = resp_status_line.split(" ", 2)
            resp_status = int(resp_parts[1]) if len(resp_parts) >= 2 and resp_parts[1].isdigit() else 502
            up_conn_close = "close" in (_header_value(resp_headers, "connection") or "").lower()

            # Self-healing cookie refresh on stale dsh-auth cookie
            if is_bu_root_nav and resp_status == 401 and bu_slug and auth_token:
                await _send_simple_response(
                    client_writer,
                    302,
                    "Found",
                    extra_headers=[("Location", f"/bu/{bu_slug}/?token={auth_token}")],
                )
                return

            is_redirect = resp_status in (301, 302, 303, 307, 308)
            rewritten_headers: list[tuple[str, str]] = []
            has_xfo = False
            for name, value in resp_headers:
                low = name.lower()
                if low in ("keep-alive", "proxy-connection"):
                    continue
                if low == "connection" and not (is_websocket and resp_status == 101):
                    continue
                if is_redirect and low == "cache-control":
                    continue
                if bu_slug is not None and low == "set-cookie":
                    value = _rewrite_set_cookie_path(value, bu_slug)
                elif bu_slug is not None and low == "location":
                    value = _rewrite_location_header(value, bu_slug)
                elif bu_slug is not None and low == "x-frame-options":
                    has_xfo = True
                    if value.strip().upper() != "SAMEORIGIN":
                        value = "SAMEORIGIN"
                elif bu_slug is not None and low == "content-security-policy":
                    value = _CSP_FRAME_ANCESTORS_NONE_RE.sub(r"\1'self'", value)
                rewritten_headers.append((name, value))

            if bu_slug is not None and not has_xfo and not (is_websocket and resp_status == 101):
                rewritten_headers.append(("X-Frame-Options", "SAMEORIGIN"))
            if is_redirect:
                rewritten_headers.append(("Cache-Control", "no-store"))
            if not (is_websocket and resp_status == 101):
                rewritten_headers.append(("Connection", "close"))

            resp_head_bytes = (
                "\r\n".join([resp_status_line, *(f"{k}: {v}" for k, v in rewritten_headers)])
                + "\r\n\r\n"
            ).encode("latin-1")
            client_writer.write(resp_head_bytes)
            await client_writer.drain()

            # WebSocket 101 Switching Protocols -> raw bidirectional TCP pipe
            if is_websocket and resp_status == 101:
                c2u = asyncio.create_task(_pipe_raw_stream(client_reader, up_writer))
                u2c = asyncio.create_task(_pipe_raw_stream(up_reader, client_writer))
                try:
                    _done, pending = await asyncio.wait({c2u, u2c}, return_when=asyncio.FIRST_COMPLETED)
                    for task in pending:
                        task.cancel()
                        try:
                            await task
                        except (asyncio.CancelledError, Exception):
                            pass
                finally:
                    for task in (c2u, u2c):
                        if not task.done():
                            task.cancel()
                return

            # HEAD / 204 / 304 have no body -> upstream socket stays clean for keep-alive reuse
            if method == "HEAD" or resp_status in (204, 304):
                keep_upstream = not up_conn_close
                return

            resp_ct = (_header_value(resp_headers, "content-type") or "").lower()
            is_sse = "text/event-stream" in resp_ct
            resp_te = (_header_value(resp_headers, "transfer-encoding") or "").lower()
            resp_cl_raw = _header_value(resp_headers, "content-length")

            if not is_sse and "chunked" in resp_te:
                while True:
                    size_line = await up_reader.readuntil(b"\r\n")
                    client_writer.write(size_line)
                    chunk_size = int(size_line.split(b";", 1)[0].strip(), 16)
                    if chunk_size == 0:
                        while True:
                            trailer = await up_reader.readuntil(b"\r\n")
                            client_writer.write(trailer)
                            if trailer == b"\r\n":
                                break
                        await client_writer.drain()
                        keep_upstream = not up_conn_close
                        return
                    remaining = chunk_size + 2
                    while remaining > 0:
                        data = await up_reader.read(min(_STREAM_CHUNK_BYTES, remaining))
                        if not data:
                            return
                        client_writer.write(data)
                        remaining -= len(data)
                    await client_writer.drain()
            elif not is_sse and resp_cl_raw is not None and resp_cl_raw.strip().isdigit():
                remaining = int(resp_cl_raw.strip())
                while remaining > 0:
                    data = await up_reader.read(min(_STREAM_CHUNK_BYTES, remaining))
                    if not data:
                        return
                    client_writer.write(data)
                    await client_writer.drain()
                    remaining -= len(data)
                keep_upstream = not up_conn_close
                return

            async def _stream_upstream_to_client() -> None:
                while True:
                    chunk = await up_reader.read(_STREAM_CHUNK_BYTES)
                    if not chunk:
                        break
                    client_writer.write(chunk)
                    await client_writer.drain()

            if not is_sse:
                await _stream_upstream_to_client()
            else:
                async def _watch_client_eof() -> None:
                    try:
                        while True:
                            if not await client_reader.read(1):
                                return
                    except (ConnectionError, asyncio.CancelledError, OSError):
                        return

                stream_task = asyncio.create_task(_stream_upstream_to_client())
                eof_task = asyncio.create_task(_watch_client_eof())
                try:
                    done, pending = await asyncio.wait({stream_task, eof_task}, return_when=asyncio.FIRST_COMPLETED)
                    for task in pending:
                        task.cancel()
                        try:
                            await task
                        except (asyncio.CancelledError, Exception):
                            pass
                    for task in done:
                        if task is stream_task and not task.cancelled():
                            exc = task.exception()
                            if exc is not None and not isinstance(exc, (ConnectionError, OSError)):
                                raise exc
                finally:
                    for task in (stream_task, eof_task):
                        if not task.done():
                            task.cancel()
        finally:
            if keep_upstream:
                self._release_upstream(upstream_port, up_reader, up_writer)
            else:
                try:
                    up_writer.close()
                    await up_writer.wait_closed()
                except Exception:
                    pass


__all__ = ["LoopbackReverseProxy", "LOOPBACK_HOST"]
