"""Zone 2 Read-Only DuckDB Deterministic DA Analytics, K-Guard & SKU Quantile Drilldown Engine.

Architecture invariants:
- Strictly opens analytics DuckDB in `read_only=True` mode (reusing `store.get_ro_duckdb_conn`
  or an inode/mtime-fingerprinted local RO pool with `threads = min(4, cpu_count)`).
- Queries compact pre-aggregated Silver tables (`daily_channel_summary`, `monthly_vip_summary`)
  with automatic transparent fallback to `event_fact` on older/minimal DBs.
- Fails closed with structured `AnalyticsError` on missing DB, uncompiled Silver objects,
  disallowed metric/dimension enums, invalid `k_min` (< 10), or missing fiscal period data.
- Zero LLM-written SQL: allowlisted parameterized SQL templates, SQL `HAVING COUNT(*) >= k_min`,
  unified `apply_k_guard` complementary suppression, anti-differencing portfolio rollups,
  and deterministic `EvidenceRef` digests.
"""

from __future__ import annotations

import atexit
from contextlib import contextmanager
from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path
import re
import threading
from typing import Any, Iterator, Literal

import duckdb
from pydantic import BaseModel, ConfigDict, Field

from contextox.adapters.base import canonical_sha256
from contextox.cleansing import apply_k_guard, register_pre_compile_hook
from contextox.data_seed import build_vip_tier_sql

MetricName = Literal[
    "gmv_wan", "valid_order_wan", "net_recognized_rev_wan", "direct_ad_spend_wan",
    "accrued_mktg_wan", "kol_accrual_wan", "net_roi", "gmv_roi",
    "return_rate_pct", "cm2_margin_wan", "pre_mktg_gross_margin_wan",
]
GroupByDimension = Literal["channel_id", "vip_tier", "fiscal_month", "portfolio"]
CohortDimension = Literal["channel_id", "vip_tier", "fiscal_month"]
BridgeType = Literal["all", "revenue", "marketing"]
WaterfallStepKind = Literal["start", "addition", "deduction", "subtotal", "end"]

ALLOWED_METRICS: frozenset[str] = frozenset({
    "gmv_wan", "valid_order_wan", "net_recognized_rev_wan", "direct_ad_spend_wan",
    "accrued_mktg_wan", "kol_accrual_wan", "net_roi", "gmv_roi",
    "return_rate_pct", "cm2_margin_wan", "pre_mktg_gross_margin_wan",
})
ALLOWED_GROUP_BY: frozenset[str] = frozenset({"channel_id", "vip_tier", "fiscal_month", "portfolio"})
ALLOWED_COHORT_DIMENSIONS: frozenset[str] = frozenset({"channel_id", "vip_tier", "fiscal_month"})
ALLOWED_BRIDGE_TYPES: frozenset[str] = frozenset({"all", "revenue", "marketing"})
ALLOWED_CHANNELS: frozenset[str] = frozenset({"CH1", "CH2", "CH3", "CH4"})
ALLOWED_VIP_TIERS: tuple[str, ...] = ("V1", "V2", "V3", "V4", "V5", "V6")
ALLOWED_VIP_TIER_SET: frozenset[str] = frozenset(ALLOWED_VIP_TIERS)

_FISCAL_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_REQUIRED_SILVER_OBJECTS: dict[str, tuple[str, ...]] = {
    "silver_ecom": ("entity", "event_fact", "ledger_entry", "evidence_anchor"),
    "silver_fin": ("entity", "event_fact", "ledger_entry", "evidence_anchor"),
}
_METRIC_META: dict[str, tuple[str, str]] = {
    "gmv_wan": ("电商支付 GMV", "CNY_WAN"), "valid_order_wan": ("电商有效成交", "CNY_WAN"),
    "net_recognized_rev_wan": ("财务净确收", "CNY_WAN"), "direct_ad_spend_wan": ("电商直投消耗", "CNY_WAN"),
    "accrued_mktg_wan": ("财务全口径权责营销费", "CNY_WAN"), "kol_accrual_wan": ("达人坑位与代理补计", "CNY_WAN"),
    "net_roi": ("财务净口径 ROI", "RATIO_X"), "gmv_roi": ("电商口径 GMV ROI", "RATIO_X"),
    "return_rate_pct": ("T+21 退货率", "PCT"), "cm2_margin_wan": ("渠道二级贡献毛利 CM2", "CNY_WAN"),
    "pre_mktg_gross_margin_wan": ("营销前毛利", "CNY_WAN"),
}
_CHANNEL_LABELS: dict[str, tuple[str, str]] = {
    "CH1": ("Douyin Live", "抖音直播"), "CH2": ("Xiaohongshu Seeding", "小红书种草"),
    "CH3": ("Tmall Search", "天猫搜索"), "CH4": ("WeChat Private Domain", "微信私域"),
}
_VIP_LABELS: dict[str, tuple[str, str, str | None]] = {
    "V1": ("Light Trail Novice", "V1 轻徒步新手", None), "V2": ("Urban Explorer", "V2 城市探索者", None),
    "V3": ("Trail Regular", "V3 山野常客", None), "V4": ("Advanced Outdoor", "V4 户外进阶玩家", None),
    "V5": ("Senior Camper", "V5 资深露营家", "PROTECT_VIP_RETENTION"),
    "V6": ("Black-Gold Gear Officer", "V6 黑金装备官", "PROTECT_VIP_T30_EXEMPTION"),
}
_VIP_TIER_FALLBACK_SQL = build_vip_tier_sql(
    "canonical_status IN ('CANCELLED_PRE_SHIP', 'CANCELLED_POST_SHIP')", "channel_id", "CAST(order_key AS BIGINT) % 100"
)
_ECOM_PIVOT: tuple[tuple[str, str], ...] = (
    ("ECOM_GMV", "gmv_wan"), ("PLATFORM_COUPON", "platform_coupon_wan"), ("PRE_SHIP_CANCEL_7D", "pre_ship_cancel_7d_wan"),
    ("ECOM_VALID_SALES", "valid_order_wan"), ("POST_DELIVERY_RETURN_T8_T21", "post_delivery_return_t8_t21_wan"),
    ("TOTAL_RETURN_T21", "total_return_t21_wan"), ("IN_TRANSIT_DEFERRAL_3D", "in_transit_deferral_3d_wan"), ("DIRECT_AD_SPEND", "direct_ad_spend_wan"),
)
_FIN_PIVOT: tuple[tuple[str, str], ...] = (
    ("FIN_NET_RECOGNIZED_REVENUE", "net_recognized_rev_wan"), ("FIN_KOL_AGENCY_ACCRUALS", "kol_accrual_wan"),
    ("FIN_TOTAL_ACCRUED_MKTG", "accrued_mktg_wan"), ("COGS_PLATFORM_REVERSE_FULFILLMENT", "cogs_platform_reverse_wan"),
    ("PRE_MKTG_GROSS_MARGIN", "pre_mktg_gross_margin_wan"), ("CM2_CONTRIBUTION_MARGIN", "cm2_margin_wan"),
)
_PIVOT_KEYS: tuple[str, ...] = (
    "gmv_wan", "platform_coupon_wan", "pre_ship_cancel_7d_wan", "valid_order_wan",
    "post_delivery_return_t8_t21_wan", "total_return_t21_wan", "in_transit_deferral_3d_wan",
    "net_recognized_rev_wan", "direct_ad_spend_wan", "kol_accrual_wan", "accrued_mktg_wan",
    "cogs_platform_reverse_wan", "pre_mktg_gross_margin_wan", "cm2_margin_wan",
)
_METRIC_SUM_KEYS: tuple[str, ...] = (
    "gmv_wan", "valid_order_wan", "net_recognized_rev_wan", "direct_ad_spend_wan",
    "kol_accrual_wan", "accrued_mktg_wan", "total_return_t21_wan", "pre_mktg_gross_margin_wan", "cm2_margin_wan",
)


class AnalyticsError(Exception):
    """Structured fail-closed error for Zone 2 DA/DS DuckDB execution."""
    def __init__(self, code: str, message: str, *, http_status: int = 400, details: dict[str, Any] | None = None) -> None:
        self.code, self.message, self.http_status, self.details = code, message, http_status, dict(details or {})
        super().__init__(f"[{code}] {message}")


# ---------------------------------------------------------------------------
# Pydantic Result Contracts
# ---------------------------------------------------------------------------


class EvidenceRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    contract_version_id: str
    view_hash: str
    query_fingerprint: str
    k_min: int = Field(ge=10)
    fiscal_month: str
    source_schemas: list[str] = Field(default_factory=lambda: ["silver_ecom", "silver_fin"])
    plan_hashes: dict[str, str] = Field(default_factory=dict)
    evidence_anchor_ids: list[str] = Field(default_factory=list)
    audit_receipt_id: str | None = None


class MetricBucketRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bucket_key: str
    bucket_label_zh: str
    metric_name: MetricName
    value: float
    unit: str
    sample_count: int = Field(ge=0)
    share_pct: float | None = None


class ContractMetricResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    metric: MetricName
    metric_label_zh: str
    unit: str
    group_by: GroupByDimension
    fiscal_month: str
    k_min: int = Field(ge=10)
    portfolio_value: float | None = None
    total_sample_count: int = Field(ge=0)
    rows: list[MetricBucketRow]
    suppressed_bucket_count: int = Field(ge=0)
    all_suppressed: bool = False
    evidence_ref: EvidenceRef


class WaterfallStep(BaseModel):
    model_config = ConfigDict(extra="forbid")
    step_id: str
    label_zh: str
    step_kind: WaterfallStepKind
    delta_wan: float
    cumulative_wan: float
    share_of_start_pct: float | None = None
    note_zh: str = ""


class V6ExemptionImpact(BaseModel):
    model_config = ConfigDict(extra="forbid")
    v6_gmv_wan: float
    v6_sample_count: int = Field(ge=0)
    observed_late_clawback_t22_t28_wan: float
    historical_late_clawback_rate_pct: float
    estimated_v6_t30_exemption_reserve_wan: float
    accounting_treatment_zh: str
    suppressed: bool = False


class ChannelWaterfallRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel_id: str
    channel_name: str
    channel_name_zh: str
    sample_count: int = Field(ge=0)
    gmv_wan: float
    platform_coupon_wan: float
    pre_ship_cancel_7d_wan: float
    valid_order_wan: float
    post_delivery_return_t8_t21_wan: float
    total_return_t21_wan: float
    in_transit_deferral_3d_wan: float
    net_recognized_rev_wan: float
    direct_ad_spend_wan: float
    kol_accrual_wan: float
    accrued_mktg_wan: float
    cogs_platform_reverse_wan: float
    pre_mktg_gross_margin_wan: float
    cm2_margin_wan: float
    return_rate_pct: float
    gmv_roi: float
    net_roi: float
    ecom_rank: int = Field(ge=1)
    fin_rank: int = Field(ge=1)
    rank_shift: int


class VarianceWaterfallResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bridge_type: BridgeType
    fiscal_month: str
    k_min: int = Field(ge=10)
    revenue_waterfall: list[WaterfallStep] = Field(default_factory=list)
    marketing_waterfall: list[WaterfallStep] = Field(default_factory=list)
    ecom_gmv_wan: float
    ecom_valid_order_wan: float
    fin_net_recognized_rev_wan: float
    ecom_direct_ad_spend_wan: float
    fin_kol_accrual_wan: float
    fin_accrued_mktg_wan: float
    ecom_gmv_roi: float
    fin_net_roi: float
    roi_illusion_gap: float
    cogs_platform_reverse_wan: float
    pre_mktg_gross_margin_wan: float
    cm2_margin_wan: float
    v6_t30_exemption_impact: V6ExemptionImpact
    channel_breakdown: list[ChannelWaterfallRow]
    ranking_inversion_detected: bool
    suppressed_bucket_count: int = Field(ge=0)
    all_suppressed: bool = False
    evidence_ref: EvidenceRef


class CohortBreakdownRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cohort_key: str
    cohort_label_zh: str
    sample_count: int = Field(ge=0)
    gmv_wan: float
    valid_order_wan: float
    net_recognized_rev_wan: float
    direct_ad_spend_wan: float
    accrued_mktg_wan: float
    pre_mktg_gross_margin_wan: float
    cm2_margin_wan: float
    return_rate_pct: float
    gmv_roi: float
    net_roi: float
    revenue_share_pct: float
    protection_tag: str | None = None


class CohortBreakdownResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dimension: CohortDimension
    fiscal_month: str
    channel_filter: str | None = None
    k_min: int = Field(ge=10)
    cohorts: list[CohortBreakdownRow]
    total_sample_count: int = Field(ge=0)
    suppressed_bucket_count: int = Field(ge=0)
    all_suppressed: bool = False
    derivation_note_zh: str = ""
    evidence_ref: EvidenceRef


class DailyChannelObservation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel_id: str
    event_date: str
    fiscal_month: str
    order_count: int = Field(ge=0)
    direct_ad_spend_wan: float
    accrued_spend_wan: float
    daily_net_rev_wan: float
    daily_gmv_wan: float


class ChannelLiveProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel_id: str
    channel_name: str
    channel_name_zh: str
    sample_count: int = Field(ge=0)
    gmv_wan: float
    valid_order_wan: float
    net_recognized_rev_wan: float
    direct_ad_spend_wan: float
    kol_accrual_wan: float
    accrued_mktg_wan: float
    cogs_platform_reverse_wan: float
    pre_mktg_gross_margin_wan: float
    cm2_margin_wan: float
    return_rate_pct: float
    gmv_roi: float
    net_roi: float
    v5_v6_net_rev_share: float = Field(ge=0.0, le=1.0)
    v6_gmv_wan: float = Field(ge=0.0)


class SkuQuantileBand(BaseModel):
    model_config = ConfigDict(extra="forbid")
    band_id: str
    band_label_zh: str
    return_rate_min_pct: float = Field(ge=0.0, le=100.0)
    return_rate_max_pct: float = Field(ge=0.0, le=100.0)
    return_rate_range_pct: str
    masked_gross_margin_ratio_pct: float
    gross_margin_band_zh: str
    sample_count: int = Field(ge=10)
    sku_bucket_size: int = Field(ge=1)


class SkuQuantileDrilldownResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fiscal_month: str
    top_n: int = Field(ge=1, le=100)
    requested_buckets: int = Field(ge=1, le=5)
    emitted_buckets: int = Field(ge=0, le=5)
    merged_adjacent_bands: int = Field(ge=0)
    k_min: int = Field(ge=10)
    total_sample_count: int = Field(ge=0)
    suppressed_bucket_count: int = Field(ge=0)
    all_suppressed: bool = False
    bands: list[SkuQuantileBand]
    privacy_note_zh: str
    evidence_ref: EvidenceRef


# ---------------------------------------------------------------------------
# Read-Only DuckDB Pooling, Metadata Inspection & Validation
# ---------------------------------------------------------------------------


@dataclass
class _SilverDbMeta:
    present_tables: frozenset[tuple[str, str]]
    has_native_vip: bool
    has_daily_summary: bool
    has_vip_summary: bool
    anchor_cache: dict[str, tuple[str, dict[str, str], list[str]]] = field(default_factory=dict)


_RO_POOL_LOCK = threading.RLock()
_MAX_RO_POOL = 16
_RO_DB_POOL: dict[str, tuple[tuple[int, int, int], duckdb.DuckDBPyConnection, _SilverDbMeta]] = {}


def _ro_threads() -> int:
    return min(4, max(1, os.cpu_count() or 1))


def invalidate_ro_analytics_pool(db_path: Path | str | None = None) -> None:
    """Close & evict cached local RO DuckDB handle(s) (auto-invoked after Blue/Green swap)."""
    with _RO_POOL_LOCK:
        keys = list(_RO_DB_POOL) if db_path is None else [k for k in _RO_DB_POOL if k == str(Path(db_path).resolve())]
        for k in keys:
            entry = _RO_DB_POOL.pop(k, None)
            if entry is not None:
                try:
                    entry[1].close()
                except Exception:
                    pass


register_pre_compile_hook(invalidate_ro_analytics_pool)
atexit.register(invalidate_ro_analytics_pool)


def validate_k_min(k_min: int) -> int:
    if isinstance(k_min, bool) or not isinstance(k_min, int) or k_min < 10 or k_min > 100_000:
        raise AnalyticsError("invalid_k_min", f"k_min must be an integer between 10 and 100000; got {k_min!r}.", http_status=422)
    return k_min


def validate_fiscal_month(fiscal_month: str, *, allow_all: bool = False) -> str:
    if not isinstance(fiscal_month, str):
        raise AnalyticsError("invalid_fiscal_month", f"fiscal_month must be a YYYY-MM string; got {fiscal_month!r}.", http_status=422)
    cleaned = fiscal_month.strip()
    if allow_all and cleaned.lower() == "all":
        return "all"
    if not _FISCAL_MONTH_RE.fullmatch(cleaned):
        raise AnalyticsError("invalid_fiscal_month", f"fiscal_month must match YYYY-MM (e.g. '2026-10'); got {fiscal_month!r}.", http_status=422)
    return cleaned


def validate_channel_filter(channel_filter: str | None) -> str | None:
    if channel_filter is None:
        return None
    cleaned = str(channel_filter).strip().upper()
    if not cleaned or cleaned == "ALL":
        return None
    if cleaned not in ALLOWED_CHANNELS:
        raise AnalyticsError("invalid_channel_filter", f"Unsupported channel_filter {channel_filter!r}; allowlist is {sorted(ALLOWED_CHANNELS)}.", http_status=422)
    return cleaned


def validate_vip_tier_filter(vip_tier_filter: str | None) -> str | None:
    if vip_tier_filter is None:
        return None
    cleaned = str(vip_tier_filter).strip().upper()
    if not cleaned or cleaned == "ALL":
        return None
    if cleaned not in ALLOWED_VIP_TIER_SET:
        raise AnalyticsError("invalid_vip_tier_filter", f"Unsupported vip_tier_filter {vip_tier_filter!r}; allowlist is {list(ALLOWED_VIP_TIERS)}.", http_status=422)
    return cleaned


def _validate_db_file(path: Path | str) -> Path:
    if isinstance(path, duckdb.DuckDBPyConnection):
        raise AnalyticsError("invalid_analytics_db_path", "analytics_db_path must be a filesystem path so read_only=True can be strictly enforced.", http_status=400)
    raw = Path(path)
    if not raw.exists():
        raise AnalyticsError("analytics_db_missing", f"Analytics DuckDB file does not exist: {raw.name!r}. Compile Zone 1 Silver views first.", http_status=404)
    resolved = raw.resolve()
    if not resolved.is_file():
        raise AnalyticsError("analytics_db_invalid", f"Analytics DuckDB path is not a regular file: {resolved.name!r}.", http_status=400)
    return resolved


def _inspect_silver_meta(con: duckdb.DuckDBPyConnection) -> _SilverDbMeta:
    rows = con.execute("SELECT table_schema, table_name FROM information_schema.tables WHERE table_schema IN ('silver_ecom', 'silver_fin') AND table_type IN ('BASE TABLE', 'VIEW')").fetchall()
    present = frozenset((str(s), str(n)) for s, n in rows)
    missing = [f"{s}.{n}" for s, ns in _REQUIRED_SILVER_OBJECTS.items() for n in ns if (s, n) not in present]
    if missing:
        raise AnalyticsError("silver_objects_uncompiled", f"Required compiled Silver views/tables are missing: {missing}.", http_status=409, details={"missing_objects": missing})
    vip_col = con.execute("SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = 'silver_ecom' AND table_name = 'event_fact' AND column_name = 'vip_tier'").fetchone()
    return _SilverDbMeta(
        present_tables=present, has_native_vip=bool(vip_col and int(vip_col[0]) > 0),
        has_daily_summary=("silver_ecom", "daily_channel_summary") in present,
        has_vip_summary=("silver_ecom", "monthly_vip_summary") in present,
    )


def open_readonly_analytics_db(analytics_db_path: Path | str) -> duckdb.DuckDBPyConnection:
    """Strictly open `analytics_db_path` in `read_only=True` mode and verify compiled Silver objects."""
    resolved = _validate_db_file(analytics_db_path)
    try:
        con = duckdb.connect(str(resolved), read_only=True)
    except Exception as exc:
        raise AnalyticsError("analytics_db_unreadable", f"Failed to open analytics DuckDB in read_only mode: {exc}", http_status=503) from exc
    try:
        con.execute(f"SET threads = {_ro_threads()}")
        _inspect_silver_meta(con)
    except Exception:
        con.close()
        raise
    return con


