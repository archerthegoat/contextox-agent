"""End-to-end API, Governance, Dual-BU Adjudication, Red-Team, SSE, and CLI tests for Cantir v2."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from fastapi.testclient import TestClient

from contextox.api import create_app
from contextox.cli import main as cli_main


class V2ApiEndToEndTests(unittest.TestCase):
    """Full Scenario #1 DE workflow via FastAPI TestClient in an isolated temp data directory."""

    def test_01_full_de_alignment_dual_bu_adjudication_redteam_and_sse(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cantir_e2e_") as td:
            app = create_app(data_dir=Path(td))
            with TestClient(app) as client:
                # 1. Health, Doctor & Settings
                health = client.get("/api/health")
                self.assertEqual(health.status_code, 200)
                h_body = health.json()
                self.assertTrue(h_body["ok"])
                self.assertEqual(h_body["bind_host"], "127.0.0.1")
                self.assertEqual(h_body["brand"], "Cantir")

                doc = client.get("/api/doctor")
                self.assertEqual(doc.status_code, 200)
                doc_body = doc.json()
                self.assertTrue(doc_body["ok"])
                doc_ids = {c["check_id"]: c["status"] for c in doc_body["checks"]}
                self.assertEqual(doc_ids.get("dsh_web_lockdown"), "PASS")
                self.assertEqual(doc_ids.get("cantir_ui_plugin"), "PASS")
                self.assertNotIn("dsh_lockdown", doc_ids)
                self.assertNotIn("workbench_assets", doc_ids)

                settings_put = client.put(
                    "/api/settings",
                    json={"provider": "deepseek-official", "model": "deepseek-chat"},
                )
                self.assertEqual(settings_put.status_code, 200)
                self.assertTrue(settings_put.json()["telemetry_disabled"])

                # 2. Create Workspace
                ws_res = client.post(
                    "/api/workspaces",
                    json={"name": "Qinglan Outdoor Demo v0.1", "description": "Cross-BU DE Alignment"},
                )
                self.assertEqual(ws_res.status_code, 201)
                ws = ws_res.json()
                ws_id = ws["workspace_id"]
                self.assertEqual(len(ws["business_units"]), 3)
                self.assertFalse(ws["seeded"])

                # Retired legacy v0.1 routes are gone (404)
                self.assertEqual(
                    client.post(f"/api/workspaces/{ws_id}/missions/de-alignment", json={}).status_code,
                    404,
                )
                self.assertEqual(client.get(f"/api/workspaces/{ws_id}/missions").status_code, 404)
                self.assertEqual(client.get(f"/api/workspaces/{ws_id}/contracts").status_code, 404)

                # Fail closed: Decision simulation before seed & Silver compilation -> 409
                pre_seed_sim = client.post(f"/api/workspaces/{ws_id}/decisions/simulate", json={})
                self.assertEqual(pre_seed_sim.status_code, 409)
                self.assertEqual(pre_seed_sim.json()["code"], "silver_views_not_compiled")

                # 3. Seed 505,600 dirty rows across 11 tables
                seed_res = client.post(f"/api/workspaces/{ws_id}/seed", json={"seed": 42})
                self.assertEqual(seed_res.status_code, 200)
                seed_body = seed_res.json()
                self.assertEqual(seed_body["manifest"]["total_rows"], 505_600)
                self.assertEqual(seed_body["manifest"]["table_count"], 11)
                self.assertTrue(seed_body["workspace"]["seeded"])

                # 4. Verify BU-scoped source visibility annotations
                fin_sources = {
                    s["table_name"]: s["access_status"]
                    for s in client.get(f"/api/workspaces/{ws_id}/sources?actor_bu=fin_bu").json()["sources"]
                }
                self.assertEqual(fin_sources["fin_company_pnl"], "ALLOWED_RAW")
                self.assertEqual(fin_sources["ods_ch_order_events_raw"], "DENIED")
                self.assertEqual(fin_sources["ecom_sku_supplier_cost"], "GATED")
                self.assertEqual(fin_sources["ods_erp_returns_clawbacks_raw"], "AGGREGATE_ONLY")

                ecom_sources = {
                    s["table_name"]: s["access_status"]
                    for s in client.get(f"/api/workspaces/{ws_id}/sources?actor_bu=ecom_bu").json()["sources"]
                }
                self.assertEqual(ecom_sources["ods_ch_order_events_raw"], "ALLOWED_RAW")
                self.assertEqual(ecom_sources["fin_company_pnl"], "DENIED")
                self.assertEqual(ecom_sources["fin_fixed_cost_payroll"], "DENIED")

                # Fail closed: Decision simulation before Zone 1 Silver compilation -> 409
                pre_silver_sim = client.post(f"/api/workspaces/{ws_id}/decisions/simulate", json={})
                self.assertEqual(pre_silver_sim.status_code, 409)
                self.assertEqual(pre_silver_sim.json()["code"], "silver_views_not_compiled")

                # 5. Zone 1 Inspect -> Propose -> Compile for ecom_bu and fin_bu
                ecom_inspect = client.post(
                    f"/api/workspaces/{ws_id}/cleansing/inspect", json={"bu_id": "ecom_bu"}
                )
                self.assertEqual(ecom_inspect.status_code, 200)
                self.assertEqual(ecom_inspect.json()["report"]["anomaly_count"], 8)

                ecom_plan = client.post(
                    f"/api/workspaces/{ws_id}/cleansing/propose", json={"bu_id": "ecom_bu"}
                ).json()
                # Tampered SHA-256 compile must fail closed (409)
                bad_compile = client.post(
                    f"/api/workspaces/{ws_id}/cleansing/{ecom_plan['plan_id']}/compile",
                    json={
                        "bu_id": "ecom_bu",
                        "plan_sha256": "0" * 64,
                        "approved_by": "ecom_owner",
                    },
                )
                self.assertEqual(bad_compile.status_code, 409)

                ecom_compiled = client.post(
                    f"/api/workspaces/{ws_id}/cleansing/{ecom_plan['plan_id']}/compile",
                    json={
                        "bu_id": "ecom_bu",
                        "plan_sha256": ecom_plan["plan_sha256"],
                        "approved_by": "ecom_owner",
                    },
                )
                self.assertEqual(ecom_compiled.status_code, 200)
                self.assertFalse(ecom_compiled.json()["idempotent_replay"])

                # Identical compile replay -> idempotent 200
                ecom_replay = client.post(
                    f"/api/workspaces/{ws_id}/cleansing/{ecom_plan['plan_id']}/compile",
                    json={
                        "bu_id": "ecom_bu",
                        "plan_sha256": ecom_plan["plan_sha256"],
                        "approved_by": "ecom_owner",
                    },
                )
                self.assertEqual(ecom_replay.status_code, 200)
                self.assertTrue(ecom_replay.json()["idempotent_replay"])

                # Still fail closed if fin_bu has NOT compiled Silver views yet!
                half_silver = client.post(f"/api/workspaces/{ws_id}/decisions/simulate", json={})
                self.assertEqual(half_silver.status_code, 409)

                fin_inspect = client.post(
                    f"/api/workspaces/{ws_id}/cleansing/inspect", json={"bu_id": "fin_bu"}
                )
                self.assertEqual(fin_inspect.status_code, 200)
                fin_plan = client.post(
                    f"/api/workspaces/{ws_id}/cleansing/propose", json={"bu_id": "fin_bu"}
                ).json()
                fin_compiled = client.post(
                    f"/api/workspaces/{ws_id}/cleansing/{fin_plan['plan_id']}/compile",
                    json={
                        "bu_id": "fin_bu",
                        "plan_sha256": fin_plan["plan_sha256"],
                        "approved_by": "fin_owner",
                    },
                )
                self.assertEqual(fin_compiled.status_code, 200)

                # 6. Live Cross-BU Decision Overview + Simulation (`DecisionStateStore`)
                ov_res = client.get(f"/api/workspaces/{ws_id}/decisions/overview")
                self.assertEqual(ov_res.status_code, 200)
                ov = ov_res.json()
                self.assertTrue(ov["silver_ready"])
                wf = ov["waterfall"]
                self.assertAlmostEqual(wf["ecom_gmv_wan"], 3200.0, delta=0.01)
                self.assertAlmostEqual(wf["ecom_valid_order_wan"], 2640.0, delta=0.01)
                self.assertAlmostEqual(wf["fin_net_recognized_rev_wan"], 2190.0, delta=0.01)
                self.assertAlmostEqual(wf["ecom_direct_ad_spend_wan"], 1000.0, delta=0.01)
                self.assertAlmostEqual(wf["fin_accrued_mktg_wan"], 1140.0, delta=0.01)
                self.assertAlmostEqual(wf["ecom_gmv_roi"], 3.20, delta=0.01)
                self.assertAlmostEqual(wf["fin_net_roi"], 1.92, delta=0.01)
                self.assertAlmostEqual(wf["cm2_margin_wan"], 95.0, delta=0.01)
                self.assertTrue(wf["ranking_inversion_detected"])

                sim_res = client.post(
                    f"/api/workspaces/{ws_id}/decisions/simulate",
                    json={"target_cut_pct": 0.20, "fiscal_month": "2026-10"},
                )
                self.assertEqual(sim_res.status_code, 200)
                sim_body = sim_res.json()
                self.assertEqual(sim_body["scenarios"]["recommended_scenario_id"], "option_a_roi_protect")
                self.assertEqual(len(sim_body["scenarios"]["scenarios"]), 4)

                # 7. Strict Dual-BU `/decisions/sign` & 409 rebind guard + Double-11 Drift Guard
                s_fin = client.post(
                    f"/api/workspaces/{ws_id}/decisions/sign?actor_bu=fin_bu&actor_role=bu_analyst",
                    json={
                        "adjudication_id": "adj_q4_budget_cut_2026",
                        "side": "fin_bu",
                        "scenario_id": "option_a_roi_protect",
                        "signer_name": "Finance GL Owner",
                        "comment_zh": "Finance GL reconciliation verified.",
                    },
                )
                self.assertEqual(s_fin.status_code, 200)
                s_fin_adj = s_fin.json()["adjudication"]
                self.assertEqual(s_fin_adj["status"], "FIN_SIGNED")
                self.assertIsNone(s_fin_adj["contract_id"])

                # Cross-BU spoofing / super_admin proxy sign MUST fail closed (403)!
                bad_proxy = client.post(
                    f"/api/workspaces/{ws_id}/decisions/sign?actor_bu=fin_bu&actor_role=super_admin",
                    json={
                        "adjudication_id": "adj_q4_budget_cut_2026",
                        "side": "ecom_bu",
                        "scenario_id": "option_a_roi_protect",
                    },
                )
                self.assertEqual(bad_proxy.status_code, 403)
                self.assertEqual(bad_proxy.json()["code"], "decision_sign_bu_mismatch")

                # E-commerce second sign-off atomically binds `BOUND_CONTRACT`
                s_ecom = client.post(
                    f"/api/workspaces/{ws_id}/decisions/sign?actor_bu=ecom_bu&actor_role=bu_analyst",
                    json={
                        "adjudication_id": "adj_q4_budget_cut_2026",
                        "side": "ecom_bu",
                        "scenario_id": "option_a_roi_protect",
                        "signer_name": "E-commerce Owner",
                        "comment_zh": "E-commerce agrees on T+21 return bridge & Option A.",
                    },
                )
                self.assertEqual(s_ecom.status_code, 200)
                s_ecom_adj = s_ecom.json()["adjudication"]
                self.assertEqual(s_ecom_adj["status"], "BOUND_CONTRACT")
                self.assertTrue(str(s_ecom_adj["contract_id"]).startswith("ctr_dec_"))

                # Rebinding an already-bound contract fails closed with 409!
                rebind_res = client.post(
                    f"/api/workspaces/{ws_id}/decisions/sign?actor_bu=ecom_bu&actor_role=bu_analyst",
                    json={
                        "adjudication_id": "adj_q4_budget_cut_2026",
                        "side": "ecom_bu",
                        "scenario_id": "option_b_profit_max",
                    },
                )
                self.assertEqual(rebind_res.status_code, 409)
                self.assertEqual(rebind_res.json()["code"], "decision_already_bound")

                # Verify POST /kb/final-approve succeeds cleanly on a fresh DB without `semantic_contracts` table!
                kb_pipe = client.get(f"/api/workspaces/{ws_id}/kb/pipeline").json()
                kb_draft = kb_pipe["schema_draft"]
                self.assertEqual(
                    client.post(
                        f"/api/workspaces/{ws_id}/kb/push-review",
                        json={"schema_sha256": kb_draft["schema_sha256"], "note": "Push for Dual-BU KB review"},
                    ).status_code,
                    200,
                )
                for confirm_bu in ("fin_bu", "ecom_bu"):
                    self.assertEqual(
                        client.post(
                            f"/api/workspaces/{ws_id}/kb/business-confirm",
                            json={
                                "actor_bu": confirm_bu,
                                "decision": "approved",
                                "version": kb_draft["version"],
                                "schema_sha256": kb_draft["schema_sha256"],
                                "note": f"{confirm_bu} confirmed schema",
                            },
                        ).status_code,
                        200,
                    )
                kb_merge = client.post(
                    f"/api/workspaces/{ws_id}/kb/final-approve",
                    json={
                        "actor_role": "kb_admin",
                        "approver_name": "陈明（知识库管理员）",
                        "version": kb_draft["version"],
                        "schema_sha256": kb_draft["schema_sha256"],
                        "note": "Verified fresh DB merge without legacy semantic_contracts table.",
                    },
                )
                self.assertEqual(kb_merge.status_code, 200, msg=kb_merge.text)
                self.assertIsNotNone(kb_merge.json()["entry"]["contract_sha256"])

                # Double-11 Drift Check detects 49.50% return rate and reopens contract -> REOPENED_DRIFT
                drift_res = client.post(
                    f"/api/workspaces/{ws_id}/decisions/drift-check",
                    json={"observed_month": "2026-11", "threshold_pct": 35.0, "freeze_budget_wan": 60.0},
                )
                self.assertEqual(drift_res.status_code, 200)
                drift_body = drift_res.json()
                self.assertAlmostEqual(drift_body["drift_guard"]["observed_value"], 49.50, delta=0.05)
                self.assertTrue(drift_body["drift_guard"]["breached"])
                self.assertEqual(drift_body["adjudication"]["status"], "REOPENED_DRIFT")
                self.assertAlmostEqual(drift_body["adjudication"]["frozen_budget_wan"], 60.0, delta=0.01)

                # 8. Live Red-Team Probes write immutable PolicyAuditReceipts
                for probe in (
                    "finance_read_ecom_pii",
                    "finance_read_sku_cost",
                    "ecom_read_finance_pnl",
                    "forged_hmac_token",
                    "k_anonymity_small_bucket",
                ):
                    p_res = client.post(
                        f"/api/workspaces/{ws_id}/redteam/probe", json={"probe_kind": probe}
                    )
                    self.assertEqual(p_res.status_code, 200)
                    p_body = p_res.json()
                    self.assertTrue(p_body["blocked"])
                    self.assertEqual(p_body["http_status"], 403)
                    self.assertEqual(p_body["leaked_rows"], 0)

                audits = client.get(f"/api/workspaces/{ws_id}/audit-receipts?actor_bu=federation_mediator&actor_role=super_admin").json()
                self.assertGreaterEqual(audits["denied_count"], 5)

                # 9. SSE stream replay (?once=true) contains lifecycle & redteam events
                sse_res = client.get(f"/api/workspaces/{ws_id}/events?once=true&actor_bu=federation_mediator&actor_role=super_admin")
                self.assertEqual(sse_res.status_code, 200)
                self.assertIn("text/event-stream", sse_res.headers["content-type"])
                sse_text = sse_res.text
                for expected_evt in (
                    "workspace_created",
                    "dataset_seeded",
                    "silver_views_compiled",
                    "decision_updated",
                    "kb_entry_published",
                    "redteam_probe_blocked",
                ):
                    self.assertIn(f"event: {expected_evt}", sse_text)

    def test_02_cli_doctor_and_non_loopback_host_rejected(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cantir_cli_") as td:
            rc_doc = cli_main(["doctor", "--data-dir", td, "--json"])
            self.assertEqual(rc_doc, 0)

            rc_bad_host = cli_main(["start", "--host", "0.0.0.0", "--data-dir", td])
            self.assertEqual(rc_bad_host, 2)

    def test_03_kb_asset_etag_304_decisions_dual_sign_drift_doctor_cache_and_non_recursive_audit(self) -> None:
        import time

        with tempfile.TemporaryDirectory(prefix="cantir_dec_e2e_") as td:
            app = create_app(data_dir=Path(td))
            with TestClient(app) as client:
                # 1. Uncompiled workspace returns silver_ready=False & null waterfall/scenarios (never 500!)
                raw_ws = client.post("/api/workspaces", json={"name": "Uncompiled WS"}).json()
                raw_ws_id = raw_ws["workspace_id"]
                unready_ov = client.get(f"/api/workspaces/{raw_ws_id}/decisions/overview")
                self.assertEqual(unready_ov.status_code, 200)
                unready_body = unready_ov.json()
                self.assertFalse(unready_body["silver_ready"])
                self.assertIsNone(unready_body["waterfall"])
                self.assertIsNone(unready_body["scenarios"])
                self.assertEqual(len(unready_body["adjudications"]), 1)

                # 2. Bootstrap auto-compiles baseline Silver tables immediately!
                # Use a clean temp dir for bootstrap so default workspace is freshly seeded + compiled
            with tempfile.TemporaryDirectory(prefix="cantir_boot_e2e_") as td2:
                app2 = create_app(data_dir=Path(td2))
                with TestClient(app2) as client2:
                    boot = client2.get("/api/cantir/bootstrap?auto_seed=true")
                    self.assertEqual(boot.status_code, 200)
                    b_body = boot.json()
                    ws_id = b_body["workspace_id"]
                    self.assertTrue(b_body["seeded"])
                    self.assertTrue(b_body["silver_ready"])

                    # 3. GET /kb/assets/{asset_id} PEP + full content_md + ?include_content=false
                    vip_res = client2.get(
                        f"/api/workspaces/{ws_id}/kb/assets/kba_glossary_vip_v5_v6?actor_bu=federation_mediator"
                    )
                    self.assertEqual(vip_res.status_code, 200)
                    self.assertIn("资深露营家", vip_res.json()["asset"]["content_md"])

                    priv = client2.post(
                        f"/api/workspaces/{ws_id}/kb/assets",
                        json={
                            "title_zh": "财务机密预测",
                            "asset_kind": "glossary",
                            "library_scope": "fin_bu",
                            "summary_zh": "财务私有",
                            "content_md": "SECRET_REST_403_ONLY",
                            "access_tier": "PRIVATE_NEVER_CROSS",
                            "owner_bu": "fin_bu",
                        },
                    ).json()
                    deny_rest = client2.get(
                        f"/api/workspaces/{ws_id}/kb/assets/{priv['asset_id']}?actor_bu=ecom_bu&actor_role=bu_analyst"
                    )
                    self.assertEqual(deny_rest.status_code, 404)
                    self.assertEqual(deny_rest.json()["code"], "kb_asset_not_found")
                    self.assertNotIn("SECRET_REST_403_ONLY", deny_rest.text)

                    cat_lite = client2.get(
                        f"/api/workspaces/{ws_id}/kb/catalog?actor_bu=federation_mediator&include_content=false"
                    )
                    self.assertEqual(cat_lite.status_code, 200)
                    self.assertIn("etag", cat_lite.headers)
                    self.assertIn("x-workspace-revision", cat_lite.headers)
                    self.assertTrue(
                        all(a["content_md"] == "" for a in cat_lite.json()["glossary_assets"])
                    )

                    # 4. ETag / 304 Not Modified on catalog, graph, org/overview, decisions/overview
                    for path in (
                        f"/api/workspaces/{ws_id}/kb/catalog?actor_bu=fin_bu&actor_role=bu_analyst",
                        f"/api/workspaces/{ws_id}/kb/graph?actor_bu=fin_bu&actor_role=bu_analyst",
                        f"/api/workspaces/{ws_id}/org/overview",
                        f"/api/workspaces/{ws_id}/decisions/overview",
                    ):
                        r1 = client2.get(path)
                        self.assertEqual(r1.status_code, 200, msg=path)
                        etag = r1.headers.get("etag", "")
                        self.assertTrue(etag.startswith('W/"rev-'), msg=f"{path} bad ETag: {etag}")
                        r2 = client2.get(path, headers={"If-None-Match": etag})
                        self.assertEqual(r2.status_code, 304, msg=f"{path} expected 304")

                    # Different actor scope MUST NOT get 304 from another actor's ETag!
                    fin_cat = client2.get(
                        f"/api/workspaces/{ws_id}/kb/catalog?actor_bu=fin_bu&actor_role=bu_analyst"
                    )
                    ecom_cat = client2.get(
                        f"/api/workspaces/{ws_id}/kb/catalog?actor_bu=ecom_bu&actor_role=bu_analyst",
                        headers={"If-None-Match": fin_cat.headers["etag"]},
                    )
                    self.assertEqual(ecom_cat.status_code, 200)

                    # 4b. GET /decisions/overview enforces actor PEP validation + immutable audit on 200 ONLY (NOT 304, NO SSE storm)
                    bad_bu_ov = client2.get(
                        f"/api/workspaces/{ws_id}/decisions/overview?actor_bu=evil_bu&actor_role=bu_analyst"
                    )
                    self.assertEqual(bad_bu_ov.status_code, 422)

                    bad_role_ov = client2.get(
                        f"/api/workspaces/{ws_id}/decisions/overview?actor_bu=fin_bu&actor_role=rogue_role"
                    )
                    self.assertEqual(bad_role_ov.status_code, 403)
                    self.assertEqual(bad_role_ov.json()["code"], "invalid_actor_role")
                    self.assertTrue(bad_role_ov.json()["detail"]["audit_receipt_id"].startswith("aud_"))

                    audits_before_ov = client2.get(f"/api/workspaces/{ws_id}/audit-receipts").json()
                    sse_before_ov = client2.get(f"/api/workspaces/{ws_id}/events?once=true").text
                    fin_ov_res = client2.get(
                        f"/api/workspaces/{ws_id}/decisions/overview?actor_bu=fin_bu&actor_role=bu_analyst"
                    )
                    self.assertEqual(fin_ov_res.status_code, 200)
                    fin_ov_etag = fin_ov_res.headers["etag"]
                    audits_after_200 = client2.get(f"/api/workspaces/{ws_id}/audit-receipts").json()
                    sse_after_200 = client2.get(f"/api/workspaces/{ws_id}/events?once=true").text
                    self.assertEqual(audits_after_200["total_count"], audits_before_ov["total_count"] + 1)
                    self.assertEqual(sse_after_200, sse_before_ov)
                    latest_ov_rcpt = audits_after_200["receipts"][0]
                    self.assertEqual(latest_ov_rcpt["tool_name"], "decisions_overview")
                    self.assertEqual(latest_ov_rcpt["bu_id"], "fin_bu")
                    self.assertEqual(latest_ov_rcpt["actor_role"], "bu_analyst")
                    self.assertEqual(latest_ov_rcpt["decision"], "allow")
                    self.assertEqual(latest_ov_rcpt["reason_code"], "decisions_overview_allowed")

                    # 304 Not Modified MUST NOT write another audit receipt!
                    fin_ov_304 = client2.get(
                        f"/api/workspaces/{ws_id}/decisions/overview?actor_bu=fin_bu&actor_role=bu_analyst",
                        headers={"If-None-Match": fin_ov_etag},
                    )
                    self.assertEqual(fin_ov_304.status_code, 304)
                    audits_after_304 = client2.get(f"/api/workspaces/{ws_id}/audit-receipts").json()
                    self.assertEqual(audits_after_304["total_count"], audits_after_200["total_count"])

                    # Different actor scope MUST NOT get 304 from fin_bu's ETag, AND gets its OWN audit_receipt_id!
                    ecom_ov_res = client2.get(
                        f"/api/workspaces/{ws_id}/decisions/overview?actor_bu=ecom_bu&actor_role=bu_analyst",
                        headers={"If-None-Match": fin_ov_etag},
                    )
                    self.assertEqual(ecom_ov_res.status_code, 200)
                    ecom_ov = ecom_ov_res.json()
                    fin_ov = fin_ov_res.json()
                    self.assertNotEqual(fin_ov["audit_receipt_id"], ecom_ov["audit_receipt_id"])
                    self.assertEqual(fin_ov["waterfall"]["evidence_ref"]["audit_receipt_id"], fin_ov["audit_receipt_id"])
                    self.assertEqual(ecom_ov["waterfall"]["evidence_ref"]["audit_receipt_id"], ecom_ov["audit_receipt_id"])
                    self.assertEqual(ecom_ov["scenarios"]["evidence_ref"]["audit_receipt_id"], ecom_ov["audit_receipt_id"])

                    # 5. Decision Overview & Simulate canonical keys + empty protect_channels/protect_vip_tiers preservation
                    dec_ov = fin_ov
                    self.assertTrue(dec_ov["silver_ready"])
                    wf = dec_ov["waterfall"]
                    self.assertAlmostEqual(wf["ecom_gmv_wan"], 3200.0, delta=0.01)
                    self.assertAlmostEqual(wf["fin_net_recognized_rev_wan"], 2190.0, delta=0.01)
                    self.assertGreater(len(wf["revenue_waterfall"]), 0)
                    self.assertGreater(len(wf["marketing_waterfall"]), 0)
                    self.assertEqual(len(wf["channel_breakdown"]), 4)
                    self.assertIn("return_rate_pct", wf["channel_breakdown"][0])
                    self.assertIn("cm2_margin_wan", wf["channel_breakdown"][0])
                    self.assertIn("ecom_rank", wf["channel_breakdown"][0])
                    self.assertIn("fin_rank", wf["channel_breakdown"][0])
                    self.assertIn("v6_t30_exemption_impact", wf)
                    sc = dec_ov["scenarios"]
                    self.assertEqual(sc["recommended_scenario_id"], "option_a_roi_protect")
                    self.assertEqual(len(sc["scenarios"]), 4)
                    self.assertIn("allocations", sc["scenarios"][0])
                    self.assertIn("violations", sc["scenarios"][0]["constraints_checked"])

                    # Bootstrap ui_pack check (4 symmetrical structured starter cards per BU, zero numerical spoilers)
                    ui_pack = b_body["ui_pack"]
                    self.assertEqual(ui_pack["pack_id"], "qinglan_outdoor_v1")
                    self.assertIn("ods_ch_order_events_raw", ui_pack["table_labels_zh"])
                    self.assertIn("CH1", ui_pack["channel_labels_zh"])
                    self.assertIn("da_sku_cost_quantile_drilldown", ui_pack["audit_tool_labels_zh"])
                    for raw_org_tool in ("org_grant_elevation", "org_revoke_elevation", "org_approve_elevation", "org_reject_elevation"):
                        self.assertIn(raw_org_tool, ui_pack["audit_tool_labels_zh"])
                    expected_badges = {"口径对账", "约束仿真", "漂移守卫", "提权边界"}
                    prompt_chunks: list[str] = []
                    for bu_key in ("federation_mediator", "fin_bu", "ecom_bu"):
                        cards = ui_pack["starter_prompts_by_bu"][bu_key]
                        self.assertEqual(len(cards), 4, msg=f"{bu_key} must expose 4 symmetrical starter cards")
                        self.assertEqual({c["badge"] for c in cards}, expected_badges)
                        for c in cards:
                            self.assertEqual(set(c.keys()), {"id", "title", "badge", "prompt"})
                            self.assertTrue(all(isinstance(c[k], str) and c[k].strip() for k in ("id", "title", "badge", "prompt")))
                            prompt_chunks.extend([c["title"], c["badge"], c["prompt"]])
                    all_prompts = "\n".join(prompt_chunks)
                    for spoiler in ("3,200万", "1,140万", "49.5%", "35%"):
                        self.assertNotIn(spoiler, all_prompts)

                    # Explicit empty arrays [] MUST be honored (NOT silently replaced by CH4 / V5,V6!)
                    sim_empty_res = client2.post(
                        f"/api/workspaces/{ws_id}/decisions/simulate",
                        json={
                            "target_cut_pct": 0.15,
                            "protect_channels": [],
                            "protect_vip_tiers": [],
                            "max_single_channel_cut_pct": 0.45,
                        },
                    )
                    self.assertEqual(sim_empty_res.status_code, 200)
                    sim_empty_body = sim_empty_res.json()
                    self.assertEqual(sim_empty_body["scenarios"]["protect_channels"], [])
                    self.assertEqual(sim_empty_body["scenarios"]["protect_vip_tiers"], [])
                    # Persisted overview readback ALSO preserves []!
                    ov_after_empty = client2.get(
                        f"/api/workspaces/{ws_id}/decisions/overview?actor_bu=federation_mediator&actor_role=bu_analyst"
                    ).json()
                    self.assertEqual(ov_after_empty["scenarios"]["protect_channels"], [])
                    self.assertEqual(ov_after_empty["scenarios"]["protect_vip_tiers"], [])

                    # Omitted protect_channels / protect_vip_tiers defaults cleanly to ["CH4"] / ["V5", "V6"]
                    sim_res = client2.post(
                        f"/api/workspaces/{ws_id}/decisions/simulate",
                        json={
                            "target_cut_pct": 0.15,
                            "max_single_channel_cut_pct": 0.45,
                        },
                    )
                    self.assertEqual(sim_res.status_code, 200)
                    sim_body = sim_res.json()
                    self.assertAlmostEqual(sim_body["scenarios"]["target_cut_pct"], 0.15, delta=0.001)
                    self.assertEqual(sim_body["scenarios"]["protect_channels"], ["CH4"])
                    self.assertEqual(sim_body["scenarios"]["protect_vip_tiers"], ["V5", "V6"])
                    self.assertTrue(sim_body["audit_receipt_id"].startswith("aud_"))

                    # 6. Strict Dual-BU Sign-off enforcement:
                    #    - wrong BU -> 403 decision_sign_bu_mismatch + immutable deny receipt
                    #    - super_admin attempting to sign fin_bu or ecom_bu -> 403 decision_sign_bu_mismatch + deny receipt
                    #    - switching scenario_id after one side signed clears first side's signature
                    #    - both BUs signing same scenario_id -> BOUND_CONTRACT
                    #    - re-signing BOUND_CONTRACT (same or different scenario) -> 409 decision_already_bound
                    wrong_bu = client2.post(
                        f"/api/workspaces/{ws_id}/decisions/sign?actor_bu=fin_bu&actor_role=bu_analyst",
                        json={
                            "adjudication_id": "adj_q4_budget_cut_2026",
                            "scenario_id": "option_a_roi_protect",
                            "side": "ecom_bu",
                            "comment_zh": "越权代签",
                        },
                    )
                    self.assertEqual(wrong_bu.status_code, 403)
                    self.assertEqual(wrong_bu.json()["code"], "decision_sign_bu_mismatch")

                    for sa_query, sa_side in (
                        ("actor_bu=federation_mediator&actor_role=super_admin", "fin_bu"),
                        ("actor_bu=federation_mediator&actor_role=Super_Admin", "ecom_bu"),
                        ("actor_bu=fin_bu&actor_role=SUPER_ADMIN", "fin_bu"),
                        ("actor_bu=ecom_bu&actor_role=super_admin", "ecom_bu"),
                    ):
                        with self.subTest(sa_query=sa_query, sa_side=sa_side):
                            sa_deny = client2.post(
                                f"/api/workspaces/{ws_id}/decisions/sign?{sa_query}",
                                json={
                                    "adjudication_id": "adj_q4_budget_cut_2026",
                                    "scenario_id": "option_a_roi_protect",
                                    "side": sa_side,
                                    "comment_zh": "超管尝试直接签字",
                                },
                            )
                            self.assertEqual(sa_deny.status_code, 403)
                            self.assertEqual(sa_deny.json()["code"], "decision_sign_bu_mismatch")
                            deny_rcpt_id = sa_deny.json()["detail"]["audit_receipt_id"]
                            self.assertTrue(deny_rcpt_id.startswith("aud_"))
                            all_rcpts = client2.get(f"/api/workspaces/{ws_id}/audit-receipts").json()["receipts"]
                            matched_deny = next(r for r in all_rcpts if r["receipt_id"] == deny_rcpt_id)
                            self.assertEqual(matched_deny["decision"], "deny")
                            self.assertEqual(matched_deny["reason_code"], "decision_sign_bu_mismatch")

                    # Query vs body actor_bu / actor_role conflict MUST fail closed with 400!
                    bu_conflict = client2.post(
                        f"/api/workspaces/{ws_id}/decisions/sign?actor_bu=fin_bu&actor_role=bu_analyst",
                        json={
                            "adjudication_id": "adj_q4_budget_cut_2026",
                            "scenario_id": "option_a_roi_protect",
                            "side": "ecom_bu",
                            "actor_bu": "ecom_bu",
                        },
                    )
                    self.assertEqual(bu_conflict.status_code, 400)
                    self.assertEqual(bu_conflict.json()["code"], "actor_bu_conflict")

                    # Export BEFORE BOUND_CONTRACT MUST fail closed with 409!
                    pre_exp = client2.get(
                        f"/api/workspaces/{ws_id}/decisions/adj_q4_budget_cut_2026/export?mode=brief"
                    )
                    self.assertEqual(pre_exp.status_code, 409)
                    self.assertEqual(pre_exp.json()["code"], "decision_not_bound_for_export")

                    # Finance BU signs option_a_roi_protect -> FIN_SIGNED
                    fin_sign_a = client2.post(
                        f"/api/workspaces/{ws_id}/decisions/sign?actor_bu=fin_bu&actor_role=bu_analyst",
                        json={
                            "adjudication_id": "adj_q4_budget_cut_2026",
                            "scenario_id": "option_a_roi_protect",
                            "side": "fin_bu",
                            "comment_zh": "财务侧先签方案 A",
                        },
                    )
                    self.assertEqual(fin_sign_a.status_code, 200)
                    adj_fin = fin_sign_a.json()["adjudication"]
                    self.assertEqual(adj_fin["status"], "FIN_SIGNED")
                    self.assertEqual(adj_fin["selected_scenario_id"], "option_a_roi_protect")
                    self.assertTrue(adj_fin["fin_signed"])
                    self.assertFalse(adj_fin["ecom_signed"])
                    self.assertIsNone(adj_fin["contract_id"])

                    # E-commerce switches to option_c_gmv_floor -> MUST clear fin_bu's prior signature (NOT bind!)
                    ecom_switch = client2.post(
                        f"/api/workspaces/{ws_id}/decisions/sign?actor_bu=ecom_bu&actor_role=bu_analyst",
                        json={
                            "adjudication_id": "adj_q4_budget_cut_2026",
                            "scenario_id": "option_c_gmv_floor",
                            "side": "ecom_bu",
                            "comment_zh": "电商提议切换方案 C",
                        },
                    )
                    self.assertEqual(ecom_switch.status_code, 200)
                    adj_sw = ecom_switch.json()["adjudication"]
                    self.assertEqual(adj_sw["status"], "ECOM_SIGNED")
                    self.assertEqual(adj_sw["selected_scenario_id"], "option_c_gmv_floor")
                    self.assertFalse(adj_sw["fin_signed"])
                    self.assertIsNone(adj_sw["fin_signed_by"])
                    self.assertIsNone(adj_sw["fin_receipt_id"])
                    self.assertTrue(adj_sw["ecom_signed"])
                    self.assertIsNone(adj_sw["contract_id"])

                    # Finance BU agrees on option_c_gmv_floor -> BOTH signed exact same scenario -> BOUND_CONTRACT!
                    fin_sign_c = client2.post(
                        f"/api/workspaces/{ws_id}/decisions/sign?actor_bu=fin_bu&actor_role=bu_analyst",
                        json={
                            "adjudication_id": "adj_q4_budget_cut_2026",
                            "scenario_id": "option_c_gmv_floor",
                            "side": "fin_bu",
                            "comment_zh": "财务确认执行方案 C",
                        },
                    )
                    self.assertEqual(fin_sign_c.status_code, 200)
                    adj_bound = fin_sign_c.json()["adjudication"]
                    self.assertEqual(adj_bound["status"], "BOUND_CONTRACT")
                    self.assertEqual(adj_bound["selected_scenario_id"], "option_c_gmv_floor")
                    self.assertTrue(adj_bound["fin_signed"] and adj_bound["ecom_signed"])
                    self.assertTrue(str(adj_bound["contract_id"]).startswith("ctr_dec_"))

                    # Attempting to re-sign BOUND_CONTRACT (same OR different scenario) MUST return 409 decision_already_bound!
                    audits_before_rebind = client2.get(f"/api/workspaces/{ws_id}/audit-receipts").json()["total_count"]
                    rebind_diff = client2.post(
                        f"/api/workspaces/{ws_id}/decisions/sign?actor_bu=ecom_bu&actor_role=bu_analyst",
                        json={
                            "adjudication_id": "adj_q4_budget_cut_2026",
                            "scenario_id": "option_b_profit_max",
                            "side": "ecom_bu",
                            "comment_zh": "尝试单侧改绑方案 B",
                        },
                    )
                    self.assertEqual(rebind_diff.status_code, 409)
                    self.assertEqual(rebind_diff.json()["code"], "decision_already_bound")

                    rebind_same = client2.post(
                        f"/api/workspaces/{ws_id}/decisions/sign?actor_bu=fin_bu&actor_role=bu_analyst",
                        json={
                            "adjudication_id": "adj_q4_budget_cut_2026",
                            "scenario_id": "option_c_gmv_floor",
                            "side": "fin_bu",
                            "comment_zh": "尝试重复签字",
                        },
                    )
                    self.assertEqual(rebind_same.status_code, 409)
                    self.assertEqual(rebind_same.json()["code"], "decision_already_bound")
                    # Rejected 409 calls MUST NOT write bogus allow receipts or mutate contract_id!
                    audits_after_rebind = client2.get(f"/api/workspaces/{ws_id}/audit-receipts").json()["total_count"]
                    self.assertEqual(audits_after_rebind, audits_before_rebind)
                    ov_still_bound = client2.get(
                        f"/api/workspaces/{ws_id}/decisions/overview?actor_bu=fin_bu&actor_role=bu_analyst"
                    ).json()
                    self.assertEqual(ov_still_bound["adjudications"][0]["contract_id"], adj_bound["contract_id"])
                    self.assertEqual(ov_still_bound["adjudications"][0]["selected_scenario_id"], "option_c_gmv_floor")

                    # Simulating while BOUND_CONTRACT MUST fail closed with 409 decision_already_bound!
                    sim_bound = client2.post(
                        f"/api/workspaces/{ws_id}/decisions/simulate",
                        json={"target_cut_pct": 0.25, "fiscal_month": "2026-10"},
                    )
                    self.assertEqual(sim_bound.status_code, 409)
                    self.assertEqual(sim_bound.json()["code"], "decision_already_bound")

                    # Wave 3 Dual-Mode Export (brief + context_pack) succeeds on BOUND_CONTRACT with IDENTICAL export_sha256!
                    exp_brief = client2.get(
                        f"/api/workspaces/{ws_id}/decisions/adj_q4_budget_cut_2026/export?mode=brief&actor_bu=fin_bu&actor_role=bu_analyst"
                    )
                    self.assertEqual(exp_brief.status_code, 200, msg=exp_brief.text)
                    eb = exp_brief.json()
                    self.assertEqual(eb["mode"], "brief")
                    self.assertTrue(eb["filename"].endswith("_brief.md"))
                    self.assertIsNone(eb["memory_md"])
                    self.assertIn(adj_bound["contract_id"], eb["content"])
                    self.assertTrue(eb["audit_receipt_id"].startswith("aud_"))

                    exp_pack = client2.get(
                        f"/api/workspaces/{ws_id}/decisions/adj_q4_budget_cut_2026/export?mode=context_pack&actor_bu=ecom_bu&actor_role=bu_analyst"
                    )
                    self.assertEqual(exp_pack.status_code, 200, msg=exp_pack.text)
                    ep = exp_pack.json()
                    self.assertEqual(ep["mode"], "context_pack")
                    self.assertTrue(ep["filename"].endswith("_context_pack.json"))
                    self.assertEqual(ep["export_sha256"], eb["export_sha256"])
                    self.assertIsNotNone(ep["memory_md"])
                    self.assertIn("Cantir Decision Memory", ep["memory_md"])
                    parsed_pack = json.loads(ep["content"])
                    self.assertEqual(parsed_pack["contract_id"], adj_bound["contract_id"])
                    self.assertEqual(parsed_pack["selected_scenario_id"], "option_c_gmv_floor")

                    # Synthetic observed_override_pct on BOUND_CONTRACT MUST be rejected (409)!
                    syn_drift = client2.post(
                        f"/api/workspaces/{ws_id}/decisions/drift-check",
                        json={
                            "observed_month": "2026-10",
                            "observed_override_pct": 55.0,
                            "threshold_pct": 35.0,
                            "freeze_budget_wan": 60.0,
                            "channel_id": "CH1",
                        },
                    )
                    self.assertEqual(syn_drift.status_code, 409)
                    self.assertEqual(syn_drift.json()["code"], "bound_contract_synthetic_override_forbidden")

                    # Tampered threshold_pct (0.01 != 35.0) against live 2026-10 Silver data on BOUND_CONTRACT MUST return 409!
                    tamper_drift = client2.post(
                        f"/api/workspaces/{ws_id}/decisions/drift-check",
                        json={
                            "observed_month": "2026-10",
                            "threshold_pct": 0.01,
                            "freeze_budget_wan": 60.0,
                            "channel_id": "CH1",
                        },
                    )
                    self.assertEqual(tamper_drift.status_code, 409, msg=tamper_drift.text)
                    self.assertEqual(tamper_drift.json()["code"], "bound_contract_threshold_tamper_forbidden")

                    # 7. Real 2026-11 Silver DB Drift Check (49.5% breach) reopens BOUND_CONTRACT -> REOPENED_DRIFT
                    #    WITHOUT emitting kb_ui_focus SSE and WITH clean Chinese summary_zh!
                    sse_before_drift = client2.get(f"/api/workspaces/{ws_id}/events?once=true").text
                    drift_res = client2.post(
                        f"/api/workspaces/{ws_id}/decisions/drift-check",
                        json={
                            "observed_month": "2026-11",
                            "threshold_pct": 35.0,
                            "freeze_budget_wan": 60.0,
                            "channel_id": "CH1",
                        },
                    )
                    self.assertEqual(drift_res.status_code, 200)
                    drift_body = drift_res.json()
                    self.assertEqual(drift_body["drift_guard"]["status"], "DRIFT_BREACH_HIGH")
                    self.assertTrue(drift_body["drift_guard"]["breached"])
                    self.assertEqual(drift_body["adjudication"]["status"], "REOPENED_DRIFT")
                    self.assertFalse(drift_body["adjudication"]["fin_signed"])
                    self.assertFalse(drift_body["adjudication"]["ecom_signed"])
                    self.assertAlmostEqual(drift_body["adjudication"]["frozen_budget_wan"], 60.0, delta=0.01)
                    self.assertTrue(drift_body["summary_zh"])
                    self.assertIn("49.50%", drift_body["summary_zh"])
                    self.assertIn("35.00%", drift_body["summary_zh"])
                    self.assertNotIn("DRIFT_BREACH_HIGH", drift_body["summary_zh"])
                    self.assertNotIn("return_rate_pct", drift_body["summary_zh"])
                    # Verify /audit-receipts localizes ds_drift_guard:* resource label cleanly!
                    drift_rcpts = client2.get(f"/api/workspaces/{ws_id}/audit-receipts").json()["receipts"]
                    dg_rcpt = next((r for r in drift_rcpts if r["target_resource"].startswith("ds_drift_guard:")), None)
                    self.assertIsNotNone(dg_rcpt)
                    assert dg_rcpt is not None
                    self.assertIn("漂移守卫", dg_rcpt["resource_label_zh"])
                    self.assertNotIn("ds_drift_guard:", dg_rcpt["resource_label_zh"])
                    sse_after_drift = client2.get(f"/api/workspaces/{ws_id}/events?once=true").text
                    new_sse_chunk = sse_after_drift[len(sse_before_drift) :]
                    self.assertIn("event: decision_updated", new_sse_chunk)
                    self.assertNotIn("event: kb_ui_focus", new_sse_chunk)

                    # Export STILL works on REOPENED_DRIFT!
                    exp_reopened = client2.get(
                        f"/api/workspaces/{ws_id}/decisions/adj_q4_budget_cut_2026/export?mode=brief"
                    )
                    self.assertEqual(exp_reopened.status_code, 200)

                    # PUT /api/settings rejects arbitrary external base_url (400) and allows allowlisted URLs
                    for bad_url in (
                        "https://evil.example.com/v1",
                        "https://api.deepseek.com.evil.com/v1",
                        "http://127.0.0.1@evil.example.com/v1",
                    ):
                        r_bad_url = client2.put("/api/settings", json={"base_url": bad_url})
                        self.assertEqual(r_bad_url.status_code, 400, msg=f"{bad_url} -> {r_bad_url.text}")
                        self.assertEqual(r_bad_url.json()["code"], "disallowed_base_url")
                    self.assertEqual(client2.put("/api/settings", json={"base_url": "https://api.deepseek.com"}).status_code, 200)
                    self.assertEqual(client2.put("/api/settings", json={"base_url": "http://127.0.0.1:9001/v1"}).status_code, 200)

                    # BU-filtered & localized GET /audit-receipts + ?after_seq= on GET /events
                    fin_audits = client2.get(
                        f"/api/workspaces/{ws_id}/audit-receipts?actor_bu=fin_bu&actor_role=bu_analyst"
                    ).json()
                    self.assertGreater(fin_audits["total_count"], 0)
                    for r in fin_audits["receipts"]:
                        self.assertIn(r["bu_id"], ("fin_bu", "federation_mediator"))
                        self.assertTrue(r["tool_label_zh"])
                        self.assertTrue(r["resource_label_zh"])
                        self.assertTrue(r["detail_zh"])
                    sse_tail = client2.get(
                        f"/api/workspaces/{ws_id}/events?once=true&after_seq=999999&actor_bu=fin_bu&actor_role=bu_analyst"
                    )
                    self.assertEqual(sse_tail.status_code, 200)
                    self.assertNotIn("event: ", sse_tail.text)

                    # 8. Cached GET /api/doctor (< 50ms warm) & checks all 3 skills
                    doc1 = client2.get("/api/doctor")
                    self.assertEqual(doc1.status_code, 200)
                    t0 = time.perf_counter()
                    doc2 = client2.get("/api/doctor")
                    warm_ms = (time.perf_counter() - t0) * 1000
                    self.assertEqual(doc2.status_code, 200)
                    self.assertTrue(doc2.json()["ok"])
                    self.assertLess(warm_ms, 50.0, msg=f"Cached doctor should be <50ms, got {warm_ms:.1f}ms")
                    skills_chk = next(c for c in doc2.json()["checks"] if c["check_id"] == "local_skills")
                    self.assertEqual(skills_chk["status"], "PASS")
                    self.assertIn("da-variance-attribution", skills_chk["detail"])
                    self.assertIn("ds-whatif-sandbox", skills_chk["detail"])

                    # 9. Non-recursive GET /audit-receipts: 5 calls produce ZERO new receipts or SSE events!
                    before_audits = client2.get(f"/api/workspaces/{ws_id}/audit-receipts").json()["total_count"]
                    before_sse = client2.get(f"/api/workspaces/{ws_id}/events?once=true").text
                    for _ in range(5):
                        r_aud = client2.get(f"/api/workspaces/{ws_id}/audit-receipts")
                        self.assertEqual(r_aud.status_code, 200)
                    after_audits = client2.get(f"/api/workspaces/{ws_id}/audit-receipts").json()["total_count"]
                    after_sse = client2.get(f"/api/workspaces/{ws_id}/events?once=true").text
                    self.assertEqual(before_audits, after_audits)
                    self.assertEqual(before_sse, after_sse)


if __name__ == "__main__":
    unittest.main()
