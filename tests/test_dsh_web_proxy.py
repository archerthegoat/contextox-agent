"""Empirical tests for `dsh --profile web` Lockdown Patch, `DshWebPool`, bootstrap API, and HTTP/WS proxy."""

from __future__ import annotations

import asyncio
import base64
import json
import os
from pathlib import Path
import re
import socket
import tempfile
import unittest
import urllib.error
import urllib.request

from contextox.cli import DshWebStack
from contextox.proxy import LoopbackReverseProxy
from contextox.runtime import (
    DEFAULT_WEB_MODEL,
    DEFAULT_WEB_REASONING_EFFORT,
    DshWebPool,
    MANDATORY_WEB_DISABLED_PLUGINS,
    audit_web_lockdown_patch,
    build_web_lockdown_patch,
    default_cantir_plugin_entry_path,
    default_skill_directory,
    render_lockdown_patch_yaml,
    verify_dsh_web_lockdown_with_binary,
)


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _http_call(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
) -> tuple[int, dict[str, str], list[str], bytes]:
    opener = urllib.request.build_opener(_NoRedirectHandler)
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with opener.open(req, timeout=15) as resp:
            set_cookies = resp.headers.get_all("Set-Cookie") or []
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, set_cookies, resp.read()
    except urllib.error.HTTPError as err:
        try:
            set_cookies = err.headers.get_all("Set-Cookie") or []
            return err.code, {k.lower(): v for k, v in err.headers.items()}, set_cookies, err.read()
        finally:
            err.close()