@contextmanager
def borrow_readonly_analytics_db(
    db_or_store: Path | str | Any,
    *,
    workspace_id: str | None = None,
    _con: duckdb.DuckDBPyConnection | None = None,
    _meta: _SilverDbMeta | None = None,
) -> Iterator[tuple[duckdb.DuckDBPyConnection, _SilverDbMeta]]:
    """Borrow a thread-safe RO DuckDB cursor reusing `store.get_ro_duckdb_conn` or local RO pool."""
    if _con is not None:
        yield _con, (_meta if _meta is not None else _inspect_silver_meta(_con))
        return

    if hasattr(db_or_store, "get_ro_duckdb_conn"):
        if not workspace_id:
            raise AnalyticsError("missing_workspace_id", "workspace_id is required when passing a store instance.", http_status=400)
        try:
            cur = db_or_store.get_ro_duckdb_conn(workspace_id)
        except Exception as exc:
            code = getattr(exc, "code", "analytics_db_unreadable")
            raise AnalyticsError(str(code), str(exc), http_status=409 if "silver" in str(code) else 503) from exc
        try:
            yield cur, _inspect_silver_meta(cur)
        finally:
            cur.close()
        return

    resolved = _validate_db_file(db_or_store)
    key = str(resolved)
    st = resolved.stat()
    fp = (int(st.st_ino), int(st.st_mtime_ns), int(st.st_size))
    with _RO_POOL_LOCK:
        cached = _RO_DB_POOL.get(key)
        if cached is not None and cached[0] == fp:
            base_con, meta = cached[1], cached[2]
        else:
            if cached is not None:
                try:
                    cached[1].close()
                except Exception:
                    pass
                _RO_DB_POOL.pop(key, None)
            if len(_RO_DB_POOL) >= _MAX_RO_POOL:
                ev = _RO_DB_POOL.pop(next(iter(_RO_DB_POOL)), None)
                if ev is not None:
                    try:
                        ev[1].close()
                    except Exception:
                        pass
            try:
                base_con = duckdb.connect(key, read_only=True)
                base_con.execute(f"SET threads = {_ro_threads()}")
                meta = _inspect_silver_meta(base_con)
            except AnalyticsError:
                base_con.close()
                raise
            except Exception as exc:
                raise AnalyticsError("analytics_db_unreadable", f"Failed to open analytics DuckDB in read_only mode: {exc}", http_status=503) from exc
            _RO_DB_POOL[key] = (fp, base_con, meta)
        cur = base_con.cursor()
    try:
        yield cur, meta
    finally:
        cur.close()


def build_evidence_ref(
    con: duckdb.DuckDBPyConnection,
    *,
    tool_name: str,
    query_params: dict[str, Any],
    contract_version_id: str,
    fiscal_month: str,
    k_min: int,
    audit_receipt_id: str | None = None,
    _meta: _SilverDbMeta | None = None,
) -> EvidenceRef:
    """Compute a deterministic, VIEW/TABLE-invariant `view_hash` and `query_fingerprint`."""
    cached = _meta.anchor_cache.get(fiscal_month) if _meta is not None else None
    if cached is not None:
        view_hash, plan_hashes, anchor_ids = cached
    else:
        anchor_rows = con.execute("""
            SELECT bu_id, anchor_id, plan_sha256, anchor_sha256 FROM (
                SELECT bu_id, anchor_id, plan_sha256, anchor_sha256, fiscal_month FROM silver_ecom.evidence_anchor
                UNION ALL SELECT bu_id, anchor_id, plan_sha256, anchor_sha256, fiscal_month FROM silver_fin.evidence_anchor
            ) WHERE (? = 'all') OR (fiscal_month = ?) ORDER BY bu_id, anchor_id
        """, [fiscal_month, fiscal_month]).fetchall()
        if not anchor_rows:
            anchor_rows = con.execute("""
                SELECT bu_id, anchor_id, plan_sha256, anchor_sha256 FROM (
                    SELECT bu_id, anchor_id, plan_sha256, anchor_sha256 FROM silver_ecom.evidence_anchor
                    UNION ALL SELECT bu_id, anchor_id, plan_sha256, anchor_sha256 FROM silver_fin.evidence_anchor
                ) ORDER BY bu_id, anchor_id
            """).fetchall()
        plan_hashes = {}
        anchor_ids = []
        digest_rows = []
        for bu_id, anchor_id, plan_sha, anchor_sha in anchor_rows:
            bu_s = str(bu_id)
            if bu_s not in plan_hashes and plan_sha:
                plan_hashes[bu_s] = str(plan_sha)
            anchor_ids.append(str(anchor_id))
            digest_rows.append([bu_s, str(anchor_id), str(plan_sha), str(anchor_sha)])
        if digest_rows:
            view_hash = canonical_sha256({"silver_anchors": digest_rows})
        else:
            srows = con.execute("""
                SELECT 'ecom', fiscal_month, channel_id, entry_category, CAST(ROUND(amount_wan, 4) AS VARCHAR), CAST(row_count AS VARCHAR) FROM silver_ecom.ledger_entry
                UNION ALL SELECT 'fin', fiscal_month, channel_id, entry_category, CAST(ROUND(amount_wan, 4) AS VARCHAR), CAST(row_count AS VARCHAR) FROM silver_fin.ledger_entry
                ORDER BY 1, 2, 3, 4
            """).fetchall()
            view_hash = canonical_sha256({"silver_ledger": [list(r) for r in srows]})
        plan_hashes = dict(sorted(plan_hashes.items()))
        anchor_ids = anchor_ids[:24]
        if _meta is not None:
            _meta.anchor_cache[fiscal_month] = (view_hash, plan_hashes, anchor_ids)

    fp = canonical_sha256({"tool": tool_name, "contract_version_id": contract_version_id, "fiscal_month": fiscal_month, "k_min": k_min, "view_hash": view_hash, "params": query_params})
    return EvidenceRef(
        contract_version_id=contract_version_id, view_hash=view_hash, query_fingerprint=fp, k_min=k_min,
        fiscal_month=fiscal_month, source_schemas=["silver_ecom", "silver_fin"],
        plan_hashes=dict(plan_hashes), evidence_anchor_ids=list(anchor_ids), audit_receipt_id=audit_receipt_id,
    )


def _safe_ratio(num: float, den: float, *, scale: float = 1.0, digits: int = 2) -> float:
    return 0.0 if abs(den) <= 1e-12 else round((num / den) * scale, digits)


def _extract_metric(row: dict[str, float], metric: MetricName) -> float:
    if metric == "gmv_roi":
        return _safe_ratio(row["gmv_wan"], row["direct_ad_spend_wan"])
    if metric == "net_roi":
        return _safe_ratio(row["net_recognized_rev_wan"], row["accrued_mktg_wan"])
    if metric == "return_rate_pct":
        return _safe_ratio(abs(row["total_return_t21_wan"]), row["gmv_wan"], scale=100.0)
    if metric in row:
        return round(row[metric], 2)
    raise AnalyticsError("invalid_metric", f"Unsupported metric: {metric!r}", http_status=422)


# ---------------------------------------------------------------------------
# Unified Core Live SQL Aggregations (HAVING >= k_min + Complementary Guard)
# ---------------------------------------------------------------------------


def _pivot_sql(specs: tuple[tuple[str, str], ...]) -> str:
    return ", ".join(f"CAST(SUM(CASE WHEN entry_category = '{c}' THEN amount_wan ELSE 0 END) AS DOUBLE) AS {a}" for c, a in specs)


def _fetch_ch_month_pivots(con: duckdb.DuckDBPyConnection, *, fiscal_month: str, k_min: int, channel_filter: str | None = None) -> tuple[dict[str, int], dict[str, list[dict[str, Any]]]]:
    """Fetch per-month channel totals and k-passing `(fiscal_month, channel_id)` ledger pivots."""
    counts = {
        str(r[0]): int(r[1])
        for r in con.execute(
            "SELECT fiscal_month, COUNT(DISTINCT channel_id) FROM silver_ecom.ledger_entry "
            "WHERE ((? = 'all') OR (fiscal_month = ?)) AND entry_category = 'ECOM_GMV' AND (? IS NULL OR channel_id = ?) GROUP BY fiscal_month ORDER BY fiscal_month",
            [fiscal_month, fiscal_month, channel_filter, channel_filter],
        ).fetchall()
    }
    if not counts:
        raise AnalyticsError("no_data_for_period", f"No compiled Silver ledger records found for fiscal_month={fiscal_month!r}.", http_status=404, details={"fiscal_month": fiscal_month, "channel_filter": channel_filter})

    rows = con.execute(f"""
        WITH e AS (
            SELECT fiscal_month, channel_id, CAST(SUM(CASE WHEN entry_category = 'ECOM_GMV' THEN row_count ELSE 0 END) AS BIGINT) AS sample_count, {_pivot_sql(_ECOM_PIVOT)}
            FROM silver_ecom.ledger_entry WHERE ((? = 'all') OR (fiscal_month = ?)) AND (? IS NULL OR channel_id = ?)
            GROUP BY 1, 2 HAVING SUM(CASE WHEN entry_category = 'ECOM_GMV' THEN row_count ELSE 0 END) >= ?
        ),
        f AS (
            SELECT fiscal_month, channel_id, {_pivot_sql(_FIN_PIVOT)}
            FROM silver_fin.ledger_entry WHERE ((? = 'all') OR (fiscal_month = ?)) AND (? IS NULL OR channel_id = ?) GROUP BY 1, 2
        )
        SELECT e.fiscal_month, e.channel_id, e.sample_count,
               e.gmv_wan, e.platform_coupon_wan, e.pre_ship_cancel_7d_wan, e.valid_order_wan,
               e.post_delivery_return_t8_t21_wan, e.total_return_t21_wan, e.in_transit_deferral_3d_wan,
               COALESCE(f.net_recognized_rev_wan, 0.0), e.direct_ad_spend_wan, COALESCE(f.kol_accrual_wan, 0.0),
               COALESCE(f.accrued_mktg_wan, 0.0), COALESCE(f.cogs_platform_reverse_wan, 0.0),
               COALESCE(f.pre_mktg_gross_margin_wan, 0.0), COALESCE(f.cm2_margin_wan, 0.0)
        FROM e LEFT JOIN f ON e.fiscal_month = f.fiscal_month AND e.channel_id = f.channel_id
        ORDER BY e.fiscal_month, e.channel_id
    """, [fiscal_month, fiscal_month, channel_filter, channel_filter, k_min, fiscal_month, fiscal_month, channel_filter, channel_filter]).fetchall()

    by_mo: dict[str, list[dict[str, Any]]] = {m: [] for m in counts}
    for r in rows:
        fm, ch = str(r[0]), str(r[1])
        en, zh = _CHANNEL_LABELS.get(ch, (ch, ch))
        item: dict[str, Any] = {"fiscal_month": fm, "channel_id": ch, "channel_name": en, "channel_name_zh": zh, "sample_count": int(r[2])}
        for idx, k in enumerate(_PIVOT_KEYS, start=3):
            item[k] = round(float(r[idx]), 2)
        by_mo.setdefault(fm, []).append(item)
    return counts, by_mo


def _query_channel_aggregates(con: duckdb.DuckDBPyConnection, *, fiscal_month: str, k_min: int, channel_filter: str | None = None) -> tuple[list[dict[str, Any]], int]:
    counts, by_mo = _fetch_ch_month_pivots(con, fiscal_month=fiscal_month, k_min=k_min, channel_filter=channel_filter)
    return apply_k_guard(by_mo.get(fiscal_month, []), total_buckets=counts[fiscal_month], k_min=k_min, count_getter=lambda x: int(x["sample_count"]), key_getter=lambda x: str(x["channel_id"]))


