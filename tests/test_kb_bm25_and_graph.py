"""Comprehensive tests for Enterprise KB v2: Single-Active Versioning, SQLite FTS5 BM25,
6 Pre-Seeded Qinglan Business Assets, Multimodal Uploads, Obsidian Graph, and 16 MCP Tools."""

from __future__ import annotations

import base64
import json
from pathlib import Path
import sqlite3
import struct
import tempfile
import unittest
import zlib

from fastapi.testclient import TestClient

from contextox.api import create_app


def _mcp_headers(token: str) -> dict[str, str]:
    return {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
    }


def _make_minimal_png_bytes(width: int = 2, height: int = 2) -> bytes:
    """Create a valid minimal PNG image using Python stdlib only."""
    sig = b"\x89PNG\r\n\x1a\n"

    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + (b"\x10\x80\xff" * width) for _ in range(height))
    idat = zlib.compress(raw)
    return sig + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")


def _publish_current_draft(
    client: TestClient,
    ws_id: str,
    *,
    approver_name: str = "陈明（知识库管理员）",
    note: str = "双边核验通过，正式发布",
) -> dict:
    draft = client.get(f"/api/workspaces/{ws_id}/kb/pipeline").json()["schema_draft"]
    push = client.post(
        f"/api/workspaces/{ws_id}/kb/push-review",
        json={"schema_sha256": draft["schema_sha256"], "note": "推送双边确认"},
    )
    assert push.status_code == 200, push.text
    for bu in ("fin_bu", "ecom_bu"):
        c = client.post(
            f"/api/workspaces/{ws_id}/kb/business-confirm",
            json={
                "actor_bu": bu,
                "decision": "approved",
                "version": draft["version"],
                "schema_sha256": draft["schema_sha256"],
                "note": f"{bu} 确认口径",
            },
        )
        assert c.status_code == 200, c.text
    merged = client.post(
        f"/api/workspaces/{ws_id}/kb/final-approve",
        json={
            "actor_role": "kb_admin",
            "approver_name": approver_name,
            "version": draft["version"],
            "schema_sha256": draft["schema_sha256"],
            "note": note,
        },
    )
    assert merged.status_code == 200, merged.text
    return merged.json()["entry"]


