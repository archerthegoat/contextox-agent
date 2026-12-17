"""Unified visibility projection, SQLite access_grants, org RBAC, hardened uploads, and previews."""

from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import sqlite3
import struct
from typing import Any, Callable, Literal, get_args
from uuid import uuid4
import xml.etree.ElementTree as ET
import zipfile

from pydantic import BaseModel, ConfigDict, Field

from contextox.adapters.base import AccessTier, canonical_sha256, utc_now_rfc3339
from contextox.adapters.duckdb_local import DEFAULT_PII_OR_SECRET_COLUMNS
from contextox.cleansing import CleansingPlanSpec, CompiledSilverResult, build_csv_read_expr
from contextox.data_seed import SeedManifest
from contextox.db import (
    GovernanceDb, StoreConflictError, StoreNotFoundError, StorePermissionError, StoreValidationError,
    _json_safe_value, _mask_sensitive_value, _parse_iso_utc, _validate_id,
)
from contextox.models import (
    BuId, CleansingCompileResponse, CleansingPlanRecord, CrossBuGrantRecord, DataSourceRecord,
    DbAdapterKind, DbConnectionRecord, DbConnectionStatus, DirtyCellHighlight, OperatingBuId,
    OrgAccessGrantRecord, OrgCreatePersonaRole, OrgDepartmentRecord, OrgOverviewResponse,
    OrgPermissionByBu, OrgPermissionCell, OrgPermissionMatrixRow, OrgPersonaRecord, OrgProcessStatus,
    PendingGrantRequestRecord, PolicyAuditReceipt, PolicyDecision, PreviewColumnMeta,
    SourceAccessStatus, UploadedFileRecord, UploadFileKind, Workspace,
)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
_MAX_XLSX_UNCOMPRESSED_BYTES = 30 * 1024 * 1024
_MAX_XLSX_ENTRY_BYTES = 10 * 1024 * 1024
_MAX_XLSX_COLUMNS = 256
_RAW_PREVIEW_SCAN_CAP = 2000

_ALLOWED_UPLOAD_EXTENSIONS: dict[str, UploadFileKind] = {
    ".csv": "csv", ".json": "json", ".md": "md", ".txt": "txt", ".xlsx": "xlsx",
    ".pdf": "pdf", ".png": "png", ".jpg": "jpg", ".jpeg": "jpeg", ".webp": "webp", ".svg": "svg",
}
_MULTIMODAL_UPLOAD_KINDS: frozenset[str] = frozenset({"pdf", "png", "jpg", "jpeg", "webp", "svg"})
_MULTIMODAL_MIME_BY_KIND: dict[str, str] = {
    "pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg",
    "jpeg": "image/jpeg", "webp": "image/webp", "svg": "image/svg+xml",
}
_SVG_NS = "http://www.w3.org/2000/svg"
_SVG_ALLOWED_TAGS: frozenset[str] = frozenset({
    "svg", "g", "defs", "title", "desc", "rect", "circle", "ellipse", "line", "polyline", "polygon",
    "path", "text", "tspan", "lineargradient", "radialgradient", "stop", "marker", "clippath", "pattern", "symbol", "use",
})
_SVG_ALLOWED_ATTRS: frozenset[str] = frozenset({
    "id", "class", "viewbox", "width", "height", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry",
    "d", "points", "fill", "fill-opacity", "fill-rule", "stroke", "stroke-width", "stroke-opacity",
    "stroke-dasharray", "stroke-linecap", "stroke-linejoin", "opacity", "transform", "font-family", "font-size",
    "font-weight", "text-anchor", "dominant-baseline", "letter-spacing", "dx", "dy", "offset", "stop-color",
    "stop-opacity", "gradientunits", "clip-path", "marker-start", "marker-mid", "marker-end", "preserveaspectratio", "href",
})
_SVG_CANON_ATTR = {"viewbox": "viewBox", "preserveaspectratio": "preserveAspectRatio", "gradientunits": "gradientUnits"}
_SAFE_LOCAL_REF_RE = re.compile(r"^#[A-Za-z_][A-Za-z0-9_.-]{0,63}$")
_SAFE_URL_REF_RE = re.compile(r"^url\(\s*#[A-Za-z_][A-Za-z0-9_.-]{0,63}\s*\)$", re.IGNORECASE)
_DANGEROUS_SCHEME_RE = re.compile(r"(?:javascript|vbscript|data|http|https)\s*:", re.IGNORECASE)
_DTD_RE = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)

AccessGrantStatus = Literal["PENDING", "ACTIVE", "REVOKED", "EXPIRED"]
_BU_ZH: dict[str, str] = {"fin_bu": "财务部", "ecom_bu": "电商部", "federation_mediator": "跨部门协同"}


class AccessGrantRecord(BaseModel):
    """Unified SQLite `access_grants` record (single source of truth for REST + MCP PEP)."""

    model_config = ConfigDict(extra="forbid")

    grant_id: str
    workspace_id: str
    owner_bu: OperatingBuId
    grantee_bu: BuId
    target_resource: str
    allowed_tier: AccessTier = "ELEVATION_GATED"
    status: AccessGrantStatus
    aggregation_only: bool = True
    k_anonymity_min: int = Field(default=10, ge=10, le=10_000)
    duration_hours: int = Field(default=24, ge=1, le=720)
    expires_at: str | None = None
    requested_by: str = ""
    approver_bu: BuId | None = None
    approver_role: str | None = None
    approver_name: str = ""
    reason: str = ""
    audit_receipt_id: str = ""
    created_at: str
    approved_at: str | None = None
    revoked_at: str | None = None

    def to_cross_bu_grant(self) -> CrossBuGrantRecord:
        return CrossBuGrantRecord(
            grant_id=self.grant_id, workspace_id=self.workspace_id, owner_bu=self.owner_bu,
            grantee_bu=self.grantee_bu, target_resource=self.target_resource, allowed_tier=self.allowed_tier,
            aggregation_only=self.aggregation_only, k_anonymity_min=self.k_anonymity_min,
            expires_at=self.expires_at or self.created_at, revoked=(self.status != "ACTIVE"),
            granted_by=self.approver_name or self.approver_bu or "org_admin", created_at=self.created_at,
        )

    def to_org_grant(self) -> OrgAccessGrantRecord:
        return OrgAccessGrantRecord(
            grant_id=self.grant_id, workspace_id=self.workspace_id, target_table=self.target_resource,
            grantee_bu=self.grantee_bu, granted_by=self.approver_name or self.approver_bu or "org_admin",
            reason_zh=self.reason, status=("active" if self.status == "ACTIVE" else "revoked"),
            created_at=self.approved_at or self.created_at, revoked_at=self.revoked_at,
        )

    def to_pending_request(self) -> PendingGrantRequestRecord:
        smap = {"PENDING": "pending", "ACTIVE": "approved", "REVOKED": "rejected", "EXPIRED": "expired"}
        return PendingGrantRequestRecord(
            request_id=self.grant_id, workspace_id=self.workspace_id, table_name=self.target_resource,
            owner_bu=self.owner_bu, requester_bu=self.grantee_bu, access_tier=self.allowed_tier,
            reason_zh=self.reason, duration_hours=self.duration_hours, status=smap[self.status],  # type: ignore[arg-type]
            audit_receipt_id=self.audit_receipt_id, created_at=self.created_at,
        )


def visible_to(
    actor_bu: BuId, actor_role: str, *, owner_bu: str | None, access_tier: AccessTier,
    resource_id: str = "", elevated_resources: set[str] | frozenset[str] = frozenset(),
) -> bool:
    """Single authoritative PEP visibility projection across pipeline, catalog, graph, and assets."""
    if (actor_role or "").strip().lower() == "super_admin" or (owner_bu and owner_bu == actor_bu):
        return True
    if access_tier == "PRIVATE_NEVER_CROSS":
        return False
    if access_tier == "ELEVATION_GATED":
        return bool(resource_id and resource_id in elevated_resources)
    return access_tier in ("SHARED_CONTRACT", "BOUNDARY_AGGREGATE")


def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[-1].lower() if isinstance(tag, str) else ""


def _sanitize_svg_text(raw_svg: str) -> str:
    """XML AST allowlist SVG sanitizer blocking namespaced scripts, nested tags, and JS/data URIs."""
    text = (raw_svg or "").strip()
    if not text:
        raise StoreValidationError("invalid_svg_upload", "SVG 内容不能为空。")
    if _DTD_RE.search(text):
        raise StoreValidationError("invalid_svg_upload", "安全网关拒绝包含 DTD/ENTITY 声明的 SVG 文件。")
    try:
        parsed = ET.fromstring(text)
    except ET.ParseError as exc:
        raise StoreValidationError("invalid_svg_upload", f"SVG XML 语法无效：{exc}") from exc
    if _local_tag(parsed.tag) != "svg":
        raise StoreValidationError("invalid_svg_upload", f"无效的 SVG 根节点：{_local_tag(parsed.tag)!r}。")

    def _clean(src: ET.Element) -> ET.Element | None:
        tag = _local_tag(src.tag)
        if tag not in _SVG_ALLOWED_TAGS:
            return None
        attrib: dict[str, str] = {}
        for rk, rv in src.attrib.items():
            an = _local_tag(rk)
            if an.startswith("on") or an not in _SVG_ALLOWED_ATTRS:
                continue
            val = re.sub(r"[\x00-\x1f\x7f]+", "", str(rv or "")).strip()
            if _DANGEROUS_SCHEME_RE.search(re.sub(r"\s+", "", val)):
                continue
            if an == "href" and not _SAFE_LOCAL_REF_RE.fullmatch(val):
                continue
            if an in ("clip-path", "marker-start", "marker-mid", "marker-end", "fill", "stroke") and "url(" in val.lower() and not _SAFE_URL_REF_RE.fullmatch(val):
                continue
            attrib[_SVG_CANON_ATTR.get(an, an)] = val
        out = ET.Element(f"{{{_SVG_NS}}}{tag}", attrib)
        out.text = src.text
        for ch in src:
            cc = _clean(ch)
            if cc is not None:
                cc.tail = ch.tail
                out.append(cc)
        return out

    clean_root = _clean(parsed)
    if clean_root is None:
        raise StoreValidationError("invalid_svg_upload", "SVG 未通过安全白名单校验。")
    ET.register_namespace("", _SVG_NS)
    return ET.tostring(clean_root, encoding="unicode")


def _extract_svg_text_summary(svg_text: str) -> str:
    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError:
        return ""
    return " · ".join(dict.fromkeys(el.text.strip() for el in root.iter() if el.text and el.text.strip()))[:200]


def _decode_text_bytes(raw_bytes: bytes) -> str:
    try:
        return raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw_bytes.decode("latin-1")