def _query_month_aggregates(con: duckdb.DuckDBPyConnection, *, fiscal_month: str, k_min: int, channel_filter: str | None = None) -> tuple[list[dict[str, Any]], int]:
    counts, by_mo = _fetch_ch_month_pivots(con, fiscal_month=fiscal_month, k_min=k_min, channel_filter=channel_filter)
    monthly: list[dict[str, Any]] = []
    for fm, total_ch in counts.items():
        surviving, _ = apply_k_guard(by_mo.get(fm, []), total_buckets=total_ch, k_min=k_min, count_getter=lambda x: int(x["sample_count"]), key_getter=lambda x: str(x["channel_id"]))
        if surviving:
            monthly.append({"fiscal_month": fm, "sample_count": sum(int(x["sample_count"]) for x in surviving), **{k: round(sum(float(x[k]) for x in surviving), 2) for k in _PIVOT_KEYS}})
    return apply_k_guard(monthly, total_buckets=len(counts), k_min=k_min, count_getter=lambda x: int(x["sample_count"]), key_getter=lambda x: str(x["fiscal_month"]))


def _vip_base_cte(meta: _SilverDbMeta) -> tuple[str, str]:
    if meta.has_vip_summary:
        return (
            "base_vip AS (SELECT channel_id, vip_tier, sample_count AS cnt, gmv_wan, (gmv_wan - coupon_wan - cancel_7d_wan) AS valid_order_wan, return_t21_wan, order_net_rev_wan FROM silver_ecom.monthly_vip_summary WHERE fiscal_month = ? AND sample_count > 0 AND (? IS NULL OR channel_id = ?)),",
            "直接读取预聚合 silver_ecom.monthly_vip_summary 物理 vip_tier 汇总表并强制执行 SQL HAVING >= k_min 与互补压制。",
        )
    vip_expr = "vip_tier" if meta.has_native_vip else _VIP_TIER_FALLBACK_SQL
    note = "直接读取 silver_ecom.event_fact 物理 vip_tier 字段并强制执行 SQL HAVING COUNT(*) >= k_min 与互补压制。" if meta.has_native_vip else "基于青岚 V1–V6 会员分级规则实时归桶并按财务总账校准，强制执行 SQL HAVING COUNT(*) >= k_min 与互补压制。"
    return (
        f"tagged_orders AS (SELECT channel_id, {vip_expr} AS vip_tier, CAST(gross_amount_cny AS DOUBLE) / 10000.0 AS gmv_wan, CAST(coupon_amount_cny AS DOUBLE) / 10000.0 AS coupon_wan, CASE WHEN canonical_status = 'CANCELLED_PRE_SHIP' THEN CAST(gross_amount_cny AS DOUBLE) / 10000.0 ELSE 0.0 END AS cancel_7d_wan, CASE WHEN canonical_status IN ('CANCELLED_PRE_SHIP', 'CANCELLED_POST_SHIP') THEN CAST(gross_amount_cny AS DOUBLE) / 10000.0 ELSE 0.0 END AS return_t21_wan, CASE WHEN canonical_status = 'PAID_COMPLETED' AND NOT is_in_transit_cutoff THEN CAST(net_amount_cny AS DOUBLE) / 10000.0 ELSE 0.0 END AS order_net_rev_wan FROM silver_ecom.event_fact WHERE event_type = 'ORDER' AND fiscal_month = ? AND (? IS NULL OR channel_id = ?)), base_vip AS (SELECT channel_id, vip_tier, COUNT(*) AS cnt, SUM(gmv_wan) AS gmv_wan, SUM(gmv_wan - coupon_wan - cancel_7d_wan) AS valid_order_wan, SUM(return_t21_wan) AS return_t21_wan, SUM(order_net_rev_wan) AS order_net_rev_wan FROM tagged_orders GROUP BY 1, 2),",
        note,
    )


def _query_vip_tier_aggregates(con: duckdb.DuckDBPyConnection, *, fiscal_month: str, k_min: int, meta: _SilverDbMeta, channel_filter: str | None = None, vip_tier_filter: str | None = None) -> tuple[list[dict[str, Any]], int, str]:
    base_cte, note = _vip_base_cte(meta)
    total_row = con.execute(
        f"WITH {base_cte[:-1]} SELECT COUNT(DISTINCT vip_tier) FROM base_vip WHERE (? IS NULL OR vip_tier = ?)",
        [fiscal_month, channel_filter, channel_filter, vip_tier_filter, vip_tier_filter],
    ).fetchone()
    total_buckets = int(total_row[0]) if total_row else 0
    if total_buckets == 0:
        raise AnalyticsError("no_data_for_period", f"No compiled Silver order events found for fiscal_month={fiscal_month!r}.", http_status=404, details={"fiscal_month": fiscal_month, "channel_filter": channel_filter})

    rows = con.execute(f"""
        WITH {base_cte}
        ct AS (SELECT channel_id, SUM(gmv_wan) AS ch_gmv, SUM(order_net_rev_wan) AS ch_net FROM base_vip GROUP BY 1),
        cf AS (
            SELECT channel_id,
                   CAST(SUM(CASE WHEN entry_category = 'FIN_NET_RECOGNIZED_REVENUE' THEN amount_wan ELSE 0 END) AS DOUBLE) AS fin_net,
                   CAST(SUM(CASE WHEN entry_category = 'FIN_DIRECT_AD_BILLING' THEN amount_wan ELSE 0 END) AS DOUBLE) AS dad,
                   CAST(SUM(CASE WHEN entry_category = 'FIN_KOL_AGENCY_ACCRUALS' THEN amount_wan ELSE 0 END) AS DOUBLE) AS kol,
                   CAST(SUM(CASE WHEN entry_category = 'FIN_TOTAL_ACCRUED_MKTG' THEN amount_wan ELSE 0 END) AS DOUBLE) AS mktg,
                   CAST(SUM(CASE WHEN entry_category = 'PRE_MKTG_GROSS_MARGIN' THEN amount_wan ELSE 0 END) AS DOUBLE) AS pgm
            FROM silver_fin.ledger_entry WHERE fiscal_month = ? AND (? IS NULL OR channel_id = ?) GROUP BY 1
        ),
        tc AS (
            SELECT b.vip_tier, b.cnt, b.gmv_wan, b.valid_order_wan, b.return_t21_wan,
                   CASE WHEN ct.ch_net > 0 THEN (b.order_net_rev_wan / ct.ch_net) * COALESCE(cf.fin_net, 0.0) ELSE 0.0 END AS net_rev,
                   CASE WHEN ct.ch_gmv > 0 THEN (b.gmv_wan / ct.ch_gmv) * COALESCE(cf.dad, 0.0) ELSE 0.0 END AS direct_ad,
                   CASE WHEN ct.ch_gmv > 0 THEN (b.gmv_wan / ct.ch_gmv) * COALESCE(cf.kol, 0.0) ELSE 0.0 END AS kol_acc,
                   CASE WHEN ct.ch_gmv > 0 THEN (b.gmv_wan / ct.ch_gmv) * COALESCE(cf.mktg, 0.0) ELSE 0.0 END AS accrued_mktg,
                   CASE WHEN ct.ch_net > 0 THEN (b.order_net_rev_wan / ct.ch_net) * COALESCE(cf.pgm, 0.0) ELSE 0.0 END AS pre_gm
            FROM base_vip b JOIN ct ON b.channel_id = ct.channel_id LEFT JOIN cf ON b.channel_id = cf.channel_id
            WHERE (? IS NULL OR b.vip_tier = ?)
        )
        SELECT vip_tier, CAST(SUM(cnt) AS BIGINT), SUM(gmv_wan), SUM(valid_order_wan), SUM(net_rev), -SUM(return_t21_wan),
               SUM(direct_ad), SUM(kol_acc), SUM(accrued_mktg), SUM(pre_gm), SUM(pre_gm) - SUM(accrued_mktg)
        FROM tc GROUP BY 1 HAVING SUM(cnt) >= ? ORDER BY 1
    """, [fiscal_month, channel_filter, channel_filter, fiscal_month, channel_filter, channel_filter, vip_tier_filter, vip_tier_filter, k_min]).fetchall()

    parsed = [
        {
            "vip_tier": str(r[0]), "label_zh": _VIP_LABELS.get(str(r[0]), (str(r[0]), str(r[0]), None))[1],
            "protection_tag": _VIP_LABELS.get(str(r[0]), (str(r[0]), str(r[0]), None))[2], "sample_count": int(r[1]),
            "gmv_wan": round(float(r[2]), 2), "valid_order_wan": round(float(r[3]), 2), "net_recognized_rev_wan": round(float(r[4]), 2),
            "total_return_t21_wan": round(float(r[5]), 2), "direct_ad_spend_wan": round(float(r[6]), 2), "kol_accrual_wan": round(float(r[7]), 2),
            "accrued_mktg_wan": round(float(r[8]), 2), "pre_mktg_gross_margin_wan": round(float(r[9]), 2), "cm2_margin_wan": round(float(r[10]), 2),
        }
        for r in rows
    ]
    guarded, suppressed = apply_k_guard(parsed, total_buckets=total_buckets, k_min=k_min, count_getter=lambda x: int(x["sample_count"]), key_getter=lambda x: str(x["vip_tier"]))
    return guarded, suppressed, note


