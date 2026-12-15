"""End-to-end API, Governance, Dual-BU Adjudication, Red-Team, SSE, and CLI tests for Cantir v2."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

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
                self.assertTrue(doc.json()["ok"])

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

                # Fail closed: DE mission before seed -> 409
                pre_seed_msn = client.post(f"/api/workspaces/{ws_id}/missions/de-alignment", json={})
                self.assertEqual(pre_seed_msn.status_code, 409)
                self.assertEqual(pre_seed_msn.json()["code"], "workspace_not_seeded")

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

                # Fail closed: DE mission before Zone 1 Silver compilation -> 409
                pre_silver_msn = client.post(f"/api/workspaces/{ws_id}/missions/de-alignment", json={})
                self.assertEqual(pre_silver_msn.status_code, 409)
                self.assertEqual(pre_silver_msn.json()["code"], "silver_views_not_compiled")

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
                half_silver = client.post(f"/api/workspaces/{ws_id}/missions/de-alignment", json={})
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

                # 6. Verify dsh_live without configured API key fails closed (409, never falls back silently!)
                with patch("contextox.api._detect_api_key_source", return_value=(False, "missing")):
                    live_fail = client.post(
                        f"/api/workspaces/{ws_id}/missions/de-alignment",
                        json={"execution_mode": "dsh_live"},
                    )
                    self.assertEqual(live_fail.status_code, 409)
                    self.assertEqual(live_fail.json()["code"], "live_model_not_configured")

                # Run DE Alignment Mission (`deterministic_local`)
                msn_res = client.post(
                    f"/api/workspaces/{ws_id}/missions/de-alignment",
                    json={"execution_mode": "deterministic_local"},
                )
                self.assertEqual(msn_res.status_code, 201)
                msn = msn_res.json()
                mission_id = msn["mission_id"]
                self.assertEqual(msn["status"], "waiting_for_human")
                self.assertEqual(msn["execution_mode"], "deterministic_local")

                # Verify exact 2026-10 Revenue & Marketing Bridges + 2026-11 CH1 drift
                report = msn["conflict_report"]
                rb = report["revenue_bridge"]
                mb = report["marketing_bridge"]
                self.assertAlmostEqual(rb["ecom_gmv_wan"], 3200.0, delta=0.01)
                self.assertAlmostEqual(rb["ecom_valid_sales_wan"], 2640.0, delta=0.01)
                self.assertAlmostEqual(rb["fin_net_recognized_revenue_wan"], 2190.0, delta=0.01)
                self.assertAlmostEqual(mb["ecom_direct_ad_spend_wan"], 1000.0, delta=0.01)
                self.assertAlmostEqual(mb["fin_total_accrued_mktg_wan"], 1140.0, delta=0.01)
                self.assertAlmostEqual(mb["ecom_reported_roi"], 3.20, delta=0.01)
                self.assertAlmostEqual(mb["fin_net_roi"], 1.92, delta=0.01)
                self.assertAlmostEqual(report["totals_cm2"]["cm2_wan"], 95.0, delta=0.01)
                self.assertAlmostEqual(report["november_drift_preview"]["return_rate_pct"], 49.50, delta=0.01)

                adjudications = msn["adjudications"]
                self.assertEqual(len(adjudications), 2)
                t1, t2 = adjudications[0], adjudications[1]

                # 7. Dual-BU Adjudication & CAS enforcement
                # Finance-only sign-off on Ticket 1 MUST stay waiting_for_human (NOT completed!)
                s1_fin = client.post(
                    f"/api/workspaces/{ws_id}/adjudications/{t1['ticket_id']}/sign",
                    json={
                        "actor_bu": "fin_bu",
                        "decision": "approve",
                        "version": t1["version"],
                        "payload_sha256": t1["payload_sha256"],
                        "note": "Finance GL reconciliation verified.",
                    },
                )
                self.assertEqual(s1_fin.status_code, 200)
                s1_fin_body = s1_fin.json()
                self.assertEqual(s1_fin_body["adjudication"]["status"], "partially_signed")
                self.assertEqual(s1_fin_body["mission_status"], "waiting_for_human")
                self.assertIsNone(s1_fin_body["published_contract"])

                # Identical replay is idempotent
                s1_fin_replay = client.post(
                    f"/api/workspaces/{ws_id}/adjudications/{t1['ticket_id']}/sign",
                    json={
                        "actor_bu": "fin_bu",
                        "decision": "approve",
                        "version": t1["version"],
                        "payload_sha256": t1["payload_sha256"],
                        "note": "Finance GL reconciliation verified.",
                    },
                )
                self.assertEqual(s1_fin_replay.status_code, 200)
                self.assertTrue(s1_fin_replay.json()["idempotent_replay"])

                # Mismatched payload_sha256 MUST fail closed with 409!
                bad_hash = client.post(
                    f"/api/workspaces/{ws_id}/adjudications/{t1['ticket_id']}/sign",
                    json={
                        "actor_bu": "ecom_bu",
                        "decision": "approve",
                        "version": t1["version"],
                        "payload_sha256": "f" * 64,
                    },
                )
                self.assertEqual(bad_hash.status_code, 409)
                self.assertEqual(bad_hash.json()["code"], "adjudication_hash_mismatch")

                # Stale version MUST fail closed with 409!
                bad_ver = client.post(
                    f"/api/workspaces/{ws_id}/adjudications/{t1['ticket_id']}/sign",
                    json={
                        "actor_bu": "ecom_bu",
                        "decision": "approve",
                        "version": t1["version"] + 5,
                        "payload_sha256": t1["payload_sha256"],
                    },
                )
                self.assertEqual(bad_ver.status_code, 409)
                self.assertEqual(bad_ver.json()["code"], "adjudication_version_conflict")

                # E-commerce second sign-off on Ticket 1 publishes Contract #1 v1.0.0
                s1_ecom = client.post(
                    f"/api/workspaces/{ws_id}/adjudications/{t1['ticket_id']}/sign",
                    json={
                        "actor_bu": "ecom_bu",
                        "decision": "approve",
                        "version": t1["version"],
                        "payload_sha256": t1["payload_sha256"],
                        "note": "E-commerce agrees on T+21 return bridge.",
                    },
                )
                self.assertEqual(s1_ecom.status_code, 200)
                self.assertEqual(s1_ecom.json()["adjudication"]["status"], "approved")
                self.assertIsNotNone(s1_ecom.json()["published_contract"])
                self.assertEqual(s1_ecom.json()["published_contract"]["version"], "1.0.0")
                # Mission still waiting_for_human until Ticket 2 is also Dual-BU signed!
                self.assertEqual(s1_ecom.json()["mission_status"], "waiting_for_human")

                # Ticket 2: Finance signs -> still waiting_for_human
                s2_fin = client.post(
                    f"/api/workspaces/{ws_id}/adjudications/{t2['ticket_id']}/sign",
                    json={
                        "actor_bu": "fin_bu",
                        "decision": "approve",
                        "version": t2["version"],
                        "payload_sha256": t2["payload_sha256"],
                    },
                )
                self.assertEqual(s2_fin.status_code, 200)
                self.assertEqual(s2_fin.json()["mission_status"], "waiting_for_human")

                # Ticket 2: E-commerce signs -> publishes Contract #2 AND atomically completes Mission!
                s2_ecom = client.post(
                    f"/api/workspaces/{ws_id}/adjudications/{t2['ticket_id']}/sign",
                    json={
                        "actor_bu": "ecom_bu",
                        "decision": "approve",
                        "version": t2["version"],
                        "payload_sha256": t2["payload_sha256"],
                    },
                )
                self.assertEqual(s2_ecom.status_code, 200)
                self.assertEqual(s2_ecom.json()["adjudication"]["status"], "approved")
                self.assertIsNotNone(s2_ecom.json()["published_contract"])
                self.assertEqual(s2_ecom.json()["mission_status"], "completed")

                # Confirm persisted Mission & Contracts readback
                msn_final = client.get(f"/api/workspaces/{ws_id}/missions/{mission_id}").json()
                self.assertEqual(msn_final["status"], "completed")
                self.assertIsNotNone(msn_final["completed_at"])
                self.assertEqual(len(msn_final["published_contract_ids"]), 2)

                contracts = client.get(f"/api/workspaces/{ws_id}/contracts").json()["contracts"]
                self.assertEqual(len(contracts), 2)
                for ctr in contracts:
                    self.assertEqual(ctr["version"], "1.0.0")
                    self.assertEqual(len(ctr["approval_receipts"]), 2)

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

                audits = client.get(f"/api/workspaces/{ws_id}/audit-receipts").json()
                self.assertGreaterEqual(audits["denied_count"], 5)

                # 9. SSE stream replay (?once=true) contains lifecycle & redteam events
                sse_res = client.get(f"/api/workspaces/{ws_id}/events?once=true")
                self.assertEqual(sse_res.status_code, 200)
                self.assertIn("text/event-stream", sse_res.headers["content-type"])
                sse_text = sse_res.text
                for expected_evt in (
                    "workspace_created",
                    "dataset_seeded",
                    "silver_views_compiled",
                    "de_bridge_reconciled",
                    "contract_published",
                    "mission_completed",
                    "redteam_probe_blocked",
                ):
                    self.assertIn(f"event: {expected_evt}", sse_text)

    def test_02_cli_doctor_and_non_loopback_host_rejected(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cantir_cli_") as td:
            rc_doc = cli_main(["doctor", "--data-dir", td, "--json"])
            self.assertEqual(rc_doc, 0)

            rc_bad_host = cli_main(["start", "--host", "0.0.0.0", "--data-dir", td])
            self.assertEqual(rc_bad_host, 2)


if __name__ == "__main__":
    unittest.main()