class DshWebLockdownAndProxyTests(unittest.TestCase):
    """Verify web-profile Lockdown, zero-warning `dsh` dump, and live HTTP/WS loopback proxy."""

    def test_01_web_lockdown_patch_audit_presets_telemetry_models_and_plugin_insert(self) -> None:
        skill_dir = default_skill_directory()

        for bu_id in ("fin_bu", "ecom_bu", "federation_mediator"):
            patch = build_web_lockdown_patch(
                bu_id,  # type: ignore[arg-type]
                skill_dir,
                plugin_entry_path=Path("/nonexistent/cantir-ui/index.js"),
            )
            yaml_text = render_lockdown_patch_yaml(patch)
            audit = audit_web_lockdown_patch(patch, rendered_yaml=yaml_text)
            self.assertTrue(audit.ok, msg=f"{bu_id} web audit violations: {audit.violations}")
            self.assertTrue(audit.telemetry_disabled)
            self.assertTrue(audit.coding_tools_disabled)
            self.assertTrue(audit.skill_isolation_enforced)
            self.assertTrue(audit.mcp_env_bound)
            self.assertNotIn("cantir-ui", yaml_text)

            by_id = {e["id"]: e for e in patch if "id" in e}
            for mandatory_off in MANDATORY_WEB_DISABLED_PLUGINS:
                self.assertIs(
                    by_id.get(mandatory_off, {}).get("disabled"),
                    True,
                    msg=f"{mandatory_off} must be disabled",
                )
            # `ui-file-drag` is a pure browser UI DI provider (`fileDrag`) required by `ui-chat`
            # and `ui-attachment`; it must stay enabled while server-side fs/coding tools stay OFF.
            self.assertNotIn("ui-file-drag", by_id)
            self.assertIs(by_id["tool-fs"]["disabled"], True)
            self.assertIs(by_id["tool-fs-search"]["disabled"], True)
            self.assertIs(by_id["tool-bash"]["disabled"], True)
            self.assertIs(by_id["ui-sidebar-files"]["disabled"], True)

            # Confirm DeepSeek-V4.1-Flash default + models NOT overridden (both flash & v4-pro live!)
            llm_ds_cfg = by_id["llm-deepseek"]["config"]
            self.assertEqual(llm_ds_cfg["apiKeyEnv"], "DEEPSEEK_API_KEY")
            self.assertEqual(llm_ds_cfg["thinking"], "enabled")
            self.assertEqual(llm_ds_cfg["reasoningEffort"], DEFAULT_WEB_REASONING_EFFORT)
            self.assertNotIn("models", llm_ds_cfg)

            default_model_cfg = by_id["agent-default-model"]["config"]
            self.assertEqual(default_model_cfg["provider"], "deepseek-official")
            self.assertEqual(default_model_cfg["model"], DEFAULT_WEB_MODEL)
            self.assertEqual(default_model_cfg["reasoningEffort"], DEFAULT_WEB_REASONING_EFFORT)

            # Confirm preset-standard strictly contains ONLY safe plugins
            preset_plugins = by_id["preset-standard"]["config"]["plugins"]
            preset_ids = {p["id"] for p in preset_plugins}
            self.assertIn("persona", preset_ids)
            self.assertIn("tool-ask-user", preset_ids)
            self.assertIn("skill-filesystem", preset_ids)
            self.assertIn("tool-skill", preset_ids)
            for forbidden in ("tool-bash", "tool-fs", "tool-web", "tool-document", "tool-cordis", "present"):
                self.assertNotIn(forbidden, preset_ids)

            self.assertIn("includeDefaultRoots: false", yaml_text)
            self.assertIn("watch: false", yaml_text)
            self.assertIn("process.env.CONTEXTOX_MCP_URL", yaml_text)
            self.assertIn("process.env.CONTEXTOX_MCP_TOKEN", yaml_text)

        # Conditional plugin insert when `index.js` exists
        with tempfile.TemporaryDirectory(prefix="cantir_plug_test_") as td:
            plug_entry = Path(td) / "index.js"
            plug_entry.write_text("export const name = 'cantir-ui'; export function apply() {}\n", encoding="utf-8")
            patch_with_plug = build_web_lockdown_patch("federation_mediator", skill_dir, plug_entry)
            yaml_with_plug = render_lockdown_patch_yaml(patch_with_plug)
            self.assertIn("- insert:", yaml_with_plug)
            self.assertIn("id: \"cantir-ui\"", yaml_with_plug)
            self.assertTrue(audit_web_lockdown_patch(patch_with_plug, rendered_yaml=yaml_with_plug).ok)

        # Negative fail-closed audit tests
        base_patch = build_web_lockdown_patch("fin_bu", skill_dir)

        # 1. Re-enabling unsafe preset or brand plugin fails audit
        tampered_preset = [e for e in base_patch if e.get("id") not in ("preset-ptc", "ui-brand-official")]
        self.assertFalse(audit_web_lockdown_patch(tampered_preset).ok)

        # 2. Sneaking tool-bash or present into preset-standard fails audit
        tampered_std = [dict(e) for e in base_patch]
        for e in tampered_std:
            if e.get("id") == "preset-standard":
                e["config"] = {
                    **e["config"],
                    "plugins": [*e["config"]["plugins"], {"id": "tool-bash", "name": "@deepseek-ai/dsh-tool-bash"}],
                }
        self.assertFalse(audit_web_lockdown_patch(tampered_std).ok)

        # 3. Literal HMAC token or API key in YAML fails audit
        base_yaml = render_lockdown_patch_yaml(base_patch)
        self.assertFalse(
            audit_web_lockdown_patch(
                base_patch,
                rendered_yaml=base_yaml + "\n# Bearer eyJ3b3Jrc3BhY2UiOiJ3cyJ9." + ("a" * 64) + "\n",
            ).ok
        )
        self.assertFalse(
            audit_web_lockdown_patch(
                base_patch,
                rendered_yaml=base_yaml + "\n# apiKey: sk-1234567890abcdef1234567890\n",
            ).ok
        )

    def test_02_real_dsh_web_dump_config_zero_warnings(self) -> None:
        skill_dir = default_skill_directory()
        ok, detail = verify_dsh_web_lockdown_with_binary(skill_dir)
        self.assertTrue(ok, msg=detail)

        # Also verify `- insert:` plugin mount parses cleanly with 0 warnings in real `dsh --dump-config`
        with tempfile.TemporaryDirectory(prefix="cantir_plug_dump_") as td:
            plug_dir = Path(td) / "cantir-ui"
            plug_dir.mkdir(parents=True)
            (plug_dir / "package.json").write_text(
                json.dumps({"name": "cantir-ui", "version": "0.1.0", "type": "module", "main": "./index.js"}),
                encoding="utf-8",
            )
            plug_entry = plug_dir / "index.js"
            plug_entry.write_text("export const name = 'cantir-ui'; export function apply() {}\n", encoding="utf-8")
            ok_plug, detail_plug = verify_dsh_web_lockdown_with_binary(skill_dir, plug_entry)
            self.assertTrue(ok_plug, msg=detail_plug)

    def test_03_live_dsh_web_stack_http_cookie_rpc_ws_bootstrap_and_mcp_pep(self) -> None:
        async def _run_e2e() -> None:
            with tempfile.TemporaryDirectory(prefix="cantir_web_proxy_e2e_") as td:
                plugin_path = default_cantir_plugin_entry_path()
                stack = DshWebStack(
                    data_dir=Path(td),
                    front_port=0,
                    plugin_entry_path=plugin_path if plugin_path.is_file() else None,
                    log_level="warning",
                )
                front_port = await stack.start()
                base_url = f"http://127.0.0.1:{front_port}"
                try:
                    # 1. GET / -> 302 redirect to /workbench/ (with Cache-Control: no-store and auto-seeded workspace)
                    status, hdrs, _, _ = await asyncio.to_thread(_http_call, f"{base_url}/")
                    self.assertEqual(status, 302)
                    self.assertEqual(hdrs.get("location"), "/workbench/")
                    self.assertEqual(hdrs.get("cache-control"), "no-store")

                    # 1b. GET /workbench (no slash) -> 302 /workbench/ (Cache-Control: no-store)
                    status, hdrs, _, _ = await asyncio.to_thread(_http_call, f"{base_url}/workbench")
                    self.assertEqual(status, 302)
                    self.assertEqual(hdrs.get("location"), "/workbench/")
                    self.assertEqual(hdrs.get("cache-control"), "no-store")

                    # 1c. GET /workbench/ -> 200 text/html Fluid Multi-BU Shell (still keeping all 3 dsh procs lazy!)
                    status, hdrs, _, shell_html_bytes = await asyncio.to_thread(_http_call, f"{base_url}/workbench/")
                    self.assertEqual(status, 200)
                    self.assertIn("text/html", hdrs.get("content-type", ""))
                    self.assertEqual(hdrs.get("cache-control"), "no-store")
                    self.assertNotEqual(hdrs.get("x-frame-options", "").upper(), "DENY")
                    shell_html = shell_html_bytes.decode("utf-8")
                    has_native_workbench_file = (plugin_path.parent / "workbench.js").is_file()
                    shell_uses_workbench = "workbench.js" in shell_html
                    if shell_uses_workbench or has_native_workbench_file:
                        self.assertIn("workbench.js", shell_html)
                        self.assertIn("cantir-embed-chat", shell_html)
                        self.assertNotIn("cantir-embed-studio", shell_html)
                    else:
                        self.assertIn("cantir-embed-chat", shell_html)
                        self.assertIn("cantir-embed-studio", shell_html)
                        self.assertIn("shell.js", shell_html)
                        self.assertIn("跨部门总控", shell_html)
                        self.assertIn("财务部", shell_html)
                        self.assertIn("电商部", shell_html)

                    # HEAD /workbench/ -> 200 with exact Content-Length and empty body
                    h_status, h_hdrs, _, h_body = await asyncio.to_thread(
                        _http_call,
                        f"{base_url}/workbench/",
                        method="HEAD",
                    )
                    self.assertEqual(h_status, 200)
                    self.assertEqual(int(h_hdrs.get("content-length", "0")), len(shell_html_bytes))
                    self.assertEqual(h_body, b"")

                    # 1d. GET /workbench/workbench.js (or transitional shell.js) -> 200 valid JS with strict same-origin validation
                    if has_native_workbench_file:
                        status, hdrs, _, wb_js_bytes = await asyncio.to_thread(
                            _http_call,
                            f"{base_url}/workbench/workbench.js",
                        )
                        self.assertEqual(status, 200)
                        self.assertIn("application/javascript", hdrs.get("content-type", ""))
                        self.assertEqual(hdrs.get("cache-control"), "no-store")
                        wb_js = wb_js_bytes.decode("utf-8")
                        self.assertIn("ev.origin === window.location.origin", wb_js)
                        self.assertIn("cantir:chat_ready", wb_js)
                        self.assertIn("cantir:send_prompt", wb_js)
                        self.assertIn("cantir:sync_context", wb_js)
                        # Removed legacy shell.js fails closed 404
                        if not (plugin_path.parent / "shell.js").is_file():
                            old_st, _, _, _ = await asyncio.to_thread(
                                _http_call,
                                f"{base_url}/workbench/shell.js",
                            )
                            self.assertEqual(old_st, 404)
                    elif (plugin_path.parent / "shell.js").is_file():
                        status, hdrs, _, shell_js_bytes = await asyncio.to_thread(
                            _http_call,
                            f"{base_url}/workbench/shell.js",
                        )
                        self.assertEqual(status, 200)
                        self.assertIn("application/javascript", hdrs.get("content-type", ""))
                        self.assertEqual(hdrs.get("cache-control"), "no-store")
                        shell_js = shell_js_bytes.decode("utf-8")
                        self.assertIn("ev.origin === window.location.origin", shell_js)
                        self.assertIn("cantir:chat_ready", shell_js)
                        self.assertIn("cantir:send_prompt", shell_js)
                        self.assertIn("cantir:sync_context", shell_js)

                    # 1e. Unknown or traversal routes under /workbench/ fail closed with 404
                    status, _, _, _ = await asyncio.to_thread(_http_call, f"{base_url}/workbench/nonexistent.js")
                    self.assertEqual(status, 404)
                    status, _, _, _ = await asyncio.to_thread(_http_call, f"{base_url}/workbench/../index.js")
                    self.assertEqual(status, 404)

                    # 2. GET /api/cantir/bootstrap -> 200 with seeded workspace + 3 stopped BU slots
                    status, _, _, raw = await asyncio.to_thread(_http_call, f"{base_url}/api/cantir/bootstrap")
                    self.assertEqual(status, 200)
                    boot = json.loads(raw.decode("utf-8"))
                    ws_id = boot["workspace_id"]
                    self.assertEqual(boot["workspace_name"], "Qinglan Oct-2026 Governance")
                    self.assertTrue(boot["seeded"])
                    self.assertEqual(boot["total_rows"], 505_600)
                    self.assertEqual(boot["table_count"], 11)
                    self.assertTrue(boot["doctor_ok"])
                    self.assertEqual(boot["default_model"], DEFAULT_WEB_MODEL)
                    self.assertEqual(boot["reasoning_effort"], DEFAULT_WEB_REASONING_EFFORT)
                    self.assertTrue(boot["lockdown_summary"]["telemetry_disabled"])
                    self.assertTrue(boot["lockdown_summary"]["session_log_deepseek_disabled"])
                    self.assertTrue(boot["lockdown_summary"]["otel_disabled"])
                    self.assertTrue(boot["lockdown_summary"]["coding_tools_disabled"])
                    self.assertEqual(len(boot["bu_instances"]), 3)
                    self.assertTrue(all(item["status"] == "stopped" for item in boot["bu_instances"]))

                    # 3. GET /bu/federation (no slash) -> 302 /bu/federation/
                    status, hdrs, _, _ = await asyncio.to_thread(_http_call, f"{base_url}/bu/federation")
                    self.assertEqual(status, 302)
                    self.assertEqual(hdrs.get("location"), "/bu/federation/")

                    # 4. GET /bu/federation/ (no cookie) -> lazily boots dsh web & redirects to ?token=...
                    status, hdrs, _, _ = await asyncio.to_thread(_http_call, f"{base_url}/bu/federation/")
                    self.assertEqual(status, 302)
                    auth_loc = hdrs.get("location", "")
                    self.assertTrue(auth_loc.startswith("/bu/federation/?token="), msg=f"Unexpected Location: {auth_loc}")

                    # Verify 0 boot warnings on the spawned dsh web process!
                    fed_inst = stack.dsh_web_pool.get_running(ws_id, "federation")
                    self.assertIsNotNone(fed_inst)
                    assert fed_inst is not None
                    self.assertEqual(fed_inst.boot_warnings, [], msg=f"Unexpected boot warnings: {fed_inst.boot_warnings}")

                    # 5. Follow /bu/federation/?token=... -> 303 ./ + per-BU scoped Set-Cookie Path=/bu/federation/
                    status, hdrs, set_cookies, _ = await asyncio.to_thread(_http_call, f"{base_url}{auth_loc}")
                    self.assertEqual(status, 303)
                    self.assertEqual(hdrs.get("location"), "./")
                    self.assertTrue(set_cookies, msg="Expected Set-Cookie from dsh token bootstrap")
                    self.assertIn("Path=/bu/federation/", set_cookies[0])
                    self.assertIn("dsh-auth-", set_cookies[0])
                    cookie_pair = set_cookies[0].split(";", 1)[0]

                    # 6. Follow GET /bu/federation/ with cookie -> HTTP 200 HTML (with real cantir-ui plugin & iframe-safe XFO!)
                    status, bu_hdrs, _, html_bytes = await asyncio.to_thread(
                        _http_call,
                        f"{base_url}/bu/federation/",
                        headers={"Cookie": cookie_pair},
                    )
                    self.assertEqual(status, 200)
                    self.assertEqual(bu_hdrs.get("x-frame-options", "").upper(), "SAMEORIGIN")
                    html = html_bytes.decode("utf-8", errors="replace")
                    self.assertIn('<base href="./">', html)
                    self.assertIn("__DSH_BOOT__", html)
                    m_boot = re.search(
                        r'globalThis\["__DSH_BOOT__"\]\s*=\s*(\{.*?\});?\s*</script>',
                        html,
                        re.S,
                    )
                    self.assertIsNotNone(m_boot, msg="Expected __DSH_BOOT__ JSON in HTML")
                    assert m_boot is not None
                    boot_entries = {e["id"] for e in json.loads(m_boot.group(1))["entries"]}
                    self.assertIn("@deepseek-ai/dsh-client-ui-file-drag", boot_entries)
                    self.assertIn("@deepseek-ai/dsh-client-ui-chat", boot_entries)
                    self.assertNotIn("@deepseek-ai/dsh-client-ui-brand-official", boot_entries)
                    self.assertNotIn("@deepseek-ai/dsh-client-ui-sidebar-files", boot_entries)
                    self.assertNotIn("@deepseek-ai/dsh-client-ui-sidebar-terminal", boot_entries)
                    self.assertNotIn("@deepseek-ai/dsh-client-ui-plugin-manager", boot_entries)
                    if plugin_path.is_file():
                        self.assertIn("cantir-ui", html)
                        m_client = re.search(r'"(plugins/\?\?cantir-ui/client\.js[^"]*)"', html)
                        self.assertIsNotNone(m_client, msg="Expected cantir-ui/client.js in __DSH_BOOT__")
                        assert m_client is not None
                        c_status, _, _, c_bytes = await asyncio.to_thread(
                            _http_call,
                            f"{base_url}/bu/federation/{m_client.group(1)}",
                            headers={"Cookie": cookie_pair},
                        )
                        self.assertEqual(c_status, 200)
                        self.assertIn(b"Cantir", c_bytes)

                    # 7. Stale cookie self-healing: bogus dsh-auth cookie gets 302 to ?token= (never 401 screen!)
                    status, hdrs, _, _ = await asyncio.to_thread(
                        _http_call,
                        f"{base_url}/bu/federation/",
                        headers={"Cookie": "dsh-auth-stale=invalid_value"},
                    )
                    self.assertEqual(status, 302)
                    self.assertTrue(hdrs.get("location", "").startswith("/bu/federation/?token="))

                    # 8. POST /bu/federation/api/llm/listProviders -> HTTP 200 via prefix-stripping proxy!
                    rpc_payload = json.dumps(
                        {
                            "type": "client-request",
                            "rpcId": "rpc_test_1",
                            "method": "llm/listProviders",
                            "payload": {"args": {}},
                        }
                    ).encode("utf-8")
                    status, _, _, rpc_raw = await asyncio.to_thread(
                        _http_call,
                        f"{base_url}/bu/federation/api/llm/listProviders",
                        method="POST",
                        headers={
                            "Cookie": cookie_pair,
                            "Origin": base_url,
                            "Content-Type": "application/json",
                        },
                        body=rpc_payload,
                    )
                    self.assertEqual(status, 200)
                    rpc_json = json.loads(rpc_raw.decode("utf-8"))
                    self.assertTrue(rpc_json["result"]["ok"])
                    provider_ids = [p["id"] for p in rpc_json["result"]["value"]]
                    self.assertIn("deepseek-official", provider_ids)
                    self.assertNotIn("deepseek-account", provider_ids)

                    # 9. WebSocket Upgrade GET /bu/federation/api/remote.mux -> HTTP 101 Switching Protocols!
                    def _ws_handshake() -> str:
                        ws_key = base64.b64encode(os.urandom(16)).decode("ascii")
                        with socket.create_connection(("127.0.0.1", front_port), timeout=5) as sock:
                            req = (
                                f"GET /bu/federation/api/remote.mux HTTP/1.1\r\n"
                                f"Host: 127.0.0.1:{front_port}\r\n"
                                f"Origin: {base_url}\r\n"
                                f"Cookie: {cookie_pair}\r\n"
                                f"Upgrade: websocket\r\n"
                                f"Connection: Upgrade\r\n"
                                f"Sec-WebSocket-Key: {ws_key}\r\n"
                                f"Sec-WebSocket-Version: 13\r\n"
                                f"\r\n"
                            ).encode("latin-1")
                            sock.sendall(req)
                            return sock.recv(4096).decode("latin-1", errors="replace")

                    ws_resp = await asyncio.to_thread(_ws_handshake)
                    self.assertTrue(ws_resp.startswith("HTTP/1.1 101"), msg=f"WS upgrade failed: {ws_resp[:240]}")
                    self.assertIn("Sec-WebSocket-Accept:", ws_resp)

                    # 10. Confirm lazy 3-BU status in /api/cantir/bootstrap (only federation running, no token leaked!)
                    status, _, _, raw2 = await asyncio.to_thread(_http_call, f"{base_url}/api/cantir/bootstrap")
                    self.assertEqual(status, 200)
                    self.assertNotIn(fed_inst.auth_token, raw2.decode("utf-8"))
                    boot2 = json.loads(raw2.decode("utf-8"))
                    by_slug = {item["bu_slug"]: item for item in boot2["bu_instances"]}
                    self.assertEqual(by_slug["federation"]["status"], "running")
                    self.assertIsNotNone(by_slug["federation"]["pid"])
                    self.assertEqual(by_slug["finance"]["status"], "stopped")
                    self.assertEqual(by_slug["ecommerce"]["status"], "stopped")

                    # 11. POST /mcp/bu-finance without token -> HTTP 401 via front-door proxy!
                    mcp_list_req = json.dumps(
                        {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
                    ).encode("utf-8")
                    status, _, _, mcp_unauth = await asyncio.to_thread(
                        _http_call,
                        f"{base_url}/mcp/bu-finance",
                        method="POST",
                        headers={
                            "Accept": "application/json, text/event-stream",
                            "Content-Type": "application/json",
                        },
                        body=mcp_list_req,
                    )
                    self.assertEqual(status, 401)
                    self.assertEqual(json.loads(mcp_unauth.decode("utf-8"))["code"], "missing_bearer_token")

                    # 12. POST /mcp/bu-finance WITH valid Finance HMAC Bearer token -> HTTP 200 (14 tools)
                    fin_token = stack.app.state.policy.mint_token(workspace_id=ws_id, bu_id="fin_bu")
                    status, _, _, mcp_ok = await asyncio.to_thread(
                        _http_call,
                        f"{base_url}/mcp/bu-finance",
                        method="POST",
                        headers={
                            "Accept": "application/json, text/event-stream",
                            "Content-Type": "application/json",
                            "Authorization": f"Bearer {fin_token}",
                        },
                        body=mcp_list_req,
                    )
                    self.assertEqual(status, 200)
                    tools = {t["name"] for t in json.loads(mcp_ok.decode("utf-8"))["result"]["tools"]}
                    self.assertEqual(len(tools), 14)
                    self.assertIn("de_detect_cross_bu_conflicts", tools)
                    self.assertIn("kb_get_pipeline_status", tools)
                    self.assertIn("kb_preview_source_sample", tools)
                    self.assertIn("kb_propose_json_schema", tools)
                    self.assertIn("kb_list_knowledge_base", tools)
                    self.assertIn("kb_select_workspace_tables", tools)

                    # 13. SSE stream through front-door proxy (`?once=true`) returns 200 text/event-stream
                    status, hdrs, _, sse_raw = await asyncio.to_thread(
                        _http_call,
                        f"{base_url}/api/workspaces/{ws_id}/events?once=true",
                    )
                    self.assertEqual(status, 200)
                    self.assertIn("text/event-stream", hdrs.get("content-type", ""))
                    sse_text = sse_raw.decode("utf-8")
                    self.assertIn("event: workspace_created", sse_text)
                    self.assertIn("event: dataset_seeded", sse_text)

                    # 14. Unknown BU scope fails closed with 404
                    status, _, _, _ = await asyncio.to_thread(_http_call, f"{base_url}/bu/evil/")
                    self.assertEqual(status, 404)

                    fed_pid = fed_inst.pid
                finally:
                    await stack.stop()

                # 15. Verify clean shutdown reaped the child dsh process (no zombie!)
                self.assertIsNone(stack.dsh_web_pool.get_running(ws_id, "federation"))
                try:
                    os.kill(fed_pid, 0)
                    alive = True
                except ProcessLookupError:
                    alive = False
                except PermissionError:
                    alive = True
                self.assertFalse(alive, msg=f"dsh subprocess pid={fed_pid} should be terminated after stop()")

        asyncio.run(_run_e2e())

    def test_04_proxy_serves_workbench_js_allowlisted_fail_closed(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory(prefix="cantir_wb_js_proxy_") as td:
                shell_dir = Path(td)
                (shell_dir / "shell.html").write_text(
                    '<!doctype html><html><body><script src="/workbench/workbench.js"></script></body></html>',
                    encoding="utf-8",
                )
                wb_src = b"export const CANTIR_WORKBENCH_NATIVE = true;\n"
                (shell_dir / "workbench.js").write_bytes(wb_src)

                async def _ws_id() -> str:
                    return "ws_test_proxy"

                class _NoopPool:
                    front_port = 0
                    mcp_base_url = "http://127.0.0.1:0"
                    api_base_url = "http://127.0.0.1:0/api"
                    plugin_entry_path = None

                proxy = LoopbackReverseProxy(
                    port=0,
                    internal_api_port=1,
                    dsh_web_pool=_NoopPool(),  # type: ignore[arg-type]
                    workspace_id_resolver=_ws_id,
                    shell_dir=shell_dir,
                )
                port = await proxy.start()
                base = f"http://127.0.0.1:{port}"
                try:
                    # GET /workbench/workbench.js -> 200 application/javascript; charset=utf-8, no-store
                    st, hdrs, _, body = await asyncio.to_thread(_http_call, f"{base}/workbench/workbench.js")
                    self.assertEqual(st, 200)
                    self.assertEqual(hdrs.get("content-type"), "application/javascript; charset=utf-8")
                    self.assertEqual(hdrs.get("cache-control"), "no-store")
                    self.assertEqual(hdrs.get("x-content-type-options"), "nosniff")
                    self.assertEqual(body, wb_src)

                    # HEAD /workbench/workbench.js -> 200 empty body with exact Content-Length
                    hst, hhdrs, _, hbody = await asyncio.to_thread(
                        _http_call,
                        f"{base}/workbench/workbench.js",
                        method="HEAD",
                    )
                    self.assertEqual(hst, 200)
                    self.assertEqual(int(hhdrs.get("content-length", "0")), len(wb_src))
                    self.assertEqual(hbody, b"")

                    # Non-allowlisted / traversal / missing paths fail closed 404
                    for bad_path in ("/workbench/evil.js", "/workbench/../workbench.js", "/workbench/client.js"):
                        bst, _, _, _ = await asyncio.to_thread(_http_call, f"{base}{bad_path}")
                        self.assertEqual(bst, 404, msg=f"Expected 404 for {bad_path}")
                finally:
                    await proxy.stop()

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