class EnterpriseKbV2Bm25AndGraphTests(unittest.TestCase):
    """Verify Enterprise KB v2 single-active lifecycle, FTS5 BM25, multimodal assets, Graph, and MCP."""

    def test_01_single_active_version_archiving_and_idempotent_baseline_backfill(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cantir_kb_ver_") as td:
            data_dir = Path(td)
            app = create_app(data_dir=data_dir)
            with TestClient(app) as client:
                ws_id = client.post("/api/workspaces", json={"name": "Single Active Versioning WS"}).json()[
                    "workspace_id"
                ]
                self.assertEqual(client.post(f"/api/workspaces/{ws_id}/seed", json={"seed": 42}).status_code, 200)

                # Initial baseline entries are both active
                e0 = client.get(f"/api/workspaces/{ws_id}/kb/entries").json()
                self.assertEqual(len(e0["entries"]), 2)
                self.assertEqual(len(e0["active_entries"]), 2)
                self.assertEqual(len(e0["archived_versions"]), 0)

                # Clone baseline revenue recognition entry (auto-appends （迭代修订版） suffix) and publish -> v1.1.0!
                cl1 = client.post(
                    f"/api/workspaces/{ws_id}/kb/entries/kbe_baseline_rev_recognition/clone-draft"
                )
                self.assertEqual(cl1.status_code, 200, msg=cl1.text)
                self.assertTrue(cl1.json()["schema_draft"]["entity_name_zh"].endswith("（迭代修订版）"))
                pub1 = _publish_current_draft(client, ws_id, note="收入口径 v1.1 修订发布")
                self.assertEqual(pub1["status"], "active")

                # Prior kbe_baseline_rev_recognition MUST now be archived; only 2 logical models active!
                e1 = client.get(f"/api/workspaces/{ws_id}/kb/entries").json()
                by_id_1 = {e["entry_id"]: e for e in e1["entries"]}
                self.assertEqual(by_id_1["kbe_baseline_rev_recognition"]["status"], "archived")
                self.assertEqual(by_id_1[pub1["entry_id"]]["status"], "active")
                self.assertEqual(by_id_1["kbe_baseline_channel_sku"]["status"], "active")
                self.assertEqual(len(e1["active_entries"]), 2)
                self.assertEqual(len(e1["archived_versions"]), 1)
                self.assertEqual(e1["archived_versions"][0]["entry_id"], "kbe_baseline_rev_recognition")

                # Clone pub1 again and publish a 3rd version -> pub1 ALSO archives, ONLY pub2 stays active!
                cl2 = client.post(
                    f"/api/workspaces/{ws_id}/kb/entries/{pub1['entry_id']}/clone-draft"
                )
                self.assertEqual(cl2.status_code, 200, msg=cl2.text)
                pub2 = _publish_current_draft(client, ws_id, note="收入口径 v1.2 修订发布")

                e2 = client.get(f"/api/workspaces/{ws_id}/kb/entries").json()
                by_id_2 = {e["entry_id"]: e for e in e2["entries"]}
                self.assertEqual(by_id_2["kbe_baseline_rev_recognition"]["status"], "archived")
                self.assertEqual(by_id_2[pub1["entry_id"]]["status"], "archived")
                self.assertEqual(by_id_2[pub2["entry_id"]]["status"], "active")
                self.assertEqual(len(e2["active_entries"]), 2)
                self.assertEqual(len(e2["archived_versions"]), 2)

                # SQLite immutability triggers STILL block tampering & deletes & un-archiving!
                con = sqlite3.connect(str(data_dir / "cantir_v2.db"))
                try:
                    with self.assertRaises(sqlite3.IntegrityError):
                        con.execute("UPDATE knowledge_base_entries SET version = 'v9.9.9'")
                    with self.assertRaises(sqlite3.IntegrityError):
                        con.execute("UPDATE knowledge_base_entries SET title_zh = 'tampered'")
                    with self.assertRaises(sqlite3.IntegrityError):
                        con.execute(
                            "UPDATE knowledge_base_entries SET status = 'active' WHERE status = 'archived'"
                        )
                    with self.assertRaises(sqlite3.IntegrityError):
                        con.execute("DELETE FROM knowledge_base_entries")
                finally:
                    con.close()

                # Verify idempotent baseline backfill even when a workspace already has custom entries before seeding!
                ws2 = client.post("/api/workspaces", json={"name": "Preexisting Custom Entry WS"}).json()[
                    "workspace_id"
                ]
                custom_pub = _publish_current_draft(client, ws2, note="历史自定义模型")
                self.assertEqual(custom_pub["status"], "active")
                # Now seed ws2 AFTER custom entry already exists -> both baseline entries MUST still backfill!
                self.assertEqual(client.post(f"/api/workspaces/{ws2}/seed", json={"seed": 42}).status_code, 200)
                ws2_entries = client.get(f"/api/workspaces/{ws2}/kb/entries").json()["entries"]
                ws2_ids = [e["entry_id"] for e in ws2_entries]
                self.assertEqual(len(ws2_entries), 3)
                self.assertTrue(any(eid.startswith("kbe_baseline_channel_sku") for eid in ws2_ids))
                self.assertTrue(any(eid.startswith("kbe_baseline_rev_recognition") for eid in ws2_ids))
                self.assertIn(custom_pub["entry_id"], ws2_ids)

    def test_02_preseeded_6_qinglan_assets_catalog_pep_and_sqlite_fts5_bm25(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cantir_kb_bm25_") as td:
            app = create_app(data_dir=Path(td))
            with TestClient(app) as client:
                ws_id = client.post("/api/workspaces", json={"name": "BM25 & Catalog WS"}).json()[
                    "workspace_id"
                ]
                self.assertEqual(client.post(f"/api/workspaces/{ws_id}/seed", json={"seed": 42}).status_code, 200)

                # 1. GET /kb/catalog returns all 6 pre-seeded assets + 2 active models + library_counts
                cat_resp = client.get(
                    f"/api/workspaces/{ws_id}/kb/catalog?actor_bu=federation_mediator&actor_role=bu_analyst&library_scope=all"
                )
                self.assertEqual(cat_resp.status_code, 200, msg=cat_resp.text)
                cat = cat_resp.json()
                self.assertEqual(cat["workspace_id"], ws_id)
                self.assertEqual(len(cat["active_models"]), 2)
                self.assertEqual(len(cat["archived_models"]), 0)
                self.assertEqual(len(cat["glossary_assets"]), 4)
                self.assertEqual(len(cat["doc_multimodal_assets"]), 2)
                self.assertEqual(len(cat["inbox_tables"]), 11)
                self.assertEqual(cat["library_counts"]["all"], 8)
                self.assertEqual(cat["library_counts"]["shared"], 6)
                self.assertEqual(cat["library_counts"]["fin_bu"], 1)
                self.assertEqual(cat["library_counts"]["ecom_bu"], 1)

                all_assets = {
                    a["asset_id"]: a
                    for a in (cat["glossary_assets"] + cat["doc_multimodal_assets"])
                }
                self.assertEqual(
                    set(all_assets.keys()),
                    {
                        "kba_glossary_vip_v5_v6",
                        "kba_glossary_rev_bridge",
                        "kba_glossary_mktg_accrual",
                        "kba_glossary_dirty_rules",
                        "kba_doc_q4_budget_memo",
                        "kba_multimodal_channel_arch",
                    },
                )

                # Verify V5/V6 VIP glossary details & Metadata JSON
                vip = all_assets["kba_glossary_vip_v5_v6"]
                self.assertEqual(vip["library_scope"], "ecom_bu")
                self.assertEqual(vip["access_tier"], "SHARED_CONTRACT")
                self.assertEqual(vip["owner_bu"], "ecom_bu")
                self.assertIn("V5", vip["content_md"])
                self.assertIn("资深露营家", vip["content_md"])
                self.assertIn("¥5,000", vip["content_md"])
                self.assertIn("V6", vip["content_md"])
                self.assertIn("黑金装备官", vip["content_md"])
                self.assertIn("¥15,000", vip["content_md"])
                self.assertIn("T+30", vip["content_md"])
                self.assertEqual(vip["metadata_json"]["schema_version"], "cantir.kb.metadata.v2")
                self.assertEqual(vip["bound_tables"], ["ods_ch_order_events_raw"])

                # Verify Multimodal SVG asset contains safe vector SVG
                svg_asset = all_assets["kba_multimodal_channel_arch"]
                self.assertEqual(svg_asset["mime_type"], "image/svg+xml")
                self.assertTrue(svg_asset["media_svg"].startswith("<svg"))
                self.assertNotIn("<script", svg_asset["media_svg"].lower())
                self.assertTrue(svg_asset["metadata_json"]["has_media_svg"])

                # Scope filtering in catalog
                cat_ecom = client.get(
                    f"/api/workspaces/{ws_id}/kb/catalog?actor_bu=ecom_bu&library_scope=ecom_bu"
                ).json()
                self.assertEqual(len(cat_ecom["glossary_assets"]), 1)
                self.assertEqual(cat_ecom["glossary_assets"][0]["asset_id"], "kba_glossary_vip_v5_v6")

                # 2. Real SQLite FTS5 BM25 Search across all 5 Chinese/English benchmark queries!
                benchmark_queries = [
                    ("V5 V6 VIP", "kba_glossary_vip_v5_v6"),
                    ("退货 确收", "kba_glossary_rev_bridge"),
                    ("营销 补计", "kba_glossary_mktg_accrual"),
                    ("预算 削减", "kba_doc_q4_budget_memo"),
                    ("脏数据 分转元", "kba_glossary_dirty_rules"),
                ]
                for query_str, expected_asset_id in benchmark_queries:
                    s_resp = client.get(
                        f"/api/workspaces/{ws_id}/kb/search",
                        params={
                            "q": query_str,
                            "actor_bu": "federation_mediator",
                            "actor_role": "bu_analyst",
                            "limit": 10,
                        },
                    )
                    self.assertEqual(s_resp.status_code, 200, msg=s_resp.text)
                    sb = s_resp.json()
                    self.assertEqual(sb["engine"], "sqlite_fts5_bm25")
                    self.assertGreater(sb["total_hits"], 0, msg=f"No BM25 hits for {query_str!r}")
                    self.assertTrue(sb["receipt_id"].startswith("aud_"))
                    top_ids = [h["asset_id"] for h in sb["hits"][:3]]
                    self.assertIn(
                        expected_asset_id,
                        top_ids,
                        msg=f"Expected {expected_asset_id} in top 3 for {query_str!r}, got {top_ids}",
                    )
                    self.assertEqual(
                        sb["hits"][0]["asset_id"],
                        expected_asset_id,
                        msg=f"Expected {expected_asset_id} at #1 for {query_str!r}, got {top_ids}",
                    )
                    self.assertGreater(sb["hits"][0]["score"], 0.0)
                    self.assertIn("schema_version", sb["hits"][0]["metadata_json"])

                # Active data models are also searchable by field key via FTS5 BM25
                field_search = client.get(
                    f"/api/workspaces/{ws_id}/kb/search",
                    params={"q": "sku_category", "actor_bu": "ecom_bu"},
                ).json()
                self.assertIn(
                    "kbe_baseline_channel_sku",
                    [h["asset_id"] for h in field_search["hits"]],
                )

                # Adversarial FTS5 syntax does NOT crash
                weird_search = client.get(
                    f"/api/workspaces/{ws_id}/kb/search",
                    params={"q": 'NOT * OR "" -- DROP TABLE kb_assets;'},
                )
                self.assertEqual(weird_search.status_code, 200)

                # 3. PEP Isolation: Private fin_bu asset is visible to fin_bu & super_admin, NEVER to ecom_bu!
                priv_create = client.post(
                    f"/api/workspaces/{ws_id}/kb/assets",
                    json={
                        "title_zh": "财务部绝密底价与高管奖金测算备忘",
                        "asset_kind": "glossary",
                        "library_scope": "fin_bu",
                        "summary_zh": "仅财务部内部可见的绝密底价规则（包含 XSECRET999 密语）",
                        "content_md": "# 绝密财务规则\n核心指标代码：XSECRET999，严禁跨部门暴露。",
                        "access_tier": "PRIVATE_NEVER_CROSS",
                        "owner_bu": "fin_bu",
                        "keywords": ["XSECRET999", "财务绝密"],
                    },
                )
                self.assertEqual(priv_create.status_code, 201, msg=priv_create.text)
                priv_id = priv_create.json()["asset_id"]

                # fin_bu sees it in search & catalog
                fin_hits = client.get(
                    f"/api/workspaces/{ws_id}/kb/search",
                    params={"q": "XSECRET999", "actor_bu": "fin_bu", "actor_role": "bu_analyst"},
                ).json()["hits"]
                self.assertEqual([h["asset_id"] for h in fin_hits], [priv_id])

                # ecom_bu & federation_mediator MUST see ZERO hits & NOT in catalog!
                ecom_hits = client.get(
                    f"/api/workspaces/{ws_id}/kb/search",
                    params={"q": "XSECRET999", "actor_bu": "ecom_bu", "actor_role": "bu_analyst"},
                ).json()["hits"]
                self.assertEqual(ecom_hits, [])
                med_hits = client.get(
                    f"/api/workspaces/{ws_id}/kb/search",
                    params={"q": "XSECRET999", "actor_bu": "federation_mediator", "actor_role": "bu_analyst"},
                ).json()["hits"]
                self.assertEqual(med_hits, [])

                ecom_cat = client.get(
                    f"/api/workspaces/{ws_id}/kb/catalog?actor_bu=ecom_bu&actor_role=bu_analyst"
                ).json()
                self.assertNotIn(priv_id, [a["asset_id"] for a in ecom_cat["glossary_assets"]])

                # Trigger a fin_bu read on the private asset, then verify omitted actor_bu on /audit-receipts & /events NEVER leaks private titles!
                self.assertEqual(
                    client.get(f"/api/workspaces/{ws_id}/kb/assets/{priv_id}?actor_bu=fin_bu&actor_role=bu_analyst").status_code,
                    200,
                )
                default_audits_txt = client.get(f"/api/workspaces/{ws_id}/audit-receipts").text
                default_events_txt = client.get(f"/api/workspaces/{ws_id}/events?once=true").text
                self.assertNotIn("财务部绝密底价", default_audits_txt)
                self.assertNotIn("财务部绝密底价", default_events_txt)
                self.assertNotIn("XSECRET999", default_audits_txt)
                self.assertNotIn("XSECRET999", default_events_txt)

                # Verify audit receipts logged BM25 searches
                receipts = client.get(f"/api/workspaces/{ws_id}/audit-receipts").json()["receipts"]
                self.assertTrue(any(r["reason_code"] == "kb_bm25_search_allowed" for r in receipts))

    def test_03_multimodal_uploads_svg_sanitization_and_kb_asset_creation(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cantir_kb_mm_") as td:
            data_dir = Path(td)
            app = create_app(data_dir=data_dir)
            with TestClient(app) as client:
                ws_id = client.post("/api/workspaces", json={"name": "Multimodal Upload WS"}).json()[
                    "workspace_id"
                ]

                # 1. SVG upload with malicious <script> & onload -> sanitized cleanly on save!
                dirty_svg = (
                    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 80" onload="alert(1)">'
                    '<script>alert("xss")</script>'
                    '<rect width="200" height="80" fill="#1E293B"/>'
                    '<text x="10" y="40" fill="#fff">青岚履约图</text>'
                    "</svg>"
                )
                svg_up = client.post(
                    f"/api/workspaces/{ws_id}/uploads",
                    json={
                        "filename": "fulfillment_diagram.svg",
                        "content_text": dirty_svg,
                        "bu_id": "federation_mediator",
                        "kind": "svg",
                    },
                )
                self.assertEqual(svg_up.status_code, 201, msg=svg_up.text)
                svg_rec = svg_up.json()
                self.assertEqual(svg_rec["kind"], "svg")
                stored_svg = (data_dir / svg_rec["relative_path"]).read_text(encoding="utf-8")
                self.assertNotIn("<script", stored_svg.lower())
                self.assertNotIn("onload", stored_svg.lower())
                self.assertIn("青岚履约图", stored_svg)

                # Previewing multimodal SVG succeeds safely
                prev_svg = client.get(
                    f"/api/workspaces/{ws_id}/sources/{svg_rec['table_name']}/preview?actor_bu=ecom_bu&stage=raw"
                )
                self.assertEqual(prev_svg.status_code, 200, msg=prev_svg.text)
                self.assertEqual(prev_svg.json()["rows"][0]["mime_type"], "image/svg+xml")

                # 2. PNG upload via base64 + dimension detection
                png_b64 = base64.b64encode(_make_minimal_png_bytes(16, 8)).decode("ascii")
                png_up = client.post(
                    f"/api/workspaces/{ws_id}/uploads",
                    json={
                        "filename": "dashboard_snapshot.png",
                        "content_base64": f"data:image/png;base64,{png_b64}",
                        "bu_id": "ecom_bu",
                        "kind": "auto",
                    },
                )
                self.assertEqual(png_up.status_code, 201, msg=png_up.text)
                self.assertEqual(png_up.json()["kind"], "png")
                self.assertIn("16x8", png_up.json()["snippet"])

                # 3. PDF upload via multipart
                pdf_up = client.post(
                    f"/api/workspaces/{ws_id}/uploads",
                    files={"file": ("q4_policy.pdf", b"%PDF-1.4\n%Qinglan Q4\n%%EOF\n", "application/pdf")},
                    data={"bu_id": "fin_bu", "kind": "auto"},
                )
                self.assertEqual(pdf_up.status_code, 201, msg=pdf_up.text)
                self.assertEqual(pdf_up.json()["kind"], "pdf")

                # 4. Path traversal & DTD/ENTITY SVG fail closed with 400!
                self.assertEqual(
                    client.post(
                        f"/api/workspaces/{ws_id}/uploads",
                        json={"filename": "../evil.svg", "content_text": "<svg/>", "bu_id": "ecom_bu"},
                    ).status_code,
                    400,
                )
                self.assertEqual(
                    client.post(
                        f"/api/workspaces/{ws_id}/uploads",
                        json={
                            "filename": "xxe.svg",
                            "content_text": '<!DOCTYPE svg [<!ENTITY xxe "bad">]><svg/>',
                            "bu_id": "ecom_bu",
                        },
                    ).status_code,
                    400,
                )

                # 5. POST /kb/assets rejects extra keys (422) and links source_upload_id cleanly (201)
                self.assertEqual(
                    client.post(
                        f"/api/workspaces/{ws_id}/kb/assets",
                        json={
                            "title_zh": "非法额外字段",
                            "asset_kind": "glossary",
                            "summary_zh": "test",
                            "content_md": "test",
                            "unexpected_key": 123,
                        },
                    ).status_code,
                    422,
                )
                created = client.post(
                    f"/api/workspaces/{ws_id}/kb/assets",
                    json={
                        "title_zh": "青岚逆向退货履约流程图.svg",
                        "asset_kind": "doc_multimodal",
                        "library_scope": "shared",
                        "summary_zh": "关联上传的 SVG 履约图并纳入 BM25 检索",
                        "content_md": "# 逆向退货履约图\n说明顺丰逆向换货与仓配节点。",
                        "access_tier": "SHARED_CONTRACT",
                        "owner_bu": "federation_mediator",
                        "bound_tables": ["ods_wms_logistics_cost_raw"],
                        "bound_fields": ["order_key"],
                        "keywords": ["逆向履约图", "顺丰换货"],
                        "source_upload_id": svg_rec["upload_id"],
                    },
                )
                self.assertEqual(created.status_code, 201, msg=created.text)
                asset = created.json()
                self.assertEqual(asset["source_ref"], f"upload:{svg_rec['upload_id']}")
                self.assertTrue(asset["media_svg"].startswith("<svg"))
                self.assertEqual(asset["mime_type"], "image/svg+xml")

                # Immediately searchable via BM25 & emitted SSE kb_catalog_updated!
                hits = client.get(
                    f"/api/workspaces/{ws_id}/kb/search",
                    params={"q": "逆向履约图 顺丰换货"},
                ).json()["hits"]
                self.assertEqual(hits[0]["asset_id"], asset["asset_id"])
                sse_text = client.get(f"/api/workspaces/{ws_id}/events?once=true").text
                self.assertIn("event: kb_catalog_updated", sse_text)

    def test_04_obsidian_knowledge_graph_fields_expansion_and_pep_locks(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cantir_kb_graph_") as td:
            app = create_app(data_dir=Path(td))
            with TestClient(app) as client:
                ws_id = client.post("/api/workspaces", json={"name": "Obsidian Graph WS"}).json()[
                    "workspace_id"
                ]
                self.assertEqual(client.post(f"/api/workspaces/{ws_id}/seed", json={"seed": 42}).status_code, 200)

                # 1. Default graph (include_fields=false) for Finance BU analyst
                g_fin = client.get(
                    f"/api/workspaces/{ws_id}/kb/graph?actor_bu=fin_bu&actor_role=bu_analyst&include_fields=false"
                )
                self.assertEqual(g_fin.status_code, 200, msg=g_fin.text)
                gf = g_fin.json()
                self.assertFalse(gf["include_fields"])
                self.assertEqual(gf["stats"]["field_count"], 0)
                self.assertEqual(gf["stats"]["table_count"], 11)
                self.assertEqual(gf["stats"]["model_count"], 2)
                self.assertEqual(gf["stats"]["glossary_count"], 4)
                self.assertEqual(gf["stats"]["doc_count"], 2)
                self.assertEqual(gf["stats"]["node_count"], len(gf["nodes"]))
                self.assertEqual(gf["stats"]["edge_count"], len(gf["edges"]))

                nodes_by_id = {n["id"]: n for n in gf["nodes"]}
                # Verify PEP locked flags for fin_bu:
                # - E-commerce PRIVATE_NEVER_CROSS & ungranted ELEVATION_GATED -> locked=True!
                self.assertTrue(nodes_by_id["table:ods_ch_order_events_raw"]["locked"])
                self.assertTrue(nodes_by_id["table:ecom_sku_supplier_cost"]["locked"])
                # - Finance own tables & shared tables -> locked=False!
                self.assertFalse(nodes_by_id["table:fin_recognized_rev_gl"]["locked"])
                self.assertFalse(nodes_by_id["table:fin_company_pnl"]["locked"])
                self.assertFalse(nodes_by_id["table:dim_channel_campaign_map_dirty"]["locked"])

                # Verify canonical join_key, defines_concept, documents, restricted_boundary edges exist!
                edge_kinds = {e["kind"] for e in gf["edges"]}
                for expected_kind in (
                    "join_key",
                    "defines_concept",
                    "documents",
                    "cleanses_into",
                    "owned_by",
                    "restricted_boundary",
                ):
                    self.assertIn(expected_kind, edge_kinds)

                join_labels = {e["label_zh"] for e in gf["edges"] if e["kind"] == "join_key"}
                self.assertIn("按 渠道/月份 关联", join_labels)
                self.assertIn("按 订单号 关联", join_labels)
                self.assertIn("按 投放活动 关联", join_labels)
                self.assertIn("按 订单号/SKU 关联", join_labels)
                self.assertIn("按 SKU 关联", join_labels)
                self.assertTrue(
                    all(e["dashed"] for e in gf["edges"] if e["kind"] == "restricted_boundary")
                )

                # 2. Issuing an active org elevation grant unlocks ecom_sku_supplier_cost dynamically!
                gr = client.post(
                    f"/api/workspaces/{ws_id}/org/grants?actor_bu=ecom_bu&actor_role=org_admin",
                    json={
                        "target_table": "ecom_sku_supplier_cost",
                        "grantee_bu": "fin_bu",
                        "granted_by": "陈明",
                        "reason_zh": "图谱联调授权测试",
                    },
                )
                self.assertEqual(gr.status_code, 201)
                gf_after = client.get(
                    f"/api/workspaces/{ws_id}/kb/graph?actor_bu=fin_bu&actor_role=bu_analyst"
                ).json()
                nodes_after = {n["id"]: n for n in gf_after["nodes"]}
                self.assertFalse(nodes_after["table:ecom_sku_supplier_cost"]["locked"])
                # PRIVATE_NEVER_CROSS stays hard-locked!
                self.assertTrue(nodes_after["table:ods_ch_order_events_raw"]["locked"])

                # 3. expand_node_id selectively expands fields + links governing glossaries to fields!
                g_exp = client.get(
                    f"/api/workspaces/{ws_id}/kb/graph",
                    params={
                        "actor_bu": "federation_mediator",
                        "actor_role": "bu_analyst",
                        "expand_node_id": "model:kbe_baseline_rev_recognition",
                    },
                ).json()
                self.assertTrue(g_exp["include_fields"])
                self.assertGreater(g_exp["stats"]["field_count"], 0)
                exp_node_ids = {n["id"] for n in g_exp["nodes"]}
                self.assertIn("field:fin_net_revenue_wan", exp_node_ids)
                self.assertIn("field:gmv_paid_wan", exp_node_ids)
                self.assertTrue(
                    any(
                        e["kind"] == "has_field"
                        and e["source"] == "model:kbe_baseline_rev_recognition"
                        and e["target"] == "field:fin_net_revenue_wan"
                        for e in g_exp["edges"]
                    )
                )
                self.assertTrue(
                    any(
                        e["kind"] == "defines_concept"
                        and e["source"] == "asset:kba_glossary_rev_bridge"
                        and e["target"] == "field:fin_net_revenue_wan"
                        for e in g_exp["edges"]
                    )
                )

                # 4. include_fields=true expands fields across tables & models
                g_all_fields = client.get(
                    f"/api/workspaces/{ws_id}/kb/graph?actor_bu=federation_mediator&actor_role=super_admin&include_fields=true"
                ).json()
                self.assertGreater(g_all_fields["stats"]["field_count"], g_exp["stats"]["field_count"])
                self.assertTrue(all(not n["locked"] for n in g_all_fields["nodes"]))

                # 5. Scoped graph never produces dangling edges
                g_scoped = client.get(
                    f"/api/workspaces/{ws_id}/kb/graph?actor_bu=ecom_bu&library_scope=ecom_bu"
                ).json()
                scoped_ids = {n["id"] for n in g_scoped["nodes"]}
                for edge in g_scoped["edges"]:
                    self.assertIn(edge["source"], scoped_ids)
                    self.assertIn(edge["target"], scoped_ids)

    def test_05_new_mcp_tools_bm25_graph_pep_and_sse_emitted_at(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cantir_kb_mcp2_") as td:
            app = create_app(data_dir=Path(td))
            with TestClient(app) as client:
                ws_id = client.post("/api/workspaces", json={"name": "KB v2 MCP Tools WS"}).json()[
                    "workspace_id"
                ]
                self.assertEqual(client.post(f"/api/workspaces/{ws_id}/seed", json={"seed": 42}).status_code, 200)

                # Add a PRIVATE_NEVER_CROSS fin_bu glossary to verify MCP zero-leakage!
                client.post(
                    f"/api/workspaces/{ws_id}/kb/assets",
                    json={
                        "title_zh": "财务内部现金流敏感规则",
                        "asset_kind": "glossary",
                        "library_scope": "fin_bu",
                        "summary_zh": "包含敏感词 MCPFINSECRET403",
                        "content_md": "MCPFINSECRET403 仅限财务部访问。",
                        "access_tier": "PRIVATE_NEVER_CROSS",
                        "owner_bu": "fin_bu",
                        "keywords": ["MCPFINSECRET403"],
                    },
                )

                policy = app.state.policy
                fin_tok = policy.mint_token(workspace_id=ws_id, bu_id="fin_bu")
                ecom_tok = policy.mint_token(workspace_id=ws_id, bu_id="ecom_bu")
                # Even an MCP token with actor_role="super_admin" MUST stay strictly scoped to ecom_bu!
                ecom_sa_tok = policy.mint_token(
                    workspace_id=ws_id, bu_id="ecom_bu", actor_role="super_admin"
                )

                # 1. kb_search_knowledge over /mcp/bu-ecommerce returns compact hits (no inline metadata_json, <6,000 chars)
                #    while REST GET /kb/search preserves full metadata_json + bound_tables!
                r_search = client.post(
                    "/mcp/bu-ecommerce",
                    headers=_mcp_headers(ecom_tok),
                    json={
                        "jsonrpc": "2.0",
                        "id": 101,
                        "method": "tools/call",
                        "params": {
                            "name": "kb_search_knowledge",
                            "arguments": {"query": "V5 V6 VIP", "library_scope": "all", "limit": 5},
                        },
                    },
                )
                self.assertEqual(r_search.status_code, 200)
                s_raw = r_search.json()["result"]["content"][0]["text"]
                self.assertLess(len(s_raw), 6000)
                s_body = json.loads(s_raw)
                self.assertTrue(s_body["ok"])
                self.assertEqual(s_body["engine"], "sqlite_fts5_bm25")
                self.assertEqual(s_body["verified_bu_id"], "ecom_bu")
                self.assertTrue(s_body["audit_receipt_id"].startswith("aud_"))
                self.assertGreater(s_body["total_hits"], 0)
                top_hit = s_body["hits"][0]
                self.assertEqual(top_hit["asset_id"], "kba_glossary_vip_v5_v6")
                self.assertNotIn("metadata_json", top_hit)
                for req_key in ("asset_id", "title_zh", "asset_kind", "library_scope", "snippet", "bm25_score", "version"):
                    self.assertIn(req_key, top_hit)

                # REST GET /kb/search still returns full metadata_json + bound_tables
                rest_search = client.get(
                    f"/api/workspaces/{ws_id}/kb/search?q=V5+V6+VIP&actor_bu=ecom_bu&actor_role=bu_analyst&limit=5"
                )
                self.assertEqual(rest_search.status_code, 200)
                rest_top = rest_search.json()["hits"][0]
                self.assertEqual(rest_top["asset_id"], "kba_glossary_vip_v5_v6")
                self.assertIn("schema_version", rest_top["metadata_json"])
                self.assertIn("ods_ch_order_events_raw", rest_top["bound_tables"])

                # 2. Parameter spoofing on kb_search_knowledge -> BLOCKED!
                r_spoof = client.post(
                    "/mcp/bu-ecommerce",
                    headers=_mcp_headers(ecom_tok),
                    json={
                        "jsonrpc": "2.0",
                        "id": 102,
                        "method": "tools/call",
                        "params": {
                            "name": "kb_search_knowledge",
                            "arguments": {"query": "MCPFINSECRET403", "requested_bu_id": "fin_bu"},
                        },
                    },
                )
                spoof_body = json.loads(r_spoof.json()["result"]["content"][0]["text"])
                self.assertTrue(spoof_body["blocked"])
                self.assertEqual(spoof_body["reason_code"], "llm_bu_param_spoofing_rejected")

                # 3. Cross-BU private asset zero-leakage over MCP (even with super_admin role in token!)
                r_leak = client.post(
                    "/mcp/bu-ecommerce",
                    headers=_mcp_headers(ecom_sa_tok),
                    json={
                        "jsonrpc": "2.0",
                        "id": 103,
                        "method": "tools/call",
                        "params": {
                            "name": "kb_search_knowledge",
                            "arguments": {"query": "MCPFINSECRET403"},
                        },
                    },
                )
                leak_body = json.loads(r_leak.json()["result"]["content"][0]["text"])
                self.assertTrue(leak_body["ok"])
                self.assertEqual(leak_body["total_hits"], 0)

                # Owner fin_bu CAN retrieve its own private glossary via MCP
                r_owner = client.post(
                    "/mcp/bu-finance",
                    headers=_mcp_headers(fin_tok),
                    json={
                        "jsonrpc": "2.0",
                        "id": 104,
                        "method": "tools/call",
                        "params": {
                            "name": "kb_search_knowledge",
                            "arguments": {"query": "MCPFINSECRET403"},
                        },
                    },
                )
                owner_body = json.loads(r_owner.json()["result"]["content"][0]["text"])
                self.assertEqual(owner_body["total_hits"], 1)

                # 4. kb_get_knowledge_graph over /mcp/bu-finance returns PEP-locked graph + join_keys!
                r_graph = client.post(
                    "/mcp/bu-finance",
                    headers=_mcp_headers(fin_tok),
                    json={
                        "jsonrpc": "2.0",
                        "id": 105,
                        "method": "tools/call",
                        "params": {
                            "name": "kb_get_knowledge_graph",
                            "arguments": {
                                "library_scope": "all",
                                "focus_node_id": "table:ods_ch_order_events_raw",
                            },
                        },
                    },
                )
                self.assertEqual(r_graph.status_code, 200)
                g_body = json.loads(r_graph.json()["result"]["content"][0]["text"])
                self.assertTrue(g_body["ok"])
                self.assertEqual(g_body["verified_bu_id"], "fin_bu")
                self.assertEqual(g_body["focus_node_id"], "table:ods_ch_order_events_raw")
                self.assertGreater(len(g_body["join_keys"]), 0)
                self.assertGreater(len(g_body["linked_concepts"]), 0)
                g_nodes = {n["id"]: n for n in g_body["nodes"]}
                self.assertTrue(g_nodes["table:ods_ch_order_events_raw"]["locked"])

                # 5. Verify SSE kb_ui_focus payloads include exact tabs, highlights, AND ISO UTC `emitted_at`!
                sse_text = client.get(f"/api/workspaces/{ws_id}/events?once=true&actor_bu=federation_mediator&actor_role=super_admin").text
                focus_by_tool: dict[str, dict] = {}
                for block in sse_text.split("\n\n"):
                    if "event: kb_ui_focus" in block:
                        for line in block.splitlines():
                            if line.startswith("data: "):
                                env = json.loads(line[6:])
                                payload = env["payload"]
                                self.assertTrue(env.get("created_at"))
                                self.assertTrue(payload.get("emitted_at"))
                                focus_by_tool[payload["tool_name"]] = payload

                self.assertIn("kb_search_knowledge", focus_by_tool)
                self.assertEqual(focus_by_tool["kb_search_knowledge"]["view"], "kb_library")
                self.assertEqual(focus_by_tool["kb_search_knowledge"]["tab"], "catalog")
                self.assertIn("kb_get_knowledge_graph", focus_by_tool)
                self.assertEqual(focus_by_tool["kb_get_knowledge_graph"]["view"], "kb_library")
                self.assertEqual(focus_by_tool["kb_get_knowledge_graph"]["tab"], "graph")
                self.assertEqual(
                    focus_by_tool["kb_get_knowledge_graph"]["highlight_node_id"],
                    "table:ods_ch_order_events_raw",
                )

    def test_06_kb_asset_full_read_pep_catalog_lightweight_revision_and_zero_write_locks(self) -> None:
        from contextox.data_seed import seed_finance_ecom_v2
        from contextox.store import GovernanceStore, StoreNotFoundError, StorePermissionError

        with tempfile.TemporaryDirectory(prefix="cantir_kb_perf_gov_") as td:
            store = GovernanceStore(Path(td))
            try:
                ws = store.create_workspace(name="Perf & Gov Test")
                ws_id = ws.workspace_id
                rev0 = store.get_workspace_revision(ws_id)
                self.assertEqual(rev0, 1)

                ds_dir = store.workspace_dataset_dir(ws_id)
                manifest = seed_finance_ecom_v2(ds_dir, seed=42)
                store.register_seed_manifest(ws_id, ds_dir, manifest)
                rev1 = store.get_workspace_revision(ws_id)
                self.assertGreater(rev1, rev0)

                # 1. get_kb_asset returns FULL content_md (V5/V6 table + Q4 Memo) & sanitized SVG
                vip = store.get_kb_asset(
                    ws_id, "kba_glossary_vip_v5_v6", actor_bu="federation_mediator", actor_role="bu_analyst"
                )
                self.assertIn("资深露营家", vip.content_md)
                self.assertIn("黑金装备官", vip.content_md)
                self.assertIn("41%", vip.content_md)
                self.assertIn("T+30 退货豁免", vip.content_md)

                memo = store.get_kb_asset(
                    ws_id, "kba_doc_q4_budget_memo", actor_bu="fin_bu", actor_role="bu_analyst"
                )
                self.assertIn("15%–20%", memo.content_md)
                self.assertIn("25%", memo.content_md)
                self.assertIn("跨部门协同", memo.content_md)

                arch = store.get_kb_asset(
                    ws_id, "kba_multimodal_channel_arch", actor_bu="ecom_bu", actor_role="bu_analyst"
                )
                self.assertIn("<svg", arch.media_svg)
                self.assertNotIn("<script", arch.media_svg.lower())

                with self.assertRaises(StoreNotFoundError):
                    store.get_kb_asset(ws_id, "kba_does_not_exist")

                # 2. Strict PEP on PRIVATE_NEVER_CROSS asset via get_kb_asset
                priv = store.create_kb_asset(
                    workspace_id=ws_id,
                    title_zh="财务绝密现金流红线",
                    asset_kind="glossary",
                    library_scope="fin_bu",
                    summary_zh="绝密条款",
                    content_md="CFO_CONFIDENTIAL_RUNWAY_FLOOR_999",
                    access_tier="PRIVATE_NEVER_CROSS",
                    owner_bu="fin_bu",
                )
                rev2 = store.get_workspace_revision(ws_id)
                self.assertGreater(rev2, rev1)

                # Owner BU and super_admin can read full content
                owner_read = store.get_kb_asset(ws_id, priv.asset_id, actor_bu="fin_bu", actor_role="bu_analyst")
                self.assertIn("CFO_CONFIDENTIAL_RUNWAY_FLOOR_999", owner_read.content_md)
                sa_read = store.get_kb_asset(ws_id, priv.asset_id, actor_bu="ecom_bu", actor_role="super_admin")
                self.assertIn("CFO_CONFIDENTIAL_RUNWAY_FLOOR_999", sa_read.content_md)

                # Cross-BU & federation_mediator MUST fail closed with UNIFORM 404 (no existence/owner/tier oracle)!
                with self.assertRaises(StoreNotFoundError) as cm_missing:
                    store.get_kb_asset(ws_id, "kba_missing_oracle_probe", actor_bu="ecom_bu", actor_role="bu_analyst")
                for bad_bu in ("ecom_bu", "federation_mediator"):
                    with self.assertRaises(StoreNotFoundError) as cm_hidden:
                        store.get_kb_asset(ws_id, priv.asset_id, actor_bu=bad_bu, actor_role="bu_analyst")
                    self.assertEqual(cm_hidden.exception.code, cm_missing.exception.code)
                    self.assertNotIn("fin_bu", cm_hidden.exception.message)
                    self.assertNotIn("PRIVATE_NEVER_CROSS", cm_hidden.exception.message)

                # 3. get_kb_catalog(include_content=False) omits bulky content_md/media_svg while default preserves them
                cat_full = store.get_kb_catalog(ws_id, actor_bu="federation_mediator", include_content=True)
                cat_lite = store.get_kb_catalog(ws_id, actor_bu="federation_mediator", include_content=False)
                self.assertEqual(len(cat_full.glossary_assets), len(cat_lite.glossary_assets))
                self.assertEqual(len(cat_full.doc_multimodal_assets), len(cat_lite.doc_multimodal_assets))
                self.assertTrue(any(len(a.content_md) > 100 for a in cat_full.glossary_assets))
                self.assertTrue(any("<svg" in a.media_svg for a in cat_full.doc_multimodal_assets))
                self.assertTrue(all(a.content_md == "" and a.media_svg == "" for a in cat_lite.glossary_assets))
                self.assertTrue(all(a.content_md == "" and a.media_svg == "" for a in cat_lite.doc_multimodal_assets))

                # 4. Steady-state GET read paths MUST perform ZERO SQLite write transactions (`_tx`) and NOT bump revision!
                orig_tx = store._tx
                tx_calls: list[bool] = []

                def _guarded_tx(*, immediate: bool = False):
                    tx_calls.append(immediate)
                    return orig_tx(immediate=immediate)

                store._tx = _guarded_tx  # type: ignore[method-assign]
                try:
                    store.get_kb_catalog(ws_id, actor_bu="federation_mediator")
                    store.list_kb_entries(ws_id)
                    store.get_kb_entry(ws_id, "kbe_baseline_rev_recognition")
                    store.search_kb_bm25(ws_id, query="V5 V6 会员", actor_bu="federation_mediator")
                    store.build_org_overview(ws_id)
                    store.build_kb_graph(ws_id, actor_bu="fin_bu", include_fields=True)
                    store.get_kb_asset(ws_id, "kba_glossary_vip_v5_v6", actor_bu="ecom_bu")
                    store.get_kb_pipeline_state(ws_id)
                finally:
                    store._tx = orig_tx  # type: ignore[method-assign]
                self.assertEqual(tx_calls, [], msg="Steady-state read paths must NOT acquire SQLite write locks!")
                self.assertEqual(store.get_workspace_revision(ws_id), rev2)
            finally:
                store.close()

    def test_07_visible_to_cross_bu_uploads_locked_graph_and_unified_kb_approvals(self) -> None:
        from contextox.data_seed import seed_finance_ecom_v2
        from contextox.store import (
            GovernanceStore,
            StorePermissionError,
            StoreValidationError,
        )

        with tempfile.TemporaryDirectory(prefix="cantir_kb_vis_gov_") as td:
            store = GovernanceStore(Path(td))
            try:
                ws = store.create_workspace(name="Visibility & Approval Hardening WS")
                ws_id = ws.workspace_id
                ds_dir = store.workspace_dataset_dir(ws_id)
                manifest = seed_finance_ecom_v2(ds_dir, seed=42)
                store.register_seed_manifest(ws_id, ds_dir, manifest)

                # 1. Cross-BU private upload isolation + PII masking in snippets + owner-only snippets
                fin_priv_csv = store.save_uploaded_file(
                    workspace_id=ws_id,
                    filename="fin_secret_payroll.csv",
                    raw_bytes=b"dept,exec_payroll,company_net_income_wan,note\nFIN,987654,123456,internal\n",
                    bu_id="fin_bu",
                    access_tier="PRIVATE_NEVER_CROSS",
                )
                self.assertNotIn("987654", fin_priv_csv.snippet)
                self.assertNotIn("123456", fin_priv_csv.snippet)
                self.assertIn("[绝密脱敏]", fin_priv_csv.snippet)

                fin_priv_svg = store.save_uploaded_file(
                    workspace_id=ws_id,
                    filename="fin_secret_chart.svg",
                    raw_bytes=b'<svg xmlns="http://www.w3.org/2000/svg"><text>FIN_TOP_SECRET</text></svg>',
                    bu_id="fin_bu",
                    access_tier="PRIVATE_NEVER_CROSS",
                )
                fin_shared_csv = store.save_uploaded_file(
                    workspace_id=ws_id,
                    filename="fin_shared_calendar.csv",
                    raw_bytes=b"month,quarter\n2026-10,Q4\n",
                    bu_id="fin_bu",
                    access_tier="SHARED_CONTRACT",
                )

                # ecom_bu MUST see ZERO trace of fin_bu's PRIVATE_NEVER_CROSS uploads in pipeline, catalog, sources, graph!
                ecom_pipe = store.get_kb_pipeline_state(ws_id, actor_bu="ecom_bu", actor_role="bu_analyst")
                ecom_upl_by_id = {u.upload_id: u for u in ecom_pipe.uploads}
                self.assertNotIn(fin_priv_csv.upload_id, ecom_upl_by_id)
                self.assertNotIn(fin_priv_svg.upload_id, ecom_upl_by_id)
                # Shared upload IS visible to ecom_bu, but its snippet is OMITTED for non-owners!
                self.assertIn(fin_shared_csv.upload_id, ecom_upl_by_id)
                self.assertEqual(ecom_upl_by_id[fin_shared_csv.upload_id].snippet, "")

                fin_pipe = store.get_kb_pipeline_state(ws_id, actor_bu="fin_bu", actor_role="bu_analyst")
                fin_upl_by_id = {u.upload_id: u for u in fin_pipe.uploads}
                self.assertIn(fin_priv_csv.upload_id, fin_upl_by_id)
                self.assertIn("2026-10", fin_upl_by_id[fin_shared_csv.upload_id].snippet)

                ecom_cat = store.get_kb_catalog(ws_id, actor_bu="ecom_bu", actor_role="bu_analyst")
                self.assertNotIn(fin_priv_csv.table_name, {t.table_name for t in ecom_cat.inbox_tables})
                self.assertNotIn(fin_priv_csv.upload_id, {u.upload_id for u in ecom_cat.inbox_uploads})
                self.assertNotIn(
                    fin_priv_csv.table_name,
                    {s.table_name for s in store.annotate_sources_for_bu(ws_id, "ecom_bu")},
                )

                # create_kb_asset(source_upload_id=...) blocks cross-BU theft AND tier downgrade!
                with self.assertRaises(StorePermissionError):
                    store.create_kb_asset(
                        workspace_id=ws_id,
                        title_zh="盗取财务密图",
                        asset_kind="doc_multimodal",
                        library_scope="ecom_bu",
                        summary_zh="尝试引用财务绝密上传",
                        content_md="stolen",
                        access_tier="SHARED_CONTRACT",
                        owner_bu="ecom_bu",
                        source_upload_id=fin_priv_svg.upload_id,
                        caller_bu="ecom_bu",
                    )
                with self.assertRaises(StorePermissionError):
                    store.create_kb_asset(
                        workspace_id=ws_id,
                        title_zh="降级发布财务密图",
                        asset_kind="doc_multimodal",
                        library_scope="shared",
                        summary_zh="尝试降级为共享",
                        content_md="downgrade",
                        access_tier="SHARED_CONTRACT",
                        owner_bu="fin_bu",
                        source_upload_id=fin_priv_svg.upload_id,
                        caller_bu="fin_bu",
                    )

                # 2. Locked graph strips row_count from metadata_json and blocks locked field expansion!
                g_fin = store.build_kb_graph(
                    ws_id,
                    actor_bu="fin_bu",
                    actor_role="bu_analyst",
                    expand_node_id="table:ods_ch_order_events_raw",
                )
                g_nodes = {n.id: n for n in g_fin.nodes}
                locked_node = g_nodes["table:ods_ch_order_events_raw"]
                self.assertTrue(locked_node.locked)
                self.assertNotIn("row_count", locked_node.metadata_json)
                self.assertEqual(locked_node.bound_fields, [])
                self.assertEqual(g_fin.stats.field_count, 0)
                # ecom_bu graph MUST NOT show fin_bu's PRIVATE_NEVER_CROSS upload!
                g_ecom = store.build_kb_graph(ws_id, actor_bu="ecom_bu", actor_role="bu_analyst")
                self.assertNotIn(f"table:{fin_priv_csv.table_name}", {n.id for n in g_ecom.nodes})

                # 3. Unified KB approval enforcement: no super_admin shortcut, no cross-BU proxy confirm
                self.assertFalse(hasattr(store, "super_admin_quick_confirm_kb"))
                draft = store.get_or_create_kb_schema_draft(ws_id)
                pushed = store.push_kb_schema_for_review(workspace_id=ws_id, schema_sha256=draft.schema_sha256)

                with self.assertRaises(StorePermissionError):
                    store.confirm_kb_schema_business(
                        workspace_id=ws_id,
                        actor_bu="fin_bu",
                        decision="approved",
                        version=pushed.version,
                        schema_sha256=pushed.schema_sha256,
                        caller_bu="ecom_bu",
                        caller_role="bu_analyst",
                    )
                with self.assertRaises(StorePermissionError):
                    store.confirm_kb_schema_business(
                        workspace_id=ws_id,
                        actor_bu="fin_bu",
                        decision="approved",
                        version=pushed.version,
                        schema_sha256=pushed.schema_sha256,
                        caller_bu="fin_bu",
                        caller_role="super_admin",
                    )

                store.confirm_kb_schema_business(
                    workspace_id=ws_id,
                    actor_bu="fin_bu",
                    decision="approved",
                    version=pushed.version,
                    schema_sha256=pushed.schema_sha256,
                    caller_bu="fin_bu",
                    caller_role="bu_analyst",
                )
                store.confirm_kb_schema_business(
                    workspace_id=ws_id,
                    actor_bu="ecom_bu",
                    decision="approved",
                    version=pushed.version,
                    schema_sha256=pushed.schema_sha256,
                    caller_bu="ecom_bu",
                    caller_role="bu_analyst",
                )
                with self.assertRaises(StoreValidationError):
                    store.final_approve_kb_merge(
                        workspace_id=ws_id,
                        actor_role="super_admin",
                        approver_name="超管越权",
                        version=pushed.version,
                        schema_sha256=pushed.schema_sha256,
                    )

                # Canvas blocks tables whose post_silver_tier is PRIVATE_NEVER_CROSS with 403 StorePermissionError!
                with self.assertRaises(StorePermissionError):
                    store.update_workspace_canvas_tables(workspace_id=ws_id, tables=["fin_company_pnl"])
            finally:
                store.close()

    def test_08_fts5_pep_starvation_pagination_ego_graph_svg_xlsx_and_scenario_packs(self) -> None:
        import io
        import warnings
        import zipfile
        from pydantic import ValidationError

        from contextox.scenarios import list_scenario_packs, load_scenario_pack
        from contextox.scenarios.pack import CleansingOpSpec
        from contextox.store import GovernanceStore, StoreValidationError, _sanitize_svg_text

        # 1. ScenarioPack loads qinglan + ai_finops cleanly and rejects raw SQL!
        packs = list_scenario_packs()
        self.assertIn("qinglan", packs)
        self.assertIn("ai_finops", packs)
        ql = load_scenario_pack("qinglan")
        af = load_scenario_pack("ai_finops")
        self.assertEqual(ql.pack_id, "qinglan_outdoor_v1")
        self.assertEqual(af.pack_id, "ai_finops_v04")
        with self.assertRaises((ValidationError, ValueError)):
            CleansingOpSpec(
                op_id="bad_sql",
                table_name="orders",
                op="trim",
                column="order_id",
                params={"expr": "SELECT * FROM fin_company_pnl"},
            )

        # 2. Hardened XML AST SVG sanitizer blocks namespaced script, nested script, and entity JS URIs!
        ns_svg = (
            '<svg:svg xmlns:svg="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink">'
            "<svg:script>alert(1)</svg:script>"
            '<svg:foreignObject><div xmlns="http://www.w3.org/1999/xhtml">bad</div></svg:foreignObject>'
            '<svg:a xlink:href="&#x6a;avascript:alert(2)"><svg:rect width="10" height="10"/></svg:a>'
            '<svg:defs><svg:linearGradient id="g1"><svg:stop offset="0%" stop-color="#000"/></svg:linearGradient></svg:defs>'
            '<svg:rect width="20" height="20" fill="url(#g1)"/>'
            '<svg:use href="#g1"/>'
            '<svg:use href="https://evil.example/x.svg#p"/>'
            "</svg:svg>"
        )
        cleaned_svg = _sanitize_svg_text(ns_svg)
        self.assertNotIn("script", cleaned_svg.lower())
        self.assertNotIn("foreignobject", cleaned_svg.lower())
        self.assertNotIn("javascript", cleaned_svg.lower())
        self.assertNotIn("evil.example", cleaned_svg.lower())
        self.assertIn("url(#g1)", cleaned_svg)
        self.assertIn('href="#g1"', cleaned_svg)

        with self.assertRaises(ValueError):
            _sanitize_svg_text("<svg><scr<script/>ipt>alert(1)</script></svg>")

        # 3. Hardened XLSX parser: >256 col cap, DTD/ENTITY rejection, ParseError -> ValueError/400, forged ZIP bomb
        def _make_xlsx(sheet_xml: bytes, *, shared_xml: bytes | None = None, forge_size: bool = False) -> bytes:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
                if shared_xml is not None:
                    zf.writestr("xl/sharedStrings.xml", shared_xml)
            raw = bytearray(buf.getvalue())
            if forge_size:
                # Zero out uncompressed size fields in local & central headers to prove we don't trust header metadata
                raw[22:26] = b"\x01\x00\x00\x00"
            return bytes(raw)

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", ResourceWarning)
            with tempfile.TemporaryDirectory(prefix="cantir_kb_scale_") as td:
                store = GovernanceStore(Path(td))
                try:
                    ws = store.create_workspace(name="Scale & Ingest Hardening WS")
                    ws_id = ws.workspace_id

                    # >256 columns (ZZZZZ1 -> StoreValidationError / ValueError, zero OOM!)
                    wide_xlsx = _make_xlsx(
                        b'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                        b'<sheetData><row><c r="A1" t="inlineStr"><is><t>ok</t></is></c>'
                        b'<c r="ZZZZZ1" t="inlineStr"><is><t>boom</t></is></c></row></sheetData></worksheet>'
                    )
                    with self.assertRaises((StoreValidationError, ValueError)):
                        store.save_uploaded_file(workspace_id=ws_id, filename="wide.xlsx", raw_bytes=wide_xlsx, bu_id="ecom_bu")

                    # DTD / ENTITY inside XLSX -> rejected
                    xxe_xlsx = _make_xlsx(b'<!DOCTYPE worksheet [<!ENTITY x "y">]><worksheet/>')
                    with self.assertRaises((StoreValidationError, ValueError)):
                        store.save_uploaded_file(workspace_id=ws_id, filename="xxe.xlsx", raw_bytes=xxe_xlsx, bu_id="ecom_bu")

                    # Corrupt XML -> ET.ParseError mapped to StoreValidationError/ValueError (HTTP 400)
                    corrupt_xlsx = _make_xlsx(b"<worksheet><broken")
                    with self.assertRaises((StoreValidationError, ValueError)):
                        store.save_uploaded_file(workspace_id=ws_id, filename="corrupt.xlsx", raw_bytes=corrupt_xlsx, bu_id="ecom_bu")

                    # Streaming unzip cap blocks >10MiB entry even if compressed tightly (<20KB zip)
                    huge_sheet = b'<worksheet><sheetData><row><c r="A1"><v>' + (b"A" * (11 * 1024 * 1024)) + b"</v></c></row></sheetData></worksheet>"
                    bomb_xlsx = _make_xlsx(huge_sheet)
                    self.assertLess(len(bomb_xlsx), 200_000)  # tiny compressed bomb!
                    with self.assertRaises((StoreValidationError, ValueError)):
                        store.save_uploaded_file(workspace_id=ws_id, filename="bomb.xlsx", raw_bytes=bomb_xlsx, bu_id="ecom_bu")

                    # 4. FTS5 PEP starvation fix + catalog pagination + focused ego-graph cap (max_nodes)
                    for i in range(120):
                        store.create_kb_asset(
                            workspace_id=ws_id,
                            title_zh=f"财务绝密文档 STARVEKEY99 #{i}",
                            asset_kind="glossary",
                            library_scope="fin_bu",
                            summary_zh="STARVEKEY99 财务绝密条款",
                            content_md="STARVEKEY99 STARVEKEY99 仅财务部可见",
                            access_tier="PRIVATE_NEVER_CROSS",
                            owner_bu="fin_bu",
                            keywords=["STARVEKEY99"],
                        )
                    shared_needle = store.create_kb_asset(
                        workspace_id=ws_id,
                        title_zh="跨部门共享口径 STARVEKEY99",
                        asset_kind="glossary",
                        library_scope="shared",
                        summary_zh="STARVEKEY99 共享术语",
                        content_md="STARVEKEY99 公开共享规范",
                        access_tier="SHARED_CONTRACT",
                        owner_bu="federation_mediator",
                        keywords=["STARVEKEY99"],
                    )

                    # Without SQL-level PEP filter before LIMIT, 120 fin_bu private rows would starve ecom_bu to 0 hits!
                    ecom_hits = store.search_kb_bm25(ws_id, query="STARVEKEY99", actor_bu="ecom_bu", limit=5)
                    self.assertEqual([h.asset_id for h in ecom_hits], [shared_needle.asset_id])

                    # Paginated get_kb_catalog(limit, cursor)
                    p1 = store.get_kb_catalog(ws_id, actor_bu="fin_bu", include_content=False, limit=5, cursor="0")
                    p2 = store.get_kb_catalog(ws_id, actor_bu="fin_bu", include_content=False, limit=5, cursor="5")
                    ids1 = [a.asset_id for a in p1.glossary_assets + p1.doc_multimodal_assets]
                    ids2 = [a.asset_id for a in p2.glossary_assets + p2.doc_multimodal_assets]
                    self.assertEqual(len(ids1), 5)
                    self.assertEqual(len(ids2), 5)
                    self.assertTrue(set(ids1).isdisjoint(set(ids2)))
                    with self.assertRaises(StoreValidationError):
                        store.get_kb_catalog(ws_id, actor_bu="fin_bu", cursor="-1")

                    # Focused ego-graph caps >120 assets cleanly to <= max_nodes with zero dangling edges!
                    g_capped = store.build_kb_graph(
                        ws_id,
                        actor_bu="fin_bu",
                        actor_role="bu_analyst",
                        max_nodes=35,
                        focus_node_id=f"asset:{shared_needle.asset_id}",
                    )
                    self.assertLessEqual(len(g_capped.nodes), 35)
                    kept_ids = {n.id for n in g_capped.nodes}
                    self.assertIn(f"asset:{shared_needle.asset_id}", kept_ids)
                    for edge in g_capped.edges:
                        self.assertIn(edge.source, kept_ids)
                        self.assertIn(edge.target, kept_ids)
                finally:
                    store.close()
            res_warns = [w for w in caught if issubclass(w.category, ResourceWarning)]
            self.assertEqual(res_warns, [], msg=f"Unexpected ResourceWarnings: {res_warns}")


if __name__ == "__main__":
    unittest.main()
