"""Comprehensive tests for the 6-Step Chinese KB Construction Pipeline, PEP previews, MCP tools, and proxy nav fix."""

from __future__ import annotations

import asyncio
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import zipfile

from fastapi.testclient import TestClient

from contextox.api import create_app
from contextox.proxy import LoopbackReverseProxy
from contextox.runtime import DshWebInstance, DshWebPool


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _http_call(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
) -> tuple[int, dict[str, str], bytes]:
    opener = urllib.request.build_opener(_NoRedirectHandler)
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with opener.open(req, timeout=10) as resp:
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read()
    except urllib.error.HTTPError as err:
        try:
            return err.code, {k.lower(): v for k, v in err.headers.items()}, err.read()
        finally:
            err.close()


def _mcp_headers(token: str) -> dict[str, str]:
    return {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
    }


def _make_minimal_xlsx_bytes() -> bytes:
    """Create a valid minimal OOXML .xlsx archive using Python stdlib only."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "xl/sharedStrings.xml",
            (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="4" uniqueCount="4">'
                "<si><t>channel</t></si>"
                "<si><t>budget_wan</t></si>"
                "<si><t>CH1_Douyin</t></si>"
                "<si><t>CH2_XHS</t></si>"
                "</sst>"
            ),
        )
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                "<sheetData>"
                '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
                '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2"><v>420</v></c></row>'
                '<row r="3"><c r="A3" t="s"><v>3</v></c><c r="B3"><v>280</v></c></row>'
                "</sheetData>"
                "</worksheet>"
            ),
        )
    return buf.getvalue()


class KnowledgeBasePipelineTests(unittest.TestCase):
    """Verify 6-step KB pipeline APIs, PEP previews, uploads, read-only connections, and MCP tools."""

    def test_01_uploads_path_traversal_and_readonly_connections(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cantir_kb_up_") as td:
            data_dir = Path(td)
            app = create_app(data_dir=data_dir)
            with TestClient(app) as client:
                ws_id = client.post("/api/workspaces", json={"name": "KB Upload Test"}).json()["workspace_id"]

                # 1. JSON CSV upload -> profiled, stored under <data_dir>/uploads/<ws_id>/, previewable
                csv_resp = client.post(
                    f"/api/workspaces/{ws_id}/uploads",
                    json={
                        "filename": "channel_budget_2026.csv",
                        "content_text": "channel_id,target_roi,owner\nCH1,2.4,ecom\nCH2,3.1,ecom\n",
                        "bu_id": "ecom_bu",
                        "kind": "csv",
                    },
                )
                self.assertEqual(csv_resp.status_code, 201, msg=csv_resp.text)
                csv_up = csv_resp.json()
                self.assertEqual(csv_up["kind"], "csv")
                self.assertEqual(csv_up["row_count"], 2)
                self.assertEqual(csv_up["column_count"], 3)
                self.assertEqual(csv_up["columns"], ["channel_id", "target_roi", "owner"])
                self.assertTrue((data_dir / csv_up["relative_path"]).is_file())

                # Preview uploaded CSV cleanly
                prev_csv = client.get(
                    f"/api/workspaces/{ws_id}/sources/{csv_up['table_name']}/preview?actor_bu=federation_mediator&stage=raw&limit=5"
                )
                self.assertEqual(prev_csv.status_code, 200, msg=prev_csv.text)
                self.assertEqual(prev_csv.json()["total_rows"], 2)
                self.assertEqual(prev_csv.json()["rows"][0]["channel_id"], "CH1")

                # 2. JSON Markdown policy upload
                md_resp = client.post(
                    f"/api/workspaces/{ws_id}/uploads",
                    json={
                        "filename": "revenue_policy_notes.md",
                        "content_text": "# 收入确认口径\n- 按 ASC 606 净额法确认\n- T+21 退货回溯原订单月\n",
                        "bu_id": "federation_mediator",
                        "kind": "md",
                    },
                )
                self.assertEqual(md_resp.status_code, 201, msg=md_resp.text)
                md_up = md_resp.json()
                self.assertEqual(md_up["row_count"], 3)
                prev_md = client.get(
                    f"/api/workspaces/{ws_id}/sources/{md_up['table_name']}/preview?actor_bu=fin_bu&stage=raw&limit=5"
                )
                self.assertEqual(prev_md.status_code, 200)
                self.assertIn("ASC 606", prev_md.json()["rows"][1]["content"])

                # 3. Multipart XLSX upload parsed via stdlib zipfile/xml
                xlsx_bytes = _make_minimal_xlsx_bytes()
                xlsx_resp = client.post(
                    f"/api/workspaces/{ws_id}/uploads",
                    files={
                        "file": (
                            "budget_q4.xlsx",
                            xlsx_bytes,
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        )
                    },
                    data={"bu_id": "fin_bu", "kind": "auto"},
                )
                self.assertEqual(xlsx_resp.status_code, 201, msg=xlsx_resp.text)
                xlsx_up = xlsx_resp.json()
                self.assertEqual(xlsx_up["kind"], "xlsx")
                self.assertEqual(xlsx_up["row_count"], 2)
                self.assertEqual(xlsx_up["columns"], ["channel", "budget_wan"])

                # 4. Path traversal & unsupported extension rejections (fail closed 400)
                for bad_name in ("../../etc/passwd", "../evil.csv", "dir/sub.csv", ".env", "shell.sh"):
                    bad_r = client.post(
                        f"/api/workspaces/{ws_id}/uploads",
                        json={"filename": bad_name, "content_text": "bad", "bu_id": "ecom_bu"},
                    )
                    self.assertEqual(bad_r.status_code, 400, msg=f"Expected 400 for {bad_name!r}, got {bad_r.status_code}")

                # 5. Read-only DB connections (password NEVER persisted or echoed; write mode rejected!)
                bad_rw = client.post(
                    f"/api/workspaces/{ws_id}/connections",
                    json={
                        "name": "Unsafe Write DB",
                        "adapter_kind": "postgres_ro",
                        "bu_id": "fin_bu",
                        "host": "pg.internal",
                        "port": 5432,
                        "database": "fin_gl",
                        "username": "ro_user",
                        "readonly_mode": False,
                    },
                )
                self.assertEqual(bad_rw.status_code, 400)
                self.assertEqual(bad_rw.json()["code"], "readonly_mode_required")

                bad_duck = client.post(
                    f"/api/workspaces/{ws_id}/connections",
                    json={
                        "name": "Escape Host Path",
                        "adapter_kind": "duckdb_local",
                        "bu_id": "ecom_bu",
                        "database": "/etc/passwd",
                        "readonly_mode": True,
                    },
                )
                self.assertEqual(bad_duck.status_code, 400)

                secret_pw = "SUPER_SECRET_NEVER_PERSIST_987654"
                ch_conn = client.post(
                    f"/api/workspaces/{ws_id}/connections",
                    json={
                        "name": "电商 ClickHouse 只读集群",
                        "adapter_kind": "clickhouse_http",
                        "bu_id": "ecom_bu",
                        "host": "clickhouse.internal",
                        "port": 8123,
                        "database": "ecom_ods",
                        "username": "cantir_ro",
                        "password": secret_pw,
                        "readonly_mode": True,
                    },
                )
                self.assertEqual(ch_conn.status_code, 201, msg=ch_conn.text)
                self.assertNotIn(secret_pw, ch_conn.text)
                self.assertEqual(ch_conn.json()["status"], "configured_readonly")

                duck_conn = client.post(
                    f"/api/workspaces/{ws_id}/connections",
                    json={
                        "name": "本地 DuckDB 只读内存引擎",
                        "adapter_kind": "duckdb_local",
                        "bu_id": "fin_bu",
                        "database": ":memory:",
                        "readonly_mode": True,
                    },
                )
                self.assertEqual(duck_conn.status_code, 201)
                self.assertEqual(duck_conn.json()["status"], "connected")

                list_conns = client.get(f"/api/workspaces/{ws_id}/connections")
                self.assertEqual(list_conns.status_code, 200)
                self.assertEqual(len(list_conns.json()["connections"]), 2)
                self.assertNotIn(secret_pw, list_conns.text)

                # Confirm password never touched SQLite file
                db_bytes = (data_dir / "cantir_v2.db").read_bytes()
                self.assertNotIn(secret_pw.encode("utf-8"), db_bytes)

                # Confirm SSE stream includes kb_source_uploaded and kb_connection_added
                sse = client.get(f"/api/workspaces/{ws_id}/events?once=true")
                self.assertEqual(sse.status_code, 200)
                self.assertIn("event: kb_source_uploaded", sse.text)
                self.assertIn("event: kb_connection_added", sse.text)

    def test_02_pep_guarded_raw_and_silver_previews_with_dirty_highlights(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cantir_kb_prev_") as td:
            app = create_app(data_dir=Path(td))
            with TestClient(app) as client:
                ws_id = client.post("/api/workspaces", json={"name": "KB Preview Test"}).json()["workspace_id"]
                self.assertEqual(client.post(f"/api/workspaces/{ws_id}/seed", json={"seed": 42}).status_code, 200)

                # 1. Cross-BU PRIVATE_NEVER_CROSS raw preview -> 403 zero leakage + immutable audit receipt!
                deny_fin = client.get(
                    f"/api/workspaces/{ws_id}/sources/ods_ch_order_events_raw/preview?actor_bu=fin_bu&stage=raw&limit=10"
                )
                self.assertEqual(deny_fin.status_code, 403)
                d_body = deny_fin.json()
                self.assertEqual(d_body["code"], "private_never_cross_denied")
                self.assertEqual(d_body["requested_tier"], "PRIVATE_NEVER_CROSS")
                self.assertEqual(d_body["owner_bu"], "ecom_bu")
                self.assertIn("403", d_body["message_zh"])
                self.assertTrue(d_body["receipt_id"].startswith("aud_"))
                self.assertNotIn("rows", d_body)

                # Ungranted ELEVATION_GATED -> 403
                deny_sku = client.get(
                    f"/api/workspaces/{ws_id}/sources/ecom_sku_supplier_cost/preview?actor_bu=fin_bu&stage=raw&limit=5"
                )
                self.assertEqual(deny_sku.status_code, 403)
                self.assertEqual(deny_sku.json()["code"], "elevation_grant_required")

                # E-com reading Finance confidential P&L -> 403
                deny_pnl = client.get(
                    f"/api/workspaces/{ws_id}/sources/fin_company_pnl/preview?actor_bu=ecom_bu&stage=raw&limit=5"
                )
                self.assertEqual(deny_pnl.status_code, 403)
                self.assertEqual(deny_pnl.json()["owner_bu"], "fin_bu")

                # Federation mediator barred from raw PRIVATE_NEVER_CROSS -> 403
                deny_med = client.get(
                    f"/api/workspaces/{ws_id}/sources/ods_ch_order_events_raw/preview?actor_bu=federation_mediator&stage=raw&limit=5"
                )
                self.assertEqual(deny_med.status_code, 403)
                self.assertEqual(deny_med.json()["code"], "mediator_raw_table_forbidden")

                # 2. Owner BU raw preview -> 200 with REAL dirty highlights & masked PII!
                ecom_raw = client.get(
                    f"/api/workspaces/{ws_id}/sources/ods_ch_order_events_raw/preview?actor_bu=ecom_bu&stage=raw&limit=10"
                )
                self.assertEqual(ecom_raw.status_code, 200, msg=ecom_raw.text)
                er = ecom_raw.json()
                self.assertEqual(er["stage"], "raw")
                self.assertEqual(er["total_rows"], 320_000)
                self.assertEqual(len(er["rows"]), 10)
                self.assertTrue(er["receipt_id"].startswith("aud_"))

                badges = {h["badge_zh"] for h in er["dirty_highlights"]}
                self.assertIn("分单位", badges)
                self.assertTrue("UTC跨月" in badges or "UTC时区" in badges)
                self.assertIn("压测脏单", badges)
                self.assertIn("发货后取消", badges)
                self.assertIn("绝密脱敏", badges)
                # Confirm raw phone/address are masked even in owner preview
                for row in er["rows"]:
                    self.assertIn("****", str(row["user_phone"]))
                    self.assertIn("脱敏", str(row["user_address"]))

                # Finance raw preview shows currency string formatting dirty highlight
                fin_raw = client.get(
                    f"/api/workspaces/{ws_id}/sources/fin_accrued_mktg_ledger/preview?actor_bu=fin_bu&stage=raw&limit=10"
                )
                self.assertEqual(fin_raw.status_code, 200)
                fin_badges = {h["badge_zh"] for h in fin_raw.json()["dirty_highlights"]}
                self.assertIn("格式混杂", fin_badges)

                # 3. Silver preview BEFORE compiling -> 409 fail-closed
                pre_silver = client.get(
                    f"/api/workspaces/{ws_id}/sources/ods_ch_order_events_raw/preview?actor_bu=ecom_bu&stage=silver&limit=5"
                )
                self.assertEqual(pre_silver.status_code, 409)
                self.assertEqual(pre_silver.json()["code"], "silver_views_not_compiled")

                # Compile both BUs' Silver views
                for bu_id in ("ecom_bu", "fin_bu"):
                    plan = client.post(
                        f"/api/workspaces/{ws_id}/cleansing/propose", json={"bu_id": bu_id}
                    ).json()
                    comp = client.post(
                        f"/api/workspaces/{ws_id}/cleansing/{plan['plan_id']}/compile",
                        json={
                            "bu_id": bu_id,
                            "plan_sha256": plan["plan_sha256"],
                            "approved_by": f"{bu_id}_owner",
                        },
                    )
                    self.assertEqual(comp.status_code, 200)

                # 4. Silver preview AFTER compiling:
                # Owner ecom_bu sees cleaned event_fact (zero PII columns, Beijing time, yuan)
                ecom_silver = client.get(
                    f"/api/workspaces/{ws_id}/sources/ods_ch_order_events_raw/preview?actor_bu=ecom_bu&stage=silver&limit=10"
                )
                self.assertEqual(ecom_silver.status_code, 200, msg=ecom_silver.text)
                es = ecom_silver.json()
                self.assertEqual(es["stage"], "silver")
                self.assertEqual(es["silver_view_name"], "silver_ecom.event_fact")
                col_names = {c["name"] for c in es["columns"]}
                self.assertIn("event_ts_shanghai", col_names)
                self.assertIn("gross_amount_cny", col_names)
                self.assertNotIn("user_phone", col_names)
                self.assertNotIn("user_address", col_names)
                self.assertEqual(es["dirty_highlights"], [])

                # Cross-BU mediator sees ONLY k-anonymous ledger_entry aggregates (row_count >= 10)
                med_silver = client.get(
                    f"/api/workspaces/{ws_id}/sources/ods_ch_order_events_raw/preview?actor_bu=federation_mediator&stage=silver&limit=10"
                )
                self.assertEqual(med_silver.status_code, 200)
                ms = med_silver.json()
                self.assertEqual(ms["silver_view_name"], "silver_ecom.ledger_entry")
                self.assertTrue(all(r["row_count"] >= 10 for r in ms["rows"]))

                # Excluded confidential tables stay blocked even on stage=silver!
                silver_pnl = client.get(
                    f"/api/workspaces/{ws_id}/sources/fin_company_pnl/preview?actor_bu=ecom_bu&stage=silver&limit=5"
                )
                self.assertEqual(silver_pnl.status_code, 403)
                self.assertEqual(silver_pnl.json()["code"], "silver_excluded_private_table")

                # Verify live policy_audit_receipt SSE events were genuinely published!
                sse_text = client.get(f"/api/workspaces/{ws_id}/events?once=true").text
                self.assertIn("event: policy_audit_receipt", sse_text)

    def test_03_full_6_step_schema_edit_dual_business_confirm_and_high_privilege_merge(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cantir_kb_flow_") as td:
            data_dir = Path(td)
            app = create_app(data_dir=data_dir)
            with TestClient(app) as client:
                ws_id = client.post("/api/workspaces", json={"name": "KB 6-Step Flow"}).json()["workspace_id"]
                self.assertEqual(client.post(f"/api/workspaces/{ws_id}/seed", json={"seed": 42}).status_code, 200)

                # Initial pipeline auto-creates 6 steps + 10-field default JSON Schema Draft
                p0 = client.get(f"/api/workspaces/{ws_id}/kb/pipeline")
                self.assertEqual(p0.status_code, 200, msg=p0.text)
                pipe0 = p0.json()
                self.assertEqual(
                    [s["step_id"] for s in pipe0["steps"]],
                    [
                        "1_ingest",
                        "2_preview",
                        "3_cleanse",
                        "4_schema",
                        "5_business_confirm",
                        "6_final_approve",
                    ],
                )
                draft1 = pipe0["schema_draft"]
                self.assertEqual(draft1["version"], 1)
                self.assertEqual(draft1["status"], "draft")
                self.assertEqual(len(draft1["fields"]), 10)
                self.assertFalse(pipe0["final_approval"]["unlocked"])

                # Edit JSON schema draft -> version bumps to 2, sha256 changes!
                edited_fields = list(draft1["fields"])
                edited_fields[-1] = {
                    **edited_fields[-1],
                    "formula_zh": "财务净确收 ÷ 财务全口径权责营销费（2026-10 经营终审口径）",
                }
                put_r = client.put(
                    f"/api/workspaces/{ws_id}/kb/schema-draft",
                    json={
                        "entity_name_zh": "青岚轻户外 · 统一营收与营销知识模型 v2",
                        "fields": edited_fields,
                    },
                )
                self.assertEqual(put_r.status_code, 200, msg=put_r.text)
                draft2 = put_r.json()
                self.assertEqual(draft2["version"], 2)
                self.assertNotEqual(draft2["schema_sha256"], draft1["schema_sha256"])
                self.assertEqual(draft2["status"], "draft")

                # Push review with stale v1 sha -> fail-closed 409!
                bad_push = client.post(
                    f"/api/workspaces/{ws_id}/kb/push-review",
                    json={"schema_sha256": draft1["schema_sha256"], "note": "stale"},
                )
                self.assertEqual(bad_push.status_code, 409)
                self.assertEqual(bad_push.json()["code"], "kb_schema_hash_mismatch")

                # Push review with exact v2 sha -> status="in_review"
                ok_push = client.post(
                    f"/api/workspaces/{ws_id}/kb/push-review",
                    json={"schema_sha256": draft2["schema_sha256"], "note": "请财务与电商核对"},
                )
                self.assertEqual(ok_push.status_code, 200)
                self.assertEqual(ok_push.json()["status"], "in_review")

                # Single-side confirmation (fin_bu only) -> stays in_review, Step 6 STILL LOCKED!
                fin_conf = client.post(
                    f"/api/workspaces/{ws_id}/kb/business-confirm",
                    json={
                        "actor_bu": "fin_bu",
                        "decision": "approved",
                        "version": draft2["version"],
                        "schema_sha256": draft2["schema_sha256"],
                        "note": "财务部已核对 ASC 606 净确收与权责营销公式",
                    },
                )
                self.assertEqual(fin_conf.status_code, 200, msg=fin_conf.text)
                self.assertEqual(fin_conf.json()["schema_draft"]["status"], "in_review")
                self.assertFalse(fin_conf.json()["final_approval_unlocked"])

                # Attempt Step 6 final approve BEFORE both BUs confirm -> fail-closed 409!
                premature_final = client.post(
                    f"/api/workspaces/{ws_id}/kb/final-approve",
                    json={
                        "actor_role": "kb_admin",
                        "approver_name": "张总（知识库管理员）",
                        "version": draft2["version"],
                        "schema_sha256": draft2["schema_sha256"],
                    },
                )
                self.assertEqual(premature_final.status_code, 409)
                self.assertEqual(premature_final.json()["code"], "kb_business_confirmation_incomplete")

                # Editing schema after single-side confirm invalidates status back to draft!
                put_r3 = client.put(
                    f"/api/workspaces/{ws_id}/kb/schema-draft",
                    json={"entity_name_zh": draft2["entity_name_zh"], "fields": edited_fields},
                )
                self.assertEqual(put_r3.status_code, 200)
                draft3 = put_r3.json()
                self.assertEqual(draft3["version"], 3)
                self.assertEqual(draft3["status"], "draft")

                # Re-push v3 and complete BOTH fin_bu AND ecom_bu confirmations
                self.assertEqual(
                    client.post(
                        f"/api/workspaces/{ws_id}/kb/push-review",
                        json={"schema_sha256": draft3["schema_sha256"]},
                    ).status_code,
                    200,
                )
                c_fin = client.post(
                    f"/api/workspaces/{ws_id}/kb/business-confirm",
                    json={
                        "actor_bu": "fin_bu",
                        "decision": "approved",
                        "version": draft3["version"],
                        "schema_sha256": draft3["schema_sha256"],
                    },
                )
                self.assertEqual(c_fin.status_code, 200)
                self.assertFalse(c_fin.json()["final_approval_unlocked"])

                c_ecom = client.post(
                    f"/api/workspaces/{ws_id}/kb/business-confirm",
                    json={
                        "actor_bu": "ecom_bu",
                        "decision": "approved",
                        "version": draft3["version"],
                        "schema_sha256": draft3["schema_sha256"],
                        "note": "电商部确认统一口径字段",
                    },
                )
                self.assertEqual(c_ecom.status_code, 200)
                self.assertEqual(c_ecom.json()["schema_draft"]["status"], "business_confirmed")
                self.assertTrue(c_ecom.json()["final_approval_unlocked"])

                # Step 6 non-admin role -> fail-closed HTTP 403 + immutable deny audit receipt!
                non_admin = client.post(
                    f"/api/workspaces/{ws_id}/kb/final-approve",
                    json={
                        "actor_role": "ecom_bu_analyst",
                        "approver_name": "普通分析员",
                        "version": draft3["version"],
                        "schema_sha256": draft3["schema_sha256"],
                    },
                )
                self.assertEqual(non_admin.status_code, 403)
                self.assertEqual(non_admin.json()["code"], "kb_admin_privilege_required")

                # Step 6 wrong hash as kb_admin -> fail-closed HTTP 409!
                bad_hash_final = client.post(
                    f"/api/workspaces/{ws_id}/kb/final-approve",
                    json={
                        "actor_role": "kb_admin",
                        "approver_name": "张总",
                        "version": draft3["version"],
                        "schema_sha256": "0" * 64,
                    },
                )
                self.assertEqual(bad_hash_final.status_code, 409)

                # Step 6 valid high-privilege merge -> atomically publishes v1.0.0 + audit receipt!
                merged = client.post(
                    f"/api/workspaces/{ws_id}/kb/final-approve",
                    json={
                        "actor_role": "kb_admin",
                        "approver_name": "陈首席数据官",
                        "version": draft3["version"],
                        "schema_sha256": draft3["schema_sha256"],
                        "note": "核验双部门确认回执与字段哈希一致，批准正式合入知识库",
                    },
                )
                self.assertEqual(merged.status_code, 200, msg=merged.text)
                m_body = merged.json()
                self.assertFalse(m_body["idempotent_replay"])
                self.assertEqual(m_body["entry"]["version"], "v1.0.0")
                self.assertEqual(m_body["entry"]["approved_by"], "陈首席数据官")
                self.assertEqual(m_body["entry"]["fields_count"], 10)
                self.assertEqual(len(m_body["entry"]["business_confirmers"]), 2)
                self.assertEqual(m_body["audit_receipt"]["reason_code"], "kb_final_merge_approved")
                self.assertEqual(m_body["schema_draft"]["status"], "merged")

                # Idempotent replay returns exact same entry without duplicating
                replay = client.post(
                    f"/api/workspaces/{ws_id}/kb/final-approve",
                    json={
                        "actor_role": "kb_admin",
                        "approver_name": "陈首席数据官",
                        "version": draft3["version"],
                        "schema_sha256": draft3["schema_sha256"],
                    },
                )
                self.assertEqual(replay.status_code, 200)
                self.assertTrue(replay.json()["idempotent_replay"])
                self.assertEqual(replay.json()["entry"]["entry_id"], m_body["entry"]["entry_id"])

                # Pipeline readback confirms Step 6 done + entry listed
                pipe_final = client.get(f"/api/workspaces/{ws_id}/kb/pipeline").json()
                self.assertEqual(pipe_final["steps"][5]["status"], "done")
                self.assertTrue(pipe_final["final_approval"]["approved"])
                self.assertEqual(len(pipe_final["kb_entries"]), 1)

                # Verify SSE emitted all KB lifecycle events
                sse_text = client.get(f"/api/workspaces/{ws_id}/events?once=true").text
                for ev in (
                    "kb_schema_updated",
                    "kb_review_pushed",
                    "kb_business_confirmed",
                    "kb_entry_published",
                    "policy_audit_receipt",
                ):
                    self.assertIn(f"event: {ev}", sse_text)

                # Verify SQLite immutability triggers reject UPDATE/DELETE on knowledge_base_entries & kb_confirmations
                con = sqlite3.connect(str(data_dir / "cantir_v2.db"))
                try:
                    with self.assertRaises(sqlite3.IntegrityError):
                        con.execute("UPDATE knowledge_base_entries SET version = 'v9.9.9'")
                    with self.assertRaises(sqlite3.IntegrityError):
                        con.execute("DELETE FROM knowledge_base_entries")
                    with self.assertRaises(sqlite3.IntegrityError):
                        con.execute("DELETE FROM kb_confirmations")
                finally:
                    con.close()

    def test_04_new_kb_mcp_tools_enforce_bearer_scope_and_pep(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cantir_kb_mcp_") as td:
            app = create_app(data_dir=Path(td))
            with TestClient(app) as client:
                ws_id = client.post("/api/workspaces", json={"name": "KB MCP Test"}).json()["workspace_id"]
                client.post(f"/api/workspaces/{ws_id}/seed", json={"seed": 42})

                policy = app.state.policy
                fin_tok = policy.mint_token(workspace_id=ws_id, bu_id="fin_bu")
                ecom_tok = policy.mint_token(workspace_id=ws_id, bu_id="ecom_bu")

                # 1. kb_get_pipeline_status
                r_pipe = client.post(
                    "/mcp/bu-finance",
                    headers=_mcp_headers(fin_tok),
                    json={
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "tools/call",
                        "params": {"name": "kb_get_pipeline_status", "arguments": {}},
                    },
                )
                self.assertEqual(r_pipe.status_code, 200)
                pipe_res = json.loads(r_pipe.json()["result"]["content"][0]["text"])
                self.assertTrue(pipe_res["ok"])
                self.assertEqual(len(pipe_res["pipeline"]["steps"]), 6)

                # 2. kb_preview_source_sample: Finance cross-BU raw read BLOCKED (403, zero rows!)
                r_deny = client.post(
                    "/mcp/bu-finance",
                    headers=_mcp_headers(fin_tok),
                    json={
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "tools/call",
                        "params": {
                            "name": "kb_preview_source_sample",
                            "arguments": {"table_name": "ods_ch_order_events_raw", "stage": "raw", "limit": 3},
                        },
                    },
                )
                deny_res = json.loads(r_deny.json()["result"]["content"][0]["text"])
                self.assertFalse(deny_res["ok"])
                self.assertTrue(deny_res["blocked"])
                self.assertEqual(deny_res["http_status"], 403)
                self.assertNotIn("rows", deny_res)

                # 3. Parameter spoofing rejected
                r_spoof = client.post(
                    "/mcp/bu-finance",
                    headers=_mcp_headers(fin_tok),
                    json={
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "tools/call",
                        "params": {
                            "name": "kb_preview_source_sample",
                            "arguments": {
                                "table_name": "ods_ch_order_events_raw",
                                "requested_bu_id": "ecom_bu",
                            },
                        },
                    },
                )
                spoof_res = json.loads(r_spoof.json()["result"]["content"][0]["text"])
                self.assertTrue(spoof_res["blocked"])
                self.assertEqual(spoof_res["reason_code"], "llm_bu_param_spoofing_rejected")

                # 4. E-commerce own raw preview allowed + dirty highlights returned
                r_allow = client.post(
                    "/mcp/bu-ecommerce",
                    headers=_mcp_headers(ecom_tok),
                    json={
                        "jsonrpc": "2.0",
                        "id": 4,
                        "method": "tools/call",
                        "params": {
                            "name": "kb_preview_source_sample",
                            "arguments": {"table_name": "ods_ch_order_events_raw", "stage": "raw", "limit": 5},
                        },
                    },
                )
                allow_res = json.loads(r_allow.json()["result"]["content"][0]["text"])
                self.assertTrue(allow_res["ok"])
                self.assertEqual(len(allow_res["preview"]["rows"]), 5)
                self.assertTrue(len(allow_res["preview"]["dirty_highlights"]) > 0)

                # 5. kb_propose_json_schema updates draft without self-approving
                r_schema = client.post(
                    "/mcp/bu-finance",
                    headers=_mcp_headers(fin_tok),
                    json={
                        "jsonrpc": "2.0",
                        "id": 5,
                        "method": "tools/call",
                        "params": {
                            "name": "kb_propose_json_schema",
                            "arguments": {
                                "entity_name_zh": "财务协同草案模型",
                                "selected_field_keys": ["channel_id", "fiscal_month", "fin_net_recognized_rev_wan"],
                            },
                        },
                    },
                )
                schema_res = json.loads(r_schema.json()["result"]["content"][0]["text"])
                self.assertTrue(schema_res["ok"])
                self.assertEqual(schema_res["schema_draft"]["status"], "draft")
                self.assertEqual(schema_res["schema_draft"]["version"], 2)
                self.assertEqual(
                    len(schema_res["schema_draft"]["compiled_json_schema"]["required"]), 3
                )

    def test_05_proxy_referer_redirect_no_store_headers_and_single_flight_boot(self) -> None:
        async def _run_proxy_checks() -> None:
            with tempfile.TemporaryDirectory(prefix="cantir_proxy_nav_") as td:
                app = create_app(data_dir=Path(td))
                pool = DshWebPool(
                    data_dir=Path(td),
                    store=app.state.store,
                    policy=app.state.policy,
                    front_port=0,
                )

                # Stub `ensure_started` to count real invocations under heavy concurrent calls
                call_count = 0
                count_lock = threading.Lock()
                fake_inst = DshWebInstance(
                    workspace_id="ws_nav_test",
                    bu_id="fin_bu",
                    bu_slug="finance",
                    mcp_scope="bu-finance",
                    port=59999,
                    auth_token="tok_fake_nav_123",
                    pid=12345,
                    rss_mb=12.0,
                    status="running",
                    dsh_home=td,
                    public_url="http://127.0.0.1:0/bu/finance/",
                    started_at=time.time(),
                )

                def _slow_ensure_started(ws_id: str, bu_slug: str) -> DshWebInstance:
                    nonlocal call_count
                    time.sleep(0.08)
                    with count_lock:
                        call_count += 1
                    return fake_inst

                running_flag = {"started": False}

                def _fake_get_running(ws_id: str, bu_slug: str) -> DshWebInstance | None:
                    return fake_inst if running_flag["started"] else None

                def _wrapped_ensure(ws_id: str, bu_slug: str) -> DshWebInstance:
                    inst = _slow_ensure_started(ws_id, bu_slug)
                    running_flag["started"] = True
                    return inst

                pool.ensure_started = _wrapped_ensure  # type: ignore[method-assign]
                pool.get_running = _fake_get_running  # type: ignore[method-assign]

                # 1. Single-flight lock: 8 concurrent aensure_started calls boot ONLY ONCE!
                results = await asyncio.gather(
                    *(pool.aensure_started("ws_nav_test", "finance") for _ in range(8))
                )
                self.assertEqual(len(results), 8)
                self.assertEqual(call_count, 1)

                # 2. Live proxy redirect tests: Cache-Control: no-store & Referer recovery
                async def _ws_resolver() -> str:
                    return "ws_nav_test"

                proxy = LoopbackReverseProxy(
                    port=0,
                    internal_api_port=59998,
                    dsh_web_pool=pool,
                    workspace_id_resolver=_ws_resolver,
                )
                front_port = await proxy.start()
                base_url = f"http://127.0.0.1:{front_port}"
                try:
                    # Root `/` -> 302 /bu/federation/ + Cache-Control: no-store
                    st, hdrs, _ = await asyncio.to_thread(_http_call, f"{base_url}/")
                    self.assertEqual(st, 302)
                    self.assertEqual(hdrs.get("location"), "/bu/federation/")
                    self.assertEqual(hdrs.get("cache-control"), "no-store")

                    # Trailing slash `/bu/finance` -> 302 /bu/finance/ + Cache-Control: no-store
                    st, hdrs, _ = await asyncio.to_thread(_http_call, f"{base_url}/bu/finance")
                    self.assertEqual(st, 302)
                    self.assertEqual(hdrs.get("location"), "/bu/finance/")
                    self.assertEqual(hdrs.get("cache-control"), "no-store")

                    # Token bootstrap `/bu/finance/` without cookie -> 302 ?token=... + Cache-Control: no-store
                    st, hdrs, _ = await asyncio.to_thread(_http_call, f"{base_url}/bu/finance/")
                    self.assertEqual(st, 302)
                    self.assertEqual(hdrs.get("location"), "/bu/finance/?token=tok_fake_nav_123")
                    self.assertEqual(hdrs.get("cache-control"), "no-store")

                    # Non-prefixed `/settings` with valid loopback BU Referer -> 302 `/bu/finance/settings`
                    st, hdrs, _ = await asyncio.to_thread(
                        _http_call,
                        f"{base_url}/settings",
                        headers={"Referer": f"{base_url}/bu/finance/"},
                    )
                    self.assertEqual(st, 302)
                    self.assertEqual(hdrs.get("location"), "/bu/finance/settings")
                    self.assertEqual(hdrs.get("cache-control"), "no-store")

                    # Non-prefixed `/sessions/s_1?tab=2` with valid BU Referer -> 302 `/bu/ecommerce/sessions/s_1?tab=2`
                    st, hdrs, _ = await asyncio.to_thread(
                        _http_call,
                        f"{base_url}/sessions/s_1?tab=2",
                        headers={"Referer": f"{base_url}/bu/ecommerce/chat"},
                    )
                    self.assertEqual(st, 302)
                    self.assertEqual(hdrs.get("location"), "/bu/ecommerce/sessions/s_1?tab=2")
                    self.assertEqual(hdrs.get("cache-control"), "no-store")

                    # Untrusted external Referer MUST fail closed (404)!
                    st, _, _ = await asyncio.to_thread(
                        _http_call,
                        f"{base_url}/settings",
                        headers={"Referer": "https://evil.example/bu/finance/"},
                    )
                    self.assertEqual(st, 404)

                    # Missing Referer MUST fail closed (404)!
                    st, _, _ = await asyncio.to_thread(_http_call, f"{base_url}/settings")
                    self.assertEqual(st, 404)
                finally:
                    await proxy.stop()

        asyncio.run(_run_proxy_checks())


if __name__ == "__main__":
    unittest.main()