def _compute_v6_t30_exemption_impact(con: duckdb.DuckDBPyConnection, *, fiscal_month: str, k_min: int, meta: _SilverDbMeta) -> V6ExemptionImpact:
    """Compute k-guarded V6 T+30 exemption reserve disclosure (suppresses exact V6 values if count < k_min)."""
    if meta.has_vip_summary:
        v6_row = con.execute("SELECT CAST(SUM(sample_count) AS BIGINT), COALESCE(SUM(gmv_wan), 0.0) FROM silver_ecom.monthly_vip_summary WHERE fiscal_month = ? AND vip_tier = 'V6' HAVING SUM(sample_count) >= ?", [fiscal_month, k_min]).fetchone()
    else:
        vip_expr = "vip_tier" if meta.has_native_vip else _VIP_TIER_FALLBACK_SQL
        v6_row = con.execute(f"WITH t AS (SELECT {vip_expr} AS vt, CAST(gross_amount_cny AS DOUBLE) / 10000.0 AS g FROM silver_ecom.event_fact WHERE event_type = 'ORDER' AND fiscal_month = ?) SELECT COUNT(*), COALESCE(SUM(g), 0.0) FROM t WHERE vt = 'V6' HAVING COUNT(*) >= ?", [fiscal_month, k_min]).fetchone()

    if v6_row is None:
        return V6ExemptionImpact(
            v6_gmv_wan=0.0, v6_sample_count=0, observed_late_clawback_t22_t28_wan=0.0,
            historical_late_clawback_rate_pct=0.0, estimated_v6_t30_exemption_reserve_wan=0.0,
            accounting_treatment_zh=f"V6 样本量低于 k-匿名底线（k>={k_min}），已按隐私护栏压制 V6 样本数、GMV 与 T+30 备付敞口明细。",
            suppressed=True,
        )

    v6_cnt, v6_gmv = int(v6_row[0]), round(float(v6_row[1]), 2)
    if meta.has_vip_summary:
        lr = con.execute(
            "SELECT COALESCE(SUM(CASE WHEN fiscal_month = ? THEN late_clawback_t22_t28_wan ELSE 0.0 END), 0.0), "
            "COALESCE(SUM(CASE WHEN fiscal_month < ? THEN late_clawback_t22_t28_wan ELSE 0.0 END), 0.0), "
            "COALESCE(SUM(CASE WHEN fiscal_month < ? THEN gmv_wan ELSE 0.0 END), 0.0) FROM silver_ecom.monthly_vip_summary WHERE fiscal_month <= ?",
            [fiscal_month, fiscal_month, fiscal_month, fiscal_month],
        ).fetchone()
        obs_late, hist_late, hist_gmv = round(float(lr[0]), 2), float(lr[1]), float(lr[2])
    else:
        obs_late = round(float(con.execute("SELECT COALESCE(SUM(CAST(gross_amount_cny AS DOUBLE)) / 10000.0, 0.0) FROM silver_ecom.event_fact WHERE event_type = 'RETURN' AND fiscal_month = ? AND refund_lag_days BETWEEN 22 AND 30", [fiscal_month]).fetchone()[0]), 2)
        hr = con.execute(
            "SELECT (SELECT COALESCE(SUM(CAST(gross_amount_cny AS DOUBLE)) / 10000.0, 0.0) FROM silver_ecom.event_fact WHERE event_type = 'RETURN' AND fiscal_month < ? AND refund_lag_days BETWEEN 22 AND 30), "
            "(SELECT COALESCE(SUM(CAST(amount_wan AS DOUBLE)), 0.0) FROM silver_ecom.ledger_entry WHERE fiscal_month < ? AND entry_category = 'ECOM_GMV')",
            [fiscal_month, fiscal_month],
        ).fetchone()
        hist_late, hist_gmv = float(hr[0]), float(hr[1])

    hist_rate = _safe_ratio(hist_late, hist_gmv, scale=100.0, digits=2)
    est_reserve = round(v6_gmv * (hist_rate / 100.0), 2)
    return V6ExemptionImpact(
        v6_gmv_wan=v6_gmv, v6_sample_count=v6_cnt, observed_late_clawback_t22_t28_wan=obs_late,
        historical_late_clawback_rate_pct=hist_rate, estimated_v6_t30_exemption_reserve_wan=est_reserve,
        accounting_treatment_zh=f"V6 黑金装备官享有 T+30 退货豁免权益；主收入桥严格按双边 T+21 确收口径对账至财务总账，同时依据历史 T+22..T+28 延迟退货率（{hist_rate:.2f}%）单列 V6 T+30 豁免备付敞口 ¥{est_reserve:.2f}万（不重复扣减主桥净确收）。",
        suppressed=False,
    )


# ---------------------------------------------------------------------------
# Public DA Tools 1..4
# ---------------------------------------------------------------------------


def da_query_contract_metric(
    analytics_db_path: Path | str | Any, metric: str, group_by: str = "channel_id", fiscal_month: str = "2026-10",
    k_min: int = 10, contract_version_id: str = "baseline", *, channel_filter: str | None = None,
    vip_tier_filter: str | None = None, audit_receipt_id: str | None = None, workspace_id: str | None = None,
) -> ContractMetricResult:
    if metric not in ALLOWED_METRICS:
        raise AnalyticsError("invalid_metric", f"Disallowed metric {metric!r}; allowlist is {sorted(ALLOWED_METRICS)}.", http_status=422)
    if group_by not in ALLOWED_GROUP_BY:
        raise AnalyticsError("invalid_dimension", f"Disallowed group_by dimension {group_by!r}; allowlist is {sorted(ALLOWED_GROUP_BY)}.", http_status=422)
    k_val, fm = validate_k_min(k_min), validate_fiscal_month(fiscal_month, allow_all=(group_by == "fiscal_month"))
    ch_filter, vip_filter = validate_channel_filter(channel_filter), validate_vip_tier_filter(vip_tier_filter)
    metric_typed: MetricName = metric  # type: ignore[assignment]
    group_typed: GroupByDimension = group_by  # type: ignore[assignment]
    metric_label_zh, unit = _METRIC_META[metric]

    with borrow_readonly_analytics_db(analytics_db_path, workspace_id=workspace_id) as (con, meta):
        if group_typed == "channel_id":
            raw_rows, suppressed = _query_channel_aggregates(con, fiscal_month=fm, k_min=k_val, channel_filter=ch_filter)
            key_fn = lambda r: (r["channel_id"], r["channel_name_zh"])
        elif group_typed == "fiscal_month":
            raw_rows, suppressed = _query_month_aggregates(con, fiscal_month=fm, k_min=k_val, channel_filter=ch_filter)
            key_fn = lambda r: (r["fiscal_month"], r["fiscal_month"])
        elif group_typed == "vip_tier":
            raw_rows, suppressed, _ = _query_vip_tier_aggregates(con, fiscal_month=fm, k_min=k_val, meta=meta, channel_filter=ch_filter, vip_tier_filter=vip_filter)
            key_fn = lambda r: (r["vip_tier"], r["label_zh"])
        else:
            if vip_filter is not None:
                raw_rows, suppressed, _ = _query_vip_tier_aggregates(con, fiscal_month=fm, k_min=k_val, meta=meta, channel_filter=ch_filter, vip_tier_filter=vip_filter)
                key_fn = lambda _r: (f"ALL_{vip_filter}", f"全渠道汇总（{vip_filter}）")
            else:
                ch_surv, suppressed = _query_channel_aggregates(con, fiscal_month=fm, k_min=k_val, channel_filter=ch_filter)
                raw_rows = [{"sample_count": sum(int(r["sample_count"]) for r in ch_surv), **{k: round(sum(float(r[k]) for r in ch_surv), 2) for k in _METRIC_SUM_KEYS}}] if ch_surv else []
                key_fn = lambda _r: ("ALL", "全渠道汇总")

        total_samples = sum(int(r["sample_count"]) for r in raw_rows)
        portfolio_val = _extract_metric({k: sum(r[k] for r in raw_rows) for k in _METRIC_SUM_KEYS}, metric_typed) if raw_rows else None
        additive = unit == "CNY_WAN"
        sum_vals = sum(_extract_metric(r, metric_typed) for r in raw_rows) if additive else 0.0
        bucket_rows = [
            MetricBucketRow(
                bucket_key=key_fn(r)[0], bucket_label_zh=key_fn(r)[1], metric_name=metric_typed,
                value=(val := _extract_metric(r, metric_typed)), unit=unit, sample_count=int(r["sample_count"]),
                share_pct=round((val / sum_vals) * 100.0, 2) if (additive and abs(sum_vals) > 1e-9 and metric_typed != "cm2_margin_wan") else None,
            )
            for r in raw_rows
        ]
        evidence = build_evidence_ref(
            con, tool_name="da_query_contract_metric",
            query_params={"metric": metric_typed, "group_by": group_typed, "fiscal_month": fm, "channel_filter": ch_filter, "vip_tier_filter": vip_filter},
            contract_version_id=contract_version_id, fiscal_month=fm, k_min=k_val, audit_receipt_id=audit_receipt_id, _meta=meta,
        )

    return ContractMetricResult(
        metric=metric_typed, metric_label_zh=metric_label_zh, unit=unit, group_by=group_typed, fiscal_month=fm,
        k_min=k_val, portfolio_value=portfolio_val, total_sample_count=total_samples, rows=bucket_rows,
        suppressed_bucket_count=suppressed, all_suppressed=(len(raw_rows) == 0 and suppressed > 0), evidence_ref=evidence,
    )


