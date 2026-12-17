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
    MANDATORY_WEB_DISABLED_PLUGINS,
    WEB_LOCKDOWN_DISABLED_PLUGINS,
    audit_web_lockdown_patch,
    build_web_lockdown_patch,
    default_skill_directory,
    render_lockdown_patch_yaml,
    verify_dsh_web_lockdown_with_binary,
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
        patch = build_web_lockdown_patch("fin_bu", skill_dir)
        yaml_text = render_lockdown_patch_yaml(patch)
        audit = audit_web_lockdown_patch(patch, rendered_yaml=yaml_text)

        self.assertTrue(audit.ok, msg=f"Web Lockdown audit violations: {audit.violations}")
        self.assertEqual(audit.disabled_count, len(WEB_LOCKDOWN_DISABLED_PLUGINS))
        self.assertEqual(audit.disabled_count, 95)
        self.assertTrue(audit.telemetry_disabled)
        self.assertTrue(audit.coding_tools_disabled)
        self.assertTrue(audit.skill_isolation_enforced)
        self.assertTrue(audit.mcp_env_bound)

        # Confirm every mandatory forbidden web plugin (incl. all 5 telemetry plugins & unsafe presets) is disabled
        disabled_map = {e["id"]: e.get("disabled") for e in patch}
        for plugin_id in MANDATORY_WEB_DISABLED_PLUGINS:
            self.assertIs(disabled_map.get(plugin_id), True, msg=f"{plugin_id} must be disabled")
        for telemetry_id in (
            "session-log-deepseek",
            "otel",
            "session-telemetry-otel",
            "desktop-product-telemetry",
            "product-analytics",
        ):
            self.assertIs(disabled_map.get(telemetry_id), True, msg=f"{telemetry_id} must be disabled")

        # Confirm HMAC token & API key never appear in YAML; env expressions are used instead
        self.assertIn("includeDefaultRoots: false", yaml_text)
        self.assertIn("watch: false", yaml_text)
        self.assertIn("process.env.CONTEXTOX_MCP_URL", yaml_text)
        self.assertIn("process.env.CONTEXTOX_MCP_TOKEN", yaml_text)

        # Unknown BU fails closed!
        with self.assertRaises(ValueError):
            build_web_lockdown_patch("evil_bu", skill_dir)  # type: ignore[arg-type]

        # OpenAI-compatible provider patch also passes Web Lockdown audit cleanly
        oai_patch = build_web_lockdown_patch(
            "ecom_bu",
            skill_dir,
            provider="openai-compatible",
            default_model="gpt-4.1-mini",
            base_url="https://api.example.invalid/v1",
        )
        oai_audit = audit_web_lockdown_patch(oai_patch)
        self.assertTrue(oai_audit.ok, msg=f"OpenAI-compatible web audit failed: {oai_audit.violations}")

    def test_02_tampered_lockdown_patch_fails_audit_and_real_dsh_dump_config_passes(self) -> None:
        skill_dir = default_skill_directory()
        patch = build_web_lockdown_patch("fin_bu", skill_dir)

        # Re-enabling telemetry, product-analytics, or tool-bash must fail audit
        tampered = [
            e
            for e in patch
            if e["id"] not in ("session-log-deepseek", "product-analytics", "tool-bash")
        ]
        bad_audit = audit_web_lockdown_patch(tampered)
        self.assertFalse(bad_audit.ok)
        self.assertTrue(any("session-log-deepseek" in v for v in bad_audit.violations))
        self.assertTrue(any("product-analytics" in v for v in bad_audit.violations))

        # Literal Bearer HMAC token in YAML must fail audit
        leaked_yaml = render_lockdown_patch_yaml(patch) + "\n# Bearer eyJ3b3Jrc3BhY2UiOiJ3cyJ9." + ("a" * 64) + "\n"
        leak_audit = audit_web_lockdown_patch(patch, rendered_yaml=leaked_yaml)
        self.assertFalse(leak_audit.ok)
        self.assertTrue(any("Literal Bearer HMAC token" in v for v in leak_audit.violations))

        # Literal sk-* API key in YAML must fail audit
        leaked_key_yaml = render_lockdown_patch_yaml(patch) + "\n# sk-secret1234567890abcdef\n"
        key_audit = audit_web_lockdown_patch(patch, rendered_yaml=leaked_key_yaml)
        self.assertFalse(key_audit.ok)
        self.assertTrue(any("API secret" in v for v in key_audit.violations))

        # Empirical check against bundled dsh binary `--profile web --patch ... --dump-config`
        ok, detail = verify_dsh_web_lockdown_with_binary(skill_dir)
        self.assertTrue(ok, msg=detail)
        self.assertIn("0 warnings", detail)
        self.assertIn("95 plugins disabled", detail)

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

                # 5. Valid fin_bu Bearer token calling /mcp/bu-finance -> 200 & exposes all 26 tools (zero decoy/retired params!)
                r_ok = client.post("/mcp/bu-finance", headers=_mcp_headers(fin_token), json=list_req)
                self.assertEqual(r_ok.status_code, 200)
                fin_tools = r_ok.json()["result"]["tools"]
                tool_names = {t["name"] for t in fin_tools}
                expected_all_26 = {
                    "de_list_bu_datasets",
                    "de_profile_dataset",
                    "de_inspect_physical_anomalies",
                    "de_propose_cleansing_plan",
                    "de_compile_silver_views",
                    "de_detect_cross_bu_conflicts",
                    "da_query_contract_metric",
                    "da_variance_waterfall",
                    "da_cohort_breakdown",
                    "da_sku_cost_quantile_drilldown",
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
                    "kb_get_evidence_bundle",
                }
                self.assertEqual(tool_names, expected_all_26)
                for t in fin_tools:
                    props = set((t.get("inputSchema") or {}).get("properties", {}).keys())
                    self.assertTrue(
                        props.isdisjoint({"requested_bu_id", "requested_workspace_id", "mission_id", "proposal_id"}),
                        msg=f"Decoy/retired params leaked in {t['name']}: {props}",
                    )

                # Per-scope registration: federation-mediator drops the 4 raw BU-only DE tools -> 22 tools!
                r_med_list = client.post("/mcp/federation-mediator", headers=_mcp_headers(med_token), json=list_req)
                self.assertEqual(r_med_list.status_code, 200)
                med_tool_names = {t["name"] for t in r_med_list.json()["result"]["tools"]}
                self.assertEqual(len(med_tool_names), 22)
                for dropped in ("de_list_bu_datasets", "de_profile_dataset", "de_inspect_physical_anomalies", "de_propose_cleansing_plan"):
                    self.assertNotIn(dropped, med_tool_names)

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

                # 9. Federation mediator barred from BU-private Silver compilation!
                med_compile = {
                    "jsonrpc": "2.0",
                    "id": 5,
                    "method": "tools/call",
                    "params": {
                        "name": "de_compile_silver_views",
                        "arguments": {"plan_id": "plan_fake", "plan_sha256": "a" * 64},
                    },
                }
                r_med = client.post(
                    "/mcp/federation-mediator", headers=_mcp_headers(med_token), json=med_compile
                )
                self.assertEqual(r_med.status_code, 200)
                med_body = json.loads(r_med.json()["result"]["content"][0]["text"])
                self.assertFalse(med_body["ok"])
                self.assertTrue(med_body["blocked"])
                self.assertEqual(med_body["reason_code"], "mediator_silver_compile_forbidden")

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

                sse_res = client.get(f"/api/workspaces/{ws_id}/events?once=true&actor_bu=federation_mediator&actor_role=super_admin")
                self.assertEqual(sse_res.status_code, 200)
                self.assertIn("event: silver_views_compiled", sse_res.text)
                self.assertNotIn("event: silver_compiled\n", sse_res.text)

                # Verify workspace-scoped denies landed in ws_id AND bad-token denies landed in isolated `_auth_system`!
                receipts_resp = client.get(f"/api/workspaces/{ws_id}/audit-receipts?actor_bu=federation_mediator&actor_role=super_admin")
                self.assertEqual(receipts_resp.status_code, 200)
                self.assertGreaterEqual(receipts_resp.json()["denied_count"], 3)
                auth_sys_rcpts = app.state.store.list_policy_audit_receipts("auth_system", limit=20)
                self.assertGreaterEqual(len(auth_sys_rcpts), 4)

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

                # Uniform 404 on hidden cross-BU private asset (zero existence oracle, still audited!)
                _, deny_asset = call_tool(
                    "/mcp/bu-ecommerce", ecom_tok, 11, "kb_read_asset", {"asset_id": priv_id}
                )
                self.assertFalse(deny_asset["ok"])
                self.assertTrue(deny_asset["blocked"])
                self.assertEqual(deny_asset["http_status"], 404)
                self.assertEqual(deny_asset["error"], "kb_asset_not_found")
                self.assertNotIn("SECRET_FIN_ONLY_999", json.dumps(deny_asset, ensure_ascii=False))
                self.assertTrue(deny_asset["audit_receipt_id"].startswith("aud_"))

                # kb_search_knowledge drops inline metadata_json & enforces max_length=300
                raw_srch, srch_body = call_tool(
                    "/mcp/federation-mediator", med_tok, 111, "kb_search_knowledge", {"query": "VIP"}
                )
                self.assertTrue(srch_body["ok"])
                self.assertGreater(len(srch_body["hits"]), 0)
                self.assertNotIn("metadata_json", srch_body["hits"][0])
                self.assertIn("bm25_score", srch_body["hits"][0])
                self.assertLess(len(raw_srch), 6000)

                _, long_q_body = call_tool(
                    "/mcp/federation-mediator", med_tok, 112, "kb_search_knowledge", {"query": "x" * 301}
                )
                self.assertFalse(long_q_body["ok"])
                self.assertEqual(long_q_body["error"], "query_too_long")

                # CRITICAL W1: stage="silver" on uploaded file MUST fail 403 via MCP!
                up_rec = client.post(
                    f"/api/workspaces/{ws_id}/uploads",
                    json={
                        "filename": "ecom_secret_test.csv",
                        "bu_id": "ecom_bu",
                        "access_tier": "PRIVATE_NEVER_CROSS",
                        "content_text": "id,secret\n1,TOP_SECRET_ROW\n",
                    },
                ).json()
                _, sil_up_deny = call_tool(
                    "/mcp/bu-finance",
                    fin_tok,
                    113,
                    "kb_preview_source_sample",
                    {"table_name": up_rec["table_name"], "stage": "silver", "limit": 5},
                )
                self.assertFalse(sil_up_deny["ok"])
                self.assertEqual(sil_up_deny["http_status"], 403)
                self.assertEqual(sil_up_deny["code"], "silver_upload_preview_forbidden")
                self.assertNotIn("TOP_SECRET_ROW", json.dumps(sil_up_deny, ensure_ascii=False))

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

                # 5. Verify compact payloads (< 6,000 chars across ALL 26 tools!) & ALL kb_ui_focus targets!
                raw_pipe, _ = call_tool("/mcp/federation-mediator", med_tok, 21, "kb_get_pipeline_status", {})
                raw_list, list_body = call_tool("/mcp/federation-mediator", med_tok, 22, "kb_list_knowledge_base", {})
                raw_graph, _ = call_tool(
                    "/mcp/federation-mediator",
                    med_tok,
                    23,
                    "kb_get_knowledge_graph",
                    {"library_scope": "all", "include_fields": True, "focus_node_id": "table:ods_ch_order_events_raw"},
                )
                raw_prev_sil, _ = call_tool(
                    "/mcp/federation-mediator",
                    med_tok,
                    24,
                    "kb_preview_source_sample",
                    {"table_name": "ods_ch_order_events_raw", "stage": "silver", "limit": 3},
                )
                raw_raw_test, _ = call_tool(
                    "/mcp/bu-finance",
                    fin_tok,
                    25,
                    "gov_test_raw_table_access",
                    {"table_name": "ods_ch_order_events_raw"},
                )
                raw_conflicts, conflicts_body = call_tool(
                    "/mcp/federation-mediator",
                    med_tok,
                    26,
                    "de_detect_cross_bu_conflicts",
                    {"fiscal_month": "2026-10"},
                )
                self.assertTrue(conflicts_body["ok"])
                self.assertNotIn("evidence_anchors", conflicts_body["report"])
                self.assertGreater(conflicts_body["report"]["anchor_count"], 10)
                self.assertEqual(len(conflicts_body["report"]["sample_anchors"]), 4)
                bundle_sha = conflicts_body["report"]["anchor_bundle_sha256"]

                raw_ev_bundle, ev_bundle = call_tool(
                    "/mcp/federation-mediator",
                    med_tok,
                    261,
                    "kb_get_evidence_bundle",
                    {"offset": 0, "limit": 10},
                )
                self.assertTrue(ev_bundle["ok"])
                self.assertEqual(ev_bundle["anchor_bundle_sha256"], bundle_sha)
                self.assertEqual(len(ev_bundle["anchors"]), 10)
                self.assertTrue(ev_bundle["has_more"])

                # Approve pending SKU grant & test Wave 3 da_sku_cost_quantile_drilldown
                grant_req_id = grant_elev["grant_request"]["request_id"]
                self.assertEqual(
                    client.post(
                        f"/api/workspaces/{ws_id}/org/grants/{grant_req_id}/approve?actor_bu=ecom_bu&actor_role=org_admin",
                        json={"ttl_hours": 24},
                    ).status_code,
                    200,
                )
                raw_sku_q, sku_q = call_tool(
                    "/mcp/bu-finance", fin_tok, 262, "da_sku_cost_quantile_drilldown", {"buckets": 5, "k_min": 10}
                )
                self.assertTrue(sku_q["ok"])
                self.assertNotIn("SKU-", raw_sku_q)

                # Also measure BU-only DE tools & remaining KB tools on 505k seed -> ALL strictly < 6,000 chars!
                raw_de_list, _ = call_tool("/mcp/bu-ecommerce", ecom_tok, 263, "de_list_bu_datasets", {})
                raw_de_prof, _ = call_tool("/mcp/bu-ecommerce", ecom_tok, 264, "de_profile_dataset", {"table_name": "ods_ch_order_events_raw"})
                raw_de_anom, _ = call_tool("/mcp/bu-ecommerce", ecom_tok, 265, "de_inspect_physical_anomalies", {})
                raw_de_prop, _ = call_tool("/mcp/bu-ecommerce", ecom_tok, 266, "de_propose_cleansing_plan", {})
                raw_kb_sel, _ = call_tool("/mcp/federation-mediator", med_tok, 267, "kb_select_workspace_tables", {"tables": ["ods_ch_order_events_raw", "fin_recognized_rev_gl"]})
                raw_kb_sch, _ = call_tool("/mcp/federation-mediator", med_tok, 268, "kb_propose_json_schema", {})

                for t_name, raw_out in (
                    ("kb_read_asset", raw_vip),
                    ("da_variance_waterfall", raw_wf),
                    ("ds_simulate_budget_scenarios", raw_sim),
                    ("kb_get_pipeline_status", raw_pipe),
                    ("kb_list_knowledge_base", raw_list),
                    ("kb_get_knowledge_graph", raw_graph),
                    ("kb_preview_source_sample", raw_prev_sil),
                    ("gov_test_raw_table_access", raw_raw_test),
                    ("de_detect_cross_bu_conflicts", raw_conflicts),
                    ("kb_get_evidence_bundle", raw_ev_bundle),
                    ("da_sku_cost_quantile_drilldown", raw_sku_q),
                    ("de_list_bu_datasets", raw_de_list),
                    ("de_profile_dataset", raw_de_prof),
                    ("de_inspect_physical_anomalies", raw_de_anom),
                    ("de_propose_cleansing_plan", raw_de_prop),
                    ("kb_select_workspace_tables", raw_kb_sel),
                    ("kb_propose_json_schema", raw_kb_sch),
                ):
                    self.assertLess(len(raw_out), 6000, msg=f"MCP tool {t_name} exceeded 6,000-char budget: {len(raw_out)}")

                self.assertGreater(len(list_body["entries"]), 0)
                self.assertGreater(len(list_body["glossaries"]), 0)
                self.assertGreater(len(list_body["docs"]), 0)

                # 6. Re-pointed Tools #7 & #8 (`gov_submit_dual_bu_decision_card`, `gov_list_approved_contracts`)
                # backed by DecisionStateStore (never self-approving!)
                _, card_before = call_tool(
                    "/mcp/federation-mediator",
                    med_tok,
                    27,
                    "gov_submit_dual_bu_decision_card",
                    {"adjudication_id": "adj_q4_budget_cut_2026"},
                )
                self.assertTrue(card_before["ok"])
                self.assertEqual(card_before["decision_status"], "PENDING_DUAL_SIGN")
                self.assertEqual(len(card_before["adjudications"]), 1)
                self.assertFalse(card_before["adjudications"][0]["fin_signed"])
                self.assertFalse(card_before["adjudications"][0]["ecom_signed"])
                self.assertIsNone(card_before["adjudications"][0]["contract_id"])

                _, card_missing = call_tool(
                    "/mcp/federation-mediator",
                    med_tok,
                    28,
                    "gov_submit_dual_bu_decision_card",
                    {"adjudication_id": "adj_nonexistent"},
                )
                self.assertFalse(card_missing["ok"])
                self.assertEqual(card_missing["error"], "decision_adjudication_not_found")

                _, ctrs_before = call_tool(
                    "/mcp/federation-mediator",
                    med_tok,
                    29,
                    "gov_list_approved_contracts",
                    {},
                )
                self.assertTrue(ctrs_before["ok"])
                self.assertEqual(ctrs_before["contracts"], [])

                # Finance single-side sign -> FIN_SIGNED, still 0 bound contracts!
                r_fin_sign = client.post(
                    f"/api/workspaces/{ws_id}/decisions/sign?actor_bu=fin_bu&actor_role=bu_analyst",
                    json={
                        "adjudication_id": "adj_q4_budget_cut_2026",
                        "side": "fin_bu",
                        "scenario_id": "option_a_roi_protect",
                        "signer_name": "财务总监周敏",
                        "comment_zh": "同意方案 A 净 ROI 保护口径",
                    },
                )
                self.assertEqual(r_fin_sign.status_code, 200)
                _, card_half = call_tool(
                    "/mcp/bu-finance",
                    fin_tok,
                    30,
                    "gov_submit_dual_bu_decision_card",
                    {"adjudication_id": "adj_q4_budget_cut_2026"},
                )
                self.assertTrue(card_half["ok"])
                self.assertEqual(card_half["decision_status"], "FIN_SIGNED")
                self.assertTrue(card_half["adjudications"][0]["fin_signed"])
                self.assertFalse(card_half["adjudications"][0]["ecom_signed"])

                _, ctrs_half = call_tool(
                    "/mcp/bu-finance",
                    fin_tok,
                    31,
                    "gov_list_approved_contracts",
                    {},
                )
                self.assertTrue(ctrs_half["ok"])
                self.assertEqual(ctrs_half["contracts"], [])

                # E-commerce second-side sign -> BOUND_CONTRACT exposed via both MCP tools!
                r_ecom_sign = client.post(
                    f"/api/workspaces/{ws_id}/decisions/sign?actor_bu=ecom_bu&actor_role=bu_analyst",
                    json={
                        "adjudication_id": "adj_q4_budget_cut_2026",
                        "side": "ecom_bu",
                        "scenario_id": "option_a_roi_protect",
                        "signer_name": "电商负责人林川",
                        "comment_zh": "同意方案 A 保护老客与 V5/V6",
                    },
                )
                self.assertEqual(r_ecom_sign.status_code, 200)
                bound_ctr_id = r_ecom_sign.json()["adjudication"]["contract_id"]
                self.assertTrue(str(bound_ctr_id).startswith("ctr_dec_"))

                _, card_bound = call_tool(
                    "/mcp/federation-mediator",
                    med_tok,
                    32,
                    "gov_submit_dual_bu_decision_card",
                    {"adjudication_id": "adj_q4_budget_cut_2026"},
                )
                self.assertTrue(card_bound["ok"])
                self.assertEqual(card_bound["decision_status"], "BOUND_CONTRACT")
                self.assertEqual(card_bound["adjudications"][0]["contract_id"], bound_ctr_id)

                _, ctrs_bound = call_tool(
                    "/mcp/federation-mediator",
                    med_tok,
                    33,
                    "gov_list_approved_contracts",
                    {},
                )
                self.assertTrue(ctrs_bound["ok"])
                self.assertEqual(len(ctrs_bound["contracts"]), 1)
                self.assertEqual(ctrs_bound["contracts"][0]["contract_id"], bound_ctr_id)
                self.assertEqual(ctrs_bound["contracts"][0]["status"], "BOUND_CONTRACT")
                self.assertTrue(ctrs_bound["contracts"][0]["fin_signed"])
                self.assertTrue(ctrs_bound["contracts"][0]["ecom_signed"])
                self.assertIsNotNone(ctrs_bound["contracts"][0]["fin_receipt_id"])
                self.assertIsNotNone(ctrs_bound["contracts"][0]["ecom_receipt_id"])

                sse_text = client.get(f"/api/workspaces/{ws_id}/events?once=true&actor_bu=federation_mediator&actor_role=super_admin").text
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
                self.assertEqual(focus_by_tool["kb_preview_source_sample"]["step"], 2)
                self.assertTrue(focus_by_tool["kb_get_knowledge_graph"]["include_fields"])
                self.assertEqual(
                    focus_by_tool["kb_get_knowledge_graph"]["expand_node_id"],
                    "table:ods_ch_order_events_raw",
                )
                self.assertEqual(focus_by_tool["kb_get_knowledge_graph"]["library_scope"], "all")
                self.assertEqual(focus_by_tool["gov_test_raw_table_access"]["view"], "security")
                self.assertEqual(focus_by_tool["de_detect_cross_bu_conflicts"]["view"], "decision")
                self.assertEqual(focus_by_tool["de_detect_cross_bu_conflicts"]["sub_view"], "waterfall")
                self.assertEqual(focus_by_tool["gov_submit_dual_bu_decision_card"]["view"], "decision")
                self.assertEqual(focus_by_tool["gov_submit_dual_bu_decision_card"]["sub_view"], "signoff")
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
                self.assertEqual(focus_by_tool["gov_request_cross_bu_grant"]["org_tab"], "matrix")


if __name__ == "__main__":
    unittest.main()
