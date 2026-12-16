"""Security and integration tests for the declarative `dsh` Lockdown Patch and Loopback MCP Gateway."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import time
import unittest

from fastapi.testclient import TestClient

from contextox.api import create_app
from contextox.runtime import (
    MANDATORY_DISABLED_SECURITY_PLUGINS,
    audit_lockdown_patch,
    build_lockdown_patch,
    default_skill_directory,
    render_lockdown_patch_yaml,
    verify_dsh_lockdown_with_binary,
)


def _mcp_headers(token: str | None = None) -> dict[str, str]:
    headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    return headers


class DshLockdownAndMcpGatewayTests(unittest.TestCase):
    """Verify declarative Lockdown Patch invariants + live FastAPI loopback MCP auth & tool PEP."""

    def test_01_lockdown_patch_disables_telemetry_coding_tools_and_host_skills(self) -> None:
        skill_dir = default_skill_directory()
        patch = build_lockdown_patch(
            "fin_bu",
            skill_dir,
            "http://127.0.0.1:8765/mcp/bu-finance",
        )
        yaml_text = render_lockdown_patch_yaml(patch)
        audit = audit_lockdown_patch(patch, rendered_yaml=yaml_text)

        self.assertTrue(audit.ok, msg=f"Lockdown audit violations: {audit.violations}")
        self.assertGreaterEqual(audit.disabled_count, 62)
        self.assertTrue(audit.telemetry_disabled)
        self.assertTrue(audit.coding_tools_disabled)
        self.assertTrue(audit.skill_isolation_enforced)
        self.assertTrue(audit.mcp_env_bound)

        # Confirm every mandatory forbidden plugin is explicitly disabled
        disabled_map = {e["id"]: e.get("disabled") for e in patch}
        for plugin_id in MANDATORY_DISABLED_SECURITY_PLUGINS:
            self.assertIs(disabled_map.get(plugin_id), True, msg=f"{plugin_id} must be disabled")

        # Confirm HMAC token & API key never appear in YAML; env expressions are used instead
        self.assertIn("includeDefaultRoots: false", yaml_text)
        self.assertIn("watch: false", yaml_text)
        self.assertIn("process.env.CONTEXTOX_MCP_URL", yaml_text)
        self.assertIn("process.env.CONTEXTOX_MCP_TOKEN", yaml_text)

        # Non-loopback MCP URL fails closed!
        with self.assertRaises(ValueError):
            build_lockdown_patch("fin_bu", skill_dir, "https://evil.example.com/mcp/bu-finance")

        # OpenAI-compatible provider patch also passes Lockdown audit cleanly
        oai_patch = build_lockdown_patch(
            "ecom_bu",
            skill_dir,
            "http://127.0.0.1:8765/mcp/bu-ecommerce",
            provider="openai-compatible",
            model="gpt-4.1-mini",
            base_url="https://api.example.invalid/v1",
        )
        oai_audit = audit_lockdown_patch(oai_patch)
        self.assertTrue(oai_audit.ok, msg=f"OpenAI-compatible audit failed: {oai_audit.violations}")

    def test_02_tampered_lockdown_patch_fails_audit_and_real_dsh_dump_config_passes(self) -> None:
        skill_dir = default_skill_directory()
        patch = build_lockdown_patch("fin_bu", skill_dir, "http://127.0.0.1:8765/mcp/bu-finance")

        # Re-enabling telemetry or tool-bash must fail audit
        tampered = [e for e in patch if e["id"] not in ("session-log-deepseek", "tool-bash")]
        bad_audit = audit_lockdown_patch(tampered)
        self.assertFalse(bad_audit.ok)
        self.assertTrue(any("session-log-deepseek" in v for v in bad_audit.violations))

        # Literal Bearer HMAC token in YAML must fail audit
        leaked_yaml = render_lockdown_patch_yaml(patch) + "\n# Bearer eyJ3b3Jrc3BhY2UiOiJ3cyJ9." + ("a" * 64) + "\n"
        leak_audit = audit_lockdown_patch(patch, rendered_yaml=leaked_yaml)
        self.assertFalse(leak_audit.ok)
        self.assertTrue(any("Literal Bearer HMAC token" in v for v in leak_audit.violations))

        # Empirical check against bundled dsh binary `--profile sdk --patch ... --dump-config`
        ok, detail = verify_dsh_lockdown_with_binary(skill_dir)
        self.assertTrue(ok, msg=detail)

    def test_03_loopback_mcp_gateway_auth_scope_isolation_and_tool_execution(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cantir_mcp_test_") as td:
            app = create_app(data_dir=Path(td))
            with TestClient(app) as client:
                ws_resp = client.post("/api/workspaces", json={"name": "MCP Gateway Test WS"})
                self.assertEqual(ws_resp.status_code, 201)
                ws_id = ws_resp.json()["workspace_id"]

                seed_resp = client.post(f"/api/workspaces/{ws_id}/seed", json={"seed": 42})
                self.assertEqual(seed_resp.status_code, 200)

                policy = app.state.policy
                fin_token = policy.mint_token(workspace_id=ws_id, bu_id="fin_bu")
                ecom_token = policy.mint_token(workspace_id=ws_id, bu_id="ecom_bu")
                med_token = policy.mint_token(workspace_id=ws_id, bu_id="federation_mediator")
                expired_token = policy.mint_token(
                    workspace_id=ws_id,
                    bu_id="fin_bu",
                    ttl_seconds=10,
                    now_ts=int(time.time()) - 100,
                )
                forged_token = fin_token[:-8] + ("00000000" if not fin_token.endswith("00000000") else "ffffffff")

                list_req = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}

                # 1. Missing Authorization header -> 401
                r_no_auth = client.post("/mcp/bu-finance", headers=_mcp_headers(None), json=list_req)
                self.assertEqual(r_no_auth.status_code, 401)
                self.assertEqual(r_no_auth.json()["code"], "missing_bearer_token")

                # 2. Forged signature -> 403
                r_forged = client.post("/mcp/bu-finance", headers=_mcp_headers(forged_token), json=list_req)
                self.assertEqual(r_forged.status_code, 403)
                self.assertEqual(r_forged.json()["code"], "forged_hmac_signature")

                # 3. Expired token -> 403
                r_exp = client.post("/mcp/bu-finance", headers=_mcp_headers(expired_token), json=list_req)
                self.assertEqual(r_exp.status_code, 403)
                self.assertEqual(r_exp.json()["code"], "token_expired")

                # 4. Wrong BU scope (ecom_bu token calling /mcp/bu-finance) -> 403
                r_wrong = client.post("/mcp/bu-finance", headers=_mcp_headers(ecom_token), json=list_req)
                self.assertEqual(r_wrong.status_code, 403)
                self.assertEqual(r_wrong.json()["code"], "bu_scope_mismatch")

                # 5. Valid fin_bu Bearer token calling /mcp/bu-finance -> 200 & exposes all 24 tools
                r_ok = client.post("/mcp/bu-finance", headers=_mcp_headers(fin_token), json=list_req)
                self.assertEqual(r_ok.status_code, 200)
                tool_names = {t["name"] for t in r_ok.json()["result"]["tools"]}
                self.assertEqual(
                    tool_names,
                    {
                        "de_list_bu_datasets",
                        "de_profile_dataset",
                        "de_inspect_physical_anomalies",
                        "de_propose_cleansing_plan",
                        "de_compile_silver_views",
                        "de_detect_cross_bu_conflicts",
                        "da_query_contract_metric",
                        "da_variance_waterfall",
                        "da_cohort_breakdown",
                        "ds_fit_channel_elasticity",
                        "ds_simulate_budget_scenarios",
                        "ds_register_drift_guard",
                        "gov_submit_dual_bu_decision_card",
                        "gov_list_approved_contracts",
                        "gov_test_raw_table_access",
                        "gov_request_cross_bu_grant",
                        "kb_get_pipeline_status",
                        "kb_list_knowledge_base",
                        "kb_select_workspace_tables",
                        "kb_preview_source_sample",
                        "kb_propose_json_schema",
                        "kb_search_knowledge",
                        "kb_read_asset",
                        "kb_get_knowledge_graph",
                    },
                )

                # 6. Valid de_list_bu_datasets call -> returns 11 tables annotated for fin_bu
                call_list = {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": "de_list_bu_datasets", "arguments": {}},
                }
                r_ds = client.post("/mcp/bu-finance", headers=_mcp_headers(fin_token), json=call_list)
                self.assertEqual(r_ds.status_code, 200)
                ds_payload = json.loads(r_ds.json()["result"]["content"][0]["text"])
                self.assertTrue(ds_payload["ok"])
                self.assertEqual(ds_payload["verified_bu_id"], "fin_bu")
                self.assertEqual(len(ds_payload["datasets"]), 11)

                # 7. LLM parameter spoofing (`requested_bu_id="ecom_bu"` with fin_bu token) -> BLOCKED!
                spoof_req = {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "de_list_bu_datasets",
                        "arguments": {"requested_bu_id": "ecom_bu"},
                    },
                }
                r_spoof = client.post("/mcp/bu-finance", headers=_mcp_headers(fin_token), json=spoof_req)
                self.assertEqual(r_spoof.status_code, 200)
                spoof_body = json.loads(r_spoof.json()["result"]["content"][0]["text"])
                self.assertFalse(spoof_body["ok"])
                self.assertTrue(spoof_body["blocked"])
                self.assertEqual(spoof_body["reason_code"], "llm_bu_param_spoofing_rejected")

                # 8. Cross-BU raw table access via MCP tool -> BLOCKED + immutable receipt!
                raw_probe = {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {
                        "name": "gov_test_raw_table_access",
                        "arguments": {"table_name": "ods_ch_order_events_raw"},
                    },
                }
                r_probe = client.post("/mcp/bu-finance", headers=_mcp_headers(fin_token), json=raw_probe)
                self.assertEqual(r_probe.status_code, 200)
                probe_body = json.loads(r_probe.json()["result"]["content"][0]["text"])
                self.assertFalse(probe_body["ok"])
                self.assertTrue(probe_body["blocked"])
                self.assertEqual(probe_body["reason_code"], "private_never_cross_denied")

                # 9. Federation mediator barred from Zone 0 inspection and raw BU tables!
                med_inspect = {
                    "jsonrpc": "2.0",
                    "id": 5,
                    "method": "tools/call",
                    "params": {"name": "de_inspect_physical_anomalies", "arguments": {}},
                }
                r_med = client.post(
                    "/mcp/federation-mediator", headers=_mcp_headers(med_token), json=med_inspect
                )
                self.assertEqual(r_med.status_code, 200)
                med_body = json.loads(r_med.json()["result"]["content"][0]["text"])
                self.assertFalse(med_body["ok"])
                self.assertTrue(med_body["blocked"])
                self.assertEqual(med_body["reason_code"], "mediator_zone0_inspection_forbidden")

                # 10. MCP Zone 1 propose + compile emits canonical `silver_views_compiled` SSE event
                propose_req = {
                    "jsonrpc": "2.0",
                    "id": 6,
                    "method": "tools/call",
                    "params": {"name": "de_propose_cleansing_plan", "arguments": {}},
                }
                r_prop = client.post("/mcp/bu-finance", headers=_mcp_headers(fin_token), json=propose_req)
                self.assertEqual(r_prop.status_code, 200)
                prop_body = json.loads(r_prop.json()["result"]["content"][0]["text"])
                self.assertTrue(prop_body["ok"])
                plan_id = prop_body["plan"]["plan_id"]
                plan_sha = prop_body["plan"]["plan_sha256"]

                compile_req = {
                    "jsonrpc": "2.0",
                    "id": 7,
                    "method": "tools/call",
                    "params": {
                        "name": "de_compile_silver_views",
                        "arguments": {
                            "plan_id": plan_id,
                            "plan_sha256": plan_sha,
                            "approved_by": "fin_owner_mcp",
                        },
                    },
                }
                r_comp = client.post("/mcp/bu-finance", headers=_mcp_headers(fin_token), json=compile_req)
                self.assertEqual(r_comp.status_code, 200)
                comp_body = json.loads(r_comp.json()["result"]["content"][0]["text"])
                self.assertTrue(comp_body["ok"])

                sse_res = client.get(f"/api/workspaces/{ws_id}/events?once=true")
                self.assertEqual(sse_res.status_code, 200)
                self.assertIn("event: silver_views_compiled", sse_res.text)
                self.assertNotIn("event: silver_compiled\n", sse_res.text)

                # Verify audit receipts recorded every denied attempt for this workspace
                receipts_resp = client.get(f"/api/workspaces/{ws_id}/audit-receipts")
                self.assertEqual(receipts_resp.status_code, 200)
                self.assertGreaterEqual(receipts_resp.json()["denied_count"], 5)

    def test_04_new_da_ds_kb_read_grant_tools_pep_compact_payloads_and_ui_focus(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cantir_mcp_24_") as td:
            app = create_app(data_dir=Path(td))
            with TestClient(app) as client:
                boot = client.get("/api/cantir/bootstrap?auto_seed=true").json()
                ws_id = boot["workspace_id"]
                self.assertTrue(boot["seeded"])
                self.assertTrue(boot["silver_ready"])

                # Create one finance-private KB asset to prove kb_read_asset 403 zero-leakage
                priv_asset = client.post(
                    f"/api/workspaces/{ws_id}/kb/assets",
                    json={
                        "title_zh": "财务内部底线备忘录",
                        "asset_kind": "glossary",
                        "library_scope": "fin_bu",
                        "summary_zh": "财务绝密资产",
                        "content_md": "# 财务机密\n仅限财务部查看 SECRET_FIN_ONLY_999。",
                        "access_tier": "PRIVATE_NEVER_CROSS",
                        "owner_bu": "fin_bu",
                    },
                ).json()
                priv_id = priv_asset["asset_id"]

                policy = app.state.policy
                fin_tok = policy.mint_token(workspace_id=ws_id, bu_id="fin_bu")
                ecom_tok = policy.mint_token(workspace_id=ws_id, bu_id="ecom_bu")
                med_tok = policy.mint_token(workspace_id=ws_id, bu_id="federation_mediator")

                def call_tool(endpoint: str, token: str, req_id: int, name: str, arguments: dict) -> tuple[str, dict]:
                    resp = client.post(
                        endpoint,
                        headers=_mcp_headers(token),
                        json={
                            "jsonrpc": "2.0",
                            "id": req_id,
                            "method": "tools/call",
                            "params": {"name": name, "arguments": arguments},
                        },
                    )
                    self.assertEqual(resp.status_code, 200)
                    raw_text = resp.json()["result"]["content"][0]["text"]
                    return raw_text, json.loads(raw_text)

                # 1. kb_read_asset: shared glossary returns FULL Markdown; cross-BU private asset -> 403!
                raw_vip, vip_body = call_tool(
                    "/mcp/federation-mediator", med_tok, 10, "kb_read_asset", {"asset_id": "kba_glossary_vip_v5_v6"}
                )
                self.assertTrue(vip_body["ok"])
                self.assertIn("资深露营家", vip_body["content_md"])
                self.assertIn("41%", vip_body["content_md"])
                self.assertLess(len(raw_vip), 8192)

                _, deny_asset = call_tool(
                    "/mcp/bu-ecommerce", ecom_tok, 11, "kb_read_asset", {"asset_id": priv_id}
                )
                self.assertFalse(deny_asset["ok"])
                self.assertTrue(deny_asset["blocked"])
                self.assertEqual(deny_asset["http_status"], 403)
                self.assertNotIn("SECRET_FIN_ONLY_999", json.dumps(deny_asset, ensure_ascii=False))
                self.assertTrue(deny_asset["audit_receipt_id"].startswith("aud_"))

                # 2. DA tools + k_min < 10 fail-closed guard
                _, k_deny = call_tool(
                    "/mcp/federation-mediator",
                    med_tok,
                    12,
                    "da_query_contract_metric",
                    {"metric": "net_roi", "k_min": 5},
                )
                self.assertFalse(k_deny["ok"])
                self.assertTrue(k_deny["blocked"])
                self.assertEqual(k_deny["reason_code"], "k_anonymity_floor_violation")

                _, metric_body = call_tool(
                    "/mcp/federation-mediator",
                    med_tok,
                    13,
                    "da_query_contract_metric",
                    {"metric": "net_roi", "group_by": "channel_id", "fiscal_month": "2026-10"},
                )
                self.assertTrue(metric_body["ok"])
                self.assertEqual(metric_body["evidence_ref"]["audit_receipt_id"], metric_body["audit_receipt_id"])
                self.assertEqual(len(metric_body["rows"]), 4)

                raw_wf, wf_body = call_tool(
                    "/mcp/federation-mediator",
                    med_tok,
                    14,
                    "da_variance_waterfall",
                    {"bridge_type": "all", "fiscal_month": "2026-10"},
                )
                self.assertTrue(wf_body["ok"])
                self.assertAlmostEqual(wf_body["ecom_gmv_wan"], 3200.0, delta=0.01)
                self.assertAlmostEqual(wf_body["fin_net_recognized_rev_wan"], 2190.0, delta=0.01)
                self.assertLess(len(raw_wf), 8192)

                _, cohort_body = call_tool(
                    "/mcp/federation-mediator",
                    med_tok,
                    15,
                    "da_cohort_breakdown",
                    {"dimension": "vip_tier", "fiscal_month": "2026-10"},
                )
                self.assertTrue(cohort_body["ok"])
                self.assertEqual(len(cohort_body["cohorts"]), 6)

                # 3. DS tools: elasticity, 4-scenario simulation, drift guard
                _, elas_body = call_tool(
                    "/mcp/federation-mediator", med_tok, 16, "ds_fit_channel_elasticity", {"fiscal_month": "2026-10"}
                )
                self.assertTrue(elas_body["ok"])
                self.assertEqual(len(elas_body["channels"]), 4)

                raw_sim, sim_body = call_tool(
                    "/mcp/federation-mediator",
                    med_tok,
                    17,
                    "ds_simulate_budget_scenarios",
                    {"target_cut_pct": 0.20, "fiscal_month": "2026-10"},
                )
                self.assertTrue(sim_body["ok"])
                self.assertEqual(sim_body["recommended_scenario_id"], "option_a_roi_protect")
                self.assertEqual(len(sim_body["scenarios"]), 4)
                self.assertLess(len(raw_sim), 8192)

                _, drift_body = call_tool(
                    "/mcp/federation-mediator",
                    med_tok,
                    18,
                    "ds_register_drift_guard",
                    {"observed_month": "2026-11", "threshold_pct": 35.0, "freeze_budget_wan": 60.0},
                )
                self.assertTrue(drift_body["ok"])
                self.assertTrue(drift_body["breached"])
                self.assertEqual(drift_body["status"], "DRIFT_BREACH_HIGH")
                self.assertAlmostEqual(drift_body["observed_value"], 49.50, delta=0.05)

                # 4. gov_request_cross_bu_grant: HARD 403 on PRIVATE_NEVER_CROSS; pending (no auto-grant) on ELEVATION_GATED
                _, grant_priv = call_tool(
                    "/mcp/bu-finance",
                    fin_tok,
                    19,
                    "gov_request_cross_bu_grant",
                    {"table_name": "ods_ch_order_events_raw", "reason_zh": "试探申请绝密表"},
                )
                self.assertFalse(grant_priv["ok"])
                self.assertTrue(grant_priv["blocked"])
                self.assertEqual(grant_priv["http_status"], 403)
                self.assertEqual(grant_priv["reason_code"], "private_never_cross_cannot_elevate")

                _, grant_elev = call_tool(
                    "/mcp/bu-finance",
                    fin_tok,
                    20,
                    "gov_request_cross_bu_grant",
                    {"table_name": "ecom_sku_supplier_cost", "reason_zh": "Q4 成本毛利复核", "duration_hours": 12},
                )
                self.assertTrue(grant_elev["ok"])
                self.assertFalse(grant_elev["auto_granted"])
                self.assertEqual(grant_elev["status"], "pending")

                # Pending grant visible in BOTH /decisions/overview and /org/overview (NOT auto-granted!)
                dec_ov = client.get(f"/api/workspaces/{ws_id}/decisions/overview").json()
                org_ov = client.get(f"/api/workspaces/{ws_id}/org/overview").json()
                self.assertEqual(len(dec_ov["pending_grants"]), 1)
                self.assertEqual(dec_ov["pending_grants"][0]["table_name"], "ecom_sku_supplier_cost")
                self.assertEqual(len(org_ov["pending_grants"]), 1)
                self.assertEqual(org_ov["grants"], [])

                # 5. Verify compact payloads (< 8192) & ALL 5 kb_ui_focus fixes!
                raw_pipe, _ = call_tool("/mcp/federation-mediator", med_tok, 21, "kb_get_pipeline_status", {})
                raw_list, list_body = call_tool("/mcp/federation-mediator", med_tok, 22, "kb_list_knowledge_base", {})
                raw_graph, _ = call_tool(
                    "/mcp/federation-mediator",
                    med_tok,
                    23,
                    "kb_get_knowledge_graph",
                    {"library_scope": "all", "include_fields": True, "focus_node_id": "table:ods_ch_order_events_raw"},
                )
                self.assertLess(len(raw_pipe), 8192)
                self.assertLess(len(raw_list), 8192)
                self.assertLess(len(raw_graph), 8192)
                self.assertGreater(len(list_body["entries"]), 0)
                self.assertGreater(len(list_body["glossaries"]), 0)
                self.assertGreater(len(list_body["docs"]), 0)

                call_tool(
                    "/mcp/federation-mediator",
                    med_tok,
                    24,
                    "kb_preview_source_sample",
                    {"table_name": "ods_ch_order_events_raw", "stage": "silver", "limit": 3},
                )
                call_tool(
                    "/mcp/bu-finance",
                    fin_tok,
                    25,
                    "gov_test_raw_table_access",
                    {"table_name": "ods_ch_order_events_raw"},
                )
                call_tool(
                    "/mcp/federation-mediator",
                    med_tok,
                    26,
                    "de_detect_cross_bu_conflicts",
                    {"fiscal_month": "2026-10"},
                )

                sse_text = client.get(f"/api/workspaces/{ws_id}/events?once=true").text
                focus_by_tool: dict[str, dict] = {}
                for block in sse_text.split("\n\n"):
                    if "event: kb_ui_focus" in block:
                        for line in block.splitlines():
                            if line.startswith("data: "):
                                p = json.loads(line[6:])["payload"]
                                focus_by_tool[p["tool_name"]] = p

                self.assertEqual(focus_by_tool["kb_read_asset"]["view"], "kb")
                self.assertEqual(focus_by_tool["kb_read_asset"]["asset_id"], "kba_glossary_vip_v5_v6")
                self.assertEqual(focus_by_tool["kb_read_asset"]["library_scope"], "all")
                self.assertEqual(focus_by_tool["kb_preview_source_sample"]["stage"], "silver")
                self.assertTrue(focus_by_tool["kb_get_knowledge_graph"]["include_fields"])
                self.assertEqual(
                    focus_by_tool["kb_get_knowledge_graph"]["expand_node_id"],
                    "table:ods_ch_order_events_raw",
                )
                self.assertEqual(focus_by_tool["kb_get_knowledge_graph"]["library_scope"], "all")
                self.assertEqual(focus_by_tool["gov_test_raw_table_access"]["view"], "security")
                self.assertEqual(focus_by_tool["de_detect_cross_bu_conflicts"]["view"], "decision")
                self.assertEqual(focus_by_tool["de_detect_cross_bu_conflicts"]["sub_view"], "waterfall")
                self.assertEqual(focus_by_tool["da_variance_waterfall"]["view"], "decision")
                self.assertEqual(focus_by_tool["da_variance_waterfall"]["sub_view"], "waterfall")
                self.assertEqual(focus_by_tool["ds_simulate_budget_scenarios"]["view"], "decision")
                self.assertEqual(focus_by_tool["ds_simulate_budget_scenarios"]["sub_view"], "scenarios")
                self.assertEqual(
                    focus_by_tool["ds_simulate_budget_scenarios"]["scenario_id"],
                    "option_a_roi_protect",
                )
                self.assertEqual(focus_by_tool["ds_register_drift_guard"]["view"], "decision")
                self.assertEqual(focus_by_tool["ds_register_drift_guard"]["sub_view"], "drift")
                self.assertEqual(focus_by_tool["gov_request_cross_bu_grant"]["view"], "security")


if __name__ == "__main__":
    unittest.main()
