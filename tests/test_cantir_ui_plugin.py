"""Empirical boot & contract verification for `plugins/cantir-ui/` inside `dsh --profile web`."""

from __future__ import annotations

import http.cookiejar
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import unittest
import urllib.request

from deepseek_harness_runtime import bundled_runtime_path

REPO_ROOT = Path(__file__).resolve().parents[1]
PLUGIN_DIR = REPO_ROOT / "plugins" / "cantir-ui"


class TestCantirUiPlugin(unittest.TestCase):
    """Verify `plugins/cantir-ui/` manifest, syntax, 6-step Chinese Studio contract, and live `dsh --profile web` boot."""

    def test_manifest_and_js_syntax(self) -> None:
        pkg_path = PLUGIN_DIR / "package.json"
        index_path = PLUGIN_DIR / "index.js"
        client_path = PLUGIN_DIR / "client.js"
        self.assertTrue(pkg_path.is_file(), "plugins/cantir-ui/package.json missing")
        self.assertTrue(index_path.is_file(), "plugins/cantir-ui/index.js missing")
        self.assertTrue(client_path.is_file(), "plugins/cantir-ui/client.js missing")

        pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
        self.assertEqual(pkg["name"], "cantir-ui")
        self.assertEqual(pkg["exports"]["./client"], "./client.js")
        self.assertEqual(pkg["exports"]["./package.json"], "./package.json")
        self.assertEqual(pkg["dsh"]["client"]["platform"], "web")
        inject_list = pkg["dsh"]["client"]["inject"]
        self.assertIn("@deepseek-ai/dsh-client-ui-renderer", inject_list)
        self.assertIn("@deepseek-ai/dsh-client-ui-conversation", inject_list)
        self.assertIn("@deepseek-ai/dsh-client-ui-sidebar-right", inject_list)

        # Verify valid JS syntax using Node if present on PATH
        node_bin = shutil.which("node")
        if node_bin:
            for js_file in (index_path, client_path):
                res = subprocess.run(
                    [node_bin, "--check", str(js_file)],
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )
                self.assertEqual(
                    res.returncode,
                    0,
                    f"node --check failed for {js_file.name}: {res.stderr}",
                )

    def test_cantir_whitelabel_chinese_6step_and_security_contracts(self) -> None:
        client_src = (PLUGIN_DIR / "client.js").read_text(encoding="utf-8")

        # Exact Scheme A Twin-L SVG geometry + #22D3EE contract line + Chinese branding
        for token in (
            'id: "cantir-ui"',
            "0 0 60 32",
            "M0 8H8V24H44V32H0Z",
            "M16 0H60V24H52V8H16Z",
            "#22D3EE",
            "Cantir — 跨部门企业知识库工作台",
            "企业知识库工作台",
        ):
            self.assertIn(token, client_src, f"Missing branding token: {token}")

        # Required Cordis UI slots
        for slot in (
            "sidebar.brand.mark",
            "sidebar.brand.name",
            "conversation.hero.brand.mark",
            "conversation.hero.frame",
            "conversation.header.leading",
            "sidebar.right.pane.tab",
            "sidebar.right.pane.tab.title",
            "shell.overlay",
        ):
            self.assertIn(slot, client_src, f"Missing slot hook: {slot}")

        # Debounced BU navigation lock, session persistence & OS-isolated routes
        for nav_marker in (
            "switchingBu",
            "buNavigationLocked",
            "cantir_dock_open",
            "cantir_active_step",
            "切换中…",
            "/bu/finance/",
            "/bu/ecommerce/",
            "/bu/federation/",
            "跨部门总控",
            "财务部",
            "电商部",
        ):
            self.assertIn(nav_marker, client_src, f"Missing navigation/debounce marker: {nav_marker}")

        # Security Lockdown & Red-Team markers MUST stay intact
        for sec_marker in (
            "local-simulated-bu-actor",
            "Lockdown Active · session-log OFF · 0 coding tools",
            "安全沙箱已锁",
            "安全与审计",
            "finance_read_ecom_pii",
            "finance_read_sku_cost",
            "ecom_read_finance_pnl",
            "forged_hmac_token",
            "k_anonymity_small_bucket",
            "财务越权读电商手机号",
            "财务越权读SKU底价",
            "电商越权读财务总账",
            "伪造签名令牌",
            "k-匿名小样本拦截",
        ):
            self.assertIn(sec_marker, client_src, f"Missing security marker: {sec_marker}")

        # Chinese access tier translations & 4 Starter Prompt Cards
        for ui_marker in (
            "绝密不跨境",
            "审批脱敏可见",
            "仅聚合可见",
            "共享口径",
            "① 查看原库脏数据",
            "② 物理清洗与字段设计",
            "③ 跨部门口径对账",
            "④ 越权隔离安全测试",
        ):
            self.assertIn(ui_marker, client_src, f"Missing Chinese UI marker: {ui_marker}")

        # 6-Step Visual Flowchart & Pipeline Contract Markers
        for flow_marker in (
            "知识库流程",
            "接入与上传",
            "原库预览",
            "清洗重处理",
            "JSON设计",
            "业务确认",
            "终审入库",
            "权限网关已拦截（403）",
            "自动检测并执行只读清洗",
            "清洗前 vs 清洗后样本对比",
            "财务部口径确认",
            "电商部业务确认",
            "高权限终审 · 正式合入知识库",
            "已正式入库 · 企业知识库 v1.0 生效",
            "已生效企业知识库",
            "/api/cantir/bootstrap?auto_seed=true",
            "/uploads",
            "/connections",
            "/preview?actor_bu=",
            "/kb/pipeline",
            "/kb/schema-draft",
            "/kb/push-review",
            "/kb/business-confirm",
            "/kb/final-approve",
            "kb_source_uploaded",
            "kb_connection_added",
            "kb_schema_updated",
            "kb_review_pushed",
            "kb_business_confirmed",
            "kb_entry_published",
            "policy_audit_receipt",
            "silver_views_compiled",
        ):
            self.assertIn(flow_marker, client_src, f"Missing 6-step KB flow marker: {flow_marker}")

        # Visual layout & exact 11 seeded table Chinese label regressions (#74)
        for layout_marker in (
            "cantir-split-open",
            "padding-left: 48px",
            "clamp(460px, 46vw, 560px)",
            "clamp(448px, 45vw, 548px)",
            "← 切回对话",
            "dim_channel_campaign_map_dirty",
            "ecom_ad_creatives_bids",
            "ecom_sku_supplier_cost",
            "ods_ad_spend_daily_raw",
            "ods_ch_order_events_raw",
            "ods_erp_returns_clawbacks_raw",
            "ods_wms_logistics_cost_raw",
            "fin_accrued_mktg_ledger",
            "fin_company_pnl",
            "fin_fixed_cost_payroll",
            "fin_recognized_rev_gl",
        ):
            self.assertIn(layout_marker, client_src, f"Missing visual/table regression marker: {layout_marker}")

    def test_live_dsh_profile_web_boots_cantir_ui_plugin(self) -> None:
        dsh_bin = Path(bundled_runtime_path()).resolve()
        self.assertTrue(dsh_bin.is_file(), f"Bundled dsh binary not found at {dsh_bin}")

        plugin_entry = (PLUGIN_DIR / "index.js").resolve()
        expected_client_js = (PLUGIN_DIR / "client.js").read_text(encoding="utf-8")

        with tempfile.TemporaryDirectory(prefix="cantir_ui_plugin_test_") as td:
            tmp = Path(td)
            dsh_home = tmp / "dsh_home"
            home_dir = tmp / "home"
            dsh_home.mkdir()
            home_dir.mkdir()

            patch_file = tmp / "cantir_plugin_patch.yml"
            patch_file.write_text(
                "- id: ui-brand-official\n"
                "  disabled: true\n"
                "- id: session-log-deepseek\n"
                "  disabled: true\n"
                "- id: otel\n"
                "  disabled: true\n"
                "- id: session-telemetry-otel\n"
                "  disabled: true\n"
                "- id: desktop-product-telemetry\n"
                "  disabled: true\n"
                "- id: product-analytics\n"
                "  disabled: true\n"
                "- insert:\n"
                "    - id: cantir-ui\n"
                f"      name: {plugin_entry}\n",
                encoding="utf-8",
            )

            env = os.environ.copy()
            env["DSH_HOME"] = str(dsh_home)
            env["HOME"] = str(home_dir)

            proc = subprocess.Popen(
                [
                    str(dsh_bin),
                    "--profile",
                    "web",
                    "--patch",
                    str(patch_file),
                    "--no-open",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "0",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                env=env,
                cwd=str(home_dir),
            )

            boot_lines: list[str] = []
            auth_url: str | None = None
            try:
                deadline = time.time() + 20.0
                assert proc.stdout is not None
                while time.time() < deadline:
                    line = proc.stdout.readline()
                    if not line:
                        break
                    boot_lines.append(line.rstrip())
                    m = re.search(r"(http://127\.0\.0\.1:\d+/\?token=[^\s]+)", line)
                    if m:
                        auth_url = m.group(1)
                        break

                self.assertIsNotNone(
                    auth_url,
                    f"dsh --profile web failed to emit auth URL. Output: {boot_lines}",
                )
                for line in boot_lines:
                    low = line.lower()
                    self.assertNotIn("error", low, f"Plugin boot error line: {line}")
                    self.assertNotIn("failed", low, f"Plugin boot failure line: {line}")

                assert auth_url is not None
                cj = http.cookiejar.CookieJar()
                opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
                html_resp = opener.open(auth_url, timeout=10)
                self.assertEqual(html_resp.status, 200)
                html = html_resp.read().decode("utf-8", errors="replace")

                m_boot = re.search(
                    r'globalThis\["__DSH_BOOT__"\]\s*=\s*(\{.*?\});?</script>',
                    html,
                    re.S,
                )
                self.assertIsNotNone(m_boot, "__DSH_BOOT__ payload missing from index.html")
                assert m_boot is not None
                boot_data = json.loads(m_boot.group(1))
                entries = boot_data.get("entries", [])
                by_id = {e["id"]: e for e in entries}

                self.assertIn("cantir-ui", by_id, "cantir-ui missing from __DSH_BOOT__")
                self.assertNotIn(
                    "@deepseek-ai/dsh-client-ui-brand-official",
                    by_id,
                    "ui-brand-official should be disabled when Cantir white-label is active",
                )

                cantir_entry = by_id["cantir-ui"]
                self.assertIn("cantir-ui/client.js", cantir_entry["url"])

                base_url = auth_url.split("/?")[0]
                client_resp = opener.open(f"{base_url}/{cantir_entry['url']}", timeout=10)
                self.assertEqual(client_resp.status, 200)
                served_js = client_resp.read().decode("utf-8")
                self.assertTrue(
                    served_js.startswith(expected_client_js),
                    "Served client.js does not match on-disk plugins/cantir-ui/client.js",
                )
            finally:
                if proc.stdout is not None:
                    proc.stdout.close()
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