def da_variance_waterfall(
    analytics_db_path: Path | str | Any, bridge_type: str = "all", fiscal_month: str = "2026-10",
    k_min: int = 10, contract_version_id: str = "baseline", *, audit_receipt_id: str | None = None, workspace_id: str | None = None,
) -> VarianceWaterfallResult:
    if bridge_type not in ALLOWED_BRIDGE_TYPES:
        raise AnalyticsError("invalid_bridge_type", f"Disallowed bridge_type {bridge_type!r}; allowlist is {sorted(ALLOWED_BRIDGE_TYPES)}.", http_status=422)
    bridge_typed: BridgeType = bridge_type  # type: ignore[assignment]
    k_val, fm = validate_k_min(k_min), validate_fiscal_month(fiscal_month, allow_all=False)

    with borrow_readonly_analytics_db(analytics_db_path, workspace_id=workspace_id) as (con, meta):
        ch_rows, suppressed = _query_channel_aggregates(con, fiscal_month=fm, k_min=k_val)
        v6_impact = _compute_v6_t30_exemption_impact(con, fiscal_month=fm, k_min=k_val, meta=meta)
        enriched = [
            {**r, "gmv_roi": _safe_ratio(r["gmv_wan"], r["direct_ad_spend_wan"]), "net_roi": _safe_ratio(r["net_recognized_rev_wan"], r["accrued_mktg_wan"]), "return_rate_pct": _safe_ratio(abs(r["total_return_t21_wan"]), r["gmv_wan"], scale=100.0)}
            for r in ch_rows
        ]
        e_ord = [x["channel_id"] for x in sorted(enriched, key=lambda x: (-x["gmv_roi"], x["channel_id"]))]
        f_ord = [x["channel_id"] for x in sorted(enriched, key=lambda x: (-x["net_roi"], x["channel_id"]))]
        breakdown = [
            ChannelWaterfallRow(**{k: v for k, v in item.items() if k != "fiscal_month"}, ecom_rank=(er := e_ord.index(item["channel_id"]) + 1), fin_rank=(fr := f_ord.index(item["channel_id"]) + 1), rank_shift=er - fr)
            for item in enriched
        ]
        all_sup = len(breakdown) == 0 and suppressed > 0
        tot = lambda a: round(sum(getattr(c, a) for c in breakdown), 2)
        tot_gmv, tot_coupon, tot_c7, tot_valid = tot("gmv_wan"), tot("platform_coupon_wan"), tot("pre_ship_cancel_7d_wan"), tot("valid_order_wan")
        tot_pret, tot_tr, tot_nrev = tot("post_delivery_return_t8_t21_wan"), tot("in_transit_deferral_3d_wan"), tot("net_recognized_rev_wan")
        tot_dad, tot_kol, tot_mktg, tot_cogs, tot_pgm, tot_cm2 = tot("direct_ad_spend_wan"), tot("kol_accrual_wan"), tot("accrued_mktg_wan"), tot("cogs_platform_reverse_wan"), tot("pre_mktg_gross_margin_wan"), tot("cm2_margin_wan")
        e_roi, f_roi = _safe_ratio(tot_gmv, tot_dad), _safe_ratio(tot_nrev, tot_mktg)
        roi_gap = round(f_roi - e_roi, 2)

        v6_note = "V6 样本量低于 k-匿名底线已压制备付敞口" if v6_impact.suppressed else f"全口径 T+21 退货含发货前与签收后；另披露 V6 T+30 豁免备付敞口 ¥{v6_impact.estimated_v6_t30_exemption_reserve_wan:.2f}万"
        rev_steps = [
            WaterfallStep(step_id=sid, label_zh=lbl, step_kind=knd, delta_wan=d, cumulative_wan=cum, share_of_start_pct=100.0 if knd == "start" else _safe_ratio(d, tot_gmv, scale=100.0), note_zh=nt)
            for sid, lbl, knd, d, cum, nt in (
                ("ecom_gmv", "电商支付 GMV（去重 + UTC+8 校准）", "start", tot_gmv, tot_gmv, "Zone 1 清洗后口径，剔除压测脏单与软删除残留"),
                ("platform_coupon", "平台及商家补贴优惠券冲减", "deduction", tot_coupon, round(tot_gmv + tot_coupon, 2), "ASC 606 净额法冲减平台补贴"),
                ("pre_ship_cancel_7d", "发货前 7 天取消与秒退", "deduction", tot_c7, tot_valid, "电商有效成交已扣除的发货前取消"),
                ("ecom_valid_sales", "电商有效成交（Valid Orders）", "subtotal", tot_valid, tot_valid, "电商口径中期小计，尚未计提签收后跨期退货"),
                ("post_delivery_return_t8_t21", "签收后 T+8..T+21 跨期退货冲回", "deduction", tot_pret, round(tot_valid + tot_pret, 2), v6_note),
                ("in_transit_deferral_3d", "月末 3 天在途发货递延（UTC+8 截止）", "deduction", tot_tr, tot_nrev, "按北京时间签收确认跨月在途订单递延至次月"),
                ("fin_net_recognized_revenue", "财务 ASC 606 净确收（Net Recognized Revenue）", "end", tot_nrev, tot_nrev, "与财务总账 100% 一致的跨部门统一净收入基准"),
            )
        ] if (bridge_typed in ("all", "revenue") and not all_sup) else []
        mktg_steps = [
            WaterfallStep(step_id=sid, label_zh=lbl, step_kind=knd, delta_wan=d, cumulative_wan=cum, share_of_start_pct=100.0 if knd == "start" else _safe_ratio(d, tot_dad, scale=100.0), note_zh=nt)
            for sid, lbl, knd, d, cum, nt in (
                ("ecom_direct_ad_spend", "电商广告后台直投消耗", "start", tot_dad, tot_dad, f"对应电商表观 GMV ROI = {e_roi:.2f}x"),
                ("fin_kol_agency_accruals", "财务权责补计（达人固定坑位费与代理服务费）", "addition", tot_kol, tot_mktg, "集中发生于直播与种草渠道的离线达人坑位费摊销与返点冲回净额"),
                ("fin_total_accrued_mktg", "财务全口径权责营销费", "end", tot_mktg, tot_mktg, f"对应财务真实 Net ROI = {f_roi:.2f}x（ROI 幻觉差 {roi_gap:+.2f}x）"),
            )
        ] if (bridge_typed in ("all", "marketing") and not all_sup) else []
        evidence = build_evidence_ref(con, tool_name="da_variance_waterfall", query_params={"bridge_type": bridge_typed, "fiscal_month": fm}, contract_version_id=contract_version_id, fiscal_month=fm, k_min=k_val, audit_receipt_id=audit_receipt_id, _meta=meta)

    return VarianceWaterfallResult(
        bridge_type=bridge_typed, fiscal_month=fm, k_min=k_val, revenue_waterfall=rev_steps, marketing_waterfall=mktg_steps,
        ecom_gmv_wan=tot_gmv, ecom_valid_order_wan=tot_valid, fin_net_recognized_rev_wan=tot_nrev,
        ecom_direct_ad_spend_wan=tot_dad, fin_kol_accrual_wan=tot_kol, fin_accrued_mktg_wan=tot_mktg,
        ecom_gmv_roi=e_roi, fin_net_roi=f_roi, roi_illusion_gap=roi_gap, cogs_platform_reverse_wan=tot_cogs,
        pre_mktg_gross_margin_wan=tot_pgm, cm2_margin_wan=tot_cm2, v6_t30_exemption_impact=v6_impact,
        channel_breakdown=breakdown, ranking_inversion_detected=(len(breakdown) >= 2 and any(r.ecom_rank != r.fin_rank for r in breakdown)),
        suppressed_bucket_count=suppressed, all_suppressed=all_sup, evidence_ref=evidence,
    )


def da_cohort_breakdown(
    analytics_db_path: Path | str | Any, dimension: str = "channel_id", fiscal_month: str = "2026-10",
    k_min: int = 10, contract_version_id: str = "baseline", *, channel_filter: str | None = None,
    audit_receipt_id: str | None = None, workspace_id: str | None = None,
    _con: duckdb.DuckDBPyConnection | None = None, _meta: _SilverDbMeta | None = None,
) -> CohortBreakdownResult:
    if dimension not in ALLOWED_COHORT_DIMENSIONS:
        raise AnalyticsError("invalid_dimension", f"Disallowed cohort dimension {dimension!r}; allowlist is {sorted(ALLOWED_COHORT_DIMENSIONS)}.", http_status=422)
    dim_typed: CohortDimension = dimension  # type: ignore[assignment]
    k_val, fm, ch_filter = validate_k_min(k_min), validate_fiscal_month(fiscal_month, allow_all=(dim_typed == "fiscal_month")), validate_channel_filter(channel_filter)

    with borrow_readonly_analytics_db(analytics_db_path, workspace_id=workspace_id, _con=_con, _meta=_meta) as (con, meta):
        note = "所有指标均实时聚合自已编译的只读 DuckDB Silver 表/视图，并强制执行 SQL HAVING COUNT(*) >= k_min 与互补压制。"
        if dim_typed == "channel_id":
            raw_rows, suppressed = _query_channel_aggregates(con, fiscal_month=fm, k_min=k_val, channel_filter=ch_filter)
            items = [(r["channel_id"], r["channel_name_zh"], "PROTECT_PRIVATE_DOMAIN" if r["channel_id"] == "CH4" else ("NEGATIVE_CM2_HIGH_RETURN" if r["cm2_margin_wan"] < 0 else None), r) for r in raw_rows]
        elif dim_typed == "vip_tier":
            raw_rows, suppressed, note = _query_vip_tier_aggregates(con, fiscal_month=fm, k_min=k_val, meta=meta, channel_filter=ch_filter)
            items = [(r["vip_tier"], r["label_zh"], r["protection_tag"], r) for r in raw_rows]
        else:
            raw_rows, suppressed = _query_month_aggregates(con, fiscal_month=fm, k_min=k_val, channel_filter=ch_filter)
            items = [(r["fiscal_month"], r["fiscal_month"], "DRIFT_MONITOR_MONTH" if r["fiscal_month"] == "2026-11" else None, r) for r in raw_rows]

        tot_net = sum(r["net_recognized_rev_wan"] for _, _, _, r in items)
        cohorts = [
            CohortBreakdownRow(
                cohort_key=ck, cohort_label_zh=cl, sample_count=int(r["sample_count"]), gmv_wan=r["gmv_wan"],
                valid_order_wan=r["valid_order_wan"], net_recognized_rev_wan=r["net_recognized_rev_wan"],
                direct_ad_spend_wan=r["direct_ad_spend_wan"], accrued_mktg_wan=r["accrued_mktg_wan"],
                pre_mktg_gross_margin_wan=r["pre_mktg_gross_margin_wan"], cm2_margin_wan=r["cm2_margin_wan"],
                return_rate_pct=_safe_ratio(abs(r["total_return_t21_wan"]), r["gmv_wan"], scale=100.0),
                gmv_roi=_safe_ratio(r["gmv_wan"], r["direct_ad_spend_wan"]), net_roi=_safe_ratio(r["net_recognized_rev_wan"], r["accrued_mktg_wan"]),
                revenue_share_pct=_safe_ratio(r["net_recognized_rev_wan"], tot_net, scale=100.0), protection_tag=pt,
            )
            for ck, cl, pt, r in items
        ]
        evidence = build_evidence_ref(con, tool_name="da_cohort_breakdown", query_params={"dimension": dim_typed, "fiscal_month": fm, "channel_filter": ch_filter}, contract_version_id=contract_version_id, fiscal_month=fm, k_min=k_val, audit_receipt_id=audit_receipt_id, _meta=meta)

    return CohortBreakdownResult(
        dimension=dim_typed, fiscal_month=fm, channel_filter=ch_filter, k_min=k_val, cohorts=cohorts,
        total_sample_count=sum(c.sample_count for c in cohorts), suppressed_bucket_count=suppressed,
        all_suppressed=(len(cohorts) == 0 and suppressed > 0), derivation_note_zh=note, evidence_ref=evidence,
    )


def _resolve_sku_cost_path(db_or_store: Any, workspace_id: str | None, raw_sku_csv_path: Path | str | None) -> Path:
    if raw_sku_csv_path is not None:
        p = Path(raw_sku_csv_path).resolve()
    elif hasattr(db_or_store, "get_workspace") and workspace_id:
        ds = getattr(db_or_store.get_workspace(workspace_id), "dataset_dir", None)
        if not ds:
            raise AnalyticsError("sku_cost_source_missing", "Workspace dataset_dir is not seeded for SKU drilldown.", http_status=404)
        cand = Path(ds) / "ecom_sku_supplier_cost.parquet"
        p = (cand if cand.is_file() else Path(ds) / "ecom_sku_supplier_cost.csv").resolve()
    else:
        raise AnalyticsError("sku_cost_source_missing", "raw_sku_csv_path is required when store/workspace dataset_dir is unavailable.", http_status=400)
    if not p.is_file() or p.suffix.lower() not in (".parquet", ".csv"):
        raise AnalyticsError("sku_cost_source_missing", f"SKU cost file not found or unsupported format: {p.name!r}.", http_status=404)
    return p