def _sanitize_upload_filename(raw_filename: str, requested_kind: str) -> tuple[str, UploadFileKind, str]:
    cleaned = raw_filename.strip()
    if not cleaned or any(ch in cleaned for ch in ("/", "\\", "..", "\x00", ":")) or cleaned.startswith("."):
        raise StoreValidationError("invalid_filename_path_traversal", f"文件名 {raw_filename!r} 包含非法路径字符，已拒绝上传。")
    ext = Path(cleaned).suffix.lower()
    if ext not in _ALLOWED_UPLOAD_EXTENSIONS:
        raise StoreValidationError("unsupported_upload_extension", f"不支持的文件格式 {ext or '(无后缀)'}。")
    inferred = _ALLOWED_UPLOAD_EXTENSIONS[ext]
    if requested_kind not in ("auto", inferred):
        raise StoreValidationError("upload_kind_mismatch", f"声明类型 {requested_kind!r} 与后缀 {ext!r} 不一致。")
    safe_stem = re.sub(r"[^a-zA-Z0-9_]+", "_", Path(cleaned).stem).strip("_").lower()[:48] or f"doc_{hashlib.sha256(cleaned.encode('utf-8')).hexdigest()[:8]}"
    return f"{safe_stem}{ext}", inferred, safe_stem


def _xlsx_col_ref_to_index(cell_ref: str) -> int:
    letters = "".join(ch for ch in cell_ref if ch.isalpha()).upper()
    if len(letters) > 4:
        raise StoreValidationError("xlsx_too_many_columns", f"XLSX 列数超出安全上限（{_MAX_XLSX_COLUMNS} 列）。")
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    col_idx = max(0, idx - 1)
    if col_idx >= _MAX_XLSX_COLUMNS:
        raise StoreValidationError("xlsx_too_many_columns", f"XLSX 列数超出安全上限（{_MAX_XLSX_COLUMNS} 列）。")
    return col_idx


def _read_zip_member_bounded(zf: zipfile.ZipFile, name: str, budget: list[int]) -> bytes:
    chunks, entry_read = [], 0
    with zf.open(name, "r") as stream:
        while chunk := stream.read(65536):
            entry_read += len(chunk)
            budget[0] -= len(chunk)
            if entry_read > _MAX_XLSX_ENTRY_BYTES or budget[0] < 0:
                raise StoreValidationError("upload_too_large", "XLSX 解压后体积超出安全限制（30 MiB）。")
            chunks.append(chunk)
    return b"".join(chunks)


def _parse_xml_strict(raw_xml: bytes, label: str) -> ET.Element:
    try:
        text = raw_xml.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise StoreValidationError("invalid_xlsx_upload", f"XLSX {label} 编码无效。") from exc
    if _DTD_RE.search(text):
        raise StoreValidationError("invalid_xlsx_upload", f"安全网关拒绝包含 DTD/ENTITY 的 XLSX {label}。")
    try:
        return ET.fromstring(text)
    except ET.ParseError as exc:
        raise StoreValidationError("invalid_xlsx_upload", f"XLSX {label} XML 解析失败：{exc}") from exc


