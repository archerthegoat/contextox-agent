"""Enterprise KB v2: SQL-filtered FTS5 BM25, focused Obsidian Graph, unified schema approvals, and views."""

from __future__ import annotations

from collections import deque
import hashlib
import hmac
import json
import re
import sqlite3
from typing import Any, Literal
from uuid import uuid4

from contextox.adapters.base import AccessTier, canonical_sha256, utc_now_rfc3339
from contextox.db import (
    StoreConflictError, StoreNotFoundError, StorePermissionError, StoreValidationError,
    _json_safe_value, _validate_id,
)
from contextox.governance import _MULTIMODAL_MIME_BY_KIND, GovernanceMixin, _sanitize_svg_text, visible_to
from contextox.models import (
    BuId, KbAssetKind, KbAssetRecord, KbBusinessConfirmResponse, KbBusinessReviewState,
    KbCanvasTablesResponse, KbCatalogResponse, KbCloneDraftResponse, KbConfirmDecision,
    KbConfirmationRecord, KbFinalApprovalState, KbFinalApproveResponse, KbGraphEdge,
    KbGraphEdgeKind, KbGraphNode, KbGraphNodeKind, KbGraphResponse, KbGraphStats,
    KbLibraryCounts, KbLibraryScope, KbLibraryScopeFilter, KbLineageConsumerNode, KbLineageEdge,
    KbLineageGraph, KbLineageKbNode, KbLineageSourceNode, KbLineageTransformNode,
    KbPipelineResponse, KbPipelineStepRecord, KbSavedViewDeleteResponse, KbSavedViewRecord,
    KbSchemaDraftRecord, KbSchemaField, KbSearchHit, KbViewDataColumn, KbViewType,
    KnowledgeBaseEntryRecord, OperatingBuId, PolicyAuditReceipt, Workspace,
)

_GRAPH_TIER_ZH = {"PRIVATE_NEVER_CROSS": "绝密不跨境", "ELEVATION_GATED": "审批脱敏可见", "BOUNDARY_AGGREGATE": "仅聚合可见", "SHARED_CONTRACT": "共享口径"}
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
_ASCII_TOKEN_RE = re.compile(r"[a-zA-Z0-9]+(?:_[a-zA-Z0-9]+)*")
_T_PLUS_NUM_RE = re.compile(r"\b([a-zA-Z])\+([0-9]+)\b")
_KB_DRAFT_TRANSITIONS = {
    ("draft", "push_review"): "in_review", ("in_review", "push_review"): "in_review",
    ("in_review", "reject"): "draft", ("in_review", "confirm_partial"): "in_review",
    ("in_review", "confirm_dual"): "business_confirmed", ("business_confirmed", "final_approve"): "merged",
}
_KB_SILVER_SQL = {
    "channel_sku": "SELECT e.channel_id, COALESCE(ch.channel_name_zh, e.channel_id), MIN(e.campaign_id), e.sku_key, CASE (TRY_CAST(RIGHT(e.sku_key, 5) AS INTEGER) % 3) WHEN 0 THEN '轻量冲锋衣' WHEN 1 THEN '露营装备' ELSE '徒步背包' END, TRUE, CAST(COUNT(*) AS BIGINT) AS order_count FROM silver_ecom.event_fact e LEFT JOIN silver_ecom.entity ch ON ch.entity_type = 'channel' AND ch.channel_id = e.channel_id WHERE e.event_type = 'ORDER' GROUP BY e.channel_id, ch.channel_name_zh, e.sku_key HAVING COUNT(*) >= 10 ORDER BY order_count DESC, e.channel_id ASC, e.sku_key ASC LIMIT ?",
    "rev_mktg": "WITH fin_piv AS (SELECT fiscal_month, channel_id, ROUND(SUM(CASE WHEN entry_category='GROSS_GMV_BILLING' THEN amount_wan ELSE 0 END),2) AS gmv_paid_wan, ROUND(ABS(SUM(CASE WHEN entry_category='PLATFORM_COUPON_CONTRA' THEN amount_wan ELSE 0 END)),2) AS coupon_contra_wan, ROUND(ABS(SUM(CASE WHEN entry_category='RETURN_RESERVE_T21' THEN amount_wan ELSE 0 END)),2) AS return_reserve_wan, ROUND(SUM(CASE WHEN entry_category='FIN_NET_RECOGNIZED_REVENUE' THEN amount_wan ELSE 0 END),2) AS fin_net_revenue_wan, ROUND(SUM(CASE WHEN entry_category='FIN_DIRECT_AD_BILLING' THEN amount_wan ELSE 0 END),2) AS ecom_ad_spend_wan, ROUND(SUM(CASE WHEN entry_category='FIN_TOTAL_ACCRUED_MKTG' THEN amount_wan ELSE 0 END),2) AS fin_accrued_mktg_wan, ROUND(SUM(CASE WHEN entry_category='CM2_CONTRIBUTION_MARGIN' THEN amount_wan ELSE 0 END),2) AS cm2_margin_wan FROM silver_fin.ledger_entry WHERE row_count >= 10 GROUP BY fiscal_month, channel_id), ecom_piv AS (SELECT fiscal_month, channel_id, ROUND(SUM(CASE WHEN entry_category='ECOM_VALID_SALES' THEN amount_wan ELSE 0 END),2) AS valid_order_wan, ROUND(ABS(SUM(CASE WHEN entry_category='POST_DELIVERY_RETURN_T8_T21' THEN amount_wan ELSE 0 END)),2) AS post_t21_return_wan FROM silver_ecom.ledger_entry WHERE row_count >= 10 GROUP BY fiscal_month, channel_id) SELECT f.fiscal_month, f.channel_id, f.gmv_paid_wan, COALESCE(e.valid_order_wan, ROUND(f.gmv_paid_wan - f.coupon_contra_wan, 2)), COALESCE(e.post_t21_return_wan, f.return_reserve_wan), f.fin_net_revenue_wan, f.ecom_ad_spend_wan, f.fin_accrued_mktg_wan, CASE WHEN f.fin_accrued_mktg_wan > 0 THEN ROUND(f.fin_net_revenue_wan / f.fin_accrued_mktg_wan, 2) ELSE 0.0 END, f.cm2_margin_wan FROM fin_piv f LEFT JOIN ecom_piv e ON e.fiscal_month = f.fiscal_month AND e.channel_id = f.channel_id ORDER BY CASE WHEN f.fiscal_month = '2026-10' THEN 0 ELSE 1 END, f.fiscal_month DESC, f.channel_id ASC LIMIT ?",
    "fin_summary": "SELECT fiscal_month, channel_id, ROUND(SUM(amount_wan), 2) FROM silver_fin.ledger_entry WHERE entry_category = 'FIN_NET_RECOGNIZED_REVENUE' AND row_count >= 10 GROUP BY fiscal_month, channel_id ORDER BY CASE WHEN fiscal_month = '2026-10' THEN 0 ELSE 1 END, fiscal_month DESC, channel_id ASC LIMIT ?",
}


def _canonical_kb_model_name(title_zh: str) -> str:
    s = (title_zh or "").strip()
    while True:
        prev = s
        for suf in ("（迭代修订版）", "(迭代修订版)", "（修订版）", "(修订版)"):
            if s.endswith(suf):
                s = s[: -len(suf)].strip()
        if s == prev:
            return s


def _compile_kb_json_schema(workspace_id: str, entity_name_zh: str, fields: list[KbSchemaField]) -> tuple[dict[str, Any], str]:
    sel = [f for f in fields if f.selected]
    compiled: dict[str, Any] = {
        "$schema": "https://json-schema.org/draft/2020-12/schema", "title": entity_name_zh, "type": "object", "additionalProperties": False,
        "x-cantir-governance": {"workspace_id": workspace_id, "k_anonymity_min": 10, "source_mutation": "forbidden_read_only", "approval_policy": "dual_bu_business_confirm_plus_kb_admin_gate"},
        "required": [f.key for f in sel],
        "properties": {f.key: {"type": f.json_type, "title": f.label_zh, "description": f.description_zh, "x-source-mapping": f.source_mapping, "x-formula-zh": f.formula_zh, "x-access-tier": f.access_tier} for f in sel},
    }
    return compiled, canonical_sha256({"entity_name_zh": entity_name_zh, "fields": [f.model_dump() for f in fields], "compiled_json_schema": compiled})


def _tokenize_for_fts(text: str) -> str:
    if not text:
        return ""
    toks = [f"{m.group(1).lower()}{m.group(2)}" for m in _T_PLUS_NUM_RE.finditer(text)]
    for m in _ASCII_TOKEN_RE.finditer(text):
        t = m.group(0).lower()
        toks.append(t)
        if "_" in t:
            toks.extend(p for p in t.split("_") if p)
    for m in _CJK_RUN_RE.finditer(text):
        run = m.group(0)
        toks.extend([run] if len(run) == 1 else (([run] if len(run) <= 4 else []) + [run[i : i + 2] for i in range(len(run) - 1)]))
    return " ".join(toks)


def _fts_quote(token: str) -> str:
    return '"' + token.replace('"', '""') + '"'


def _build_fts5_queries(raw_query: str) -> tuple[str | None, str | None]:
    cleaned = (raw_query or "").strip()
    if not cleaned:
        return None, None
    clauses: list[str] = []
    all_terms = list(dict.fromkeys(_fts_quote(f"{m.group(1).lower()}{m.group(2)}") for m in _T_PLUS_NUM_RE.finditer(cleaned)))
    for cl in [c for c in re.split(r"[\s,，、/|+]+", cleaned) if c]:
        sub: list[str] = []
        for m in _ASCII_TOKEN_RE.finditer(cl):
            qt = _fts_quote(m.group(0).lower())
            if qt not in sub:
                sub.append(qt)
            if qt not in all_terms:
                all_terms.append(qt)
        for m in _CJK_RUN_RE.finditer(cl):
            run = m.group(0)
            for it in ([f"{_fts_quote(run)}*"] if len(run) == 1 else [_fts_quote(run[i : i + 2]) for i in range(len(run) - 1)]):
                if it not in sub:
                    sub.append(it)
                if it not in all_terms:
                    all_terms.append(it)
        if sub:
            clauses.append(sub[0] if len(sub) == 1 else f"({' AND '.join(sub)})")
    return ((" AND ".join(clauses) if clauses else None), " OR ".join(all_terms)) if all_terms else (None, None)


def _make_search_snippet(query: str, text: str, max_len: int = 180) -> str:
    flat = re.sub(r"\s+", " ", (text or "").strip())
    if len(flat) <= max_len:
        return flat
    lo = flat.lower()
    pos_list = [p for t in re.split(r"[\s,，、/+]+", query) if t.strip() and (p := lo.find(t.strip().lower())) != -1]
    if not pos_list:
        return flat[: max_len - 1] + "…"
    st = max(0, min(pos_list) - 40)
    en = min(len(flat), st + max_len)
    return f"{'…' if st > 0 else ''}{flat[st:en]}{'…' if en < len(flat) else ''}"


def _infer_model_library_scope(entry: KnowledgeBaseEntryRecord, owner_by_table: dict[str, str]) -> KbLibraryScope:
    if {"fin_bu", "ecom_bu"}.issubset({c.actor_bu for c in entry.business_confirmers}):
        return "shared"
    owners = {owner_by_table.get(t) for t in entry.source_tables if owner_by_table.get(t)}
    return "fin_bu" if owners == {"fin_bu"} else ("ecom_bu" if owners == {"ecom_bu"} else "shared")


def _build_asset_metadata_json(
    *, asset_id: str, workspace_id: str, asset_kind: KbAssetKind, library_scope: KbLibraryScope, owner_bu: BuId,
    access_tier: AccessTier, version: str, mime_type: str, bound_tables: list[str], bound_fields: list[str],
    keywords: list[str], content_md: str, media_svg: str, source_ref: str, domain_zh: str, created_at: str,
) -> dict[str, Any]:
    return {
        "schema_version": "cantir.kb.metadata.v2", "asset_id": asset_id, "workspace_id": workspace_id,
        "asset_kind": asset_kind, "library_scope": library_scope, "owner_bu": owner_bu, "access_tier": access_tier,
        "version": version, "mime_type": mime_type, "domain_zh": domain_zh, "bound_tables": list(bound_tables),
        "bound_fields": list(bound_fields), "keywords": list(keywords), "source_ref": source_ref, "has_media_svg": bool(media_svg),
        "content_sha256": canonical_sha256({"asset_id": asset_id, "content_md": content_md, "media_svg": media_svg, "bound_tables": bound_tables, "bound_fields": bound_fields}),
        "created_at": created_at,
    }


