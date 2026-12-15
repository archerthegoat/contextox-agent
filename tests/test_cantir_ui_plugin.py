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
    """Verify `plugins/cantir-ui/` manifest, syntax, branding contract, and live `dsh --profile web` boot."""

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

    def test_cantir_whitelabel_and_governance_contracts(self) -> None:
        client_src = (PLUGIN_DIR / "client.js").read_text(encoding="utf-8")

        # Exact Scheme A Twin-L SVG geometry + #22D3EE contract line
        for token in (
            'id: "cantir-ui"',
            "0 0 60 32",
            "M0 8H8V24H44V32H0Z",
            "M16 0H60V24H52V8H16Z",
            "#22D3EE",
            "Cantir — Cross-BU Decision Brain",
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

        # Cross-BU OS-isolated process routes & governance endpoints (root-relative `/api/...`)
        for marker in (
            "/bu/finance/",
            "/bu/ecommerce/",
            "/bu/federation/",
            "local-simulated-bu-actor",
            "Lockdown Active · session-log OFF · 0 coding tools",
            "/api/cantir/bootstrap",
            "/api/workspaces/",
            "finance_read_ecom_pii",
            "finance_read_sku_cost",
            "ecom_read_finance_pnl",
            "forged_hmac_token",
            "k_anonymity_small_bucket",
            "Zone 1 物理清理",
            "跨 BU 口径桥",
            "零泄露红队测试",
            "已批准契约与审计",
        ):
            self.assertIn(marker, client_src, f"Missing functional marker: {marker}")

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