def _parse_xlsx_rows(raw_bytes: bytes, *, max_rows: int = 2000) -> tuple[list[str], list[dict[str, Any]], int]:
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes))
    except zipfile.BadZipFile as exc:
        raise StoreValidationError("invalid_xlsx_upload", "无法解析 .xlsx 文件（非有效压缩表结构）。") from exc
    budget = [_MAX_XLSX_UNCOMPRESSED_BYTES]
    with zf:
        names = zf.namelist()
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            ss_root = _parse_xml_strict(_read_zip_member_bounded(zf, "xl/sharedStrings.xml", budget), "sharedStrings")
            shared = ["".join((t.text or "") for t in si.iter() if _local_tag(t.tag) == "t") for si in ss_root.iter() if _local_tag(si.tag) == "si"]
        sheets = sorted(n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
        if not sheets:
            raise StoreValidationError("invalid_xlsx_upload", "XLSX 文件中未找到有效工作表。")
        sheet_root = _parse_xml_strict(_read_zip_member_bounded(zf, sheets[0], budget), "worksheet")
        grid: list[list[str]] = []
        for row_el in sheet_root.iter():
            if _local_tag(row_el.tag) != "row":
                continue
            rvals: list[str] = []
            for cell in row_el:
                if _local_tag(cell.tag) != "c":
                    continue
                c_idx = _xlsx_col_ref_to_index(cell.attrib.get("r", "")) if cell.attrib.get("r") else len(rvals)
                if c_idx >= _MAX_XLSX_COLUMNS:
                    raise StoreValidationError("xlsx_too_many_columns", f"XLSX 列数超出安全上限（{_MAX_XLSX_COLUMNS} 列）。")
                if len(rvals) <= c_idx:
                    rvals.extend([""] * (c_idx + 1 - len(rvals)))
                ct = cell.attrib.get("t", "")
                if ct == "inlineStr":
                    vt = "".join((t.text or "") for t in cell.iter() if _local_tag(t.tag) == "t")
                else:
                    vel = next((ch for ch in cell if _local_tag(ch.tag) == "v"), None)
                    vt = (shared[int(vel.text)] if int(vel.text) < len(shared) else "") if (vel is not None and vel.text and ct == "s" and vel.text.isdigit()) else (vel.text or "" if vel is not None else "")
                rvals[c_idx] = vt
            if any(v.strip() for v in rvals):
                grid.append(rvals)
        if not grid:
            return [], [], 0
        headers = [h.strip() or f"col_{i + 1}" for i, h in enumerate(grid[0][:_MAX_XLSX_COLUMNS])]
        data_rows = grid[1:]
        return headers, [{headers[i]: (r[i] if i < len(r) else "") for i in range(len(headers))} for r in data_rows[:max_rows]], len(data_rows)


def _mask_snippet_obj(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: ("[绝密脱敏]" if str(k) in DEFAULT_PII_OR_SECRET_COLUMNS else _mask_snippet_obj(v)) for k, v in obj.items()}
    return [_mask_snippet_obj(i) for i in obj] if isinstance(obj, list) else obj


def _profile_uploaded_bytes(raw_bytes: bytes, kind: UploadFileKind) -> tuple[int, list[str], str]:
    if kind == "xlsx":
        headers, rows, total = _parse_xlsx_rows(raw_bytes, max_rows=5)
        return total, headers, json.dumps(_mask_snippet_obj(rows[:2]), ensure_ascii=False)[:300]
    if kind in _MULTIMODAL_UPLOAD_KINDS:
        fsha, mime = hashlib.sha256(raw_bytes).hexdigest(), _MULTIMODAL_MIME_BY_KIND.get(kind, "application/octet-stream")
        cols = ["asset_type", "mime_type", "byte_size", "sha256_prefix", "summary"]
        if kind == "svg":
            ext = _extract_svg_text_summary(raw_bytes.decode("utf-8", errors="replace"))
            return 1, cols, (f"SVG 矢量架构图（{len(raw_bytes):,} 字节，SHA-256: {fsha[:12]}…）" + (f"：{ext}" if ext else ""))[:300]
        if kind == "pdf":
            return 1, cols, f"PDF 文档资产（{len(raw_bytes):,} 字节，SHA-256: {fsha[:12]}…）"
        dim = f"，尺寸 {struct.unpack('>II', raw_bytes[16:24])[0]}x{struct.unpack('>II', raw_bytes[16:24])[1]}" if (kind == "png" and len(raw_bytes) >= 24 and raw_bytes[:8] == b"\x89PNG\r\n\x1a\n") else ""
        return 1, cols, f"多模态图片资产 {kind.upper()}（{mime}，{len(raw_bytes):,} 字节{dim}，SHA-256: {fsha[:12]}…）"
    text = _decode_text_bytes(raw_bytes)
    if kind == "csv":
        reader = csv.DictReader(io.StringIO(text))
        cols = [c.strip() for c in (reader.fieldnames or []) if c and c.strip()]
        row_cnt, samples = 0, []
        for r in reader:
            row_cnt += 1
            if len(samples) < 2:
                samples.append(_mask_snippet_obj({k.strip(): v for k, v in r.items() if k}))
        return row_cnt, cols, json.dumps(samples, ensure_ascii=False)[:300]
    if kind == "json":
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise StoreValidationError("invalid_json_upload", f"JSON 文件解析失败：{exc.msg}") from exc
        masked = _mask_snippet_obj(parsed)
        if isinstance(parsed, list):
            cols = [str(c) for c in (list(parsed[0].keys()) if parsed and isinstance(parsed[0], dict) else ["value"])[:50]]
            return len(parsed), cols, json.dumps(masked[:2], ensure_ascii=False)[:300]
        cols = [str(c) for c in list(parsed.keys())[:50]] if isinstance(parsed, dict) else ["value"]
        return 1, cols, json.dumps(masked, ensure_ascii=False)[:300]
    return sum(1 for ln in text.splitlines() if ln.strip()), ["line_no", "content"], text.strip()[:300]


def _read_uploaded_preview_rows(file_path: Path, kind: UploadFileKind, limit: int) -> tuple[int, list[PreviewColumnMeta], list[dict[str, Any]]]:
    raw_bytes = file_path.read_bytes()
    if kind == "xlsx":
        headers, rows, total = _parse_xlsx_rows(raw_bytes, max_rows=limit)
        return total, [PreviewColumnMeta(name=h, dtype="VARCHAR", sensitive_stripped=False) for h in headers], rows[:limit]
    if kind in _MULTIMODAL_UPLOAD_KINDS:
        _, col_names, summary = _profile_uploaded_bytes(raw_bytes, kind)
        return (1, [PreviewColumnMeta(name=c, dtype="VARCHAR", sensitive_stripped=False) for c in col_names],
                [{"asset_type": kind.upper(), "mime_type": _MULTIMODAL_MIME_BY_KIND.get(kind, "application/octet-stream"), "byte_size": len(raw_bytes), "sha256_prefix": hashlib.sha256(raw_bytes).hexdigest()[:16], "summary": summary}])
    text = _decode_text_bytes(raw_bytes)
    if kind == "csv":
        reader = csv.DictReader(io.StringIO(text))
        cnames = [c.strip() for c in (reader.fieldnames or []) if c and c.strip()]
        rows, total = [], 0
        for r in reader:
            total += 1
            if len(rows) < limit:
                rows.append({c: r.get(c, "") for c in cnames})
        return total, [PreviewColumnMeta(name=c, dtype="VARCHAR", sensitive_stripped=False) for c in cnames], rows
    if kind == "json":
        parsed = json.loads(text)
        if isinstance(parsed, list):
            items, total = parsed[:limit], len(parsed)
            if items and isinstance(items[0], dict):
                cnames = list(dict.fromkeys(str(k) for it in items if isinstance(it, dict) for k in it))
                rows = [{c: _json_safe_value(it.get(c)) if isinstance(it, dict) else None for c in cnames} for it in items]
            else:
                cnames, rows = ["index", "value"], [{"index": i + 1, "value": _json_safe_value(v)} for i, v in enumerate(items)]
        elif isinstance(parsed, dict):
            cnames, rows, total = [str(k) for k in parsed], [{str(k): _json_safe_value(v) for k, v in parsed.items()}], 1
        else:
            cnames, rows, total = ["value"], [{"value": _json_safe_value(parsed)}], 1
        return total, [PreviewColumnMeta(name=c, dtype="JSON", sensitive_stripped=False) for c in cnames], rows
    lines = [(i + 1, ln) for i, ln in enumerate(text.splitlines()) if ln.strip()]
    return len(lines), [PreviewColumnMeta(name="line_no", dtype="INTEGER", sensitive_stripped=False), PreviewColumnMeta(name="content", dtype="TEXT", sensitive_stripped=False)], [{"line_no": ln, "content": ct} for ln, ct in lines[:limit]]


def _select_representative_rows(table_name: str, col_names: list[str], fetched: list[tuple[Any, ...]], limit: int) -> list[tuple[Any, ...]]:
    if len(fetched) <= limit:
        return fetched
    im = {c: i for i, c in enumerate(col_names)}
    picked, seen = [], set()

    def _pick(pred: Callable[[tuple[Any, ...]], bool], cap: int) -> None:
        added = 0
        for i, row in enumerate(fetched):
            if i not in seen and pred(row):
                seen.add(i)
                picked.append(i)
                added += 1
                if added >= cap or len(picked) >= limit:
                    return

    if table_name == "ods_ch_order_events_raw" and "raw_status" in im:
        si, ti, di = im["raw_status"], im.get("event_ts_utc"), im.get("is_deleted")
        if ti is not None:
            _pick(lambda r: str(r[si]) == "1" and any(f" {h:02d}:" in str(r[ti]) for h in range(16, 24)), 3)
        _pick(lambda r: str(r[si]) == "QA_STRESS", 2)
        _pick(lambda r: str(r[si]) == "CANCEL_AFTER_SHIP", 2)
        if di is not None:
            _pick(lambda r: r[di] is True, 2)
    elif table_name == "fin_accrued_mktg_ledger":
        if "raw_amount_text" in im:
            _pick(lambda r: "¥" in str(r[im["raw_amount_text"]] or "") or "万" in str(r[im["raw_amount_text"]] or ""), 5)
        if "entry_type" in im:
            _pick(lambda r: str(r[im["entry_type"]]) in ("ACCRUAL", "REVERSAL"), 3)
    elif table_name == "ods_erp_returns_clawbacks_raw" and "webhook_retry_seq" in im:
        _pick(lambda r: isinstance(r[im["webhook_retry_seq"]], int) and r[im["webhook_retry_seq"]] > 1, 4)
    elif table_name == "ods_ad_spend_daily_raw" and "campaign_id" in im:
        _pick(lambda r: "ORPHAN" in str(r[im["campaign_id"]] or "").upper(), 4)
    for i in range(len(fetched)):
        if len(picked) >= limit:
            break
        if i not in seen:
            seen.add(i)
            picked.append(i)
    return [fetched[i] for i in picked[:limit]]


def _detect_dirty_highlights(rows: list[dict[str, Any]], sensitive_cols: set[str]) -> list[DirtyCellHighlight]:
    out: list[DirtyCellHighlight] = []
    for ri, row in enumerate(rows):
        for col, val in row.items():
            tv = str(val) if val is not None else ""
            if col in sensitive_cols:
                badge, detail = "绝密脱敏", f"字段 {col} 含敏感隐私或商业机密，清洗视图中将彻底剥离。"
            elif col in ("pay_amt_fen", "coupon_amt_fen", "spend_fen"):
                badge, detail = "分单位", f"原始金额 {val} 以「分」存储，清洗时换算为元（÷100）。"
            elif col in ("event_ts_utc", "refund_ts_utc"):
                badge, detail = ("UTC跨月" if any(f" {h:02d}:" in tv for h in range(16, 24)) else "UTC时区"), "UTC 时间戳清洗时统一转北京时间 (UTC+8)。"
            elif col == "raw_status" and tv in ("QA_STRESS", "CANCEL_AFTER_SHIP", "1", "2", "0", "PAID"):
                badge, detail = ("压测脏单" if tv == "QA_STRESS" else "发货后取消" if tv == "CANCEL_AFTER_SHIP" else "状态混杂"), f"原始状态码 {tv!r} 将按规则隔离或映射。"
            elif col == "is_deleted" and val is True:
                badge, detail = "软删除残留", "上游软删除记录将在清洗时过滤。"
            elif col == "raw_amount_text" and any(ch in tv for ch in ("¥", ",", "万", "$")):
                badge, detail = "格式混杂", f"金额文本 {tv!r} 含货币符号或万单位，将归一化为数值。"
            elif col == "raw_campaign_id" and (tv != tv.strip() or tv != tv.upper()):
                badge, detail = "主键脏空格", "活动编码含空格或大小写漂移，将 TRIM+UPPER。"
            elif col == "erp_order_ref" and tv.startswith("ORD-"):
                badge, detail = "主键前缀漂移", "含 ORD- 前缀，清洗时统一剥离。"
            elif col == "webhook_retry_seq" and isinstance(val, int) and val > 1:
                badge, detail = "Webhook重试", f"第 {val} 次回调重复推送，将按序列号去重。"
            elif col == "campaign_id" and "ORPHAN" in tv.upper():
                badge, detail = "孤儿投放计划", "历史孤儿投放计划将按渠道归集。"
            elif col == "raw_sku_num":
                badge, detail = "SKU编码漂移", "纯数字 SKU 将左补零规范为 SKU-XXXXX。"
            else:
                continue
            out.append(DirtyCellHighlight(row_index=ri, column=col, badge_zh=badge, detail_zh=detail))
    return out


class GovernanceMixin(GovernanceDb):
    """Unified access_grants, audit receipts, sources, cleansing plans, org RBAC, and previews."""

    def _row_to_access_grant(self, r: sqlite3.Row, *, now_utc: datetime | None = None) -> AccessGrantRecord:
        now = now_utc or datetime.now(timezone.utc)
        st: AccessGrantStatus = "EXPIRED" if (r["status"] == "ACTIVE" and r["expires_at"] and _parse_iso_utc(str(r["expires_at"])) <= now) else r["status"]
        return AccessGrantRecord(
            grant_id=r["grant_id"], workspace_id=r["workspace_id"], owner_bu=r["owner_bu"], grantee_bu=r["grantee_bu"],
            target_resource=r["target_resource"], allowed_tier=r["allowed_tier"], status=st,
            aggregation_only=bool(r["aggregation_only"]), k_anonymity_min=max(10, int(r["k_anonymity_min"])),
            duration_hours=int(r["duration_hours"] or 24), expires_at=r["expires_at"], requested_by=r["requested_by"] or "",
            approver_bu=r["approver_bu"], approver_role=r["approver_role"], approver_name=r["approver_name"] or "",
            reason=r["reason"] or "", audit_receipt_id=r["audit_receipt_id"] or "",
            created_at=r["created_at"], approved_at=r["approved_at"], revoked_at=r["revoked_at"],
        )

    def _resolve_resource_owner_and_tier(self, ws_id: str, target_resource: str) -> tuple[OperatingBuId | None, AccessTier]:
        src = self.get_source_table(ws_id, target_resource)
        if src is not None:
            return (src["bu_id"] if src.get("bu_id") in ("fin_bu", "ecom_bu") else None), src["access_tier"]
        pol = self.scenario_pack.canonical_table_policy().get(target_resource)
        return (pol[0], pol[1]) if pol is not None else (None, "PRIVATE_NEVER_CROSS")

    def _verify_grant_approver(self, grant: AccessGrantRecord, *, approver_bu: BuId, approver_role: str) -> None:
        owner_zh, grantee_zh = _BU_ZH.get(grant.owner_bu, grant.owner_bu), _BU_ZH.get(grant.grantee_bu, grant.grantee_bu)
        if (approver_role or "").strip().lower() != "org_admin":
            raise StorePermissionError("approver_role_forbidden", f"仅资源归属部门（{owner_zh}）的部门权限管理员可审批跨部门脱敏授权，请切换至对应部门权限管理员身份。")
        if approver_bu == grant.grantee_bu:
            raise StorePermissionError("self_approval_forbidden", f"禁止自审自批：申请方（{grantee_zh}）不可审批自身提权请求，请由资源归属部门（{owner_zh}）权限管理员审批。")
        if approver_bu != grant.owner_bu:
            raise StorePermissionError("approver_bu_mismatch", f"仅资源归属部门（{owner_zh}）的部门权限管理员可审批此跨部门脱敏授权，请切换至对应部门权限管理员身份。")

    def request_access_grant(
        self, workspace_id: str, *, owner_bu: OperatingBuId, grantee_bu: BuId, target_resource: str,
        requested_by: str = "", reason: str = "", duration_hours: int = 24, audit_receipt_id: str = "",
        k_anonymity_min: int = 10, aggregation_only: bool = True,
    ) -> AccessGrantRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_workspace(ws_id)
        if owner_bu == grantee_bu:
            raise StoreValidationError("already_owner_bu", f"归属部门（{_BU_ZH.get(owner_bu, owner_bu)}）已拥有本部门数据权限，无需跨部门申请。")
        _, tier = self._resolve_resource_owner_and_tier(ws_id, target_resource)
        if tier == "PRIVATE_NEVER_CROSS":
            raise StorePermissionError("private_never_cross_cannot_elevate", f"资源 {target_resource!r} 属绝密不跨境，严禁申请提权。")
        if tier in ("BOUNDARY_AGGREGATE", "SHARED_CONTRACT"):
            raise StoreValidationError("elevation_not_needed", f"资源 {target_resource!r} 无需临时提权。")
        gid, now, hours = f"grq_{uuid4().hex[:12]}", utc_now_rfc3339(), max(1, min(int(duration_hours), 720))
        with self._tx(immediate=True) as con:
            con.execute("UPDATE access_grants SET status = 'REVOKED', revoked_at = ? WHERE workspace_id = ? AND target_resource = ? AND grantee_bu = ? AND status = 'PENDING'", (now, ws_id, target_resource, grantee_bu))
            con.execute(
                "INSERT INTO access_grants (grant_id, workspace_id, owner_bu, grantee_bu, target_resource, allowed_tier, status, aggregation_only, k_anonymity_min, duration_hours, expires_at, requested_by, approver_bu, approver_role, approver_name, reason, audit_receipt_id, created_at) VALUES (?, ?, ?, ?, ?, 'ELEVATION_GATED', 'PENDING', ?, ?, ?, NULL, ?, NULL, NULL, '', ?, ?, ?)",
                (gid, ws_id, owner_bu, grantee_bu, target_resource, int(aggregation_only), max(10, int(k_anonymity_min)), hours, requested_by.strip() or grantee_bu, reason.strip(), audit_receipt_id, now),
            )
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            return self._row_to_access_grant(con.execute("SELECT * FROM access_grants WHERE workspace_id = ? AND grant_id = ?", (ws_id, gid)).fetchone())

    def _decide_pending_grant(
        self, workspace_id: str, grant_id: str, *, approve: bool, approver_bu: BuId, approver_role: str,
        approver_name: str = "", duration_hours: int | None = None, reason: str = "", now_utc: datetime | None = None,
    ) -> AccessGrantRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        now_dt = now_utc or datetime.now(timezone.utc)
        now_iso = now_dt.isoformat().replace("+00:00", "Z")
        with self._tx(immediate=True) as con:
            row = con.execute("SELECT * FROM access_grants WHERE workspace_id = ? AND grant_id = ?", (ws_id, grant_id)).fetchone()
            if row is None:
                raise StoreNotFoundError("grant_not_found", "未找到对应的跨部门授权申请记录。")
            grant = self._row_to_access_grant(row, now_utc=now_dt)
            self._verify_grant_approver(grant, approver_bu=approver_bu, approver_role=approver_role)
            if grant.status != "PENDING":
                raise StoreConflictError("grant_not_pending", "该跨部门授权申请已处理或已失效，无需重复审批。")
            if approve:
                _, tier = self._resolve_resource_owner_and_tier(ws_id, grant.target_resource)
                if tier != "ELEVATION_GATED":
                    raise StorePermissionError("private_never_cross_cannot_elevate", f"资源 {grant.target_resource!r} 不可审批提权。")
                hours = max(1, min(int(duration_hours if duration_hours is not None else grant.duration_hours), 720))
                exp = (now_dt + timedelta(hours=hours)).isoformat().replace("+00:00", "Z")
                con.execute("UPDATE access_grants SET status = 'ACTIVE', approver_bu = ?, approver_role = 'org_admin', approver_name = ?, duration_hours = ?, expires_at = ?, reason = COALESCE(NULLIF(?, ''), reason), approved_at = ? WHERE workspace_id = ? AND grant_id = ?", (approver_bu, approver_name.strip() or approver_bu, hours, exp, reason.strip(), now_iso, ws_id, grant_id))
            else:
                con.execute("UPDATE access_grants SET status = 'REVOKED', approver_bu = ?, approver_role = 'org_admin', approver_name = ?, reason = COALESCE(NULLIF(?, ''), reason), revoked_at = ? WHERE workspace_id = ? AND grant_id = ?", (approver_bu, approver_name.strip() or approver_bu, reason.strip(), now_iso, ws_id, grant_id))
            self._bump_workspace_revision_in_tx(con, ws_id, now_iso)
            return self._row_to_access_grant(con.execute("SELECT * FROM access_grants WHERE workspace_id = ? AND grant_id = ?", (ws_id, grant_id)).fetchone(), now_utc=now_dt)

    def approve_access_grant(
        self, workspace_id: str, grant_id: str, *, approver_bu: BuId, approver_role: str,
        approver_name: str = "", duration_hours: int | None = None, reason: str = "", now_utc: datetime | None = None,
    ) -> AccessGrantRecord:
        return self._decide_pending_grant(workspace_id, grant_id, approve=True, approver_bu=approver_bu, approver_role=approver_role, approver_name=approver_name, duration_hours=duration_hours, reason=reason, now_utc=now_utc)

    def reject_access_grant(
        self, workspace_id: str, grant_id: str, *, approver_bu: BuId, approver_role: str,
        approver_name: str = "", reason: str = "",
    ) -> AccessGrantRecord:
        return self._decide_pending_grant(workspace_id, grant_id, approve=False, approver_bu=approver_bu, approver_role=approver_role, approver_name=approver_name, reason=reason)

    def revoke_access_grant(self, workspace_id: str, grant_id: str, *, actor_bu: BuId | None = None, actor_role: str | None = None) -> AccessGrantRecord:
        ws_id, now = _validate_id(workspace_id, "workspace_id"), utc_now_rfc3339()
        with self._tx(immediate=True) as con:
            row = con.execute("SELECT * FROM access_grants WHERE workspace_id = ? AND grant_id = ?", (ws_id, grant_id)).fetchone()
            if row is None:
                raise StoreNotFoundError("grant_not_found", "未找到对应的跨部门脱敏授权记录。")
            grant = self._row_to_access_grant(row)
            if actor_bu is None or actor_role is None or actor_role.strip().lower() != "org_admin" or actor_bu != grant.owner_bu:
                raise StorePermissionError("revoke_forbidden", f"仅资源归属部门（{_BU_ZH.get(grant.owner_bu, grant.owner_bu)}）的部门权限管理员可撤销该跨部门脱敏授权，请切换至对应部门权限管理员身份。")
            if grant.status != "REVOKED":
                con.execute("UPDATE access_grants SET status = 'REVOKED', revoked_at = ? WHERE workspace_id = ? AND grant_id = ?", (now, ws_id, grant_id))
                self._bump_workspace_revision_in_tx(con, ws_id, now)
            return self._row_to_access_grant(con.execute("SELECT * FROM access_grants WHERE workspace_id = ? AND grant_id = ?", (ws_id, grant_id)).fetchone())

    def list_access_grants(
        self, workspace_id: str, *, grantee_bu: BuId | None = None, target_resource: str | None = None,
        status: AccessGrantStatus | None = None, now_utc: datetime | None = None,
    ) -> list[AccessGrantRecord]:
        ws_id, now = _validate_id(workspace_id, "workspace_id"), now_utc or datetime.now(timezone.utc)
        clauses, params = ["workspace_id = ?"], [ws_id]
        if grantee_bu is not None:
            clauses.append("grantee_bu = ?")
            params.append(grantee_bu)
        if target_resource is not None:
            clauses.append("target_resource = ?")
            params.append(target_resource)
        rows = self._ro_connect().execute(f"SELECT * FROM access_grants WHERE {' AND '.join(clauses)} ORDER BY CASE status WHEN 'ACTIVE' THEN 0 WHEN 'PENDING' THEN 1 ELSE 2 END, created_at DESC, grant_id DESC", params).fetchall()
        grants = [self._row_to_access_grant(r, now_utc=now) for r in rows]
        return [g for g in grants if g.status == status] if status is not None else grants

    def _load_elevated_resources_ro(self, con: sqlite3.Connection, ws_id: str, actor_bu: BuId, *, now_utc: datetime | None = None) -> set[str]:
        now = now_utc or datetime.now(timezone.utc)
        rows = con.execute("SELECT target_resource, expires_at FROM access_grants WHERE workspace_id = ? AND grantee_bu = ? AND status = 'ACTIVE'", (ws_id, actor_bu)).fetchall()
        return {str(r["target_resource"]) for r in rows if r["expires_at"] and _parse_iso_utc(str(r["expires_at"])) > now}

    def list_active_grants(self, workspace_id: str, *, grantee_bu: BuId | None = None, target_resource: str | None = None, now_utc: datetime | None = None) -> list[CrossBuGrantRecord]:
        return [g.to_cross_bu_grant() for g in self.list_access_grants(workspace_id, grantee_bu=grantee_bu, target_resource=target_resource, status="ACTIVE", now_utc=now_utc)]

    def create_org_access_grant(
        self, workspace_id: str, *, target_table: str, grantee_bu: BuId, granted_by: str, reason_zh: str = "",
        owner_bu: OperatingBuId | None = None, approver_bu: BuId | None = None, approver_role: str | None = None,
        duration_hours: int = 24, now_utc: datetime | None = None,
    ) -> tuple[OrgAccessGrantRecord, bool]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        now_dt = now_utc or datetime.now(timezone.utc)
        now_iso = now_dt.isoformat().replace("+00:00", "Z")
        owner = owner_bu or self._resolve_resource_owner_and_tier(ws_id, target_table)[0] or "ecom_bu"
        app_role = (approver_role or "").strip().lower()
        if approver_bu is None or not app_role or app_role != "org_admin" or approver_bu != owner or approver_bu == grantee_bu:
            raise StorePermissionError("approver_bu_mismatch", f"仅资源归属部门（{_BU_ZH.get(owner, owner)}）的部门权限管理员可签发或审批跨部门脱敏授权，请切换至对应部门权限管理员身份。")
        app_bu = approver_bu
        hours = max(1, min(int(duration_hours), 720))
        exp = (now_dt + timedelta(hours=hours)).isoformat().replace("+00:00", "Z")
        with self._tx(immediate=True) as con:
            ex = con.execute("SELECT * FROM access_grants WHERE workspace_id = ? AND target_resource = ? AND grantee_bu = ? AND status = 'ACTIVE' ORDER BY created_at DESC LIMIT 1", (ws_id, target_table, grantee_bu)).fetchone()
            if ex is not None and self._row_to_access_grant(ex, now_utc=now_dt).status == "ACTIVE":
                return self._row_to_access_grant(ex, now_utc=now_dt).to_org_grant(), False
            pend = con.execute("SELECT grant_id FROM access_grants WHERE workspace_id = ? AND target_resource = ? AND grantee_bu = ? AND status = 'PENDING' ORDER BY created_at DESC LIMIT 1", (ws_id, target_table, grantee_bu)).fetchone()
            if pend is not None:
                gid = str(pend["grant_id"])
                con.execute("UPDATE access_grants SET status = 'ACTIVE', owner_bu = ?, approver_bu = ?, approver_role = 'org_admin', approver_name = ?, duration_hours = ?, expires_at = ?, reason = COALESCE(NULLIF(?, ''), reason), approved_at = ? WHERE workspace_id = ? AND grant_id = ?", (owner, app_bu, granted_by.strip(), hours, exp, reason_zh.strip(), now_iso, ws_id, gid))
            else:
                gid = f"grt_{uuid4().hex[:12]}"
                con.execute("INSERT INTO access_grants (grant_id, workspace_id, owner_bu, grantee_bu, target_resource, allowed_tier, status, aggregation_only, k_anonymity_min, duration_hours, expires_at, requested_by, approver_bu, approver_role, approver_name, reason, audit_receipt_id, created_at, approved_at) VALUES (?, ?, ?, ?, ?, 'ELEVATION_GATED', 'ACTIVE', 1, 10, ?, ?, ?, ?, 'org_admin', ?, ?, '', ?, ?)", (gid, ws_id, owner, grantee_bu, target_table, hours, exp, grantee_bu, app_bu, granted_by.strip(), reason_zh.strip(), now_iso, now_iso))
            self._bump_workspace_revision_in_tx(con, ws_id, now_iso)
            return self._row_to_access_grant(con.execute("SELECT * FROM access_grants WHERE workspace_id = ? AND grant_id = ?", (ws_id, gid)).fetchone(), now_utc=now_dt).to_org_grant(), True

    def get_active_org_grant(self, workspace_id: str, target_table: str, grantee_bu: BuId, *, now_utc: datetime | None = None) -> OrgAccessGrantRecord | None:
        gs = self.list_access_grants(workspace_id, grantee_bu=grantee_bu, target_resource=target_table, status="ACTIVE", now_utc=now_utc)
        return gs[0].to_org_grant() if gs else None

    def list_org_grants(self, workspace_id: str, *, grantee_bu: BuId | None = None, active_only: bool = False, now_utc: datetime | None = None) -> list[OrgAccessGrantRecord]:
        return [g.to_org_grant() for g in self.list_access_grants(workspace_id, grantee_bu=grantee_bu, status=("ACTIVE" if active_only else None), now_utc=now_utc) if g.status != "PENDING"]

    def revoke_org_access_grant(self, workspace_id: str, grant_id: str, *, actor_bu: BuId | None = None, actor_role: str | None = None) -> OrgAccessGrantRecord:
        return self.revoke_access_grant(workspace_id, grant_id, actor_bu=actor_bu, actor_role=actor_role).to_org_grant()

    # --- Append-Only Policy Audit Receipts ---

    def append_policy_audit_receipt(
        self, *, workspace_id: str, bu_id: BuId, actor_role: str, tool_name: str, target_resource: str,
        requested_tier: AccessTier, decision: PolicyDecision, reason_code: str, detail: str = "", dataset_sha256: str = "",
    ) -> PolicyAuditReceipt:
        rcpt = PolicyAuditReceipt(
            receipt_id=f"aud_{uuid4().hex[:14]}", workspace_id=workspace_id, bu_id=bu_id, actor_role=actor_role,
            tool_name=tool_name, target_resource=target_resource, requested_tier=requested_tier,
            decision=decision, reason_code=reason_code, detail=detail, dataset_sha256=dataset_sha256, created_at=utc_now_rfc3339(),
        )
        with self._tx(immediate=True) as con:
            con.execute(
                "INSERT INTO policy_audit_receipts (receipt_id, workspace_id, bu_id, actor_role, tool_name, target_resource, requested_tier, decision, reason_code, detail, dataset_sha256, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (rcpt.receipt_id, rcpt.workspace_id, rcpt.bu_id, rcpt.actor_role, rcpt.tool_name, rcpt.target_resource, rcpt.requested_tier, rcpt.decision, rcpt.reason_code, rcpt.detail, rcpt.dataset_sha256, rcpt.created_at),
            )
        return rcpt

    def _audit_receipt_filter_sql(self, workspace_id: str, actor_bu: BuId | None, actor_role: str) -> tuple[str, list[Any]]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        clauses: list[str] = ["workspace_id = ?"]
        params: list[Any] = [ws_id]
        if actor_bu is not None and (actor_role or "").strip().lower() != "super_admin":
            if actor_bu == "federation_mediator":
                clauses.append("(bu_id = 'federation_mediator' OR requested_tier IN ('SHARED_CONTRACT', 'BOUNDARY_AGGREGATE'))")
            else:
                clauses.append("(bu_id = ? OR (bu_id = 'federation_mediator' AND requested_tier IN ('SHARED_CONTRACT', 'BOUNDARY_AGGREGATE')))")
                params.append(actor_bu)
        return " AND ".join(clauses), params

    def list_policy_audit_receipts(self, workspace_id: str, *, limit: int = 200, actor_bu: BuId | None = None, actor_role: str = "bu_analyst") -> list[PolicyAuditReceipt]:
        where_sql, params = self._audit_receipt_filter_sql(workspace_id, actor_bu, actor_role)
        rows = self._ro_connect().execute(f"SELECT * FROM policy_audit_receipts WHERE {where_sql} ORDER BY created_at DESC, rowid DESC LIMIT ?", [*params, max(1, min(limit, 1000))]).fetchall()
        return [PolicyAuditReceipt(**{k: r[k] for k in r.keys()}) for r in rows]

    def count_policy_audit_receipts(self, workspace_id: str, *, actor_bu: BuId | None = None, actor_role: str = "bu_analyst") -> tuple[int, int]:
        where_sql, params = self._audit_receipt_filter_sql(workspace_id, actor_bu, actor_role)
        row = self._ro_connect().execute(f"SELECT COUNT(*), COALESCE(SUM(CASE WHEN decision IN ('deny', 'suppress_k_anonymity') THEN 1 ELSE 0 END), 0) FROM policy_audit_receipts WHERE {where_sql}", params).fetchone()
        return (int(row[0]), int(row[1])) if row is not None else (0, 0)

    # --- Sources & Cleansing Plans ---

    def register_seed_manifest(self, workspace_id: str, dataset_dir: Path, manifest: SeedManifest) -> Workspace:
        ws_id, now = _validate_id(workspace_id, "workspace_id"), utc_now_rfc3339()
        with self._tx(immediate=True) as con:
            if con.execute("SELECT 1 FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone() is None:
                raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")
            con.execute("UPDATE workspaces SET seeded = 1, dataset_dir = ?, manifest_sha256 = ?, total_rows = ?, table_count = ?, revision = COALESCE(revision, 1) + 1, updated_at = ? WHERE workspace_id = ?", (str(dataset_dir.resolve()), manifest.manifest_sha256, manifest.total_rows, manifest.table_count, now, ws_id))
            con.execute("DELETE FROM source_tables WHERE workspace_id = ? AND source_id NOT LIKE 'upl_%'", (ws_id,))
            for t in manifest.tables:
                con.execute("INSERT INTO source_tables (source_id, workspace_id, bu_id, table_name, relative_path, format, access_tier, post_silver_tier, row_count, byte_size, sha256, pii_columns_json, description, registered_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (f"src_{canonical_sha256({'ws': ws_id, 't': t.table_name})[:12]}", ws_id, t.bu_id, t.table_name, t.relative_path, t.format, t.access_tier, t.post_silver_tier, t.row_count, t.byte_size, t.sha256, json.dumps(t.pii_columns), t.description, now))
            self._bootstrap_workspace_in_tx(con, ws_id, seeded=True)
            ws = self._hydrate_workspace(con, con.execute("SELECT * FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone())
        self._bootstrapped_ws[ws_id] = True
        return ws

    def list_source_tables_raw(self, workspace_id: str) -> list[dict[str, Any]]:
        ws_id, con = _validate_id(workspace_id, "workspace_id"), self._ro_connect()
        if con.execute("SELECT 1 FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone() is None:
            raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")
        rows = con.execute("SELECT s.*, b.silver_compiled FROM source_tables s LEFT JOIN business_units b ON b.workspace_id = s.workspace_id AND b.bu_id = s.bu_id WHERE s.workspace_id = ? ORDER BY s.bu_id ASC, s.table_name ASC", (ws_id,)).fetchall()
        return [{**{k: r[k] for k in r.keys() if k != "pii_columns_json"}, "pii_columns": json.loads(r["pii_columns_json"] or "[]"), "silver_compiled": bool(r["silver_compiled"] or 0)} for r in rows]

    def get_source_table(self, workspace_id: str, table_name: str) -> dict[str, Any] | None:
        ws_id, con = _validate_id(workspace_id, "workspace_id"), self._ro_connect()
        row = con.execute("SELECT s.*, b.silver_compiled FROM source_tables s LEFT JOIN business_units b ON b.workspace_id = s.workspace_id AND b.bu_id = s.bu_id WHERE s.workspace_id = ? AND s.table_name = ?", (ws_id, table_name)).fetchone()
        if row is not None:
            item = {**{k: row[k] for k in row.keys() if k != "pii_columns_json"}, "pii_columns": json.loads(row["pii_columns_json"] or "[]"), "silver_compiled": bool(row["silver_compiled"] or 0)}
            if str(item.get("source_id", "")).startswith("upl_"):
                item["is_upload"] = True
            return item
        upl = con.execute("SELECT * FROM uploaded_files WHERE workspace_id = ? AND (table_name = ? OR upload_id = ? OR filename = ?) LIMIT 1", (ws_id, table_name, table_name, table_name)).fetchone()
        if upl is None:
            return None
        return {"source_id": f"upl_{upl['upload_id']}", "workspace_id": upl["workspace_id"], "bu_id": (upl["bu_id"] if upl["bu_id"] in ("fin_bu", "ecom_bu") else None), "table_name": upl["table_name"], "relative_path": upl["relative_path"], "format": upl["kind"], "access_tier": upl["access_tier"], "post_silver_tier": upl["access_tier"], "row_count": int(upl["row_count"]), "byte_size": int(upl["byte_size"]), "sha256": upl["sha256"], "pii_columns": [], "description": upl["description"], "silver_compiled": False, "is_upload": True}

    def annotate_sources_for_bu(
        self, workspace_id: str, actor_bu: BuId, active_grant_resources: set[str] | None = None, *,
        actor_role: str = "bu_analyst", active_org_grant_resources: set[str] | None = None,
    ) -> list[DataSourceRecord]:
        raw_sources = self.list_source_tables_raw(workspace_id)
        elevated = self._load_elevated_resources_ro(self._ro_connect(), workspace_id, actor_bu) if (active_grant_resources is None and active_org_grant_resources is None) else (set(active_grant_resources or ()) | set(active_org_grant_resources or ()))
        is_sa = (actor_role or "").strip().lower() == "super_admin"
        allowed_bus, allowed_fmts = set(get_args(DataSourceRecord.model_fields["bu_id"].annotation)), set(get_args(DataSourceRecord.model_fields["format"].annotation))
        records: list[DataSourceRecord] = []
        for s in raw_sources:
            ob, tier, tn = str(s["bu_id"]), s["access_tier"], str(s["table_name"])
            if str(s.get("source_id", "")).startswith("upl_") and not visible_to(actor_bu, actor_role, owner_bu=ob, access_tier=tier, resource_id=tn, elevated_resources=elevated):
                continue
            pt, sok, elev_prev = s["post_silver_tier"], bool(s["silver_compiled"]), False
            status: SourceAccessStatus
            if actor_bu == ob:
                status, reason = "ALLOWED_RAW", f"Owner BU ({ob}) has local read-only Zone 0 access."
            elif tier == "SHARED_CONTRACT":
                status, reason = "ALLOWED_RAW", "SHARED_CONTRACT reference dimension visible across BUs."
            elif tier == "PRIVATE_NEVER_CROSS":
                status, reason = ("AGGREGATE_ONLY", "Zone 0 raw table DENIED; post-Silver k>=10 aggregates only.") if (pt == "BOUNDARY_AGGREGATE" and sok) else ("DENIED", f"PRIVATE_NEVER_CROSS owned by {ob}; hard-blocked.")
            elif tier == "ELEVATION_GATED":
                if tn in elevated:
                    status, elev_prev, reason = "AGGREGATE_ONLY", True, f"Active elevation grant authorizes masked preview & k>=10 buckets on {tn}."
                else:
                    status, reason = "GATED", f"ELEVATION_GATED owned by {ob}; requires active access grant."
            else:
                status, reason = ("AGGREGATE_ONLY", "BOUNDARY_AGGREGATE: k>=10 aggregates only.") if tier == "BOUNDARY_AGGREGATE" else ("DENIED", "Fail-closed default policy.")
            records.append(DataSourceRecord(
                source_id=s["source_id"], workspace_id=s["workspace_id"], bu_id=(ob if ob in allowed_bus else "ecom_bu"),  # type: ignore[arg-type]
                table_name=tn, relative_path=s["relative_path"], format=(str(s["format"]) if str(s["format"]) in allowed_fmts else "csv"),  # type: ignore[arg-type]
                access_tier=tier, post_silver_tier=pt, row_count=int(s["row_count"]), byte_size=int(s["byte_size"]),
                sha256=s["sha256"], pii_columns=list(s["pii_columns"]), description=s["description"],
                access_status=status, access_reason=reason, silver_compiled=sok,
                preview_allowed=(True if (is_sa or elev_prev) else status == "ALLOWED_RAW"),
            ))
        return records

    def _row_to_plan(self, r: sqlite3.Row) -> CleansingPlanRecord:
        return CleansingPlanRecord(
            plan_id=r["plan_id"], workspace_id=r["workspace_id"], bu_id=r["bu_id"], plan_version=r["plan_version"],
            version=int(r["version"]), status=r["status"], plan_sha256=r["plan_sha256"], source_manifest_sha256=r["source_manifest_sha256"],
            spec=CleansingPlanSpec.model_validate_json(r["spec_json"]), approved_by=r["approved_by"],
            compiled_result=(CompiledSilverResult.model_validate_json(r["compiled_result_json"]) if r["compiled_result_json"] else None),
            created_at=r["created_at"], compiled_at=r["compiled_at"],
        )

    def save_cleansing_plan(self, workspace_id: str, spec: CleansingPlanSpec) -> CleansingPlanRecord:
        ws_id, now = _validate_id(workspace_id, "workspace_id"), utc_now_rfc3339()
        with self._tx(immediate=True) as con:
            if con.execute("SELECT 1 FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone() is None:
                raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")
            ex = con.execute("SELECT * FROM cleansing_plans WHERE workspace_id = ? AND bu_id = ? AND plan_sha256 = ? ORDER BY version DESC LIMIT 1", (ws_id, spec.bu_id, spec.sha256)).fetchone()
            if ex is not None:
                return self._row_to_plan(ex)
            nv = int((con.execute("SELECT COALESCE(MAX(version), 0) FROM cleansing_plans WHERE workspace_id = ? AND bu_id = ?", (ws_id, spec.bu_id)).fetchone() or [0])[0]) + 1
            pid = f"plan_{ws_id[-8:]}_{spec.bu_id}_v{nv}_{spec.sha256[:10]}"
            con.execute("INSERT INTO cleansing_plans (plan_id, workspace_id, bu_id, plan_version, version, status, plan_sha256, source_manifest_sha256, spec_json, created_at) VALUES (?, ?, ?, ?, ?, 'proposed', ?, ?, ?, ?)", (pid, ws_id, spec.bu_id, spec.plan_version, nv, spec.sha256, spec.source_manifest_sha256, spec.model_dump_json(), now))
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            return self._row_to_plan(con.execute("SELECT * FROM cleansing_plans WHERE plan_id = ?", (pid,)).fetchone())

    def list_cleansing_plans(self, workspace_id: str, bu_id: OperatingBuId | None = None) -> list[CleansingPlanRecord]:
        ws_id, con = _validate_id(workspace_id, "workspace_id"), self._ro_connect()
        rows = con.execute("SELECT * FROM cleansing_plans WHERE workspace_id = ? AND bu_id = ? ORDER BY version DESC", (ws_id, bu_id)).fetchall() if bu_id else con.execute("SELECT * FROM cleansing_plans WHERE workspace_id = ? ORDER BY bu_id ASC, version DESC", (ws_id,)).fetchall()
        return [self._row_to_plan(r) for r in rows]

    def mark_cleansing_plan_compiled(
        self, *, workspace_id: str, plan_id: str, bu_id: OperatingBuId, plan_sha256: str,
        approved_by: str, expected_version: int | None, compile_fn: Callable[[CleansingPlanSpec], CompiledSilverResult],
    ) -> CleansingCompileResponse:
        ws_id = _validate_id(workspace_id, "workspace_id")
        with self._tx(immediate=True) as con:
            row = con.execute("SELECT * FROM cleansing_plans WHERE workspace_id = ? AND plan_id = ?", (ws_id, plan_id)).fetchone()
            if row is None:
                raise StoreNotFoundError("cleansing_plan_not_found", f"Plan {plan_id!r} not found.")
            plan = self._row_to_plan(row)
            if plan.bu_id != bu_id:
                raise StoreConflictError("cleansing_plan_bu_mismatch", f"Plan belongs to {plan.bu_id}, not {bu_id}.")
            if plan.plan_sha256 != plan_sha256:
                raise StoreConflictError("cleansing_plan_hash_mismatch", "plan_sha256 mismatch.")
            if expected_version is not None and plan.version != expected_version:
                raise StoreConflictError("cleansing_plan_version_conflict", f"Expected v{expected_version}, found v{plan.version}.")
            if plan.status == "superseded":
                raise StoreConflictError("cleansing_plan_superseded", f"Plan {plan_id!r} superseded.")
            if plan.status == "compiled" and plan.compiled_result is not None:
                if plan.approved_by == approved_by:
                    return CleansingCompileResponse(plan=plan, compiled=plan.compiled_result, idempotent_replay=True)
                raise StoreConflictError("cleansing_plan_already_compiled", f"Already compiled by {plan.approved_by!r}.")
            self.invalidate_ro_duckdb_conn(ws_id)
            compiled = compile_fn(plan.spec)
            now = compiled.compiled_at
            con.execute("UPDATE cleansing_plans SET status = 'superseded' WHERE workspace_id = ? AND bu_id = ? AND plan_id != ? AND status = 'compiled'", (ws_id, bu_id, plan_id))
            con.execute("UPDATE cleansing_plans SET status = 'compiled', approved_by = ?, compiled_result_json = ?, compiled_at = ? WHERE workspace_id = ? AND plan_id = ?", (approved_by, compiled.model_dump_json(), now, ws_id, plan_id))
            con.execute("UPDATE business_units SET silver_compiled = 1, silver_plan_id = ?, silver_plan_sha256 = ?, silver_compiled_at = ? WHERE workspace_id = ? AND bu_id = ?", (plan_id, plan.plan_sha256, now, ws_id, bu_id))
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            return CleansingCompileResponse(plan=self._row_to_plan(con.execute("SELECT * FROM cleansing_plans WHERE workspace_id = ? AND plan_id = ?", (ws_id, plan_id)).fetchone()), compiled=compiled, idempotent_replay=False)

    # --- Uploads & DB Connections ---

    def _row_to_uploaded_file(self, r: sqlite3.Row, *, include_snippet: bool = True) -> UploadedFileRecord:
        return UploadedFileRecord(
            upload_id=r["upload_id"], workspace_id=r["workspace_id"], bu_id=r["bu_id"], filename=r["filename"],
            table_name=r["table_name"], kind=r["kind"], relative_path=r["relative_path"], access_tier=r["access_tier"],
            byte_size=int(r["byte_size"]), row_count=int(r["row_count"]), column_count=int(r["column_count"]),
            columns=json.loads(r["columns_json"]), snippet=(r["snippet"] if include_snippet else ""),
            sha256=r["sha256"], description=r["description"], created_at=r["created_at"],
        )

    def save_uploaded_file(
        self, *, workspace_id: str, filename: str, raw_bytes: bytes, bu_id: BuId = "ecom_bu",
        kind: str = "auto", description: str = "", access_tier: AccessTier = "SHARED_CONTRACT",
    ) -> UploadedFileRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_workspace(ws_id)
        if not raw_bytes:
            raise StoreValidationError("empty_upload", "上传文件内容不能为空。")
        if len(raw_bytes) > MAX_UPLOAD_BYTES:
            raise StoreValidationError("upload_too_large", f"上传文件超过 10 MiB 上限（当前 {len(raw_bytes):,} 字节）。")
        safe_fn, resolved_kind, safe_stem = _sanitize_upload_filename(filename, kind)
        eff_tier: AccessTier = "SHARED_CONTRACT" if bu_id == "federation_mediator" else access_tier
        eff_bytes = raw_bytes
        if resolved_kind == "svg":
            try:
                eff_bytes = _sanitize_svg_text(raw_bytes.decode("utf-8-sig")).encode("utf-8")
            except UnicodeDecodeError as exc:
                raise StoreValidationError("invalid_svg_upload", "SVG 文件必须是合法 UTF-8 文本。") from exc
        row_cnt, cols, snippet = _profile_uploaded_bytes(eff_bytes, resolved_kind)
        fsha, uid = hashlib.sha256(eff_bytes).hexdigest(), f"upl_{uuid4().hex[:12]}"
        uploads_dir = self.workspace_uploads_dir(ws_id)
        stored = f"{uid}_{safe_fn}"
        dest = (uploads_dir / stored).resolve()
        if uploads_dir.resolve() != dest.parent:
            raise StoreValidationError("invalid_filename_path_traversal", "检测到非法路径跳转，上传已拦截。")
        dest.write_bytes(eff_bytes)
        rel, now = f"uploads/{ws_id}/{stored}", utc_now_rfc3339()
        with self._tx(immediate=True) as con:
            bt = f"upload_{safe_stem}"
            clash = con.execute("SELECT 1 FROM uploaded_files WHERE workspace_id = ? AND table_name = ? UNION ALL SELECT 1 FROM source_tables WHERE workspace_id = ? AND table_name = ? LIMIT 1", (ws_id, bt, ws_id, bt)).fetchone()
            tname = f"{bt}_{uid[-4:]}" if clash else bt
            desc = description.strip() or f"用户上传的 {resolved_kind.upper()} 知识文件（{safe_fn}）"
            con.execute("INSERT INTO uploaded_files (upload_id, workspace_id, bu_id, filename, table_name, kind, relative_path, access_tier, byte_size, row_count, column_count, columns_json, snippet, sha256, description, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (uid, ws_id, bu_id, safe_fn, tname, resolved_kind, rel, eff_tier, len(eff_bytes), row_cnt, len(cols), json.dumps(cols, ensure_ascii=False), snippet, fsha, desc, now))
            if resolved_kind in ("csv", "xlsx", "json"):
                con.execute("INSERT INTO source_tables (source_id, workspace_id, bu_id, table_name, relative_path, format, access_tier, post_silver_tier, row_count, byte_size, sha256, pii_columns_json, description, registered_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '[]', ?, ?)", (f"upl_{uid}", ws_id, bu_id, tname, rel, resolved_kind, eff_tier, eff_tier, row_cnt, len(eff_bytes), fsha, desc, now))
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            return self._row_to_uploaded_file(con.execute("SELECT * FROM uploaded_files WHERE workspace_id = ? AND upload_id = ?", (ws_id, uid)).fetchone())

    def get_uploaded_file(self, workspace_id: str, identifier: str) -> UploadedFileRecord | None:
        row = self._ro_connect().execute("SELECT * FROM uploaded_files WHERE workspace_id = ? AND (table_name = ? OR upload_id = ? OR filename = ?) LIMIT 1", (_validate_id(workspace_id, "workspace_id"), identifier, identifier, identifier)).fetchone()
        return self._row_to_uploaded_file(row) if row is not None else None

    def _row_to_db_connection(self, r: sqlite3.Row) -> DbConnectionRecord:
        return DbConnectionRecord(connection_id=r["connection_id"], workspace_id=r["workspace_id"], bu_id=r["bu_id"], name=r["name"], adapter_kind=r["adapter_kind"], host=r["host"], port=(int(r["port"]) if r["port"] is not None else None), database=r["database_name"], username=r["username"], readonly_mode=bool(r["readonly_mode"]), status=r["status"], status_zh=r["status_zh"], health_message_zh=r["health_message_zh"], created_at=r["created_at"])

    def create_db_connection(
        self, *, workspace_id: str, name: str, adapter_kind: DbAdapterKind, bu_id: BuId, host: str,
        port: int | None, database: str, username: str, readonly_mode: bool, status: DbConnectionStatus, status_zh: str, health_message_zh: str,
    ) -> DbConnectionRecord:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_workspace(ws_id)
        if not readonly_mode:
            raise StoreValidationError("readonly_mode_required", "仅允许以只读模式（readonly_mode=true）接入数据库。")
        cid, now = f"conn_{uuid4().hex[:12]}", utc_now_rfc3339()
        with self._tx(immediate=True) as con:
            con.execute("INSERT INTO db_connections (connection_id, workspace_id, bu_id, name, adapter_kind, host, port, database_name, username, readonly_mode, status, status_zh, health_message_zh, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)", (cid, ws_id, bu_id, name.strip(), adapter_kind, host.strip(), port, database.strip(), username.strip(), status, status_zh, health_message_zh, now))
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            return self._row_to_db_connection(con.execute("SELECT * FROM db_connections WHERE workspace_id = ? AND connection_id = ?", (ws_id, cid)).fetchone())

    def list_db_connections(self, workspace_id: str, *, actor_bu: BuId | None = None, actor_role: str = "bu_analyst") -> list[DbConnectionRecord]:
        ws_id = _validate_id(workspace_id, "workspace_id")
        self.get_workspace(ws_id)
        conns = [self._row_to_db_connection(r) for r in self._ro_connect().execute("SELECT * FROM db_connections WHERE workspace_id = ? ORDER BY created_at DESC, connection_id DESC", (ws_id,)).fetchall()]
        return [c for c in conns if c.bu_id in (actor_bu, "federation_mediator")] if (actor_bu is not None and (actor_role or "").strip().lower() != "super_admin") else conns

    # --- Organization RBAC ---

    def _ensure_org_baseline_in_tx(self, con: sqlite3.Connection, ws_id: str) -> None:
        now = utc_now_rfc3339()
        for d in self.scenario_pack.departments:
            con.execute("INSERT OR IGNORE INTO org_departments (workspace_id, dept_id, slug, name_zh, owner_name, dsh_bu_scope, accent_color, description_zh, is_builtin, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)", (ws_id, d.dept_id, d.slug, d.name_zh, d.owner_name, d.dsh_bu_scope, d.accent_color, d.description_zh, now))
        for p in self.scenario_pack.personas:
            con.execute("INSERT OR IGNORE INTO org_personas (workspace_id, persona_id, display_name, title_zh, dept_id, actor_bu, actor_role, scope_summary_zh, is_default, is_builtin, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)", (ws_id, p.persona_id, p.display_name, p.title_zh, p.dept_id, p.actor_bu, p.actor_role, p.scope_summary_zh, int(p.is_default), now))

    def _compute_dept_metrics_in_tx(self, con: sqlite3.Connection, ws_id: str) -> tuple[dict[str, int], dict[str, int]]:
        owner_by_table: dict[str, str] = {}
        tc = {"fin_bu": 0, "ecom_bu": 0, "federation_mediator": 0}
        for sql in ("SELECT bu_id, table_name FROM source_tables WHERE workspace_id = ?", "SELECT bu_id, table_name FROM uploaded_files WHERE workspace_id = ?"):
            for r in con.execute(sql, (ws_id,)).fetchall():
                if (t := str(r["table_name"])) not in owner_by_table:
                    owner_by_table[t] = str(r["bu_id"])
                    if owner_by_table[t] in ("fin_bu", "ecom_bu"):
                        tc[owner_by_table[t]] += 1
        tc["federation_mediator"] = len(owner_by_table)
        kbs = con.execute("SELECT source_tables_json FROM knowledge_base_entries WHERE workspace_id = ? AND status = 'active'", (ws_id,)).fetchall()
        kc = {"fin_bu": 0, "ecom_bu": 0, "federation_mediator": len(kbs)}
        for kb in kbs:
            owners = {owner_by_table.get(str(t)) for t in json.loads(kb["source_tables_json"] or "[]")}
            if "fin_bu" in owners or not owners:
                kc["fin_bu"] += 1
            if "ecom_bu" in owners or not owners:
                kc["ecom_bu"] += 1
        return tc, kc

    def build_org_overview(self, workspace_id: str, *, process_status_by_bu: dict[str, tuple[OrgProcessStatus, int | None]] | None = None) -> OrgOverviewResponse:
        ws_id, proc_map, con = _validate_id(workspace_id, "workspace_id"), process_status_by_bu or {}, self._ro_connect()
        ws_row = con.execute("SELECT enterprise_name, seeded FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone()
        if ws_row is None:
            raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")
        self._ensure_workspace_bootstrapped(ws_id, seeded=bool(ws_row["seeded"]))
        tc, kc = self._compute_dept_metrics_in_tx(con, ws_id)
        departments = [
            OrgDepartmentRecord(
                dept_id=d["dept_id"], workspace_id=d["workspace_id"], slug=d["slug"], name_zh=d["name_zh"],
                owner_name=d["owner_name"], dsh_bu_scope=d["dsh_bu_scope"], accent_color=d["accent_color"],
                description_zh=d["description_zh"], is_builtin=bool(d["is_builtin"]),
                table_count=tc.get(str(d["dsh_bu_scope"]), 0), kb_count=kc.get(str(d["dsh_bu_scope"]), 0),
                process_status=proc_map.get(str(d["dsh_bu_scope"]), ("stopped", None))[0],
                process_pid=proc_map.get(str(d["dsh_bu_scope"]), ("stopped", None))[1], created_at=d["created_at"],
            )
            for d in con.execute("SELECT * FROM org_departments WHERE workspace_id = ? ORDER BY CASE dept_id WHEN 'federation_mediator' THEN 0 WHEN 'fin_bu' THEN 1 WHEN 'ecom_bu' THEN 2 ELSE 3 END, created_at ASC", (ws_id,)).fetchall()
        ]
        personas = [
            OrgPersonaRecord(persona_id=p["persona_id"], workspace_id=p["workspace_id"], display_name=p["display_name"], title_zh=p["title_zh"], dept_id=p["dept_id"], actor_bu=p["actor_bu"], actor_role=p["actor_role"], scope_summary_zh=p["scope_summary_zh"], is_default=bool(p["is_default"]), is_builtin=bool(p["is_builtin"]), created_at=p["created_at"])
            for p in con.execute("SELECT * FROM org_personas WHERE workspace_id = ? ORDER BY is_default DESC, CASE persona_id WHEN 'persona_super_admin' THEN 0 WHEN 'persona_fed_officer' THEN 1 WHEN 'persona_fin_bp' THEN 2 WHEN 'persona_ecom_ops' THEN 3 WHEN 'persona_ecom_admin' THEN 4 WHEN 'persona_kb_admin' THEN 5 ELSE 6 END, created_at ASC", (ws_id,)).fetchall()
        ]
        all_grants = self.list_access_grants(ws_id)
        active_idx = {(g.target_resource, g.grantee_bu): g for g in all_grants if g.status == "ACTIVE"}

        def _cell(tn: str, owner: str, tier: AccessTier, bu: BuId) -> OrgPermissionCell:
            if bu == owner:
                return OrgPermissionCell(effect="owner", label_zh="归属只读")
            if tier == "SHARED_CONTRACT":
                return OrgPermissionCell(effect="shared", label_zh="共享口径可读")
            if tier == "BOUNDARY_AGGREGATE":
                return OrgPermissionCell(effect="aggregate", label_zh="仅聚合可见 (k≥10)")
            if tier == "ELEVATION_GATED":
                gr = active_idx.get((tn, bu))
                return OrgPermissionCell(effect="elevated", label_zh="已审批脱敏可见", grant_id=gr.grant_id) if gr else OrgPermissionCell(effect="denied", label_zh="需审批提权 (403)", can_grant=True)
            return OrgPermissionCell(effect="denied", label_zh="物理隔离 403")

        seen, matrix = set(), []
        for a in list(con.execute("SELECT table_name, bu_id, access_tier, row_count FROM source_tables WHERE workspace_id = ? ORDER BY bu_id ASC, table_name ASC", (ws_id,)).fetchall()) + list(con.execute("SELECT table_name, bu_id, access_tier, row_count FROM uploaded_files WHERE workspace_id = ? ORDER BY created_at DESC, table_name ASC", (ws_id,)).fetchall()):
            if (tn := str(a["table_name"])) in seen:
                continue
            seen.add(tn)
            ob, tr = str(a["bu_id"]), a["access_tier"]
            matrix.append(OrgPermissionMatrixRow(table_name=tn, owner_bu=ob, access_tier=tr, row_count=int(a["row_count"]), access_by_bu=OrgPermissionByBu(fin_bu=_cell(tn, ob, tr, "fin_bu"), ecom_bu=_cell(tn, ob, tr, "ecom_bu"), federation_mediator=_cell(tn, ob, tr, "federation_mediator"), super_admin=OrgPermissionCell(effect="super_admin_masked", label_zh="超管脱敏预览"))))
        return OrgOverviewResponse(workspace_id=ws_id, enterprise_name=str(ws_row["enterprise_name"]), departments=departments, personas=personas, grants=[g.to_org_grant() for g in all_grants if g.status != "PENDING"], permission_matrix=matrix, pending_grants=[g.to_pending_request() for g in all_grants if g.status == "PENDING"])

    def create_org_department(
        self, workspace_id: str, *, name_zh: str, owner_name: str, dsh_bu_scope: BuId = "federation_mediator",
        accent_color: str = "#14B8A6", description_zh: str = "", process_status_by_bu: dict[str, tuple[OrgProcessStatus, int | None]] | None = None,
    ) -> OrgDepartmentRecord:
        ws_id, now = _validate_id(workspace_id, "workspace_id"), utc_now_rfc3339()
        digest = canonical_sha256({"ws": ws_id, "name_zh": name_zh.strip(), "nonce": uuid4().hex[:8]})[:10]
        did, slug = f"dept_{digest}", f"dept-{digest}"
        ps, pp = (process_status_by_bu or {}).get(dsh_bu_scope, ("stopped", None))
        with self._tx(immediate=True) as con:
            if con.execute("SELECT 1 FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone() is None:
                raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")
            self._ensure_org_baseline_in_tx(con, ws_id)
            con.execute("INSERT INTO org_departments (workspace_id, dept_id, slug, name_zh, owner_name, dsh_bu_scope, accent_color, description_zh, is_builtin, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?)", (ws_id, did, slug, name_zh.strip(), owner_name.strip(), dsh_bu_scope, accent_color.strip(), description_zh.strip(), now))
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            tc, kc = self._compute_dept_metrics_in_tx(con, ws_id)
            return OrgDepartmentRecord(dept_id=did, workspace_id=ws_id, slug=slug, name_zh=name_zh.strip(), owner_name=owner_name.strip(), dsh_bu_scope=dsh_bu_scope, accent_color=accent_color.strip(), description_zh=description_zh.strip(), is_builtin=False, table_count=tc.get(dsh_bu_scope, 0), kb_count=kc.get(dsh_bu_scope, 0), process_status=ps, process_pid=pp, created_at=now)

    def create_org_persona(self, workspace_id: str, *, display_name: str, title_zh: str, dept_id: str, actor_role: OrgCreatePersonaRole = "bu_analyst") -> OrgPersonaRecord:
        ws_id, now, pid = _validate_id(workspace_id, "workspace_id"), utc_now_rfc3339(), f"persona_{uuid4().hex[:10]}"
        with self._tx(immediate=True) as con:
            if con.execute("SELECT 1 FROM workspaces WHERE workspace_id = ?", (ws_id,)).fetchone() is None:
                raise StoreNotFoundError("workspace_not_found", f"Workspace {ws_id!r} not found.")
            self._ensure_org_baseline_in_tx(con, ws_id)
            dept = con.execute("SELECT dept_id, name_zh, dsh_bu_scope FROM org_departments WHERE workspace_id = ? AND dept_id = ?", (ws_id, dept_id.strip())).fetchone()
            if dept is None:
                raise StoreNotFoundError("department_not_found", f"Department {dept_id!r} not found.")
            abu, dn = dept["dsh_bu_scope"], str(dept["name_zh"])
            summary = f"{dn} · 知识库终审与跨部门治理权" if actor_role == "kb_admin" else (f"{dn} · 部门 4 级权限审批与脱敏临时授权签发" if actor_role == "org_admin" else (f"{dn} · 财务表只读 + 财务签字 · 电商原表 403" if abu == "fin_bu" else (f"{dn} · 电商表只读 + 电商签字 · 财务原表 403" if abu == "ecom_bu" else f"{dn} · 共享口径与聚合视图只读 · 私密原表 403")))
            con.execute("INSERT INTO org_personas (workspace_id, persona_id, display_name, title_zh, dept_id, actor_bu, actor_role, scope_summary_zh, is_default, is_builtin, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?)", (ws_id, pid, display_name.strip(), title_zh.strip(), str(dept["dept_id"]), abu, actor_role, summary, now))
            self._bump_workspace_revision_in_tx(con, ws_id, now)
            return OrgPersonaRecord(persona_id=pid, workspace_id=ws_id, display_name=display_name.strip(), title_zh=title_zh.strip(), dept_id=str(dept["dept_id"]), actor_bu=abu, actor_role=actor_role, scope_summary_zh=summary, is_default=False, is_builtin=False, created_at=now)

    # --- Read-Only Previews (1-Pass Bounded Scan, Zero ORDER BY inside COUNT(*)) ---

    def read_uploaded_file_preview(self, workspace_id: str, upload: UploadedFileRecord, *, limit: int = 10, super_admin_mask: bool = False, elevation_mask: bool = False) -> tuple[int, list[PreviewColumnMeta], list[dict[str, Any]], list[DirtyCellHighlight]]:
        fp = (self.data_dir / upload.relative_path).resolve()
        if self.workspace_uploads_dir(workspace_id).resolve() not in fp.parents or not fp.is_file():
            raise StoreNotFoundError("uploaded_file_missing", f"上传文件 {upload.filename!r} 不存在。")
        total, cols, rows = _read_uploaded_preview_rows(fp, upload.kind, max(1, min(limit, 20)))
        sens = set(DEFAULT_PII_OR_SECRET_COLUMNS)
        return total, [PreviewColumnMeta(name=c.name, dtype=c.dtype, sensitive_stripped=(c.name in sens)) for c in cols], [{k: (_mask_sensitive_value(k, v, super_admin=super_admin_mask, elevation_mask=elevation_mask) if k in sens else v) for k, v in r.items()} for r in rows], []

    def read_raw_source_preview_rows(self, workspace_id: str, table_name: str, *, limit: int = 10, super_admin_mask: bool = False, elevation_mask: bool = False) -> tuple[int, list[PreviewColumnMeta], list[dict[str, Any]], list[DirtyCellHighlight]]:
        ws = self.get_workspace(workspace_id)
        if not ws.seeded or not ws.dataset_dir:
            raise StoreConflictError("workspace_not_seeded", "工作区尚未加载演示数据集。")
        src = self.get_source_table(workspace_id, table_name)
        if src is None or src.get("is_upload"):
            raise StoreNotFoundError("source_not_found", f"未找到数据表 {table_name!r}。")
        root = Path(ws.dataset_dir).resolve()
        fp = (root / str(src["relative_path"])).resolve()
        if root not in fp.parents or not fp.is_file():
            raise StoreNotFoundError("source_file_missing", f"数据表 {table_name!r} 物理文件缺失。")
        esc = str(fp).replace("'", "''")
        reader_expr = f"read_parquet('{esc}')" if str(src["format"]) == "parquet" else build_csv_read_expr(f"'{esc}'", table_name, all_varchar=True)
        sens, vcnt = set(DEFAULT_PII_OR_SECRET_COLUMNS) | set(src.get("pii_columns", [])), int(src.get("row_count") or 0)
        con = self._get_memory_duckdb_cursor()
        try:
            cur = con.execute(f"SELECT * FROM {reader_expr} LIMIT {_RAW_PREVIEW_SCAN_CAP}")
            desc = cur.description or []
            cnames, ctypes = [str(d[0]) for d in desc], {str(d[0]): str(d[1]) for d in desc}
            fetched = cur.fetchall()
            if table_name == "ods_ch_order_events_raw" and "raw_status" in cnames and not any(str(r[cnames.index("raw_status")]) == "QA_STRESS" for r in fetched):
                fetched.extend(con.execute(f"SELECT * FROM {reader_expr} WHERE raw_status = 'QA_STRESS' LIMIT 2").fetchall())
            sampled = _select_representative_rows(table_name, cnames, fetched, max(1, min(limit, 20)))
            total = vcnt if vcnt > 0 else int((con.execute(f"SELECT COUNT(*) FROM {reader_expr}").fetchone() or [len(sampled)])[0])
        finally:
            con.close()
        rows = [{c: (_mask_sensitive_value(c, v, super_admin=super_admin_mask, elevation_mask=elevation_mask) if c in sens else _json_safe_value(v)) for c, v in zip(cnames, tup)} for tup in sampled]
        return total, [PreviewColumnMeta(name=c, dtype=ctypes.get(c, "VARCHAR"), sensitive_stripped=(c in sens)) for c in cnames], rows, _detect_dirty_highlights(rows, sens)

    def read_silver_view_preview_rows(self, workspace_id: str, table_name: str, actor_bu: BuId, *, limit: int = 10) -> tuple[str, int, list[PreviewColumnMeta], list[dict[str, Any]]]:
        bounded, ws = max(1, min(limit, 20)), self.get_workspace(workspace_id)
        if not self.workspace_analytics_db(workspace_id).is_file():
            raise StoreConflictError("silver_views_not_compiled", "清洗标准视图尚未编译，请先执行物理清洗。")
        ready = {b.bu_id: bool(b.silver_compiled) for b in ws.business_units}
        order_sql = ""
        direct = {
            f"{s}.{p}": (bu, p in ("quarantine_events", "event_fact"), f"SELECT * FROM {s}.{p}" + (" WHERE row_count >= 10" if p in ("ledger_entry", "evidence_anchor") else ""))
            for bu, s in (("ecom_bu", "silver_ecom"), ("fin_bu", "silver_fin"))
            for p in ("entity", "ledger_entry", "policy_rule", "evidence_anchor", "quarantine_events", "event_fact")
        }
        routes = {
            "ods_ch_order_events_raw": ("ecom_bu", "silver_ecom", "ORDER"), "ods_erp_returns_clawbacks_raw": ("ecom_bu", "silver_ecom", "RETURN"),
            "ods_ad_spend_daily_raw": ("ecom_bu", "silver_ecom", "AD_SPEND"), "fin_accrued_mktg_ledger": ("fin_bu", "silver_fin", "MKTG_ACCRUAL"),
            "fin_recognized_rev_gl": ("fin_bu", "silver_fin", "GL_RECOGNITION"),
        }
        if table_name in direct:
            req_bu, owner_only, filter_sql = direct[table_name]
            if not ready.get(req_bu):
                raise StoreConflictError("silver_views_not_compiled", "清洗视图尚未编译。")
            if owner_only and actor_bu != req_bu:
                agg = "silver_ecom.ledger_entry" if req_bu == "ecom_bu" else "silver_fin.ledger_entry"
                target_view, filter_sql, order_sql = agg, f"SELECT * FROM {agg} WHERE row_count >= 10", " ORDER BY fiscal_month DESC, channel_id ASC"
            else:
                target_view = table_name
        elif table_name in routes:
            req_bu, sc, ev = routes[table_name]
            if not ready.get(req_bu):
                raise StoreConflictError("silver_views_not_compiled", "清洗视图尚未编译。")
            target_view, filter_sql, order_sql = (f"{sc}.event_fact", f"SELECT * FROM {sc}.event_fact WHERE event_type = '{ev}'", " ORDER BY fiscal_month DESC") if actor_bu == req_bu else (f"{sc}.ledger_entry", f"SELECT * FROM {sc}.ledger_entry WHERE source_table = '{table_name}' AND row_count >= 10", " ORDER BY fiscal_month DESC, channel_id ASC")
        elif table_name == "ods_wms_logistics_cost_raw":
            if not ready.get("ecom_bu"):
                raise StoreConflictError("silver_views_not_compiled", "电商部清洗视图尚未编译。")
            target_view, filter_sql, order_sql = ("silver_ecom.event_fact", "SELECT * FROM silver_ecom.event_fact WHERE event_type = 'WMS_LOGISTICS'", " ORDER BY fiscal_month DESC") if actor_bu == "ecom_bu" else ("silver_ecom.event_fact[k_anon_logistics]", "SELECT fiscal_month, channel_id, COUNT(*) AS row_count, ROUND(SUM(gross_amount_cny), 2) AS total_logistics_cny FROM silver_ecom.event_fact WHERE event_type = 'WMS_LOGISTICS' GROUP BY fiscal_month, channel_id HAVING COUNT(*) >= 10", " ORDER BY fiscal_month DESC, channel_id ASC")
        elif table_name == "dim_channel_campaign_map_dirty":
            if not ready.get("ecom_bu"):
                raise StoreConflictError("silver_views_not_compiled", "电商部清洗视图尚未编译。")
            target_view, filter_sql = "silver_ecom.entity", "SELECT * FROM silver_ecom.entity"
        else:
            raise StoreNotFoundError("silver_view_not_found", f"数据表 {table_name!r} 没有对应的只读清洗视图。")

        srev = self.get_silver_compile_revision(workspace_id)
        ckey = (workspace_id, srev, f"{target_view}|{filter_sql}")
        with self._duckdb_lock:
            cached = self._silver_preview_count_cache.get(ckey)
        con = self.get_ro_duckdb_conn(workspace_id, expected_revision=srev)
        try:
            cur = con.execute(f"{filter_sql}{order_sql} LIMIT {bounded}")
            desc = cur.description or []
            cnames, ctypes = [str(d[0]) for d in desc], {str(d[0]): str(d[1]) for d in desc}
            fetched = cur.fetchall()
            if cached is not None:
                total = cached
            else:
                total = int((con.execute(f"SELECT COUNT(*) FROM ({filter_sql}) _sub").fetchone() or [len(fetched)])[0])
                with self._duckdb_lock:
                    self._silver_preview_count_cache[ckey] = total
        finally:
            con.close()
        safe = [c for c in cnames if c not in DEFAULT_PII_OR_SECRET_COLUMNS]
        return target_view, total, [PreviewColumnMeta(name=c, dtype=ctypes.get(c, "VARCHAR"), sensitive_stripped=False) for c in safe], [{c: _json_safe_value(dict(zip(cnames, tup))[c]) for c in safe} for tup in fetched]