def _build_model_metadata_json(entry: KnowledgeBaseEntryRecord, scope: KbLibraryScope) -> dict[str, Any]:
    return {
        "schema_version": "cantir.kb.metadata.v2", "asset_id": entry.entry_id, "workspace_id": entry.workspace_id,
        "asset_kind": "data_model", "library_scope": scope, "owner_bu": ("federation_mediator" if scope == "shared" else scope),
        "access_tier": "SHARED_CONTRACT", "version": entry.version, "status": entry.status, "mime_type": "application/schema+json",
        "bound_tables": list(entry.source_tables), "bound_fields": [f.key for f in entry.fields], "fields_count": entry.fields_count,
        "schema_sha256": entry.schema_sha256, "approved_by": entry.approved_by, "audit_receipt_id": entry.audit_receipt_id, "merged_at": entry.merged_at,
    }


class KbMixin(GovernanceMixin):
    """KB schema pipeline, unified approval transitions, assets, SQL-filtered FTS5, and ego-graph."""

    def _compute_kb_confirm_hmac(self, *, workspace_id: str, draft_id: str, actor_bu: OperatingBuId, decision: KbConfirmDecision, version: int, schema_sha256: str, confirmed_at: str) -> str:
        return hmac.new(self._receipt_hmac_key, f"kb_confirm|{workspace_id}|{draft_id}|{actor_bu}|{decision}|{version}|{schema_sha256}|{confirmed_at}".encode("utf-8"), hashlib.sha256).hexdigest()

    def _row_to_kb_schema_draft(self, r: sqlite3.Row) -> KbSchemaDraftRecord:
        return KbSchemaDraftRecord(draft_id=r["draft_id"], workspace_id=r["workspace_id"], version=int(r["version"]), schema_sha256=r["schema_sha256"], status=r["status"], entity_name_zh=r["entity_name_zh"], fields=[KbSchemaField.model_validate(i) for i in json.loads(r["fields_json"])], compiled_json_schema=json.loads(r["compiled_json_schema_json"]), created_at=r["created_at"], updated_at=r["updated_at"])

    def _row_to_kb_confirmation(self, r: sqlite3.Row) -> KbConfirmationRecord:
        return KbConfirmationRecord(**{k: r[k] for k in r.keys()})

    def _row_to_kb_entry(self, r: sqlite3.Row) -> KnowledgeBaseEntryRecord:
        compiled = json.loads(r["compiled_json_schema_json"])
        keys = set(r.keys())
        fields = [KbSchemaField.model_validate(i) for i in json.loads((r["fields_json"] if "fields_json" in keys else "[]") or "[]")]
        if not fields and isinstance(compiled.get("properties"), dict):
            for fk, p in compiled["properties"].items():
                if isinstance(p, dict):
                    jt = str(p.get("type") or "string")
                    tr = str(p.get("x-access-tier") or "BOUNDARY_AGGREGATE")
                    fields.append(KbSchemaField(key=str(fk), label_zh=str(p.get("title") or fk), json_type=(jt if jt in ("string", "number", "integer", "boolean", "array", "object") else "string"), source_mapping=str(p.get("x-source-mapping") or ""), formula_zh=str(p.get("x-formula-zh") or ""), access_tier=(tr if tr in _GRAPH_TIER_ZH else "BOUNDARY_AGGREGATE"), selected=True, description_zh=str(p.get("description") or "")))  # type: ignore[arg-type]
        st = str(r["status"]) if "status" in keys and r["status"] in ("active", "superseded", "archived") else "active"
        tzh, ab, ma = str(r["title_zh"]), str(r["approved_by"]), str(r["merged_at"])
        return KnowledgeBaseEntryRecord(
            entry_id=r["entry_id"], workspace_id=r["workspace_id"], draft_id=r["draft_id"], version=r["version"],
            title_zh=tzh, entity_name_zh=tzh, summary_zh=(str(r["summary_zh"]) if "summary_zh" in keys and r["summary_zh"] is not None else ""),
            source_tables=(list(json.loads(r["source_tables_json"] or "[]")) if "source_tables_json" in keys else []),
            fields=fields, status=st, schema_version=int(r["schema_version"]), schema_sha256=r["schema_sha256"],  # type: ignore[arg-type]
            contract_sha256=r["contract_sha256"], merged_at=ma, published_at=ma, approved_by=ab, approver_name=ab,
            approver_role=r["approver_role"], approval_note=r["approval_note"], fields_count=int(r["fields_count"]),
            compiled_json_schema=compiled, business_confirmers=[KbConfirmationRecord.model_validate(i) for i in json.loads(r["business_confirmers_json"])],
            audit_receipt_id=r["audit_receipt_id"],
        )

    def _row_to_kb_asset(self, r: sqlite3.Row) -> KbAssetRecord:
        return KbAssetRecord(
            asset_id=str(r["asset_id"]), workspace_id=str(r["workspace_id"]), library_scope=r["library_scope"],
            asset_kind=r["asset_kind"], lifecycle=r["lifecycle"], title_zh=str(r["title_zh"]),
            summary_zh=str(r["summary_zh"] or ""), content_md=str(r["content_md"] or ""),
            mime_type=str(r["mime_type"] or "text/markdown"), media_svg=str(r["media_svg"] or ""),
            access_tier=r["access_tier"], owner_bu=r["owner_bu"], bound_tables=list(json.loads(r["bound_tables_json"] or "[]")),
            bound_fields=list(json.loads(r["bound_fields_json"] or "[]")), keywords=list(json.loads(r["keywords_json"] or "[]")),
            metadata_json=dict(json.loads(r["metadata_json"] or "{}")), version=str(r["version"] or "v1.0.0"),
            source_ref=str(r["source_ref"] or ""), created_at=str(r["created_at"]), updated_at=str(r["updated_at"]),
        )

    # --- Baseline Bootstrapping (ScenarioPack-driven) ---

    def _ensure_seeded_canvas_in_tx(self, con: sqlite3.Connection, ws_id: str) -> list[str]:
        ex = con.execute("SELECT tables_json FROM kb_workspace_canvas WHERE workspace_id = ?", (ws_id,)).fetchone()
        if ex is not None:
            return [str(t) for t in json.loads(ex["tables_json"] or "[]")]
        ws_row = con.execute("SELECT seeded FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone()
        if ws_row is None or not bool(ws_row["seeded"]):
            return []
        valid = {str(r["table_name"]) for r in con.execute("SELECT table_name FROM source_tables WHERE workspace_id = ?", (ws_id,)).fetchall()}
        defaults = [t for t in self.scenario_pack.default_seeded_canvas_tables if t in valid] or list(self.scenario_pack.default_seeded_canvas_tables)
        con.execute("INSERT OR IGNORE INTO kb_workspace_canvas (workspace_id, tables_json, updated_source, updated_at) VALUES (?, ?, 'system_seed', ?)", (ws_id, json.dumps(defaults, ensure_ascii=False), utc_now_rfc3339()))
        return defaults

    def _ensure_single_active_kb_versions_in_tx(self, con: sqlite3.Connection, ws_id: str) -> list[str]:
        seen, archived = set(), []
        for r in con.execute("SELECT entry_id, title_zh FROM knowledge_base_entries WHERE workspace_id = ? AND status = 'active' ORDER BY merged_at DESC, rowid DESC", (ws_id,)).fetchall():
            canon, eid = _canonical_kb_model_name(str(r["title_zh"])), str(r["entry_id"])
            if canon in seen:
                con.execute("UPDATE knowledge_base_entries SET status = 'archived' WHERE workspace_id = ? AND entry_id = ? AND status = 'active'", (ws_id, eid))
                con.execute("DELETE FROM kb_assets_fts WHERE workspace_id = ? AND doc_id = ?", (ws_id, eid))
                archived.append(eid)
            else:
                seen.add(canon)
        return archived

    def _ensure_draft_row_in_tx(self, con: sqlite3.Connection, ws_id: str) -> sqlite3.Row:
        row = con.execute("SELECT * FROM kb_schema_drafts WHERE workspace_id = ?", (ws_id,)).fetchone()
        if row is not None:
            return row
        did, now = f"kbs_{uuid4().hex[:12]}", utc_now_rfc3339()
        fields = [f.model_copy() for f in self.scenario_pack.default_kb_schema_fields]
        ename = self.scenario_pack.default_kb_entity_name_zh
        compiled, sha = _compile_kb_json_schema(ws_id, ename, fields)
        con.execute("INSERT INTO kb_schema_drafts (draft_id, workspace_id, version, schema_sha256, status, entity_name_zh, fields_json, compiled_json_schema_json, pushed_sha256, pushed_note, pushed_at, created_at, updated_at) VALUES (?, ?, 1, ?, 'draft', ?, ?, ?, NULL, '', NULL, ?, ?)", (did, ws_id, sha, ename, json.dumps([f.model_dump() for f in fields], ensure_ascii=False), json.dumps(compiled, ensure_ascii=False), now, now))
        return con.execute("SELECT * FROM kb_schema_drafts WHERE workspace_id = ?", (ws_id,)).fetchone()

    def _ensure_baseline_kb_entries_in_tx(self, con: sqlite3.Connection, ws_id: str) -> None:
        ws_row = con.execute("SELECT seeded FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone()
        if ws_row is None or not bool(ws_row["seeded"]):
            return
        draft_id, inserted = str(self._ensure_draft_row_in_tx(con, ws_id)["draft_id"]), False
        for spec in self.scenario_pack.baseline_kb_entries:
            dis = f"{spec.entry_id}_{ws_id[-6:]}"
            if con.execute("SELECT 1 FROM knowledge_base_entries WHERE workspace_id = ? AND (entry_id = ? OR entry_id = ?) LIMIT 1", (ws_id, spec.entry_id, dis)).fetchone():
                continue
            eid = spec.entry_id if con.execute("SELECT 1 FROM knowledge_base_entries WHERE entry_id = ?", (spec.entry_id,)).fetchone() is None else dis
            compiled, sha = _compile_kb_json_schema(ws_id, spec.title_zh, spec.fields)
            confs = [KbConfirmationRecord(confirmation_id=f"kbc_{eid}_{bu}", workspace_id=ws_id, draft_id=draft_id, actor_bu=bu, actor_mode="local-simulated-bu-actor", decision="approved", signed_version=1, signed_schema_sha256=sha, note=f"企业基线标准库双边确认（{spec.title_zh}）", receipt_hmac_sha256=self._compute_kb_confirm_hmac(workspace_id=ws_id, draft_id=draft_id, actor_bu=bu, decision="approved", version=1, schema_sha256=sha, confirmed_at=spec.merged_at), confirmed_at=spec.merged_at) for bu in ("fin_bu", "ecom_bu")]  # type: ignore[arg-type]
            con.execute("INSERT INTO knowledge_base_entries (entry_id, workspace_id, draft_id, version, title_zh, summary_zh, source_tables_json, fields_json, status, schema_version, schema_sha256, contract_sha256, compiled_json_schema_json, fields_count, business_confirmers_json, approved_by, approver_role, approval_note, audit_receipt_id, merged_at) VALUES (?, ?, ?, 'v1.0.0', ?, ?, ?, ?, 'active', 1, ?, NULL, ?, ?, ?, '陈明（企业超管）', 'kb_admin', ?, ?, ?)", (eid, ws_id, draft_id, spec.title_zh, spec.summary_zh, json.dumps(spec.source_tables, ensure_ascii=False), json.dumps([f.model_dump() for f in spec.fields], ensure_ascii=False), sha, json.dumps(compiled, ensure_ascii=False), len(spec.fields), json.dumps([c.model_dump() for c in confs], ensure_ascii=False), f"预置企业基线知识库：{spec.summary_zh}", f"aud_{eid}", spec.merged_at))
            inserted = True
        self._ensure_single_active_kb_versions_in_tx(con, ws_id)
        if inserted:
            self._ensure_fts_index_synced_in_tx(con, ws_id)

    def _ensure_baseline_kb_assets_in_tx(self, con: sqlite3.Connection, ws_id: str) -> None:
        for spec in self.scenario_pack.baseline_kb_assets:
            dis = f"{spec.asset_id}_{ws_id[-6:]}"
            if con.execute("SELECT 1 FROM kb_assets WHERE workspace_id = ? AND (asset_id = ? OR asset_id = ?) LIMIT 1", (ws_id, spec.asset_id, dis)).fetchone():
                continue
            aid = spec.asset_id if con.execute("SELECT 1 FROM kb_assets WHERE asset_id = ?", (spec.asset_id,)).fetchone() is None else dis
            svg = _sanitize_svg_text(spec.media_svg) if spec.media_svg else ""
            meta = _build_asset_metadata_json(asset_id=aid, workspace_id=ws_id, asset_kind=spec.asset_kind, library_scope=spec.library_scope, owner_bu=spec.owner_bu, access_tier=spec.access_tier, version=spec.version, mime_type=spec.mime_type, bound_tables=spec.bound_tables, bound_fields=spec.bound_fields, keywords=spec.keywords, content_md=spec.content_md, media_svg=svg, source_ref=f"seed:{spec.asset_id}", domain_zh=spec.domain_zh or self.scenario_pack.enterprise_name, created_at=spec.created_at)
            con.execute("INSERT INTO kb_assets (asset_id, workspace_id, library_scope, asset_kind, lifecycle, title_zh, summary_zh, content_md, mime_type, media_svg, access_tier, owner_bu, bound_tables_json, bound_fields_json, keywords_json, metadata_json, version, source_ref, created_at, updated_at) VALUES (?, ?, ?, ?, 'active_kb', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (aid, ws_id, spec.library_scope, spec.asset_kind, spec.title_zh, spec.summary_zh, spec.content_md, spec.mime_type, svg, spec.access_tier, spec.owner_bu, json.dumps(spec.bound_tables, ensure_ascii=False), json.dumps(spec.bound_fields, ensure_ascii=False), json.dumps(spec.keywords, ensure_ascii=False), json.dumps(meta, ensure_ascii=False), spec.version, f"seed:{spec.asset_id}", spec.created_at, spec.created_at))
            self._upsert_kb_asset_fts_in_tx(con, self._row_to_kb_asset(con.execute("SELECT * FROM kb_assets WHERE workspace_id = ? AND asset_id = ?", (ws_id, aid)).fetchone()))

    def _upsert_kb_asset_fts_in_tx(self, con: sqlite3.Connection, a: KbAssetRecord) -> None:
        con.execute("DELETE FROM kb_assets_fts WHERE workspace_id = ? AND doc_id = ?", (a.workspace_id, a.asset_id))
        if a.lifecycle != "active_kb":
            return
        kw = _tokenize_for_fts(" ".join([*a.keywords, *a.bound_tables, *a.bound_fields, a.asset_kind, a.library_scope, a.owner_bu, a.mime_type]))
        body = _tokenize_for_fts("\n".join([a.summary_zh, a.content_md, json.dumps(a.metadata_json, ensure_ascii=False)]))
        con.execute("INSERT INTO kb_assets_fts (doc_id, workspace_id, doc_type, library_scope, owner_bu, access_tier, title_tokens, keywords_tokens, body_tokens) VALUES (?, ?, 'asset', ?, ?, ?, ?, ?, ?)", (a.asset_id, a.workspace_id, a.library_scope, a.owner_bu, a.access_tier, _tokenize_for_fts(a.title_zh), kw, body))

    def _upsert_kb_entry_fts_in_tx(self, con: sqlite3.Connection, e: KnowledgeBaseEntryRecord, owner_by_table: dict[str, str] | None = None) -> None:
        con.execute("DELETE FROM kb_assets_fts WHERE workspace_id = ? AND doc_id = ?", (e.workspace_id, e.entry_id))
        if e.status != "active":
            return
        obt = owner_by_table if owner_by_table is not None else {str(r["table_name"]): str(r["bu_id"]) for r in con.execute("SELECT table_name, bu_id FROM source_tables WHERE workspace_id = ?", (e.workspace_id,)).fetchall()}
        ms = _infer_model_library_scope(e, obt)
        kw = _tokenize_for_fts(" ".join([*e.source_tables, *(f.key for f in e.fields), *(f.label_zh for f in e.fields), e.version, "数据模型"]))
        fbody = "\n".join(f"{f.key} {f.label_zh} {f.source_mapping} {f.formula_zh} {f.description_zh}" for f in e.fields)
        con.execute("INSERT INTO kb_assets_fts (doc_id, workspace_id, doc_type, library_scope, owner_bu, access_tier, title_tokens, keywords_tokens, body_tokens) VALUES (?, ?, 'data_model', ?, ?, 'SHARED_CONTRACT', ?, ?, ?)", (e.entry_id, e.workspace_id, ms, ("federation_mediator" if ms == "shared" else ms), _tokenize_for_fts(e.title_zh), kw, _tokenize_for_fts(f"{e.summary_zh}\n{fbody}")))

    def _ensure_fts_index_synced_in_tx(self, con: sqlite3.Connection, ws_id: str) -> None:
        exp = {str(r[0]) for r in con.execute("SELECT asset_id FROM kb_assets WHERE workspace_id = ? AND lifecycle = 'active_kb' UNION ALL SELECT entry_id FROM knowledge_base_entries WHERE workspace_id = ? AND status = 'active'", (ws_id, ws_id)).fetchall()}
        if {str(r[0]) for r in con.execute("SELECT doc_id FROM kb_assets_fts WHERE workspace_id = ?", (ws_id,)).fetchall()} == exp:
            return
        obt = {str(r["table_name"]): str(r["bu_id"]) for r in con.execute("SELECT table_name, bu_id FROM source_tables WHERE workspace_id = ?", (ws_id,)).fetchall()}
        con.execute("DELETE FROM kb_assets_fts WHERE workspace_id = ?", (ws_id,))
        for r in con.execute("SELECT * FROM kb_assets WHERE workspace_id = ? AND lifecycle = 'active_kb'", (ws_id,)).fetchall():
            self._upsert_kb_asset_fts_in_tx(con, self._row_to_kb_asset(r))
        for r in con.execute("SELECT * FROM knowledge_base_entries WHERE workspace_id = ? AND status = 'active'", (ws_id,)).fetchall():
            self._upsert_kb_entry_fts_in_tx(con, self._row_to_kb_entry(r), obt)

    # --- Unified KB Schema Draft & Dual-BU Approval Transition Pipeline ---

    def _verify_draft_cas(self, cur: sqlite3.Row, *, version: int | None = None, schema_sha256: str) -> None:
        if version is not None and version != int(cur["version"]):
            raise StoreConflictError("kb_schema_version_conflict", f"版本冲突：预期 v{cur['version']}，收到 v{version}。")
        if schema_sha256 != cur["schema_sha256"]:
            raise StoreConflictError("kb_schema_hash_mismatch", f"JSON 结构哈希不匹配（当前 {cur['schema_sha256'][:12]}…）。")

    def get_or_create_kb_schema_draft(self, workspace_id: str) -> KbSchemaDraftRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self._ensure_workspace_bootstrapped(ws_id, seeded=self.get_workspace(ws_id).seeded)
        row = self._ro_connect().execute("SELECT * FROM kb_schema_drafts WHERE workspace_id = ?", (ws_id,)).fetchone()
        if row is not None:
            return self._row_to_kb_schema_draft(row)
        with self._tx(immediate=True) as wcon:
            return self._row_to_kb_schema_draft(self._ensure_draft_row_in_tx(wcon, ws_id))

    def update_kb_schema_draft(self, *, workspace_id: str, entity_name_zh: str, fields: list[KbSchemaField]) -> KbSchemaDraftRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_workspace(ws_id)
        if len({f.key for f in fields}) != len(fields):
            raise StoreValidationError("duplicate_schema_field_key", "JSON 字段键名重复。")
        compiled, sha = _compile_kb_json_schema(ws_id, entity_name_zh.strip(), fields)
        now = utc_now_rfc3339()
        with self._tx(immediate=True) as con:
            cur = self._ensure_draft_row_in_tx(con, ws_id)
            con.execute("UPDATE kb_schema_drafts SET version = ?, schema_sha256 = ?, status = 'draft', entity_name_zh = ?, fields_json = ?, compiled_json_schema_json = ?, pushed_sha256 = NULL, pushed_note = '', pushed_at = NULL, updated_at = ? WHERE workspace_id = ? AND draft_id = ?", (int(cur["version"]) + 1, sha, entity_name_zh.strip(), json.dumps([f.model_dump() for f in fields], ensure_ascii=False), json.dumps(compiled, ensure_ascii=False), now, ws_id, cur["draft_id"]))
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            return self._row_to_kb_schema_draft(con.execute("SELECT * FROM kb_schema_drafts WHERE workspace_id = ? AND draft_id = ?", (ws_id, cur["draft_id"])).fetchone())

    def push_kb_schema_for_review(self, *, workspace_id: str, schema_sha256: str, note: str = "") -> KbSchemaDraftRecord:
        ws_id, now = _validate_id(workspace_id, "workspace_id"), utc_now_rfc3339()
        self.get_workspace(ws_id)
        with self._tx(immediate=True) as con:
            cur = self._ensure_draft_row_in_tx(con, ws_id)
            self._verify_draft_cas(cur, schema_sha256=schema_sha256)
            draft = self._row_to_kb_schema_draft(cur)
            if not any(f.selected for f in draft.fields):
                raise StoreValidationError("kb_schema_no_selected_fields", "请至少勾选 1 个业务字段后再推送。")
            if cur["status"] in ("business_confirmed", "merged") and cur["pushed_sha256"] == schema_sha256:
                return draft
            next_st = _KB_DRAFT_TRANSITIONS.get((str(cur["status"]), "push_review"))
            if next_st is None:
                raise StoreConflictError("invalid_draft_transition", f"状态 {cur['status']} 不允许推送确认。")
            con.execute("UPDATE kb_schema_drafts SET status = ?, pushed_sha256 = ?, pushed_note = ?, pushed_at = ?, updated_at = ? WHERE workspace_id = ? AND draft_id = ?", (next_st, schema_sha256, note.strip(), now, now, ws_id, cur["draft_id"]))
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            return self._row_to_kb_schema_draft(con.execute("SELECT * FROM kb_schema_drafts WHERE workspace_id = ? AND draft_id = ?", (ws_id, cur["draft_id"])).fetchone())

    def _build_business_review_state_in_tx(self, con: sqlite3.Connection, ws_id: str, dr: sqlite3.Row) -> KbBusinessReviewState:
        confs = [self._row_to_kb_confirmation(r) for r in con.execute("SELECT * FROM kb_confirmations WHERE workspace_id = ? AND draft_id = ? AND signed_version = ? AND signed_schema_sha256 = ? ORDER BY confirmed_at ASC", (ws_id, dr["draft_id"], int(dr["version"]), dr["schema_sha256"])).fetchall()]
        approved = {c.actor_bu for c in confs if c.decision == "approved"}
        pushed = bool(dr["pushed_sha256"] == dr["schema_sha256"] and dr["status"] in ("in_review", "business_confirmed", "merged"))
        return KbBusinessReviewState(pushed=pushed, pushed_sha256=(dr["pushed_sha256"] if pushed else None), pushed_note=(dr["pushed_note"] if pushed else ""), pushed_at=(dr["pushed_at"] if pushed else None), fin_confirmed=("fin_bu" in approved and pushed), ecom_confirmed=("ecom_bu" in approved and pushed), confirmations=confs)

    def confirm_kb_schema_business(
        self, *, workspace_id: str, actor_bu: OperatingBuId, decision: KbConfirmDecision, version: int,
        schema_sha256: str, note: str = "", caller_bu: BuId | None = None, caller_role: str | None = None,
    ) -> KbBusinessConfirmResponse:
        """Record one operating BU's independent confirmation (NO cross-BU or super_admin proxy-signing)."""
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_workspace(ws_id)
        if caller_role is not None and caller_role.strip().lower() == "super_admin":
            raise StorePermissionError("super_admin_confirm_forbidden", "禁止超管代签：业务口径确认必须由对应业务部门独立完成。")
        if caller_bu is not None and caller_bu != actor_bu:
            raise StorePermissionError("kb_confirm_bu_mismatch", f"禁止跨部门代签：{caller_bu} 不可代表 {actor_bu} 确认口径。")
        if actor_bu not in ("fin_bu", "ecom_bu"):
            raise StoreValidationError("invalid_confirming_bu", f"仅允许 fin_bu 或 ecom_bu 进行业务确认，拒绝 {actor_bu!r}。")
        now = utc_now_rfc3339()
        with self._tx(immediate=True) as con:
            cur = self._ensure_draft_row_in_tx(con, ws_id)
            did, cver, csha, cst = cur["draft_id"], int(cur["version"]), cur["schema_sha256"], str(cur["status"])
            if cst == "draft" or cur["pushed_sha256"] != csha:
                raise StoreConflictError("kb_review_not_pushed", "请先推送给业务确认并锁定结构哈希。")
            self._verify_draft_cas(cur, version=version, schema_sha256=schema_sha256)
            ex = con.execute("SELECT * FROM kb_confirmations WHERE workspace_id = ? AND draft_id = ? AND actor_bu = ? AND signed_version = ? AND signed_schema_sha256 = ?", (ws_id, did, actor_bu, cver, csha)).fetchone()
            if ex is not None:
                ex_rec = self._row_to_kb_confirmation(ex)
                if ex_rec.decision == decision:
                    dobj = self._row_to_kb_schema_draft(cur)
                    return KbBusinessConfirmResponse(confirmation=ex_rec, schema_draft=dobj, business_review=self._build_business_review_state_in_tx(con, ws_id, cur), final_approval_unlocked=(dobj.status in ("business_confirmed", "merged")), idempotent_replay=True)
                raise StoreConflictError("kb_confirmation_already_recorded", f"{actor_bu} 已记录 {ex_rec.decision}，不可覆盖。")
            if cst == "merged":
                raise StoreConflictError("kb_already_merged", "当前版本已正式终审入库。")
            cid = f"kbc_{actor_bu}_{uuid4().hex[:10]}"
            con.execute("INSERT INTO kb_confirmations (confirmation_id, workspace_id, draft_id, actor_bu, actor_mode, decision, signed_version, signed_schema_sha256, note, receipt_hmac_sha256, confirmed_at) VALUES (?, ?, ?, ?, 'local-simulated-bu-actor', ?, ?, ?, ?, ?, ?)", (cid, ws_id, did, actor_bu, decision, cver, csha, note.strip(), self._compute_kb_confirm_hmac(workspace_id=ws_id, draft_id=did, actor_bu=actor_bu, decision=decision, version=cver, schema_sha256=csha, confirmed_at=now), now))
            if decision == "rejected":
                con.execute("UPDATE kb_schema_drafts SET status = ?, pushed_sha256 = NULL, pushed_note = '', pushed_at = NULL, updated_at = ? WHERE workspace_id = ? AND draft_id = ?", (_KB_DRAFT_TRANSITIONS[(cst, "reject")], now, ws_id, did))
            else:
                bus = {r[0] for r in con.execute("SELECT DISTINCT actor_bu FROM kb_confirmations WHERE workspace_id = ? AND draft_id = ? AND signed_version = ? AND signed_schema_sha256 = ? AND decision = 'approved'", (ws_id, did, cver, csha)).fetchall()}
                nxt = _KB_DRAFT_TRANSITIONS.get((cst, "confirm_dual" if {"fin_bu", "ecom_bu"}.issubset(bus) else "confirm_partial"), cst)
                if nxt != cst:
                    con.execute("UPDATE kb_schema_drafts SET status = ?, updated_at = ? WHERE workspace_id = ? AND draft_id = ?", (nxt, now, ws_id, did))
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            upd = con.execute("SELECT * FROM kb_schema_drafts WHERE workspace_id = ? AND draft_id = ?", (ws_id, did)).fetchone()
            dobj = self._row_to_kb_schema_draft(upd)
            return KbBusinessConfirmResponse(confirmation=self._row_to_kb_confirmation(con.execute("SELECT * FROM kb_confirmations WHERE workspace_id = ? AND confirmation_id = ?", (ws_id, cid)).fetchone()), schema_draft=dobj, business_review=self._build_business_review_state_in_tx(con, ws_id, upd), final_approval_unlocked=(dobj.status == "business_confirmed"), idempotent_replay=False)

    def final_approve_kb_merge(
        self, *, workspace_id: str, actor_role: str, approver_name: str, version: int,
        schema_sha256: str, note: str = "", contract_sha256: str | None = None,
    ) -> KbFinalApproveResponse:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_workspace(ws_id)
        if (actor_role or "").strip().lower() != "kb_admin":
            raise StoreValidationError("kb_admin_privilege_required", "需要高权限知识库管理员角色 (kb_admin) 才能执行正式入库终审。")
        now = utc_now_rfc3339()
        with self._tx(immediate=True) as con:
            cur = self._ensure_draft_row_in_tx(con, ws_id)
            did, cver, csha, cst = cur["draft_id"], int(cur["version"]), cur["schema_sha256"], str(cur["status"])
            ex = con.execute("SELECT * FROM knowledge_base_entries WHERE workspace_id = ? AND draft_id = ? AND schema_version = ? AND schema_sha256 = ? ORDER BY merged_at DESC LIMIT 1", (ws_id, did, version, schema_sha256)).fetchone()
            if ex is not None and cst == "merged":
                eobj = self._row_to_kb_entry(ex)
                rc = con.execute("SELECT * FROM policy_audit_receipts WHERE receipt_id = ?", (eobj.audit_receipt_id,)).fetchone()
                return KbFinalApproveResponse(entry=eobj, schema_draft=self._row_to_kb_schema_draft(cur), audit_receipt=PolicyAuditReceipt(**{k: rc[k] for k in rc.keys()}), idempotent_replay=True)
            self._verify_draft_cas(cur, version=version, schema_sha256=schema_sha256)
            nxt = _KB_DRAFT_TRANSITIONS.get((cst, "final_approve"))
            if nxt is None:
                raise StoreConflictError("kb_business_confirmation_incomplete", "必须同时获得财务部与电商部独立确认后方可终审入库。")
            confs = [self._row_to_kb_confirmation(r) for r in con.execute("SELECT * FROM kb_confirmations WHERE workspace_id = ? AND draft_id = ? AND signed_version = ? AND signed_schema_sha256 = ? AND decision = 'approved' ORDER BY confirmed_at ASC", (ws_id, did, cver, csha)).fetchall()]
            if not {"fin_bu", "ecom_bu"}.issubset({c.actor_bu for c in confs}):
                raise StoreConflictError("kb_business_confirmation_incomplete", "缺少财务部或电商部对当前版本的有效确认回执。")
            dobj = self._row_to_kb_schema_draft(cur)
            tcanon = _canonical_kb_model_name(dobj.entity_name_zh)
            all_ws = con.execute("SELECT entry_id, title_zh, status FROM knowledge_base_entries WHERE workspace_id = ?", (ws_id,)).fetchall()
            minor = max(sum(1 for r in all_ws if not str(r["entry_id"]).startswith("kbe_baseline_")), sum(1 for r in all_ws if _canonical_kb_model_name(str(r["title_zh"])) == tcanon))
            semver, eid = f"v1.{minor}.0", f"kbe_{uuid4().hex[:12]}"
            for pr in all_ws:
                if str(pr["status"]) == "active" and _canonical_kb_model_name(str(pr["title_zh"])) == tcanon:
                    con.execute("UPDATE knowledge_base_entries SET status = 'archived' WHERE workspace_id = ? AND entry_id = ? AND status = 'active'", (ws_id, str(pr["entry_id"])))
                    con.execute("DELETE FROM kb_assets_fts WHERE workspace_id = ? AND doc_id = ?", (ws_id, str(pr["entry_id"])))
            sfields, canvas = [f for f in dobj.fields if f.selected], self._ensure_seeded_canvas_in_tx(con, ws_id)
            summary = note.strip() or f"基于 {len(canvas)} 张数据源构建的企业统一知识库（{len(sfields)} 项核心字段，双边确认终审生效）。"
            rcpt = PolicyAuditReceipt(receipt_id=f"aud_{uuid4().hex[:14]}", workspace_id=ws_id, bu_id="federation_mediator", actor_role="kb_admin", tool_name="kb_final_approve", target_resource=f"kb_entry:{eid}", requested_tier="SHARED_CONTRACT", decision="allow", reason_code="kb_final_merge_approved", detail=f"高权限终审通过：{approver_name.strip()} 正式合入 {semver}（{csha[:12]}…）。", dataset_sha256=csha, created_at=now)
            con.execute("INSERT INTO policy_audit_receipts (receipt_id, workspace_id, bu_id, actor_role, tool_name, target_resource, requested_tier, decision, reason_code, detail, dataset_sha256, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (rcpt.receipt_id, rcpt.workspace_id, rcpt.bu_id, rcpt.actor_role, rcpt.tool_name, rcpt.target_resource, rcpt.requested_tier, rcpt.decision, rcpt.reason_code, rcpt.detail, rcpt.dataset_sha256, rcpt.created_at))
            con.execute("INSERT INTO knowledge_base_entries (entry_id, workspace_id, draft_id, version, title_zh, summary_zh, source_tables_json, fields_json, status, schema_version, schema_sha256, contract_sha256, compiled_json_schema_json, fields_count, business_confirmers_json, approved_by, approver_role, approval_note, audit_receipt_id, merged_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?, ?, ?, ?, ?, 'kb_admin', ?, ?, ?)", (eid, ws_id, did, semver, dobj.entity_name_zh, summary, json.dumps(canvas, ensure_ascii=False), json.dumps([f.model_dump() for f in sfields], ensure_ascii=False), cver, csha, contract_sha256, cur["compiled_json_schema_json"], len(sfields), json.dumps([c.model_dump() for c in confs], ensure_ascii=False), approver_name.strip(), note.strip(), rcpt.receipt_id, now))
            con.execute("UPDATE kb_schema_drafts SET status = ?, updated_at = ? WHERE workspace_id = ? AND draft_id = ?", (nxt, now, ws_id, did))
            published = self._row_to_kb_entry(con.execute("SELECT * FROM knowledge_base_entries WHERE workspace_id = ? AND entry_id = ?", (ws_id, eid)).fetchone())
            self._upsert_kb_entry_fts_in_tx(con, published)
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            return KbFinalApproveResponse(entry=published, schema_draft=self._row_to_kb_schema_draft(con.execute("SELECT * FROM kb_schema_drafts WHERE workspace_id = ? AND draft_id = ?", (ws_id, did)).fetchone()), audit_receipt=rcpt, idempotent_replay=False)

    def list_kb_entries(self, workspace_id: str) -> list[KnowledgeBaseEntryRecord]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self._ensure_workspace_bootstrapped(ws_id, seeded=self.get_workspace(ws_id).seeded)
        return [self._row_to_kb_entry(r) for r in self._ro_connect().execute("SELECT * FROM knowledge_base_entries WHERE workspace_id = ? ORDER BY merged_at DESC, rowid DESC", (ws_id,)).fetchall()]

    def get_kb_entry(self, workspace_id: str, entry_id: str) -> KnowledgeBaseEntryRecord:
        ws_id, con = _validate_id(workspace_id, "workspace_id"), self._ro_connect()
        ws_row = con.execute("SELECT seeded FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone()
        if ws_row is None:
            raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")
        self._ensure_workspace_bootstrapped(ws_id, seeded=bool(ws_row["seeded"]))
        row = con.execute("SELECT * FROM knowledge_base_entries WHERE workspace_id = ? AND entry_id = ?", (ws_id, entry_id)).fetchone()
        if row is None:
            raise StoreNotFoundError("kb_entry_not_found", f"Knowledge base entry {entry_id!r} not found.")
        return self._row_to_kb_entry(row)

    def get_workspace_canvas_tables(self, workspace_id: str) -> list[str]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self._ensure_workspace_bootstrapped(ws_id, seeded=self.get_workspace(ws_id).seeded)
        row = self._ro_connect().execute("SELECT tables_json FROM kb_workspace_canvas WHERE workspace_id = ?", (ws_id,)).fetchone()
        return [str(t) for t in json.loads(row["tables_json"] or "[]")] if row is not None else []

    def update_workspace_canvas_tables(self, *, workspace_id: str, tables: list[str], source: str = "user_drag") -> KbCanvasTablesResponse:
        ws_id, now = _validate_id(workspace_id, "workspace_id"), utc_now_rfc3339()
        self.get_workspace(ws_id)
        with self._tx(immediate=True) as con:
            tiers = {str(r[0]): str(r[1]) for r in con.execute("SELECT table_name, post_silver_tier FROM source_tables WHERE workspace_id = ?", (ws_id,)).fetchall()}
            for r in con.execute("SELECT table_name, access_tier FROM uploaded_files WHERE workspace_id = ?", (ws_id,)).fetchall():
                tiers.setdefault(str(r[0]), str(r[1]))
            deduped: list[str] = []
            for raw in tables:
                cl = str(raw or "").strip()
                if not cl or cl not in tiers:
                    raise StoreValidationError("unknown_canvas_table", f"工作区中不存在数据表 {raw!r}。")
                if tiers[cl] == "PRIVATE_NEVER_CROSS":
                    raise StorePermissionError("private_table_canvas_forbidden", f"绝密不跨境表 {cl!r} 禁止加入跨部门共享画布。")
                if cl not in deduped:
                    deduped.append(cl)
            con.execute("INSERT INTO kb_workspace_canvas (workspace_id, tables_json, updated_source, updated_at) VALUES (?, ?, ?, ?) ON CONFLICT(workspace_id) DO UPDATE SET tables_json = excluded.tables_json, updated_source = excluded.updated_source, updated_at = excluded.updated_at", (ws_id, json.dumps(deduped, ensure_ascii=False), source, now))
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            return KbCanvasTablesResponse(workspace_id=ws_id, tables=deduped, updated_at=now)

    def clone_kb_entry_to_draft(self, *, workspace_id: str, entry_id: str, entity_name_zh: str | None = None) -> KbCloneDraftResponse:
        ws_id, now = _validate_id(workspace_id, "workspace_id"), utc_now_rfc3339()
        ws = self.get_workspace(ws_id)
        with self._tx(immediate=True) as con:
            if ws.seeded:
                self._ensure_baseline_kb_entries_in_tx(con, ws_id)
            row = con.execute("SELECT * FROM knowledge_base_entries WHERE workspace_id = ? AND entry_id = ?", (ws_id, entry_id)).fetchone()
            if row is None:
                raise StoreNotFoundError("kb_entry_not_found", f"未找到知识库条目 {entry_id!r}。")
            entry = self._row_to_kb_entry(row)
            cfields = [f.model_copy(update={"selected": True}) for f in entry.fields] or [f.model_copy() for f in self.scenario_pack.default_kb_schema_fields]
            title = entity_name_zh.strip() if entity_name_zh and entity_name_zh.strip() else f"{entry.title_zh}（迭代修订版）"
            compiled, sha = _compile_kb_json_schema(ws_id, title, cfields)
            cur = self._ensure_draft_row_in_tx(con, ws_id)
            con.execute("UPDATE kb_schema_drafts SET version = ?, schema_sha256 = ?, status = 'draft', entity_name_zh = ?, fields_json = ?, compiled_json_schema_json = ?, pushed_sha256 = NULL, pushed_note = '', pushed_at = NULL, updated_at = ? WHERE workspace_id = ? AND draft_id = ?", (int(cur["version"]) + 1, sha, title, json.dumps([f.model_dump() for f in cfields], ensure_ascii=False), json.dumps(compiled, ensure_ascii=False), now, ws_id, cur["draft_id"]))
            valid = {str(r[0]) for r in con.execute("SELECT table_name FROM source_tables WHERE workspace_id = ? UNION ALL SELECT table_name FROM uploaded_files WHERE workspace_id = ?", (ws_id, ws_id)).fetchall()}
            ctbls = list(dict.fromkeys(t for t in entry.source_tables if t in valid))
            if ctbls:
                con.execute("INSERT INTO kb_workspace_canvas (workspace_id, tables_json, updated_source, updated_at) VALUES (?, ?, 'clone_draft', ?) ON CONFLICT(workspace_id) DO UPDATE SET tables_json = excluded.tables_json, updated_source = excluded.updated_source, updated_at = excluded.updated_at", (ws_id, json.dumps(ctbls, ensure_ascii=False), now))
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            return KbCloneDraftResponse(schema_draft=self._row_to_kb_schema_draft(con.execute("SELECT * FROM kb_schema_drafts WHERE workspace_id = ? AND draft_id = ?", (ws_id, cur["draft_id"])).fetchone()), selected_tables=ctbls, cloned_from_entry_id=entry.entry_id)

    def get_kb_pipeline_state(self, workspace_id: str, *, actor_bu: BuId = "federation_mediator", actor_role: str = "bu_analyst") -> KbPipelineResponse:
        ws_id = _validate_id(workspace_id, "workspace_id")
        ws = self.get_workspace(ws_id)
        self._ensure_workspace_bootstrapped(ws_id, seeded=ws.seeded)
        con = self._ro_connect()
        elev = self._load_elevated_resources_ro(con, ws_id, actor_bu)
        crow = con.execute("SELECT tables_json FROM kb_workspace_canvas WHERE workspace_id = ?", (ws_id,)).fetchone()
        sel_tbls = [str(t) for t in json.loads(crow["tables_json"] or "[]")] if crow else []
        drow = con.execute("SELECT * FROM kb_schema_drafts WHERE workspace_id = ?", (ws_id,)).fetchone()
        if drow is None:
            with self._tx(immediate=True) as wcon:
                drow = self._ensure_draft_row_in_tx(wcon, ws_id)
        draft, review = self._row_to_kb_schema_draft(drow), self._build_business_review_state_in_tx(con, ws_id, drow)
        uploads = [self._row_to_uploaded_file(r, include_snippet=(str(r["bu_id"]) == actor_bu)) for r in con.execute("SELECT * FROM uploaded_files WHERE workspace_id = ? ORDER BY created_at DESC", (ws_id,)).fetchall() if visible_to(actor_bu, actor_role, owner_bu=str(r["bu_id"]), access_tier=r["access_tier"], resource_id=str(r["table_name"]), elevated_resources=elev)]
        conns = self.list_db_connections(ws_id, actor_bu=actor_bu, actor_role=actor_role)
        entries = [self._row_to_kb_entry(r) for r in con.execute("SELECT * FROM knowledge_base_entries WHERE workspace_id = ? ORDER BY merged_at DESC, rowid DESC", (ws_id,)).fetchall()]
        pcnt = int((con.execute("SELECT COUNT(*) FROM policy_audit_receipts WHERE workspace_id = ? AND tool_name = 'kb_preview_source_sample'", (ws_id,)).fetchone() or [0])[0])
        scnt = sum(1 for b in ws.business_units if b.bu_id in ("ecom_bu", "fin_bu") and b.silver_compiled)
        sready, idon, s2 = scnt == 2, bool(ws.seeded or uploads or conns), bool(pcnt > 0 or scnt > 0)
        latest = next((e for e in entries if e.schema_sha256 == draft.schema_sha256 and not e.entry_id.startswith("kbe_baseline_")), None) or next((e for e in entries if not e.entry_id.startswith("kbe_baseline_")), None)
        s5 = "双边统一口径签字完成（2/2）" if (review.fin_confirmed and review.ecom_confirmed) else ("1/2 已确认（财务部已签）" if review.fin_confirmed else ("1/2 已确认（电商部已签）" if review.ecom_confirmed else ("等待双边签字（0/2）" if review.pushed else "待第 4 步锁定后推送")))
        steps = [
            KbPipelineStepRecord(step_id="1_ingest", index=1, title_zh="接入与上传", status=("done" if idon else "active"), summary_zh=f"已接入 {ws.table_count} 张表（{ws.total_rows:,} 行）、{len(uploads)} 份上传、{len(conns)} 个只读库"),
            KbPipelineStepRecord(step_id="2_preview", index=2, title_zh="原库预览", status=("done" if s2 else ("active" if idon else "waiting")), summary_zh=("已完成受控原库样本排查" if s2 else "支持按部门视角预览前 10 行真实数据")),
            KbPipelineStepRecord(step_id="3_cleanse", index=3, title_zh="清洗重处理", status=("done" if sready else ("active" if idon and (s2 or scnt > 0) else "waiting")), summary_zh=("双部门只读清洗视图均已就绪" if sready else f"只读清洗进度：{scnt}/2")),
            KbPipelineStepRecord(step_id="4_schema", index=4, title_zh="JSON设计", status=("done" if draft.status in ("in_review", "business_confirmed", "merged") else ("active" if sready or draft.version > 1 else "waiting")), summary_zh=f"v{draft.version} · 已选 {sum(1 for f in draft.fields if f.selected)}/{len(draft.fields)} 字段 · {draft.schema_sha256[:10]}…"),
            KbPipelineStepRecord(step_id="5_business_confirm", index=5, title_zh="业务确认", status=("done" if draft.status in ("business_confirmed", "merged") else ("active" if draft.status == "in_review" else "waiting")), summary_zh=s5),
            KbPipelineStepRecord(step_id="6_final_approve", index=6, title_zh="终审入库", status=("done" if draft.status == "merged" and latest else ("active" if draft.status == "business_confirmed" else "locked")), summary_zh=(f"已入库 {latest.version} · {latest.approved_by}" if latest and draft.status == "merged" else ("双边确认达标，等待 kb_admin 终审" if draft.status == "business_confirmed" else "需完成双部门独立确认"))),
        ]
        return KbPipelineResponse(workspace_id=ws_id, steps=steps, uploads=uploads, connections=conns, schema_draft=draft, business_review=review, final_approval=KbFinalApprovalState(unlocked=(draft.status == "business_confirmed"), approved=(draft.status == "merged" and latest is not None), approved_by=(latest.approved_by if latest else None), approved_at=(latest.merged_at if latest else None), approved_sha256=(latest.schema_sha256 if latest else None), entry_id=(latest.entry_id if latest else None), silver_ready=sready, schema_locked=review.pushed, business_confirmed=(draft.status in ("business_confirmed", "merged"))), kb_entries=entries, selected_tables=sel_tbls)

    # --- Saved Views & Silver-Only Live View Data ---

    def list_kb_saved_views(self, workspace_id: str, entry_id: str, *, default_visible_columns: list[str] | None = None) -> list[KbSavedViewRecord]:
        vc = list(default_visible_columns or ())
        builtins = [
            KbSavedViewRecord(view_id=vid, name_zh=nm, view_type=vt, group_by=gb, visible_columns=(vc if has_c else []), is_builtin=True)  # type: ignore[arg-type]
            for vid, nm, vt, gb, has_c in (
                ("view_builtin_table", "实时业务数据表", "table", None, True), ("view_builtin_fields", "字段与口径表", "fields", None, True),
                ("view_builtin_lineage", "血缘关系图", "lineage", None, False), ("view_builtin_board", "密级看板", "board", "access_tier", True),
                ("view_builtin_schema", "JSON 契约与存证", "schema", None, False),
            )
        ]
        rows = self._ro_connect().execute("SELECT * FROM kb_saved_views WHERE workspace_id = ? AND entry_id = ? ORDER BY created_at ASC, view_id ASC", (_validate_id(workspace_id, "workspace_id"), entry_id)).fetchall()
        return builtins + [KbSavedViewRecord(view_id=r["view_id"], name_zh=r["name_zh"], view_type=r["view_type"], group_by=r["group_by"], visible_columns=json.loads(r["visible_columns_json"] or "[]"), filter_tier=r["filter_tier"], is_builtin=bool(r["is_builtin"]), created_at=r["created_at"]) for r in rows]

    def create_kb_saved_view(self, workspace_id: str, entry_id: str, *, name_zh: str, view_type: KbViewType, group_by: str | None = None, filter_tier: str | None = None, visible_columns: list[str] | None = None) -> KbSavedViewRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_kb_entry(ws_id, entry_id)
        vid, now = f"view_{uuid4().hex[:10]}", utc_now_rfc3339()
        cols = [str(c).strip() for c in (visible_columns or []) if str(c).strip()]
        gb, ft = (group_by.strip() if group_by and group_by.strip() else None), (filter_tier.strip() if filter_tier and filter_tier.strip() else None)
        with self._tx(immediate=True) as con:
            con.execute("INSERT INTO kb_saved_views (workspace_id, entry_id, view_id, name_zh, view_type, group_by, filter_tier, visible_columns_json, is_builtin, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?)", (ws_id, entry_id, vid, name_zh.strip(), view_type, gb, ft, json.dumps(cols, ensure_ascii=False), now))
            self._bump_workspace_revision_in_tx(con, ws_id, now)
        return KbSavedViewRecord(view_id=vid, name_zh=name_zh.strip(), view_type=view_type, group_by=gb, visible_columns=cols, filter_tier=ft, is_builtin=False, created_at=now)

    def delete_kb_saved_view(self, workspace_id: str, entry_id: str, view_id: str) -> KbSavedViewDeleteResponse:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_kb_entry(ws_id, entry_id)
        if view_id.startswith("view_builtin_"):
            raise StoreValidationError("builtin_view_cannot_delete", "内置系统视图不可删除。")
        with self._tx(immediate=True) as con:
            if con.execute("DELETE FROM kb_saved_views WHERE workspace_id = ? AND entry_id = ? AND view_id = ? AND is_builtin = 0", (ws_id, entry_id, view_id)).rowcount == 0:
                raise StoreNotFoundError("kb_view_not_found", f"Saved view {view_id!r} not found.")
            self._bump_workspace_revision_in_tx(con, ws_id)
        return KbSavedViewDeleteResponse(view_id=view_id, deleted=True)

    def _query_kb_silver_cached(self, workspace_id: str, profile: str) -> list[tuple[Any, ...]]:
        srev = self.get_silver_compile_revision(workspace_id)
        key = (workspace_id, srev, profile)
        with self._duckdb_lock:
            if (cached := self._silver_view_cache.get(key)) is not None:
                return cached
        con = self.get_ro_duckdb_conn(workspace_id, expected_revision=srev)
        try:
            rows = con.execute(_KB_SILVER_SQL[profile], [50]).fetchall()
        finally:
            con.close()
        with self._duckdb_lock:
            if len(self._silver_view_cache) >= 32:
                self._silver_view_cache.pop(next(iter(self._silver_view_cache)))
            self._silver_view_cache[key] = rows
        return rows

    def _query_kb_entry_live_rows(self, ws: Workspace, entry: KnowledgeBaseEntryRecord, *, actor_bu: BuId, actor_role: str, limit: int) -> tuple[list[KbViewDataColumn], list[dict[str, Any]]]:
        pack = self.scenario_pack
        fmeta = {f.key: f for f in entry.fields if f.selected} or {f.key: f for f in entry.fields}
        mspec = {m.key: (m.label_zh, m.dtype, m.access_tier, m.column_index) for m in pack.rev_metrics}
        creq = {pack.metric_aliases.get(k, k) for k in fmeta}
        is_csku = entry.entry_id.startswith("kbe_baseline_channel_sku") or ("sku_key" in fmeta and "campaign_id" in fmeta)
        is_rm = entry.entry_id.startswith("kbe_baseline_rev_recognition") or bool(creq & (set(mspec) - {"fiscal_month", "channel_id"})) or any(t in entry.source_tables for t in ("fin_recognized_rev_gl", "fin_accrued_mktg_ledger"))
        bmap = {b.bu_id: bool(b.silver_compiled) for b in ws.business_units}
        db_ok = ws.seeded and self.workspace_analytics_db(ws.workspace_id).is_file()
        if db_ok and is_csku and bmap.get("ecom_bu"):
            cols = [KbViewDataColumn(key=m.key, label_zh=m.label_zh, dtype=m.dtype, access_tier=m.access_tier) for m in pack.channel_sku_columns]
            rows = [{"channel_id": str(r[0]), "channel_name_zh": str(r[1]), "campaign_id": str(r[2]), "sku_key": str(r[3]), "sku_category": str(r[4]), "is_active_channel": bool(r[5]), "order_count": int(r[6])} for r in self._query_kb_silver_cached(ws.workspace_id, "channel_sku")[:limit]]
            return cols, rows
        if db_ok and is_rm and bmap.get("ecom_bu") and bmap.get("fin_bu"):
            pairs: list[tuple[str, str]] = [("fiscal_month", "fiscal_month"), ("channel_id", "channel_id")]
            for fk in fmeta:
                cn = pack.metric_aliases.get(fk, fk)
                if cn in mspec and fk not in {p[0] for p in pairs}:
                    pairs.append((fk, cn))
            if len(pairs) <= 2:
                pairs = [(k, k) for k in pack.rev_default_keys]
            cols = [KbViewDataColumn(key=ok, label_zh=(fmeta[ok].label_zh if ok in fmeta else mspec[cn][0]), dtype=(fmeta[ok].json_type if ok in fmeta else mspec[cn][1]), access_tier=(fmeta[ok].access_tier if ok in fmeta else mspec[cn][2])) for ok, cn in pairs]
            return cols, [{ok: _json_safe_value(t[mspec[cn][3]]) for ok, cn in pairs} for t in self._query_kb_silver_cached(ws.workspace_id, "rev_mktg")[:limit]]
        elev = self._load_elevated_resources_ro(self._ro_connect(), ws.workspace_id, actor_bu)
        for tn in entry.source_tables:
            upl = self.get_uploaded_file(ws.workspace_id, tn)
            if upl is not None and visible_to(actor_bu, actor_role, owner_bu=upl.bu_id, access_tier=upl.access_tier, resource_id=upl.table_name, elevated_resources=elev):
                _, pcols, prows, _ = self.read_uploaded_file_preview(ws.workspace_id, upl, limit=min(limit, 20), super_admin_mask=((actor_role or "").strip().lower() == "super_admin"))
                return [KbViewDataColumn(key=c.name, label_zh=c.name, dtype=c.dtype, access_tier=upl.access_tier) for c in pcols], prows
        if db_ok and bmap.get("fin_bu"):
            return ([KbViewDataColumn(key="fiscal_month", label_zh="财报归属月份", dtype="string", access_tier="SHARED_CONTRACT"), KbViewDataColumn(key="channel_id", label_zh="标准渠道编码", dtype="string", access_tier="SHARED_CONTRACT"), KbViewDataColumn(key="fin_net_revenue_wan", label_zh="财务净确收收入 (万元)", dtype="number", access_tier="BOUNDARY_AGGREGATE")], [{"fiscal_month": str(r[0]), "channel_id": str(r[1]), "fin_net_revenue_wan": _json_safe_value(r[2])} for r in self._query_kb_silver_cached(ws.workspace_id, "fin_summary")[:limit]])
        return [KbViewDataColumn(key=f.key, label_zh=f.label_zh, dtype=f.json_type, access_tier=f.access_tier) for f in fmeta.values()], []

    def build_kb_entry_view_data(self, workspace_id: str, entry_id: str, *, actor_bu: BuId, actor_role: str = "bu_analyst", limit: int = 20) -> tuple[KnowledgeBaseEntryRecord, list[KbViewDataColumn], list[dict[str, Any]], KbLineageGraph, list[KbSavedViewRecord]]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        ws, entry = self.get_workspace(ws_id), self.get_kb_entry(ws_id, entry_id)
        dcols, drows = self._query_kb_entry_live_rows(ws, entry, actor_bu=actor_bu, actor_role=actor_role, limit=max(1, min(int(limit), 50)))
        con, lbls, snodes, edges = self._ro_connect(), self.scenario_pack.table_label_map(), [], []
        for tn in (list(entry.source_tables) or ["dim_channel_campaign_map_dirty", "fin_recognized_rev_gl"]):
            meta = self.get_source_table(ws_id, tn)
            snodes.append(KbLineageSourceNode(id=f"src:{tn}", table_name=tn, label_zh=lbls.get(tn, tn), owner_bu=(str(meta["bu_id"]) if meta and meta.get("bu_id") else "federation_mediator"), access_tier=(meta["access_tier"] if meta else "BOUNDARY_AGGREGATE"), row_count=(int(meta["row_count"]) if meta else 0)))
            edges.append(KbLineageEdge(from_id=f"src:{tn}", to="trn:cleansing", label_zh="只读采集与异常隔离"))
        rcnt = sum(len(json.loads(r[0] or "{}").get("rules", [])) for r in con.execute("SELECT spec_json FROM cleansing_plans WHERE workspace_id = ? AND status = 'compiled'", (ws_id,)).fetchall()) or 8
        knid = f"kb:{entry.entry_id}"
        edges.extend([KbLineageEdge(from_id="trn:cleansing", to="trn:pep_guard", label_zh="剔除绝密列 · k≥10 聚合"), KbLineageEdge(from_id="trn:pep_guard", to=knid, label_zh="双边签字 · 契约发布")])
        consumers = []
        for d in con.execute("SELECT dept_id, name_zh, dsh_bu_scope FROM org_departments WHERE workspace_id = ? ORDER BY CASE dept_id WHEN 'federation_mediator' THEN 0 WHEN 'fin_bu' THEN 1 WHEN 'ecom_bu' THEN 2 ELSE 3 END, created_at ASC", (ws_id,)).fetchall():
            cid, sc = f"bu:{d['dept_id']}", str(d["dsh_bu_scope"])
            consumers.append(KbLineageConsumerNode(id=cid, label_zh=str(d["name_zh"]), access_label=("共享口径 + k≥10 聚合总览" if sc == "federation_mediator" else ("财务口径对账 + 聚合只读" if sc == "fin_bu" else "电商运营问数 + 聚合只读"))))
            edges.append(KbLineageEdge(from_id=knid, to=cid, label_zh="受控授权消费"))
        lineage = KbLineageGraph(source_nodes=snodes, transform_nodes=[KbLineageTransformNode(id="trn:cleansing", label_zh="只读物理清洗与口径对齐", rules_count=rcnt), KbLineageTransformNode(id="trn:pep_guard", label_zh="4 级密级脱敏与 k≥10 匿名守卫", rules_count=4)], kb_node=KbLineageKbNode(id=knid, label_zh=entry.title_zh, version=entry.version, field_count=len(entry.fields) or entry.fields_count), consumer_nodes=consumers, edges=edges)
        return entry, dcols, drows, lineage, self.list_kb_saved_views(ws_id, entry.entry_id, default_visible_columns=[c.key for c in dcols])

    # --- KB v2 Assets, Paginated Catalog, SQL-Filtered FTS5 BM25 & Focused Ego-Graph ---

    def get_kb_asset(self, workspace_id: str, asset_id: str, actor_bu: BuId = "federation_mediator", actor_role: str = "bu_analyst") -> KbAssetRecord:
        """Read KB asset under strict PEP with UNIFORM 404 for missing or hidden assets (zero oracle)."""
        ws_id = _validate_id(workspace_id, "workspace_id")
        self._ensure_workspace_bootstrapped(ws_id, seeded=self.get_workspace(ws_id).seeded)
        con = self._ro_connect()
        row = con.execute("SELECT * FROM kb_assets WHERE workspace_id = ? AND asset_id = ? AND lifecycle = 'active_kb' LIMIT 1", (ws_id, asset_id)).fetchone()
        if row is None:
            raise StoreNotFoundError("kb_asset_not_found", f"Knowledge base asset {asset_id!r} not found in workspace {ws_id!r}.")
        asset = self._row_to_kb_asset(row)
        if not visible_to(actor_bu, actor_role, owner_bu=asset.owner_bu, access_tier=asset.access_tier, resource_id=asset.asset_id, elevated_resources=self._load_elevated_resources_ro(con, ws_id, actor_bu)):
            raise StoreNotFoundError("kb_asset_not_found", f"Knowledge base asset {asset_id!r} not found in workspace {ws_id!r}.")
        return asset.model_copy(update={"media_svg": _sanitize_svg_text(asset.media_svg)}) if asset.media_svg else asset

    def create_kb_asset(
        self, *, workspace_id: str, title_zh: str, asset_kind: Literal["glossary", "doc_multimodal"], library_scope: KbLibraryScope,
        summary_zh: str, content_md: str, access_tier: AccessTier, owner_bu: BuId, bound_tables: list[str] | None = None,
        bound_fields: list[str] | None = None, keywords: list[str] | None = None, mime_type: str = "text/markdown",
        media_svg: str = "", source_upload_id: str | None = None, caller_bu: BuId | None = None, caller_role: str = "bu_analyst",
    ) -> KbAssetRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_workspace(ws_id)
        bt = list(dict.fromkeys(str(t).strip() for t in (bound_tables or []) if str(t).strip()))
        bf = list(dict.fromkeys(str(f).strip() for f in (bound_fields or []) if str(f).strip()))
        kw = list(dict.fromkeys(str(k).strip() for k in (keywords or []) if str(k).strip()))
        svg, sref, emime, eff_caller = (_sanitize_svg_text(media_svg) if media_svg.strip() else ""), "manual:workbench", mime_type.strip() or "text/markdown", caller_bu or owner_bu
        if source_upload_id:
            upl = self.get_uploaded_file(ws_id, source_upload_id.strip())
            if upl is None:
                raise StoreNotFoundError("upload_not_found", f"未找到上传文件 {source_upload_id!r}。")
            if upl.access_tier == "PRIVATE_NEVER_CROSS" and (upl.bu_id != eff_caller or owner_bu != upl.bu_id or access_tier != "PRIVATE_NEVER_CROSS"):
                raise StorePermissionError("upload_ownership_violation", "禁止跨部门引用或降级发布绝密上传文件。")
            if upl.access_tier == "ELEVATION_GATED" and (upl.bu_id != eff_caller or owner_bu != upl.bu_id):
                raise StorePermissionError("upload_ownership_violation", "禁止非归属部门发布受控提权上传文件。")
            if upl.bu_id not in (eff_caller, "federation_mediator") and upl.access_tier != "SHARED_CONTRACT":
                raise StorePermissionError("upload_ownership_violation", "禁止非归属部门引用其他部门受限上传文件。")
            sref = f"upload:{upl.upload_id}"
            if not svg and upl.kind == "svg":
                sp = (self.data_dir / upl.relative_path).resolve()
                if self.data_dir.resolve() in sp.parents and sp.is_file():
                    svg, emime = _sanitize_svg_text(sp.read_text(encoding="utf-8", errors="replace")), "image/svg+xml"
            elif emime == "text/markdown" and upl.kind in _MULTIMODAL_MIME_BY_KIND:
                emime = _MULTIMODAL_MIME_BY_KIND[upl.kind]
        aid, now = f"kba_{uuid4().hex[:12]}", utc_now_rfc3339()
        meta = _build_asset_metadata_json(asset_id=aid, workspace_id=ws_id, asset_kind=asset_kind, library_scope=library_scope, owner_bu=owner_bu, access_tier=access_tier, version="v1.0.0", mime_type=emime, bound_tables=bt, bound_fields=bf, keywords=kw, content_md=content_md.strip(), media_svg=svg, source_ref=sref, domain_zh=("业务词典与指标口径" if asset_kind == "glossary" else "文档与多模态知识资产"), created_at=now)
        with self._tx(immediate=True) as con:
            self._ensure_baseline_kb_assets_in_tx(con, ws_id)
            con.execute("INSERT INTO kb_assets (asset_id, workspace_id, library_scope, asset_kind, lifecycle, title_zh, summary_zh, content_md, mime_type, media_svg, access_tier, owner_bu, bound_tables_json, bound_fields_json, keywords_json, metadata_json, version, source_ref, created_at, updated_at) VALUES (?, ?, ?, ?, 'active_kb', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'v1.0.0', ?, ?, ?)", (aid, ws_id, library_scope, asset_kind, title_zh.strip(), summary_zh.strip(), content_md.strip(), emime, svg, access_tier, owner_bu, json.dumps(bt, ensure_ascii=False), json.dumps(bf, ensure_ascii=False), json.dumps(kw, ensure_ascii=False), json.dumps(meta, ensure_ascii=False), sref, now, now))
            rec = self._row_to_kb_asset(con.execute("SELECT * FROM kb_assets WHERE workspace_id = ? AND asset_id = ?", (ws_id, aid)).fetchone())
            self._upsert_kb_asset_fts_in_tx(con, rec)
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            return rec

    def get_kb_catalog(
        self, workspace_id: str, *, actor_bu: BuId = "federation_mediator", actor_role: str = "bu_analyst",
        library_scope: KbLibraryScopeFilter = "all", include_content: bool = True, limit: int | None = None, cursor: str | None = None,
    ) -> KbCatalogResponse:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self._ensure_workspace_bootstrapped(ws_id, seeded=self.get_workspace(ws_id).seeded)
        con = self._ro_connect()
        elev = self._load_elevated_resources_ro(con, ws_id, actor_bu)
        entries = [self._row_to_kb_entry(r) for r in con.execute("SELECT * FROM knowledge_base_entries WHERE workspace_id = ? ORDER BY merged_at DESC, rowid DESC", (ws_id,)).fetchall()]
        acols = "*" if include_content else "asset_id, workspace_id, library_scope, asset_kind, lifecycle, title_zh, summary_zh, '' AS content_md, mime_type, '' AS media_svg, access_tier, owner_bu, bound_tables_json, bound_fields_json, keywords_json, metadata_json, version, source_ref, created_at, updated_at"
        assets = [a for a in (self._row_to_kb_asset(r) for r in con.execute(f"SELECT {acols} FROM kb_assets WHERE workspace_id = ? AND lifecycle = 'active_kb' ORDER BY created_at DESC, asset_id ASC", (ws_id,)).fetchall()) if visible_to(actor_bu, actor_role, owner_bu=a.owner_bu, access_tier=a.access_tier, resource_id=a.asset_id, elevated_resources=elev)]
        uploads = [self._row_to_uploaded_file(r, include_snippet=(str(r["bu_id"]) == actor_bu)) for r in con.execute("SELECT * FROM uploaded_files WHERE workspace_id = ? ORDER BY created_at DESC, upload_id DESC", (ws_id,)).fetchall() if visible_to(actor_bu, actor_role, owner_bu=str(r["bu_id"]), access_tier=r["access_tier"], resource_id=str(r["table_name"]), elevated_resources=elev)]
        raw_ob = {str(r[0]): str(r[1]) for r in con.execute("SELECT table_name, bu_id FROM source_tables WHERE workspace_id = ?", (ws_id,)).fetchall()}
        itbls_all = self.annotate_sources_for_bu(ws_id, actor_bu, active_grant_resources=elev, actor_role=actor_role, active_org_grant_resources=elev)
        obt = {s.table_name: raw_ob.get(s.table_name, s.bu_id) for s in itbls_all}
        act_all, arc_all = [e for e in entries if e.status == "active"], [e for e in entries if e.status != "active"]
        ms = {e.entry_id: _infer_model_library_scope(e, obt) for e in entries}
        counts = {"shared": 0, "fin_bu": 0, "ecom_bu": 0}
        for e in act_all:
            counts[ms[e.entry_id]] += 1
        for a in assets:
            counts[a.library_scope] += 1
        if library_scope == "all":
            act, arc, scoped_a, iupl, itbl = act_all, arc_all, assets, uploads, itbls_all
        else:
            act, arc, scoped_a = [e for e in act_all if ms[e.entry_id] == library_scope], [e for e in arc_all if ms[e.entry_id] == library_scope], [a for a in assets if a.library_scope == library_scope]
            if library_scope == "shared":
                iupl, itbl = [u for u in uploads if u.bu_id == "federation_mediator" or u.access_tier == "SHARED_CONTRACT"], [t for t in itbls_all if t.access_tier == "SHARED_CONTRACT" or obt.get(t.table_name) == "federation_mediator"]
            else:
                iupl, itbl = [u for u in uploads if u.bu_id == library_scope], [t for t in itbls_all if obt.get(t.table_name, t.bu_id) == library_scope]
        if cursor is not None or limit is not None:
            start = 0
            if cursor:
                try:
                    start = int(cursor)
                    if start < 0:
                        raise ValueError
                except ValueError as exc:
                    raise StoreValidationError("invalid_cursor", f"Invalid pagination cursor: {cursor!r}") from exc
            psize = max(1, min(int(limit), 500)) if limit is not None else len(scoped_a)
            scoped_a = scoped_a[start : start + psize]
        return KbCatalogResponse(workspace_id=ws_id, actor_bu=actor_bu, actor_role=actor_role, library_scope=library_scope, library_counts=KbLibraryCounts(all=sum(counts.values()), **counts), active_models=act, archived_models=arc, glossary_assets=[a for a in scoped_a if a.asset_kind == "glossary"], doc_multimodal_assets=[a for a in scoped_a if a.asset_kind == "doc_multimodal"], inbox_uploads=iupl, inbox_tables=itbl)

    def search_kb_bm25(self, workspace_id: str, *, query: str, actor_bu: BuId = "federation_mediator", actor_role: str = "bu_analyst", library_scope: KbLibraryScopeFilter = "all", limit: int = 10) -> list[KbSearchHit]:
        """PEP-enforced SQLite FTS5 BM25 filtering workspace, scope, owner & tier INSIDE SQLite before LIMIT."""
        ws_id = _validate_id(workspace_id, "workspace_id")
        self._ensure_workspace_bootstrapped(ws_id, seeded=self.get_workspace(ws_id).seeded)
        bounded, cleaned = max(1, min(int(limit), 50)), (query or "").strip()
        strict_expr, relaxed_expr = _build_fts5_queries(cleaned)
        if not strict_expr and not relaxed_expr:
            return []
        con = self._ro_connect()
        elev, is_sa = self._load_elevated_resources_ro(con, ws_id, actor_bu), (actor_role or "").strip().lower() == "super_admin"

        def _q(mexpr: str, cap: int) -> list[sqlite3.Row]:
            cl, prm = ["workspace_id = ?"], [ws_id]
            if library_scope != "all":
                cl.append("library_scope = ?")
                prm.append(library_scope)
            if not is_sa:
                if elev:
                    cl.append(f"(owner_bu = ? OR access_tier IN ('SHARED_CONTRACT', 'BOUNDARY_AGGREGATE') OR (access_tier = 'ELEVATION_GATED' AND doc_id IN ({','.join('?' for _ in elev)})))")
                    prm.extend([actor_bu, *sorted(elev)])
                else:
                    cl.append("(owner_bu = ? OR access_tier IN ('SHARED_CONTRACT', 'BOUNDARY_AGGREGATE'))")
                    prm.append(actor_bu)
            return con.execute(f"SELECT doc_id, doc_type, bm25(kb_assets_fts, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 10.0, 6.0, 1.0) AS rank_score FROM kb_assets_fts WHERE {' AND '.join(cl)} AND kb_assets_fts MATCH ? ORDER BY rank_score ASC LIMIT ?", [*prm, mexpr, cap]).fetchall()

        scores: dict[str, tuple[str, float]] = {}
        fcap = max(bounded * 2, 16)
        if strict_expr:
            for r in _q(strict_expr, fcap):
                scores[str(r[0])] = (str(r[1]), round(max(0.01, -float(r[2])) + 100.0, 4))
        if relaxed_expr and relaxed_expr != strict_expr and len(scores) < bounded:
            for r in _q(relaxed_expr, fcap):
                if (did := str(r[0])) not in scores:
                    scores[did] = (str(r[1]), round(max(0.01, -float(r[2])), 4))
        if not scores:
            return []
        aids, eids = [d for d, (dt, _) in scores.items() if dt == "asset"], [d for d, (dt, _) in scores.items() if dt != "asset"]
        amap = {str(r["asset_id"]): self._row_to_kb_asset(r) for r in con.execute(f"SELECT asset_id, workspace_id, library_scope, asset_kind, lifecycle, title_zh, summary_zh, content_md, mime_type, '' AS media_svg, access_tier, owner_bu, bound_tables_json, bound_fields_json, keywords_json, metadata_json, version, source_ref, created_at, updated_at FROM kb_assets WHERE workspace_id = ? AND lifecycle = 'active_kb' AND asset_id IN ({','.join('?' for _ in aids)})", [ws_id, *aids]).fetchall()} if aids else {}
        emap = {str(r["entry_id"]): self._row_to_kb_entry(r) for r in con.execute(f"SELECT * FROM knowledge_base_entries WHERE workspace_id = ? AND status = 'active' AND entry_id IN ({','.join('?' for _ in eids)})", [ws_id, *eids]).fetchall()} if eids else {}
        rtbls = sorted({t for e in emap.values() for t in e.source_tables})
        obt = {str(r[0]): str(r[1]) for r in con.execute(f"SELECT table_name, bu_id FROM source_tables WHERE workspace_id = ? AND table_name IN ({','.join('?' for _ in rtbls)})", [ws_id, *rtbls]).fetchall()} if rtbls else {}
        hits: list[KbSearchHit] = []
        for did, (dt, sc) in sorted(scores.items(), key=lambda it: (-it[1][1], it[0])):
            if len(hits) >= bounded:
                break
            if dt == "asset":
                a = amap.get(did)
                if a and visible_to(actor_bu, actor_role, owner_bu=a.owner_bu, access_tier=a.access_tier, resource_id=a.asset_id, elevated_resources=elev) and (library_scope == "all" or a.library_scope == library_scope):
                    hits.append(KbSearchHit(asset_id=a.asset_id, asset_kind=a.asset_kind, library_scope=a.library_scope, title_zh=a.title_zh, summary_zh=a.summary_zh, snippet_zh=_make_search_snippet(cleaned, f"{a.summary_zh}\n{a.content_md}"), score=sc, access_tier=a.access_tier, owner_bu=a.owner_bu, bound_tables=list(a.bound_tables), bound_fields=list(a.bound_fields), metadata_json=dict(a.metadata_json)))
            elif (e := emap.get(did)) is not None:
                ms = _infer_model_library_scope(e, obt)
                if library_scope == "all" or ms == library_scope:
                    ft = "；".join(f"{f.label_zh}({f.key}): {f.formula_zh or f.description_zh}" for f in e.fields)
                    hits.append(KbSearchHit(asset_id=e.entry_id, asset_kind="data_model", library_scope=ms, title_zh=e.title_zh, summary_zh=e.summary_zh, snippet_zh=_make_search_snippet(cleaned, f"{e.summary_zh}\n{ft}"), score=sc, access_tier="SHARED_CONTRACT", owner_bu=("federation_mediator" if ms == "shared" else ms), bound_tables=list(e.source_tables), bound_fields=[f.key for f in e.fields], metadata_json=_build_model_metadata_json(e, ms)))
        return hits

    def build_kb_graph(
        self, workspace_id: str, *, actor_bu: BuId = "federation_mediator", actor_role: str = "bu_analyst",
        library_scope: KbLibraryScopeFilter = "all", include_fields: bool = False,
        expand_node_id: str | None = None, max_nodes: int = 120, focus_node_id: str | None = None,
    ) -> KbGraphResponse:
        """Build PEP-enforced Obsidian Knowledge Graph capped to focused ego-neighborhood (<= max_nodes)."""
        ws_id = _validate_id(workspace_id, "workspace_id")
        self._ensure_workspace_bootstrapped(ws_id, seeded=self.get_workspace(ws_id).seeded)
        con, pack = self._ro_connect(), self.scenario_pack
        elev, is_sa = self._load_elevated_resources_ro(con, ws_id, actor_bu), (actor_role or "").strip().lower() == "super_admin"
        lbls, sfmap = pack.table_label_map(), pack.table_safe_fields_map()
        depts = con.execute("SELECT * FROM org_departments WHERE workspace_id = ? ORDER BY CASE dept_id WHEN 'federation_mediator' THEN 0 WHEN 'fin_bu' THEN 1 WHEN 'ecom_bu' THEN 2 ELSE 3 END, created_at ASC", (ws_id,)).fetchall()
        entries = [self._row_to_kb_entry(r) for r in con.execute("SELECT * FROM knowledge_base_entries WHERE workspace_id = ? AND status = 'active' ORDER BY merged_at DESC, rowid DESC", (ws_id,)).fetchall()]
        assets = [a for a in (self._row_to_kb_asset(r) for r in con.execute("SELECT asset_id, workspace_id, library_scope, asset_kind, lifecycle, title_zh, summary_zh, CASE WHEN asset_kind = 'doc_multimodal' THEN content_md ELSE '' END AS content_md, mime_type, '' AS media_svg, access_tier, owner_bu, bound_tables_json, bound_fields_json, keywords_json, metadata_json, version, source_ref, created_at, updated_at FROM kb_assets WHERE workspace_id = ? AND lifecycle = 'active_kb' ORDER BY created_at DESC, asset_id ASC", (ws_id,)).fetchall()) if visible_to(actor_bu, actor_role, owner_bu=a.owner_bu, access_tier=a.access_tier, resource_id=a.asset_id, elevated_resources=elev)]
        raw_ob: dict[str, BuId] = {str(r[0]): r[1] for r in con.execute("SELECT table_name, bu_id FROM source_tables WHERE workspace_id = ?", (ws_id,)).fetchall()}
        sources = self.annotate_sources_for_bu(ws_id, actor_bu, active_grant_resources=elev, actor_role=actor_role, active_org_grant_resources=elev)
        obt = {s.table_name: raw_ob.get(s.table_name, s.bu_id) for s in sources}
        nodes, edges = {}, {}

        def _edge(s: str, t: str, k: KbGraphEdgeKind, lbl: str, *, dashed: bool = False) -> None:
            if s != t and (eid := f"edge:{k}:{s}->{t}") not in edges:
                edges[eid] = KbGraphEdge(id=eid, source=s, target=t, kind=k, label_zh=lbl, dashed=dashed)

        for d in depts:
            did, sbu = str(d["dept_id"]), d["dsh_bu_scope"]
            nodes[f"dept:{did}"] = KbGraphNode(id=f"dept:{did}", kind="department", label_zh=str(d["name_zh"]), subtitle_zh=f"负责人 {d['owner_name']} · {d['description_zh'][:36]}", owner_bu=sbu, library_scope=("shared" if sbu == "federation_mediator" else sbu), access_tier="SHARED_CONTRACT", metadata_json={"dept_id": did, "owner_name": str(d["owner_name"]), "dsh_bu_scope": sbu, "accent_color": str(d["accent_color"])})

        locked_tbls: set[str] = set()
        for src in sources:
            tn, ob = src.table_name, obt.get(src.table_name, src.bu_id)
            lk = (not is_sa) and (ob != actor_bu) and (src.access_tier == "PRIVATE_NEVER_CROSS" or (src.access_tier == "ELEVATION_GATED" and not bool(src.preview_allowed)))
            if lk:
                locked_tbls.add(tn)
            tzh, nid = _GRAPH_TIER_ZH.get(src.access_tier, src.access_tier), f"table:{tn}"
            meta: dict[str, Any] = {"schema_version": "cantir.kb.metadata.v2", "table_name": tn, "owner_bu": ob, "access_tier": src.access_tier, "post_silver_tier": src.post_silver_tier, "locked": lk, "access_status": src.access_status}
            if not lk:
                meta["row_count"] = src.row_count
            nodes[nid] = KbGraphNode(id=nid, kind="source_table", label_zh=lbls.get(tn, tn), subtitle_zh=(f"{tn} · {tzh}（已锁定 · 403 隔离）" if lk else f"{tn} · {src.row_count:,} 行 · {tzh}"), owner_bu=ob, library_scope=("shared" if (src.access_tier == "SHARED_CONTRACT" or ob == "federation_mediator") else ob), access_tier=src.access_tier, locked=lk, bound_fields=([] if lk else [f[0] for f in sfmap.get(tn, ())]), metadata_json=meta, table_name=tn)
            if f"dept:{ob}" in nodes:
                _edge(nid, f"dept:{ob}", "owned_by", "归属部门")
            if lk and f"dept:{actor_bu}" in nodes:
                _edge(f"dept:{actor_bu}", nid, "restricted_boundary", "403 密级隔离（禁止原始跨部门读取）", dashed=True)

        for je in pack.join_edges:
            if f"table:{je.left_table}" in nodes and f"table:{je.right_table}" in nodes:
                _edge(f"table:{je.left_table}", f"table:{je.right_table}", "join_key", je.label_zh, dashed=(je.left_table in locked_tbls or je.right_table in locked_tbls))

        mfmap: dict[str, list[KbSchemaField]] = {}
        m_by_t: dict[str, list[str]] = {}
        m_by_f: dict[str, list[str]] = {}
        for e in entries:
            ms = _infer_model_library_scope(e, obt)
            mo: BuId = "federation_mediator" if ms == "shared" else ms
            mid = f"model:{e.entry_id}"
            mfmap[mid] = list(e.fields)
            for st in e.source_tables:
                m_by_t.setdefault(st, []).append(mid)
            for fld in e.fields:
                m_by_f.setdefault(fld.key, []).append(mid)
            nodes[mid] = KbGraphNode(id=mid, kind="data_model", label_zh=e.title_zh, subtitle_zh=f"{e.version} · {len(e.fields) or e.fields_count} 项治理字段 · 生效中", owner_bu=mo, library_scope=ms, access_tier="SHARED_CONTRACT", bound_fields=[f.key for f in e.fields], metadata_json=_build_model_metadata_json(e, ms), entry_id=e.entry_id)
            if f"dept:{mo}" in nodes:
                _edge(mid, f"dept:{mo}", "owned_by", "归属治理域")
            for st in e.source_tables:
                if f"table:{st}" in nodes:
                    _edge(f"table:{st}", mid, "cleanses_into", ("只读清洗入模（k≥10 聚合）" if st in locked_tbls else "只读清洗入模"), dashed=(st in locked_tbls))

        gl_refs: dict[str, list[str]] = {"vip": [], "mktg": [], "rev": []}
        docs: list[KbAssetRecord] = []
        for a in assets:
            aid, kind = f"asset:{a.asset_id}", ("glossary" if a.asset_kind == "glossary" else "doc_multimodal")
            if kind == "glossary":
                for k, pref in (("vip", "kba_glossary_vip_v5_v6"), ("mktg", "kba_glossary_mktg_accrual"), ("rev", "kba_glossary_rev_bridge")):
                    if a.asset_id.startswith(pref):
                        gl_refs[k].append(aid)
            else:
                docs.append(a)
            tzh = _GRAPH_TIER_ZH.get(a.access_tier, a.access_tier)
            nodes[aid] = KbGraphNode(id=aid, kind=kind, label_zh=a.title_zh, subtitle_zh=(f"业务词典 · {a.version} · {tzh}" if kind == "glossary" else f"文档/多模态 ({a.mime_type}) · {tzh}"), owner_bu=a.owner_bu, library_scope=a.library_scope, access_tier=a.access_tier, bound_fields=list(a.bound_fields), metadata_json=dict(a.metadata_json), asset_id=a.asset_id)  # type: ignore[arg-type]
            if f"dept:{a.owner_bu}" in nodes:
                _edge(aid, f"dept:{a.owner_bu}", "owned_by", "归属部门")
            ek: KbGraphEdgeKind = "defines_concept" if kind == "glossary" else "documents"
            matched: list[str] = []
            for bt in a.bound_tables:
                if f"table:{bt}" in nodes:
                    _edge(aid, f"table:{bt}", ek, ("定义业务口径" if kind == "glossary" else "文档/架构关联"), dashed=(bt in locked_tbls))
                matched.extend(m_by_t.get(bt, ()))
            for bf in a.bound_fields:
                matched.extend(m_by_f.get(bf, ()))
            for mid in dict.fromkeys(matched):
                _edge(aid, mid, ek, ("约束模型口径" if kind == "glossary" else "业务背景说明"))
        for doc in docs:
            dtxt = f"{doc.title_zh} {doc.summary_zh} {doc.content_md} {' '.join(doc.keywords)}".upper()
            for key, toks, lbl in (("vip", ("V5", "V6", "VIP"), "引用 V5/V6 高价值客群口径"), ("mktg", ("ROI", "营销"), "引用全口径营销费标准"), ("rev", ("确收", "退货"), "引用三数确收桥口径")):
                if gl_refs[key] and any(t in dtxt for t in toks):
                    for gnid in gl_refs[key]:
                        _edge(f"asset:{doc.asset_id}", gnid, "documents", lbl)

        def _rnid(raw: str | None) -> str | None:
            return next((c for c in (r, f"table:{r}", f"model:{r}", f"asset:{r}") if c in nodes), None) if (r := (raw or "").strip()) else None

        rexp = _rnid(expand_node_id)
        exp_targets = {nid for nid, n in nodes.items() if include_fields and n.kind in ("data_model", "source_table") and not n.locked}
        if rexp and not nodes[rexp].locked:
            exp_targets.add(rexp)
        exp_fkeys: set[str] = set()
        for tnid in sorted(exp_targets):
            tnode = nodes[tnid]
            if tnode.kind == "data_model":
                for f in mfmap.get(tnid, []):
                    fid = f"field:{f.key}"
                    nodes.setdefault(fid, KbGraphNode(id=fid, kind="field", label_zh=f"{f.label_zh} ({f.key})", subtitle_zh=f.formula_zh or f.description_zh or f.source_mapping, owner_bu=tnode.owner_bu, library_scope=tnode.library_scope, access_tier=f.access_tier, bound_fields=[f.key], metadata_json={"field_key": f.key, "label_zh": f.label_zh, "json_type": f.json_type, "source_mapping": f.source_mapping, "formula_zh": f.formula_zh, "access_tier": f.access_tier}))
                    exp_fkeys.add(f.key)
                    _edge(tnid, fid, "has_field", "包含治理字段")
            elif tnode.kind == "source_table" and tnode.table_name:
                for fk, fl, ft in sfmap.get(tnode.table_name, ()):
                    fid = f"field:{fk}"
                    nodes.setdefault(fid, KbGraphNode(id=fid, kind="field", label_zh=f"{fl} ({fk})", subtitle_zh=f"{tnode.table_name}.{fk}", owner_bu=tnode.owner_bu, library_scope=tnode.library_scope, access_tier=ft, bound_fields=[fk], metadata_json={"field_key": fk, "label_zh": fl, "table_name": tnode.table_name, "access_tier": ft}))
                    exp_fkeys.add(fk)
                    _edge(tnid, fid, "has_field", "表结构字段")
        if exp_fkeys:
            for a in assets:
                if (aid := f"asset:{a.asset_id}") in nodes:
                    for bf in a.bound_fields:
                        if bf in exp_fkeys:
                            _edge(aid, f"field:{bf}", ("defines_concept" if a.asset_kind == "glossary" else "documents"), ("定义字段口径" if a.asset_kind == "glossary" else "文档提及字段"))

        if library_scope != "all":
            primary = {nid for nid, n in nodes.items() if n.library_scope == library_scope or (library_scope in ("fin_bu", "ecom_bu") and n.owner_bu == library_scope)}
            if rexp:
                primary.add(rexp)
            keep = set(primary)
            for e in edges.values():
                if e.source in primary:
                    keep.add(e.target)
                elif e.target in primary:
                    keep.add(e.source)
        else:
            keep = set(nodes)

        cap = max(10, int(max_nodes))
        if len(keep) > cap:
            adj: dict[str, list[str]] = {nid: [] for nid in keep}
            for e in edges.values():
                if e.source in keep and e.target in keep:
                    adj[e.source].append(e.target)
                    adj[e.target].append(e.source)
            rfocus = _rnid(focus_node_id) or rexp
            seeds = ([rfocus] if rfocus and rfocus in keep else []) + [nid for kp in ("department", "data_model", "source_table") for nid in keep if nodes[nid].kind == kp]
            sel, q = set(), deque()
            for s in seeds:
                if len(sel) >= cap:
                    break
                if s not in sel:
                    sel.add(s)
                    q.append(s)
            while q and len(sel) < cap:
                for nb in adj.get(q.popleft(), ()):
                    if nb not in sel:
                        sel.add(nb)
                        q.append(nb)
                        if len(sel) >= cap:
                            break
            keep = sel

        fnodes, fedges = [n for nid, n in nodes.items() if nid in keep], [e for e in edges.values() if e.source in keep and e.target in keep]
        return KbGraphResponse(workspace_id=ws_id, include_fields=bool(include_fields or (rexp is not None and not nodes[rexp].locked)), nodes=fnodes, edges=fedges, stats=KbGraphStats(node_count=len(fnodes), edge_count=len(fedges), model_count=sum(1 for n in fnodes if n.kind == "data_model"), glossary_count=sum(1 for n in fnodes if n.kind == "glossary"), doc_count=sum(1 for n in fnodes if n.kind == "doc_multimodal"), table_count=sum(1 for n in fnodes if n.kind == "source_table"), field_count=sum(1 for n in fnodes if n.kind == "field")))