def da_sku_cost_quantile_drilldown(
    duckdb_path_or_store: Path | str | Any,
    workspace_id: str | None = None,
    *,
    fiscal_month: str = "2026-10",
    top_n: int = 15,
    buckets: int = 5,
    k_min: int = 10,
    raw_sku_csv_path: Path | str | None = None,
    contract_version_id: str = "baseline",
    audit_receipt_id: str | None = None,
) -> SkuQuantileDrilldownResult:
    """Read-only Top-N high-return SKU quantile-band drilldown (ZERO raw SKU IDs or supplier unit costs)."""
    k_val, fm = validate_k_min(k_min), validate_fiscal_month(fiscal_month, allow_all=False)
    if isinstance(top_n, bool) or not isinstance(top_n, int) or not (1 <= top_n <= 100):
        raise AnalyticsError("invalid_top_n", f"top_n must be an integer in [1, 100]; got {top_n!r}.", http_status=422)
    if isinstance(buckets, bool) or not isinstance(buckets, int) or not (1 <= buckets <= 5):
        raise AnalyticsError("invalid_buckets", f"buckets must be an integer in [1, 5]; got {buckets!r}.", http_status=422)

    sku_path = _resolve_sku_cost_path(duckdb_path_or_store, workspace_id, raw_sku_csv_path)
    sku_lit = "'" + str(sku_path).replace("'", "''") + "'"
    sku_read = f"read_parquet({sku_lit})" if sku_path.suffix.lower() == ".parquet" else f"read_csv_auto({sku_lit}, header=true)"
    h = hashlib.sha256()
    with sku_path.open("rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    sku_sha = h.hexdigest()

    with borrow_readonly_analytics_db(duckdb_path_or_store, workspace_id=workspace_id) as (con, meta):
        sku_cols = {str(r[0]) for r in con.execute(f"DESCRIBE SELECT * FROM {sku_read}").fetchall()}
        if "supplier_unit_cost_cny" not in sku_cols:
            raise AnalyticsError("invalid_sku_cost_schema", "SKU cost source missing supplier_unit_cost_cny.", http_status=422)
        sku_expr = "'SKU-' || LPAD(SPLIT_PART(sku_supplier_code, '_', 2), 5, '0')" if "sku_supplier_code" in sku_cols else ("UPPER(TRIM(sku_key))" if "sku_key" in sku_cols else ("UPPER(TRIM(sku_id))" if "sku_id" in sku_cols else ""))
        if not sku_expr:
            raise AnalyticsError("invalid_sku_cost_schema", "SKU cost source missing allowlisted SKU key column.", http_status=422)
        fm_where = "WHERE fiscal_month = ?" if "fiscal_month" in sku_cols else ""
        params: list[Any] = [fm] + ([fm] if fm_where else []) + [top_n]

        # Only unnamed numeric aggregates leave DuckDB — zero raw SKU IDs or supplier unit costs!
        top_rows = con.execute(f"""
            WITH o AS (
                SELECT sku_key, CAST(COUNT(*) AS BIGINT) AS cnt,
                       CAST(COUNT(*) FILTER (WHERE canonical_status IN ('CANCELLED_PRE_SHIP', 'CANCELLED_POST_SHIP')) AS BIGINT) AS rcnt,
                       SUM(CAST(gross_amount_cny AS DOUBLE)) AS gmv,
                       SUM(CASE WHEN canonical_status IN ('CANCELLED_PRE_SHIP', 'CANCELLED_POST_SHIP') THEN CAST(gross_amount_cny AS DOUBLE) ELSE 0.0 END) AS ret,
                       SUM(CASE WHEN canonical_status = 'PAID_COMPLETED' AND NOT is_in_transit_cutoff THEN CAST(net_amount_cny AS DOUBLE) ELSE 0.0 END) AS net
                FROM silver_ecom.event_fact WHERE event_type = 'ORDER' AND fiscal_month = ? AND sku_key IS NOT NULL GROUP BY 1
            ),
            c AS (SELECT {sku_expr} AS sku_key, AVG(CAST(supplier_unit_cost_cny AS DOUBLE)) AS ucost FROM {sku_read} {fm_where} GROUP BY 1),
            ranked AS (
                SELECT CASE WHEN o.gmv > 0 THEN (o.ret / o.gmv) * 100.0 ELSE 0.0 END AS rrate, o.cnt, o.net,
                       GREATEST(o.cnt - o.rcnt, 0) * c.ucost AS cogs, o.sku_key
                FROM o JOIN c ON o.sku_key = c.sku_key WHERE o.cnt > 0
                ORDER BY rrate DESC, o.cnt DESC, o.sku_key ASC LIMIT ?
            )
            SELECT rrate, cnt, net, cogs FROM ranked ORDER BY rrate DESC, cnt DESC
        """, params).fetchall()
        if not top_rows:
            raise AnalyticsError("no_data_for_period", f"No matched SKU orders/costs found for fiscal_month={fm!r}.", http_status=404)

        m = len(top_rows)
        n_init = min(buckets, m)
        bands: list[dict[str, Any]] = []
        for idx in range(n_init):
            chunk = top_rows[(idx * m) // n_init : ((idx + 1) * m) // n_init]
            if chunk:
                rets = [float(r[0]) for r in chunk]
                bands.append({"rmin": min(rets), "rmax": max(rets), "cnt": sum(int(r[1]) for r in chunk), "net": sum(float(r[2]) for r in chunk), "cogs": sum(float(r[3]) for r in chunk), "skus": len(chunk)})

        merged = 0
        while len(bands) > 1 and any(b["cnt"] < k_val for b in bands):
            si = min(range(len(bands)), key=lambda i: (bands[i]["cnt"], i))
            ni = 1 if si == 0 else (si - 1 if si == len(bands) - 1 else (si - 1 if bands[si - 1]["cnt"] <= bands[si + 1]["cnt"] else si + 1))
            lo, hi = (si, ni) if si < ni else (ni, si)
            a, b = bands[lo], bands[hi]
            bands[lo] = {"rmin": min(a["rmin"], b["rmin"]), "rmax": max(a["rmax"], b["rmax"]), "cnt": a["cnt"] + b["cnt"], "net": a["net"] + b["net"], "cogs": a["cogs"] + b["cogs"], "skus": a["skus"] + b["skus"]}
            del bands[hi]
            merged += 1

        guarded, suppressed = apply_k_guard(list(enumerate(bands, start=1)), total_buckets=len(bands), k_min=k_val, count_getter=lambda x: int(x[1]["cnt"]), key_getter=lambda x: f"Q{x[0]}")
        emitted = []
        for q, (_, b) in enumerate(guarded, start=1):
            rmin, rmax = round(b["rmin"], 1), round(b["rmax"], 1)
            raw_gm = ((b["net"] - b["cogs"]) / b["net"]) * 100.0 if b["net"] > 1e-9 else 0.0
            masked_gm = round(raw_gm * 2.0) / 2.0
            blo = int((masked_gm // 5) * 5)
            emitted.append(SkuQuantileBand(
                band_id=f"Q{q}", band_label_zh=f"高退货分位桶 Q{q}（Top-{top_n} 脱敏聚合）",
                return_rate_min_pct=rmin, return_rate_max_pct=rmax, return_rate_range_pct=f"{rmin:.1f}%–{rmax:.1f}%",
                masked_gross_margin_ratio_pct=masked_gm, gross_margin_band_zh=f"{blo}%–{blo + 5}%",
                sample_count=int(b["cnt"]), sku_bucket_size=int(b["skus"]),
            ))
        evidence = build_evidence_ref(con, tool_name="da_sku_cost_quantile_drilldown", query_params={"fiscal_month": fm, "top_n": top_n, "buckets": buckets, "sku_source_sha256": sku_sha[:16]}, contract_version_id=contract_version_id, fiscal_month=fm, k_min=k_val, audit_receipt_id=audit_receipt_id, _meta=meta)

    return SkuQuantileDrilldownResult(
        fiscal_month=fm, top_n=top_n, requested_buckets=buckets, emitted_buckets=len(emitted), merged_adjacent_bands=merged,
        k_min=k_val, total_sample_count=sum(b.sample_count for b in emitted), suppressed_bucket_count=suppressed,
        all_suppressed=(len(emitted) == 0 and suppressed > 0), bands=emitted,
        privacy_note_zh=f"已对 Top-{top_n} 高退货 SKU 执行脱敏分位桶聚合（相邻小样本桶自动合并满足 k>={k_val} 且启用互补压制），零暴露任何原始 SKU ID、供应商名称或单件采购底价。",
        evidence_ref=evidence,
    )


# ---------------------------------------------------------------------------
# Shared Read-Only Data Loaders for `ds_sandbox.py`
# ---------------------------------------------------------------------------


def load_channel_live_profiles(
    analytics_db_path: Path | str | Any, *, fiscal_month: str = "2026-10", k_min: int = 10,
    contract_version_id: str = "baseline", tool_name: str = "load_channel_live_profiles",
    extra_params: dict[str, Any] | None = None, audit_receipt_id: str | None = None,
    workspace_id: str | None = None, _con: duckdb.DuckDBPyConnection | None = None, _meta: _SilverDbMeta | None = None,
) -> tuple[list[ChannelLiveProfile], int, V6ExemptionImpact, EvidenceRef]:
    k_val, fm = validate_k_min(k_min), validate_fiscal_month(fiscal_month, allow_all=False)
    with borrow_readonly_analytics_db(analytics_db_path, workspace_id=workspace_id, _con=_con, _meta=_meta) as (con, meta):
        ch_rows, suppressed = _query_channel_aggregates(con, fiscal_month=fm, k_min=k_val)
        v6_impact = _compute_v6_t30_exemption_impact(con, fiscal_month=fm, k_min=k_val, meta=meta)
        if meta.has_vip_summary:
            vrows = con.execute(
                "SELECT channel_id, COALESCE(SUM(CASE WHEN vip_tier IN ('V5', 'V6') THEN order_net_rev_wan ELSE 0.0 END), 0.0), COALESCE(SUM(order_net_rev_wan), 0.0), "
                "CASE WHEN SUM(CASE WHEN vip_tier = 'V6' THEN sample_count ELSE 0 END) >= ? THEN COALESCE(SUM(CASE WHEN vip_tier = 'V6' THEN gmv_wan ELSE 0.0 END), 0.0) ELSE 0.0 END "
                "FROM silver_ecom.monthly_vip_summary WHERE fiscal_month = ? GROUP BY 1 HAVING SUM(sample_count) >= ?",
                [k_val, fm, k_val],
            ).fetchall()
        else:
            ve = "vip_tier" if meta.has_native_vip else _VIP_TIER_FALLBACK_SQL
            vrows = con.execute(
                f"WITH t AS (SELECT channel_id, {ve} AS vt, CAST(gross_amount_cny AS DOUBLE)/10000.0 AS g, CASE WHEN canonical_status='PAID_COMPLETED' AND NOT is_in_transit_cutoff THEN CAST(net_amount_cny AS DOUBLE)/10000.0 ELSE 0.0 END AS n FROM silver_ecom.event_fact WHERE event_type='ORDER' AND fiscal_month=?) "
                "SELECT channel_id, COALESCE(SUM(CASE WHEN vt IN ('V5','V6') THEN n ELSE 0.0 END),0.0), COALESCE(SUM(n),0.0), CASE WHEN COUNT(*) FILTER (WHERE vt='V6') >= ? THEN COALESCE(SUM(CASE WHEN vt='V6' THEN g ELSE 0.0 END),0.0) ELSE 0.0 END FROM t GROUP BY 1 HAVING COUNT(*) >= ?",
                [fm, k_val, k_val],
            ).fetchall()
        vmap = {str(c): (max(0.0, min(1.0, float(v56) / float(tot))) if float(tot) > 1e-12 else 0.0, round(float(v6g), 2)) for c, v56, tot, v6g in vrows}
        profiles = [
            ChannelLiveProfile(
                channel_id=r["channel_id"], channel_name=r["channel_name"], channel_name_zh=r["channel_name_zh"],
                sample_count=r["sample_count"], gmv_wan=r["gmv_wan"], valid_order_wan=r["valid_order_wan"],
                net_recognized_rev_wan=r["net_recognized_rev_wan"], direct_ad_spend_wan=r["direct_ad_spend_wan"],
                kol_accrual_wan=r["kol_accrual_wan"], accrued_mktg_wan=r["accrued_mktg_wan"],
                cogs_platform_reverse_wan=r["cogs_platform_reverse_wan"], pre_mktg_gross_margin_wan=r["pre_mktg_gross_margin_wan"],
                cm2_margin_wan=r["cm2_margin_wan"], return_rate_pct=_safe_ratio(abs(r["total_return_t21_wan"]), r["gmv_wan"], scale=100.0),
                gmv_roi=_safe_ratio(r["gmv_wan"], r["direct_ad_spend_wan"]), net_roi=_safe_ratio(r["net_recognized_rev_wan"], r["accrued_mktg_wan"]),
                v5_v6_net_rev_share=round(vmap.get(r["channel_id"], (0.0, 0.0))[0], 4), v6_gmv_wan=vmap.get(r["channel_id"], (0.0, 0.0))[1],
            )
            for r in ch_rows
        ]
        evidence = build_evidence_ref(con, tool_name=tool_name, query_params={"fiscal_month": fm, **(extra_params or {})}, contract_version_id=contract_version_id, fiscal_month=fm, k_min=k_val, audit_receipt_id=audit_receipt_id, _meta=meta)
    return profiles, suppressed, v6_impact, evidence


def _fetch_daily_channel_tuples(
    con: duckdb.DuckDBPyConnection, meta: _SilverDbMeta, *, fiscal_month: str, lookback_months: int, k_min: int
) -> list[tuple[str, str, str, int, float, float, float, float]]:
    mrows = con.execute("SELECT DISTINCT fiscal_month FROM silver_ecom.ledger_entry WHERE fiscal_month <= ? AND entry_category = 'ECOM_GMV' ORDER BY 1 DESC LIMIT ?", [fiscal_month, lookback_months]).fetchall()
    selected = sorted(str(r[0]) for r in mrows)
    if not selected or fiscal_month not in selected:
        raise AnalyticsError("no_data_for_period", f"No compiled Silver data available for fiscal_month={fiscal_month!r}.", http_status=404)
    min_m = selected[0]

    if meta.has_daily_summary:
        daily_cte = "daily_k AS (SELECT channel_id, fiscal_month, order_date AS event_date, order_count, daily_gmv_wan, raw_net_rev_wan, direct_spend_wan FROM silver_ecom.daily_channel_summary WHERE fiscal_month BETWEEN ? AND ? AND order_count >= ?),"
        d_params: list[Any] = [min_m, fiscal_month, k_min]
    else:
        daily_cte = """
        daily_ad AS (SELECT channel_id, fiscal_month, CAST(event_ts_shanghai AS DATE) AS event_date, SUM(CAST(gross_amount_cny AS DOUBLE)) / 10000.0 AS direct_spend_wan FROM silver_ecom.event_fact WHERE event_type = 'AD_SPEND' AND fiscal_month BETWEEN ? AND ? GROUP BY 1, 2, 3),
        daily_ord AS (SELECT channel_id, fiscal_month, CAST(event_ts_shanghai AS DATE) AS event_date, COUNT(*) AS order_count, SUM(CAST(gross_amount_cny AS DOUBLE)) / 10000.0 AS daily_gmv_wan, SUM(CASE WHEN canonical_status = 'PAID_COMPLETED' AND NOT is_in_transit_cutoff THEN CAST(net_amount_cny AS DOUBLE) ELSE 0.0 END) / 10000.0 AS raw_net_rev_wan FROM silver_ecom.event_fact WHERE event_type = 'ORDER' AND fiscal_month BETWEEN ? AND ? GROUP BY 1, 2, 3 HAVING COUNT(*) >= ?),
        daily_k AS (SELECT o.channel_id, o.fiscal_month, o.event_date, o.order_count, o.daily_gmv_wan, o.raw_net_rev_wan, COALESCE(a.direct_spend_wan, 0.0) AS direct_spend_wan FROM daily_ord o LEFT JOIN daily_ad a ON o.channel_id = a.channel_id AND o.fiscal_month = a.fiscal_month AND o.event_date = a.event_date),
        """
        d_params = [min_m, fiscal_month, min_m, fiscal_month, k_min]

    rows = con.execute(f"""
        WITH {daily_cte}
        ms AS (
            SELECT e.fiscal_month, e.channel_id,
                   CAST(SUM(CASE WHEN e.entry_category = 'DIRECT_AD_SPEND' THEN e.amount_wan ELSE 0 END) AS DOUBLE) AS ecom_dir,
                   COALESCE(f.fin_acc, 0.0) AS fin_acc, COALESCE(f.fin_net, 0.0) AS fin_net
            FROM silver_ecom.ledger_entry e
            LEFT JOIN (
                SELECT fiscal_month, channel_id,
                       CAST(SUM(CASE WHEN entry_category = 'FIN_TOTAL_ACCRUED_MKTG' THEN amount_wan ELSE 0 END) AS DOUBLE) AS fin_acc,
                       CAST(SUM(CASE WHEN entry_category = 'FIN_NET_RECOGNIZED_REVENUE' THEN amount_wan ELSE 0 END) AS DOUBLE) AS fin_net
                FROM silver_fin.ledger_entry WHERE fiscal_month BETWEEN ? AND ? GROUP BY 1, 2
            ) f ON e.fiscal_month = f.fiscal_month AND e.channel_id = f.channel_id
            WHERE e.fiscal_month BETWEEN ? AND ? GROUP BY 1, 2, 4, 5
        ),
        mr AS (SELECT fiscal_month, channel_id, SUM(raw_net_rev_wan) AS sum_raw_net FROM daily_k GROUP BY 1, 2)
        SELECT d.channel_id, CAST(d.event_date AS VARCHAR), d.fiscal_month, CAST(d.order_count AS BIGINT), d.direct_spend_wan,
               CASE WHEN ms.ecom_dir > 0 AND ms.fin_acc > 0 THEN d.direct_spend_wan * (ms.fin_acc / ms.ecom_dir) ELSE d.direct_spend_wan END,
               CASE WHEN mr.sum_raw_net > 0 AND ms.fin_net > 0 THEN d.raw_net_rev_wan * (ms.fin_net / mr.sum_raw_net) ELSE d.raw_net_rev_wan END,
               d.daily_gmv_wan
        FROM daily_k d LEFT JOIN ms ON d.fiscal_month = ms.fiscal_month AND d.channel_id = ms.channel_id
        LEFT JOIN mr ON d.fiscal_month = mr.fiscal_month AND d.channel_id = mr.channel_id
        WHERE d.direct_spend_wan > 0 AND d.raw_net_rev_wan > 0 ORDER BY d.channel_id, d.event_date
    """, d_params + [min_m, fiscal_month, min_m, fiscal_month]).fetchall()
    return [(str(r[0]), str(r[1]), str(r[2]), int(r[3]), float(r[4]), float(r[5]), float(r[6]), float(r[7])) for r in rows]


def load_daily_channel_spend_rev_series(
    analytics_db_path: Path | str | Any, *, fiscal_month: str = "2026-10", lookback_months: int = 12, k_min: int = 10,
    contract_version_id: str = "baseline", audit_receipt_id: str | None = None, workspace_id: str | None = None,
    _con: duckdb.DuckDBPyConnection | None = None, _meta: _SilverDbMeta | None = None,
) -> tuple[dict[str, list[DailyChannelObservation]], EvidenceRef]:
    k_val, fm = validate_k_min(k_min), validate_fiscal_month(fiscal_month, allow_all=False)
    if isinstance(lookback_months, bool) or not isinstance(lookback_months, int) or not (1 <= lookback_months <= 36):
        raise AnalyticsError("invalid_lookback_months", f"lookback_months must be between 1 and 36; got {lookback_months!r}.", http_status=422)
    with borrow_readonly_analytics_db(analytics_db_path, workspace_id=workspace_id, _con=_con, _meta=_meta) as (con, meta):
        raw = _fetch_daily_channel_tuples(con, meta, fiscal_month=fm, lookback_months=lookback_months, k_min=k_val)
        series: dict[str, list[DailyChannelObservation]] = {}
        for ch, dt, m, cnt, ds, acc, net, gmv in raw:
            series.setdefault(ch, []).append(DailyChannelObservation(channel_id=ch, event_date=dt, fiscal_month=m, order_count=cnt, direct_ad_spend_wan=round(ds, 6), accrued_spend_wan=round(acc, 6), daily_net_rev_wan=round(net, 6), daily_gmv_wan=round(gmv, 6)))
        evidence = build_evidence_ref(con, tool_name="ds_fit_channel_elasticity", query_params={"fiscal_month": fm, "lookback_months": lookback_months}, contract_version_id=contract_version_id, fiscal_month=fm, k_min=k_val, audit_receipt_id=audit_receipt_id, _meta=meta)
    return series, evidence


__all__ = [
    "ALLOWED_BRIDGE_TYPES", "ALLOWED_CHANNELS", "ALLOWED_COHORT_DIMENSIONS", "ALLOWED_GROUP_BY", "ALLOWED_METRICS",
    "ALLOWED_VIP_TIERS", "AnalyticsError", "BridgeType", "ChannelLiveProfile", "ChannelWaterfallRow",
    "CohortBreakdownResult", "CohortBreakdownRow", "CohortDimension", "ContractMetricResult", "DailyChannelObservation",
    "EvidenceRef", "GroupByDimension", "MetricBucketRow", "MetricName", "SkuQuantileBand", "SkuQuantileDrilldownResult",
    "V6ExemptionImpact", "VarianceWaterfallResult", "WaterfallStep", "WaterfallStepKind", "apply_k_guard",
    "borrow_readonly_analytics_db", "build_evidence_ref", "da_cohort_breakdown", "da_query_contract_metric",
    "da_sku_cost_quantile_drilldown", "da_variance_waterfall", "invalidate_ro_analytics_pool",
    "load_channel_live_profiles", "load_daily_channel_spend_rev_series", "open_readonly_analytics_db",
    "validate_channel_filter", "validate_fiscal_month", "validate_k_min", "validate_vip_tier_filter",
]
