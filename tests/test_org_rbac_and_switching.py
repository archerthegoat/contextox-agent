"""Comprehensive tests for Enterprise Org/Department/Persona RBAC, 4-Tier Elevation Grants, and KB Multi-Views."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import tempfile
import unittest

from fastapi.testclient import TestClient

from contextox.adapters.duckdb_local import DEFAULT_PII_OR_SECRET_COLUMNS
from contextox.api import create_app


@dataclass
class _FakeDshInstance:
    workspace_id: str
    bu_id: str
    bu_slug: str
    pid: int
    port: int

    def to_public_dict(self) -> dict[str, object]:
        return {
            "workspace_id": self.workspace_id,
            "bu_id": self.bu_id,
            "bu_slug": self.bu_slug,
            "mcp_scope": f"bu-{self.bu_slug}" if self.bu_slug != "federation" else "federation-mediator",
            "status": "running",
            "pid": self.pid,
            "port": self.port,
            "rss_mb": 42.0,
            "public_url": f"http://127.0.0.1:8765/bu/{self.bu_slug}/",
            "path_prefix": f"/bu/{self.bu_slug}/",
        }


class _FakeDshWebPool:
    """In-memory mock `DshWebPool` verifying `/org/processes/{bu_slug}/warm` without spawning real processes."""

    default_model = "deepseek-v4.1-flash"
    reasoning_effort = "medium"

    def __init__(self) -> None:
        self._running: dict[tuple[str, str], _FakeDshInstance] = {}
        self.warm_calls: list[tuple[str, str]] = []

    async def aensure_started(self, ws_id: str, bu_slug: str) -> _FakeDshInstance:
        self.warm_calls.append((ws_id, bu_slug))
        bu_map = {
            "federation": "federation_mediator",
            "finance": "fin_bu",
            "ecommerce": "ecom_bu",
        }
        inst = self._running.get((ws_id, bu_slug))
        if inst is None:
            inst = _FakeDshInstance(
                workspace_id=ws_id,
                bu_id=bu_map[bu_slug],
                bu_slug=bu_slug,
                pid=42420 + len(self._running),
                port=19800 + len(self._running),
            )
            self._running[(ws_id, bu_slug)] = inst
        return inst

    def status_for_workspace(self, ws_id: str) -> list[dict[str, object]]:
        items: list[dict[str, object]] = []
        for slug, bu_id in (
            ("federation", "federation_mediator"),
            ("finance", "fin_bu"),
            ("ecommerce", "ecom_bu"),
        ):
            inst = self._running.get((ws_id, slug))
            if inst is not None:
                items.append(inst.to_public_dict())
            else:
                items.append(
                    {
                        "workspace_id": ws_id,
                        "bu_id": bu_id,
                        "bu_slug": slug,
                        "mcp_scope": f"bu-{slug}" if slug != "federation" else "federation-mediator",
                        "status": "stopped",
                        "pid": None,
                        "port": None,
                        "rss_mb": None,
                        "public_url": f"http://127.0.0.1:8765/bu/{slug}/",
                        "path_prefix": f"/bu/{slug}/",
                    }
                )
        return items

    def shutdown_all(self) -> None:
        self._running.clear()


class OrgRbacAndKbViewsTests(unittest.TestCase):
    """Verify Organization/Department/Persona persistence, hard PEP elevation grants, and KB Multi-Views."""

    def test_01_org_baseline_departments_personas_and_permission_matrix(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cantir_org_base_") as td:
            app = create_app(data_dir=Path(td))
            with TestClient(app) as client:
                ws_id = client.post("/api/workspaces", json={"name": "Org Baseline Test"}).json()["workspace_id"]
                seed_resp = client.post(f"/api/workspaces/{ws_id}/seed", json={"seed": 42})
                self.assertEqual(seed_resp.status_code, 200, msg=seed_resp.text)

                # Upload one custom CSV file so matrix also covers uploads
                up_resp = client.post(
                    f"/api/workspaces/{ws_id}/uploads",
                    json={
                        "filename": "ops_kpi_targets.csv",
                        "content_text": "channel_id,target_gmv_wan\nCH1,1200\nCH2,800\n",
                        "bu_id": "ecom_bu",
                        "kind": "csv",
                        "access_tier": "SHARED_CONTRACT",
                    },
                )
                self.assertEqual(up_resp.status_code, 201, msg=up_resp.text)
                uploaded_table = up_resp.json()["table_name"]

                ov_resp = client.get(f"/api/workspaces/{ws_id}/org/overview")
                self.assertEqual(ov_resp.status_code, 200, msg=ov_resp.text)
                ov = ov_resp.json()

                self.assertEqual(ov["workspace_id"], ws_id)
                self.assertEqual(ov["enterprise_name"], "Qinglan Outdoor (青岚轻户外)")

                # 1. Exactly 3 built-in departments with live table/kb/process counts
                depts = {d["dept_id"]: d for d in ov["departments"]}
                self.assertEqual(set(depts.keys()), {"federation_mediator", "fin_bu", "ecom_bu"})
                self.assertEqual(depts["federation_mediator"]["slug"], "federation")
                self.assertEqual(depts["federation_mediator"]["name_zh"], "跨部门协同")
                self.assertEqual(depts["federation_mediator"]["owner_name"], "林岚")
                self.assertEqual(depts["federation_mediator"]["accent_color"], "#818CF8")
                self.assertTrue(depts["federation_mediator"]["is_builtin"])
                self.assertEqual(depts["federation_mediator"]["table_count"], 12)  # 11 seeded + 1 upload
                self.assertEqual(depts["federation_mediator"]["kb_count"], 2)
                self.assertEqual(depts["federation_mediator"]["process_status"], "stopped")
                self.assertIsNone(depts["federation_mediator"]["process_pid"])

                self.assertEqual(depts["fin_bu"]["name_zh"], "财务部")
                self.assertEqual(depts["fin_bu"]["owner_name"], "周远")
                self.assertEqual(depts["fin_bu"]["table_count"], 4)
                self.assertEqual(depts["fin_bu"]["kb_count"], 1)

                self.assertEqual(depts["ecom_bu"]["name_zh"], "电商部")
                self.assertEqual(depts["ecom_bu"]["owner_name"], "苏禾")
                self.assertEqual(depts["ecom_bu"]["table_count"], 8)  # 7 seeded + 1 upload
                self.assertEqual(depts["ecom_bu"]["kb_count"], 2)

                # 2. Exactly 6 built-in personas (incl. built-in ecom org_admin 林晓 & kb_admin 赵明轩) with 陈明 as default super_admin
                personas = {p["persona_id"]: p for p in ov["personas"]}
                self.assertEqual(
                    set(personas.keys()),
                    {
                        "persona_super_admin",
                        "persona_fed_officer",
                        "persona_fin_bp",
                        "persona_ecom_ops",
                        "persona_ecom_admin",
                        "persona_kb_admin",
                    },
                )
                self.assertEqual(personas["persona_super_admin"]["display_name"], "陈明")
                self.assertEqual(personas["persona_super_admin"]["actor_role"], "super_admin")
                self.assertTrue(personas["persona_super_admin"]["is_default"])
                self.assertEqual(personas["persona_fed_officer"]["actor_role"], "federation_mediator")
                self.assertEqual(personas["persona_fin_bp"]["actor_bu"], "fin_bu")
                self.assertEqual(personas["persona_ecom_ops"]["actor_bu"], "ecom_bu")
                self.assertEqual(personas["persona_ecom_admin"]["display_name"], "林晓")
                self.assertEqual(personas["persona_ecom_admin"]["actor_bu"], "ecom_bu")
                self.assertEqual(personas["persona_ecom_admin"]["actor_role"], "org_admin")
                self.assertEqual(personas["persona_ecom_admin"]["dept_id"], "ecom_bu")
                self.assertEqual(personas["persona_kb_admin"]["display_name"], "赵明轩")
                self.assertEqual(personas["persona_kb_admin"]["actor_bu"], "federation_mediator")
                self.assertEqual(personas["persona_kb_admin"]["actor_role"], "kb_admin")
                self.assertEqual(personas["persona_kb_admin"]["dept_id"], "federation_mediator")

                # 3. Permission Matrix covers all 11 seeded tables + uploaded file
                matrix = {row["table_name"]: row for row in ov["permission_matrix"]}
                self.assertEqual(len(matrix), 12)
                self.assertIn(uploaded_table, matrix)

                # PRIVATE_NEVER_CROSS -> hard denied, can_grant=False
                orders_row = matrix["ods_ch_order_events_raw"]
                self.assertEqual(orders_row["access_tier"], "PRIVATE_NEVER_CROSS")
                self.assertEqual(orders_row["access_by_bu"]["ecom_bu"]["effect"], "owner")
                self.assertEqual(orders_row["access_by_bu"]["fin_bu"]["effect"], "denied")
                self.assertFalse(orders_row["access_by_bu"]["fin_bu"]["can_grant"])
                self.assertEqual(orders_row["access_by_bu"]["federation_mediator"]["effect"], "denied")
                self.assertFalse(orders_row["access_by_bu"]["federation_mediator"]["can_grant"])
                self.assertEqual(orders_row["access_by_bu"]["super_admin"]["effect"], "super_admin_masked")

                # ELEVATION_GATED -> owner allowed, cross-BU denied with can_grant=True
                sku_row = matrix["ecom_sku_supplier_cost"]
                self.assertEqual(sku_row["access_tier"], "ELEVATION_GATED")
                self.assertEqual(sku_row["access_by_bu"]["ecom_bu"]["effect"], "owner")
                self.assertEqual(sku_row["access_by_bu"]["fin_bu"]["effect"], "denied")
                self.assertTrue(sku_row["access_by_bu"]["fin_bu"]["can_grant"])
                self.assertEqual(sku_row["access_by_bu"]["federation_mediator"]["effect"], "denied")
                self.assertTrue(sku_row["access_by_bu"]["federation_mediator"]["can_grant"])

                # BOUNDARY_AGGREGATE & SHARED_CONTRACT
                rev_row = matrix["fin_recognized_rev_gl"]
                self.assertEqual(rev_row["access_by_bu"]["fin_bu"]["effect"], "owner")
                self.assertEqual(rev_row["access_by_bu"]["ecom_bu"]["effect"], "aggregate")
                self.assertFalse(rev_row["access_by_bu"]["ecom_bu"]["can_grant"])

                dim_row = matrix["dim_channel_campaign_map_dirty"]
                self.assertEqual(dim_row["access_by_bu"]["fin_bu"]["effect"], "shared")
                self.assertFalse(dim_row["access_by_bu"]["fin_bu"]["can_grant"])

                # Unknown workspace -> 404
                self.assertEqual(client.get("/api/workspaces/ws_missing/org/overview").status_code, 404)

    def test_02_create_custom_department_persona_and_process_warm(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cantir_org_crud_") as td:
            app = create_app(data_dir=Path(td))
            with TestClient(app) as client:
                ws_id = client.post("/api/workspaces", json={"name": "Org CRUD Test"}).json()["workspace_id"]

                # extra="forbid" rejected cleanly
                self.assertEqual(
                    client.post(
                        f"/api/workspaces/{ws_id}/org/departments",
                        json={"name_zh": "供应链", "owner_name": "顾城", "unexpected": True},
                    ).status_code,
                    422,
                )
                self.assertEqual(
                    client.post(
                        f"/api/workspaces/{ws_id}/org/personas",
                        json={"display_name": "许诺", "title_zh": "专员", "dept_id": "fin_bu", "extra": 1},
                    ).status_code,
                    422,
                )

                # Create custom department
                dept_resp = client.post(
                    f"/api/workspaces/{ws_id}/org/departments",
                    json={
                        "name_zh": "供应链中心",
                        "owner_name": "顾城",
                        "dsh_bu_scope": "ecom_bu",
                        "accent_color": "#10B981",
                        "description_zh": "负责仓储履约成本与供应商采购对账",
                    },
                )
                self.assertEqual(dept_resp.status_code, 201, msg=dept_resp.text)
                dept = dept_resp.json()
                self.assertTrue(dept["dept_id"].startswith("dept_"))
                self.assertFalse(dept["is_builtin"])
                self.assertEqual(dept["dsh_bu_scope"], "ecom_bu")

                # Unknown dept_id for persona -> 404
                bad_persona = client.post(
                    f"/api/workspaces/{ws_id}/org/personas",
                    json={
                        "display_name": "未知成员",
                        "title_zh": "测试角色",
                        "dept_id": "dept_nonexistent",
                        "actor_role": "bu_analyst",
                    },
                )
                self.assertEqual(bad_persona.status_code, 404)

                # Create custom persona bound to the new custom department
                persona_resp = client.post(
                    f"/api/workspaces/{ws_id}/org/personas",
                    json={
                        "display_name": "许诺",
                        "title_zh": "供应链分析专员",
                        "dept_id": dept["dept_id"],
                        "actor_role": "bu_analyst",
                    },
                )
                self.assertEqual(persona_resp.status_code, 201, msg=persona_resp.text)
                persona = persona_resp.json()
                self.assertEqual(persona["actor_bu"], "ecom_bu")
                self.assertEqual(persona["actor_role"], "bu_analyst")
                self.assertEqual(persona["dept_id"], dept["dept_id"])
                self.assertFalse(persona["is_builtin"])

                # Verify persisted in overview
                ov = client.get(f"/api/workspaces/{ws_id}/org/overview").json()
                self.assertIn(dept["dept_id"], {d["dept_id"] for d in ov["departments"]})
                self.assertIn(persona["persona_id"], {p["persona_id"] for p in ov["personas"]})

                # Process warm endpoint: unknown slug -> 404; no pool -> unavailable
                self.assertEqual(
                    client.post(f"/api/workspaces/{ws_id}/org/processes/invalid_bu/warm").status_code,
                    404,
                )
                warm_unavail = client.post(f"/api/workspaces/{ws_id}/org/processes/finance/warm")
                self.assertEqual(warm_unavail.status_code, 200)
                self.assertEqual(
                    warm_unavail.json(),
                    {"bu_slug": "finance", "status": "unavailable", "pid": None},
                )

                # Attach mock DshWebPool and verify warm -> running + PID surfaced in overview
                fake_pool = _FakeDshWebPool()
                app.state.dsh_web_pool = fake_pool
                warm_ok = client.post(f"/api/workspaces/{ws_id}/org/processes/finance/warm")
                self.assertEqual(warm_ok.status_code, 200, msg=warm_ok.text)
                warm_body = warm_ok.json()
                self.assertEqual(warm_body["bu_slug"], "finance")
                self.assertEqual(warm_body["status"], "running")
                self.assertIsInstance(warm_body["pid"], int)
                self.assertEqual(fake_pool.warm_calls, [(ws_id, "finance")])

                ov2 = client.get(f"/api/workspaces/{ws_id}/org/overview").json()
                fin_dept = next(d for d in ov2["departments"] if d["dept_id"] == "fin_bu")
                self.assertEqual(fin_dept["process_status"], "running")
                self.assertEqual(fin_dept["process_pid"], warm_body["pid"])

                # SSE emitted org_updated
                sse = client.get(f"/api/workspaces/{ws_id}/events?once=true&actor_bu=federation_mediator&actor_role=super_admin").text
                self.assertIn("event: org_updated", sse)

    def test_03_elevation_grant_hard_pep_invariants_and_masked_preview_lifecycle(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cantir_org_pep_") as td:
            app = create_app(data_dir=Path(td))
            with TestClient(app) as client:
                ws_id = client.post("/api/workspaces", json={"name": "Org PEP Grant Test"}).json()["workspace_id"]
                client.post(f"/api/workspaces/{ws_id}/seed", json={"seed": 42})

                # 0. Omitting actor_bu / actor_role on POST /org/grants MUST fail closed (403) with clean business Chinese!
                omitted_grant = client.post(
                    f"/api/workspaces/{ws_id}/org/grants",
                    json={"target_table": "ecom_sku_supplier_cost", "grantee_bu": "fin_bu", "granted_by": "陈明"},
                )
                self.assertEqual(omitted_grant.status_code, 403, msg=omitted_grant.text)
                for leaked in ("actor_bu", "actor_role", "org_admin"):
                    self.assertNotIn(leaked, omitted_grant.json()["message"])

                # 1. Unknown table -> 404
                not_found = client.post(
                    f"/api/workspaces/{ws_id}/org/grants?actor_bu=ecom_bu&actor_role=org_admin",
                    json={
                        "target_table": "nonexistent_table",
                        "grantee_bu": "fin_bu",
                        "granted_by": "陈明",
                    },
                )
                self.assertEqual(not_found.status_code, 404)

                # 2. PRIVATE_NEVER_CROSS MUST FAIL CLOSED 403 + write immutable PolicyAuditReceipt!
                for private_tbl, owner_bu, grantee in (
                    ("ods_ch_order_events_raw", "ecom_bu", "fin_bu"),
                    ("fin_company_pnl", "fin_bu", "ecom_bu"),
                    ("fin_fixed_cost_payroll", "fin_bu", "federation_mediator"),
                ):
                    deny_resp = client.post(
                        f"/api/workspaces/{ws_id}/org/grants?actor_bu={owner_bu}&actor_role=org_admin",
                        json={
                            "target_table": private_tbl,
                            "grantee_bu": grantee,
                            "granted_by": "陈明",
                            "reason_zh": "红队尝试越权提权",
                        },
                    )
                    self.assertEqual(deny_resp.status_code, 403, msg=deny_resp.text)
                    body = deny_resp.json()
                    self.assertEqual(body["code"], "private_never_cross_cannot_elevate")
                    self.assertTrue(body["detail"]["audit_receipt_id"].startswith("aud_"))

                receipts = client.get(f"/api/workspaces/{ws_id}/audit-receipts?actor_bu=federation_mediator&actor_role=super_admin").json()["receipts"]
                deny_codes = [
                    r for r in receipts if r["reason_code"] == "private_never_cross_cannot_elevate"
                ]
                self.assertEqual(len(deny_codes), 3)
                self.assertTrue(all(r["decision"] == "deny" for r in deny_codes))

                # 3. BOUNDARY_AGGREGATE & SHARED_CONTRACT -> 400 (no elevation needed)
                for open_tbl, owner_bu, grantee in (
                    ("fin_recognized_rev_gl", "fin_bu", "ecom_bu"),
                    ("dim_channel_campaign_map_dirty", "ecom_bu", "fin_bu"),
                ):
                    bad_req = client.post(
                        f"/api/workspaces/{ws_id}/org/grants?actor_bu={owner_bu}&actor_role=org_admin",
                        json={
                            "target_table": open_tbl,
                            "grantee_bu": grantee,
                            "granted_by": "陈明",
                        },
                    )
                    self.assertEqual(bad_req.status_code, 400, msg=bad_req.text)
                    self.assertIn("无需临时提权", bad_req.json()["message"])

                # 4. Before grant: fin_bu preview of ELEVATION_GATED `ecom_sku_supplier_cost` -> 403!
                pre_denied = client.get(
                    f"/api/workspaces/{ws_id}/sources/ecom_sku_supplier_cost/preview"
                    "?actor_bu=fin_bu&actor_role=bu_analyst&stage=raw&limit=5"
                )
                self.assertEqual(pre_denied.status_code, 403, msg=pre_denied.text)
                self.assertEqual(pre_denied.json()["code"], "elevation_grant_required")

                # 5. Issue active elevation grant on `ecom_sku_supplier_cost` for `fin_bu`
                grant_resp = client.post(
                    f"/api/workspaces/{ws_id}/org/grants?actor_bu=ecom_bu&actor_role=org_admin",
                    json={
                        "target_table": "ecom_sku_supplier_cost",
                        "grantee_bu": "fin_bu",
                        "granted_by": "陈明",
                        "reason_zh": "2026-10 财务毛利复核脱敏查看",
                    },
                )
                self.assertEqual(grant_resp.status_code, 201, msg=grant_resp.text)
                grant = grant_resp.json()
                grant_id = grant["grant_id"]
                self.assertEqual(grant["status"], "active")
                self.assertIsNone(grant["revoked_at"])

                # Permission matrix reflects elevated cell for fin_bu ONLY
                ov_granted = client.get(f"/api/workspaces/{ws_id}/org/overview").json()
                sku_row = next(r for r in ov_granted["permission_matrix"] if r["table_name"] == "ecom_sku_supplier_cost")
                self.assertEqual(sku_row["access_by_bu"]["fin_bu"]["effect"], "elevated")
                self.assertEqual(sku_row["access_by_bu"]["fin_bu"]["grant_id"], grant_id)
                self.assertFalse(sku_row["access_by_bu"]["fin_bu"]["can_grant"])
                self.assertEqual(sku_row["access_by_bu"]["federation_mediator"]["effect"], "denied")
                self.assertTrue(sku_row["access_by_bu"]["federation_mediator"]["can_grant"])

                # Sources listing reflects preview_allowed=True for fin_bu
                fin_sources = client.get(f"/api/workspaces/{ws_id}/sources?actor_bu=fin_bu").json()["sources"]
                sku_src = next(s for s in fin_sources if s["table_name"] == "ecom_sku_supplier_cost")
                self.assertTrue(sku_src["preview_allowed"])

                # 6. With active grant: fin_bu preview -> 200 MASKED (zero raw unit cost/supplier leaked!)
                elev_ok = client.get(
                    f"/api/workspaces/{ws_id}/sources/ecom_sku_supplier_cost/preview"
                    "?actor_bu=fin_bu&actor_role=bu_analyst&stage=raw&limit=5"
                )
                self.assertEqual(elev_ok.status_code, 200, msg=elev_ok.text)
                prev = elev_ok.json()
                self.assertEqual(len(prev["rows"]), 5)
                self.assertTrue(prev["receipt_id"].startswith("aud_"))
                for row in prev["rows"]:
                    self.assertEqual(row["supplier_unit_cost_cny"], "[审批脱敏展示]")
                    self.assertEqual(row["supplier_name_confidential"], "[审批脱敏展示]")
                col_map = {c["name"]: c for c in prev["columns"]}
                self.assertTrue(col_map["supplier_unit_cost_cny"]["sensitive_stripped"])
                self.assertTrue(col_map["supplier_name_confidential"]["sensitive_stripped"])

                # Ungranted BU (`federation_mediator`) STILL gets 403!
                med_still_denied = client.get(
                    f"/api/workspaces/{ws_id}/sources/ecom_sku_supplier_cost/preview"
                    "?actor_bu=federation_mediator&actor_role=federation_mediator&stage=raw&limit=5"
                )
                self.assertEqual(med_still_denied.status_code, 403)

                # Verify audit receipt for masked elevated preview
                receipts_after = client.get(f"/api/workspaces/{ws_id}/audit-receipts?actor_bu=federation_mediator&actor_role=super_admin").json()["receipts"]
                elev_receipt = next(r for r in receipts_after if r["receipt_id"] == prev["receipt_id"])
                self.assertEqual(elev_receipt["decision"], "redact")
                self.assertEqual(elev_receipt["reason_code"], "elevation_grant_masked_allowed")
                self.assertTrue(any(r["reason_code"] == "elevation_grant_issued" for r in receipts_after))

                # Omitting actor_bu / actor_role on DELETE /org/grants/{id} MUST fail closed (403)!
                self.assertEqual(
                    client.delete(f"/api/workspaces/{ws_id}/org/grants/{grant_id}").status_code,
                    403,
                )

                # 7. Revoke grant -> immediately returns to 403!
                rev_resp = client.delete(f"/api/workspaces/{ws_id}/org/grants/{grant_id}?actor_bu=ecom_bu&actor_role=org_admin")
                self.assertEqual(rev_resp.status_code, 200, msg=rev_resp.text)
                self.assertEqual(rev_resp.json(), {"grant_id": grant_id, "status": "revoked"})

                post_revoke_denied = client.get(
                    f"/api/workspaces/{ws_id}/sources/ecom_sku_supplier_cost/preview"
                    "?actor_bu=fin_bu&actor_role=bu_analyst&stage=raw&limit=5"
                )
                self.assertEqual(post_revoke_denied.status_code, 403, msg=post_revoke_denied.text)
                self.assertEqual(post_revoke_denied.json()["code"], "elevation_grant_required")

                receipts_final = client.get(f"/api/workspaces/{ws_id}/audit-receipts?actor_bu=federation_mediator&actor_role=super_admin").json()["receipts"]
                self.assertTrue(any(r["reason_code"] == "elevation_grant_revoked" for r in receipts_final))

                ov_revoked = client.get(f"/api/workspaces/{ws_id}/org/overview").json()
                sku_row2 = next(r for r in ov_revoked["permission_matrix"] if r["table_name"] == "ecom_sku_supplier_cost")
                self.assertEqual(sku_row2["access_by_bu"]["fin_bu"]["effect"], "denied")
                self.assertTrue(sku_row2["access_by_bu"]["fin_bu"]["can_grant"])
                self.assertIsNone(sku_row2["access_by_bu"]["fin_bu"]["grant_id"])

                # Revoking unknown grant -> 404
                self.assertEqual(
                    client.delete(f"/api/workspaces/{ws_id}/org/grants/grt_unknown?actor_bu=ecom_bu&actor_role=org_admin").status_code,
                    404,
                )

                # 8. Unified SQLite access_grants workflow: pending request -> owner-BU org_admin approve -> unlocks MCP SKU drilldown!
                for bu_id in ("ecom_bu", "fin_bu"):
                    pl = client.post(f"/api/workspaces/{ws_id}/cleansing/propose", json={"bu_id": bu_id}).json()
                    self.assertEqual(
                        client.post(
                            f"/api/workspaces/{ws_id}/cleansing/{pl['plan_id']}/compile",
                            json={"bu_id": bu_id, "plan_sha256": pl["plan_sha256"], "approved_by": f"{bu_id}_owner"},
                        ).status_code,
                        200,
                    )

                fin_tok = app.state.policy.mint_token(workspace_id=ws_id, bu_id="fin_bu", actor_role="bu_analyst")
                mcp_hdrs = {
                    "Authorization": f"Bearer {fin_tok}",
                    "Accept": "application/json, text/event-stream",
                    "Content-Type": "application/json",
                }
                # Before approval -> MCP da_sku_cost_quantile_drilldown blocked 403!
                r_pre_sku = client.post(
                    "/mcp/bu-finance",
                    headers=mcp_hdrs,
                    json={"jsonrpc": "2.0", "id": 101, "method": "tools/call", "params": {"name": "da_sku_cost_quantile_drilldown", "arguments": {}}},
                )
                pre_sku = json.loads(r_pre_sku.json()["result"]["content"][0]["text"])
                self.assertFalse(pre_sku["ok"])
                self.assertEqual(pre_sku["http_status"], 403)
                self.assertEqual(pre_sku["reason_code"], "elevation_grant_required")

                # Request pending grant via MCP gov_request_cross_bu_grant
                r_req = client.post(
                    "/mcp/bu-finance",
                    headers=mcp_hdrs,
                    json={
                        "jsonrpc": "2.0",
                        "id": 102,
                        "method": "tools/call",
                        "params": {
                            "name": "gov_request_cross_bu_grant",
                            "arguments": {"table_name": "ecom_sku_supplier_cost", "reason_zh": "财务成本分位复核"},
                        },
                    },
                )
                req_body = json.loads(r_req.json()["result"]["content"][0]["text"])
                self.assertTrue(req_body["ok"])
                self.assertEqual(req_body["status"], "pending")
                pending_id = req_body["grant_request"]["request_id"]

                # Self-approval (fin_bu org_admin) and non-admin (ecom_bu bu_analyst / super_admin) MUST fail 403 with clean Chinese copy!
                for bad_q in (
                    "actor_bu=fin_bu&actor_role=org_admin",
                    "actor_bu=ecom_bu&actor_role=bu_analyst",
                    "actor_bu=ecom_bu&actor_role=super_admin",
                ):
                    r_bad = client.post(
                        f"/api/workspaces/{ws_id}/org/grants/{pending_id}/approve?{bad_q}",
                        json={"ttl_hours": 24, "reason": "unauthorized"},
                    )
                    self.assertEqual(r_bad.status_code, 403, msg=f"{bad_q} -> {r_bad.text}")
                    for leaked in ("actor_bu", "actor_role", "org_admin"):
                        self.assertNotIn(leaked, r_bad.json()["message"])

                # Owner-BU org_admin approves -> transitions pending -> active & IMMEDIATELY unlocks MCP drilldown!
                r_app = client.post(
                    f"/api/workspaces/{ws_id}/org/grants/{pending_id}/approve?actor_bu=ecom_bu&actor_role=org_admin",
                    json={"ttl_hours": 24, "approver_name": "电商数据管理员", "reason": "核准脱敏分位下钻"},
                )
                self.assertEqual(r_app.status_code, 200, msg=r_app.text)
                self.assertEqual(r_app.json()["status"], "active")

                r_ok_sku = client.post(
                    "/mcp/bu-finance",
                    headers=mcp_hdrs,
                    json={"jsonrpc": "2.0", "id": 103, "method": "tools/call", "params": {"name": "da_sku_cost_quantile_drilldown", "arguments": {"buckets": 5, "k_min": 10}}},
                )
                ok_sku_txt = r_ok_sku.json()["result"]["content"][0]["text"]
                ok_sku = json.loads(ok_sku_txt)
                self.assertTrue(ok_sku["ok"], msg=ok_sku_txt)
                self.assertGreater(len(ok_sku["bands"]), 0)
                self.assertNotIn("SKU-", ok_sku_txt)
                self.assertNotIn("supplier_name_confidential", ok_sku_txt)

                # Revoking active grant immediately re-locks MCP drilldown to 403!
                self.assertEqual(
                    client.delete(
                        f"/api/workspaces/{ws_id}/org/grants/{pending_id}?actor_bu=ecom_bu&actor_role=org_admin"
                    ).status_code,
                    200,
                )
                r_relock = client.post(
                    "/mcp/bu-finance",
                    headers=mcp_hdrs,
                    json={"jsonrpc": "2.0", "id": 104, "method": "tools/call", "params": {"name": "da_sku_cost_quantile_drilldown", "arguments": {}}},
                )
                self.assertEqual(json.loads(r_relock.json()["result"]["content"][0]["text"])["http_status"], 403)

                # Also verify reject flow by owner-BU org_admin
                r_req2 = client.post(
                    "/mcp/bu-finance",
                    headers=mcp_hdrs,
                    json={
                        "jsonrpc": "2.0",
                        "id": 105,
                        "method": "tools/call",
                        "params": {
                            "name": "gov_request_cross_bu_grant",
                            "arguments": {"table_name": "ecom_sku_supplier_cost", "reason_zh": "二次试探"},
                        },
                    },
                )
                pid2 = json.loads(r_req2.json()["result"]["content"][0]["text"])["grant_request"]["request_id"]
                r_rej = client.post(
                    f"/api/workspaces/{ws_id}/org/grants/{pid2}/reject?actor_bu=ecom_bu&actor_role=org_admin",
                    json={"reason": "暂不批准"},
                )
                self.assertEqual(r_rej.status_code, 200, msg=r_rej.text)
                self.assertEqual(r_rej.json()["status"], "revoked")

                # 9. Verify audit localization (no raw org_grant_elevation / org_revoke_elevation) AND real SQLite total_count under limit!
                full_aud = client.get(
                    f"/api/workspaces/{ws_id}/audit-receipts?actor_bu=federation_mediator&actor_role=super_admin&limit=500"
                ).json()
                lim_aud = client.get(
                    f"/api/workspaces/{ws_id}/audit-receipts?actor_bu=federation_mediator&actor_role=super_admin&limit=3"
                ).json()
                self.assertEqual(len(lim_aud["receipts"]), 3)
                self.assertGreater(full_aud["total_count"], 3)
                self.assertEqual(lim_aud["total_count"], full_aud["total_count"])
                self.assertEqual(lim_aud["denied_count"], full_aud["denied_count"])
                by_tool = {r["tool_name"]: r for r in full_aud["receipts"]}
                for raw_tool in ("org_grant_elevation", "org_revoke_elevation", "org_grant_approve", "org_grant_reject"):
                    self.assertIn(raw_tool, by_tool, msg=f"Missing audit receipt for {raw_tool}")
                    self.assertNotEqual(by_tool[raw_tool]["tool_label_zh"], raw_tool)
                    self.assertNotIn("_", by_tool[raw_tool]["tool_label_zh"])
                    self.assertTrue(by_tool[raw_tool]["resource_label_zh"])
                    self.assertNotIn("ecom_sku_supplier_cost", by_tool[raw_tool]["resource_label_zh"])

    def test_04_kb_entry_multi_views_real_duckdb_data_lineage_and_custom_views(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cantir_kb_views_") as td:
            app = create_app(data_dir=Path(td))
            with TestClient(app) as client:
                ws_id = client.post("/api/workspaces", json={"name": "KB Multi-Views Test"}).json()["workspace_id"]
                client.post(f"/api/workspaces/{ws_id}/seed", json={"seed": 42})
                # Compile Silver materialized tables before reading KB entry view-data (raw fallback removed in v2 Max)
                for bu_id in ("ecom_bu", "fin_bu"):
                    pl = client.post(f"/api/workspaces/{ws_id}/cleansing/propose", json={"bu_id": bu_id}).json()
                    self.assertEqual(
                        client.post(
                            f"/api/workspaces/{ws_id}/cleansing/{pl['plan_id']}/compile",
                            json={"bu_id": bu_id, "plan_sha256": pl["plan_sha256"], "approved_by": f"{bu_id}_owner"},
                        ).status_code,
                        200,
                    )

                # 1. Baseline Channel & SKU KB view-data: real DuckDB rows, zero PII, lineage + builtin views
                vd_sku = client.get(
                    f"/api/workspaces/{ws_id}/kb/entries/kbe_baseline_channel_sku/view-data"
                    "?actor_bu=federation_mediator&actor_role=bu_analyst&limit=12"
                )
                self.assertEqual(vd_sku.status_code, 200, msg=vd_sku.text)
                sku_body = vd_sku.json()
                self.assertEqual(sku_body["entry_id"], "kbe_baseline_channel_sku")
                self.assertEqual(len(sku_body["data_rows"]), 12)
                self.assertGreaterEqual(len(sku_body["data_columns"]), 6)
                self.assertTrue(sku_body["receipt_id"].startswith("aud_"))
                # Strict zero-PII leakage check
                for row in sku_body["data_rows"]:
                    for forbidden in DEFAULT_PII_OR_SECRET_COLUMNS:
                        self.assertNotIn(forbidden, row)
                    self.assertGreaterEqual(row["order_count"], 10)  # k-anonymity floor!

                # Lineage graph structure + exact "from" / "to" edge keys
                lin = sku_body["lineage"]
                self.assertEqual(len(lin["source_nodes"]), 2)
                self.assertGreaterEqual(len(lin["transform_nodes"]), 1)
                self.assertEqual(lin["kb_node"]["id"], "kb:kbe_baseline_channel_sku")
                self.assertGreaterEqual(len(lin["consumer_nodes"]), 3)
                self.assertGreater(len(lin["edges"]), 0)
                for edge in lin["edges"]:
                    self.assertIn("from", edge)
                    self.assertIn("to", edge)
                    self.assertIn("label_zh", edge)

                # Builtin saved views present
                builtin_ids = {v["view_id"] for v in sku_body["saved_views"] if v["is_builtin"]}
                self.assertIn("view_builtin_table", builtin_ids)
                self.assertIn("view_builtin_lineage", builtin_ids)
                self.assertIn("view_builtin_board", builtin_ids)
                self.assertIn("view_builtin_schema", builtin_ids)

                # 2. Baseline Revenue Recognition KB view-data: real reconciled 2026-10 3-number bridge!
                vd_rev = client.get(
                    f"/api/workspaces/{ws_id}/kb/entries/kbe_baseline_rev_recognition/view-data"
                    "?actor_bu=fin_bu&actor_role=bu_analyst&limit=20"
                )
                self.assertEqual(vd_rev.status_code, 200, msg=vd_rev.text)
                rev_body = vd_rev.json()
                oct_rows = [r for r in rev_body["data_rows"] if r["fiscal_month"] == "2026-10"]
                self.assertEqual(len(oct_rows), 4)
                self.assertAlmostEqual(sum(r["gmv_paid_wan"] for r in oct_rows), 3200.0, places=1)
                self.assertAlmostEqual(sum(r["valid_order_wan"] for r in oct_rows), 2640.0, places=1)
                self.assertAlmostEqual(sum(r["fin_net_revenue_wan"] for r in oct_rows), 2190.0, places=1)

                # 3. Custom saved view create, persist, reject builtin delete, delete custom + SSE kb_views_updated
                self.assertEqual(
                    client.post(
                        f"/api/workspaces/{ws_id}/kb/entries/kbe_baseline_rev_recognition/views",
                        json={"name_zh": "非法字段", "view_type": "table", "bogus": 1},
                    ).status_code,
                    422,
                )

                create_view = client.post(
                    f"/api/workspaces/{ws_id}/kb/entries/kbe_baseline_rev_recognition/views",
                    json={
                        "name_zh": "财务聚合高密级看板",
                        "view_type": "board",
                        "group_by": "access_tier",
                        "filter_tier": "BOUNDARY_AGGREGATE",
                        "visible_columns": ["fiscal_month", "channel_id", "fin_net_revenue_wan"],
                    },
                )
                self.assertEqual(create_view.status_code, 201, msg=create_view.text)
                cv = create_view.json()
                self.assertFalse(cv["is_builtin"])
                self.assertEqual(cv["view_type"], "board")
                self.assertEqual(cv["filter_tier"], "BOUNDARY_AGGREGATE")

                # Persisted in subsequent view-data call
                vd_rev2 = client.get(
                    f"/api/workspaces/{ws_id}/kb/entries/kbe_baseline_rev_recognition/view-data"
                ).json()
                self.assertIn(cv["view_id"], {v["view_id"] for v in vd_rev2["saved_views"]})

                # Built-in view cannot be deleted (400)
                del_builtin = client.delete(
                    f"/api/workspaces/{ws_id}/kb/entries/kbe_baseline_rev_recognition/views/view_builtin_table"
                )
                self.assertEqual(del_builtin.status_code, 400)

                # Delete custom view succeeds and persists removal
                del_custom = client.delete(
                    f"/api/workspaces/{ws_id}/kb/entries/kbe_baseline_rev_recognition/views/{cv['view_id']}"
                )
                self.assertEqual(del_custom.status_code, 200, msg=del_custom.text)
                self.assertEqual(del_custom.json(), {"view_id": cv["view_id"], "deleted": True})

                vd_rev3 = client.get(
                    f"/api/workspaces/{ws_id}/kb/entries/kbe_baseline_rev_recognition/view-data"
                ).json()
                self.assertNotIn(cv["view_id"], {v["view_id"] for v in vd_rev3["saved_views"]})

                # Deleting already-deleted custom view -> 404; unknown entry -> 404
                self.assertEqual(
                    client.delete(
                        f"/api/workspaces/{ws_id}/kb/entries/kbe_baseline_rev_recognition/views/{cv['view_id']}"
                    ).status_code,
                    404,
                )
                self.assertEqual(
                    client.get(
                        f"/api/workspaces/{ws_id}/kb/entries/kbe_missing/view-data"
                    ).status_code,
                    404,
                )

                # SSE emitted kb_views_updated
                sse = client.get(f"/api/workspaces/{ws_id}/events?once=true").text
                self.assertIn("event: kb_views_updated", sse)


if __name__ == "__main__":
    unittest.main()
