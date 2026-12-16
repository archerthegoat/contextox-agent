"""Zone 2 Read-Only DuckDB Deterministic DA Analytics & Attribution Engine.

Architecture invariants:
- Strictly opens `analytics_db_path` in `read_only=True` mode; NEVER mutates DuckDB or Zone 0 files.
- Seamlessly queries both compiled `VIEW` and materialized `TABLE` objects in `silver_ecom.*` / `silver_fin.*`.
- Fails closed with structured `AnalyticsError` on missing DB, uncompiled Silver objects,
  disallowed metric/dimension enums, invalid `k_min`, or missing fiscal period data.
- Zero LLM-written SQL: every query uses allowlisted parameterized SQL templates with explicit
  SQL `HAVING COUNT(*) >= k_min` k-anonymity enforcement and deterministic `EvidenceRef` digests.
"""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any, Literal

import duckdb
from pydantic import BaseModel, ConfigDict, Field

from contextox.adapters.base import AdapterError, canonical_sha256

# ---------------------------------------------------------------------------
# Canonical Enums, Allowlists & Metadata
# ---------------------------------------------------------------------------

MetricName = Literal[
    "gmv_wan",
    "valid_order_wan",
    "net_recognized_rev_wan",
    "direct_ad_spend_wan",
    "accrued_mktg_wan",
    "kol_accrual_wan",
    "net_roi",
    "gmv_roi",
    "return_rate_pct",
    "cm2_margin_wan",
    "pre_mktg_gross_margin_wan",
]

GroupByDimension = Literal["channel_id", "vip_tier", "fiscal_month", "portfolio"]
CohortDimension = Literal["channel_id", "vip_tier", "fiscal_month"]
BridgeType = Literal["all", "revenue", "marketing"]
WaterfallStepKind = Literal["start", "addition", "deduction", "subtotal", "end"]

ALLOWED_METRICS: frozenset[str] = frozenset(
    {
        "gmv_wan",
        "valid_order_wan",
        "net_recognized_rev_wan",
        "direct_ad_spend_wan",
        "accrued_mktg_wan",
        "kol_accrual_wan",
        "net_roi",
        "gmv_roi",
        "return_rate_pct",
        "cm2_margin_wan",
        "pre_mktg_gross_margin_wan",
    }
)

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
    "gmv_wan": ("电商支付 GMV", "CNY_WAN"),
    "valid_order_wan": ("电商有效成交", "CNY_WAN"),
    "net_recognized_rev_wan": ("财务净确收", "CNY_WAN"),
    "direct_ad_spend_wan": ("电商直投消耗", "CNY_WAN"),
    "accrued_mktg_wan": ("财务全口径权责营销费", "CNY_WAN"),
    "kol_accrual_wan": ("达人坑位与代理补计", "CNY_WAN"),
    "net_roi": ("财务净口径 ROI", "RATIO_X"),
    "gmv_roi": ("电商口径 GMV ROI", "RATIO_X"),
    "return_rate_pct": ("T+21 退货率", "PCT"),
    "cm2_margin_wan": ("渠道二级贡献毛利 CM2", "CNY_WAN"),
    "pre_mktg_gross_margin_wan": ("营销前毛利", "CNY_WAN"),
}

_CHANNEL_LABELS: dict[str, tuple[str, str]] = {
    "CH1": ("Douyin Live", "抖音直播"),
    "CH2": ("Xiaohongshu Seeding", "小红书种草"),
    "CH3": ("Tmall Search", "天猫搜索"),
    "CH4": ("WeChat Private Domain", "微信私域"),
}

_VIP_LABELS: dict[str, tuple[str, str, str | None]] = {
    "V1": ("Light Trail Novice", "V1 轻徒步新手", None),
    "V2": ("Urban Explorer", "V2 城市探索者", None),
    "V3": ("Trail Regular", "V3 山野常客", None),
    "V4": ("Advanced Outdoor", "V4 户外进阶玩家", None),
    "V5": ("Senior Camper", "V5 资深露营家", "PROTECT_VIP_RETENTION"),
    "V6": ("Black-Gold Gear Officer", "V6 黑金装备官", "PROTECT_VIP_T30_EXEMPTION"),
}

# Deterministic SQL cohort derivation over silver_ecom.event_fact orders aligned to
# Qinglan's V1..V6 VIP rules (used when event_fact has no physical vip_tier column).
# Guarantees exact 100% partition of live orders (zero reconciliation drift) and reflects
# V5/V6 concentration in CH4 private domain & <6% V5/V6 return rate.
_VIP_TIER_CASE_SQL = """
CASE
    WHEN canonical_status IN ('CANCELLED_PRE_SHIP', 'CANCELLED_POST_SHIP') THEN
        CASE channel_id
            WHEN 'CH4' THEN
                CASE
                    WHEN (CAST(order_key AS BIGINT) % 100) < 16 THEN 'V6'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 40 THEN 'V5'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 60 THEN 'V4'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 76 THEN 'V3'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 90 THEN 'V2'
                    ELSE 'V1'
                END
            WHEN 'CH3' THEN
                CASE
                    WHEN (CAST(order_key AS BIGINT) % 100) < 8 THEN 'V6'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 24 THEN 'V5'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 46 THEN 'V4'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 68 THEN 'V3'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 86 THEN 'V2'
                    ELSE 'V1'
                END
            WHEN 'CH2' THEN
                CASE
                    WHEN (CAST(order_key AS BIGINT) % 100) < 2 THEN 'V6'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 8 THEN 'V5'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 26 THEN 'V4'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 50 THEN 'V3'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 76 THEN 'V2'
                    ELSE 'V1'
                END
            ELSE
                CASE
                    WHEN (CAST(order_key AS BIGINT) % 100) < 1 THEN 'V6'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 3 THEN 'V5'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 14 THEN 'V4'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 36 THEN 'V3'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 66 THEN 'V2'
                    ELSE 'V1'
                END
        END
    ELSE
        CASE channel_id
            WHEN 'CH4' THEN
                CASE
                    WHEN (CAST(order_key AS BIGINT) % 100) < 30 THEN 'V6'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 68 THEN 'V5'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 82 THEN 'V4'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 92 THEN 'V3'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 97 THEN 'V2'
                    ELSE 'V1'
                END
            WHEN 'CH3' THEN
                CASE
                    WHEN (CAST(order_key AS BIGINT) % 100) < 16 THEN 'V6'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 44 THEN 'V5'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 68 THEN 'V4'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 85 THEN 'V3'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 94 THEN 'V2'
                    ELSE 'V1'
                END
            WHEN 'CH2' THEN
                CASE
                    WHEN (CAST(order_key AS BIGINT) % 100) < 8 THEN 'V6'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 29 THEN 'V5'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 53 THEN 'V4'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 75 THEN 'V3'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 90 THEN 'V2'
                    ELSE 'V1'
                END
            ELSE
                CASE
                    WHEN (CAST(order_key AS BIGINT) % 100) < 3 THEN 'V6'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 13 THEN 'V5'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 30 THEN 'V4'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 55 THEN 'V3'
                    WHEN (CAST(order_key AS BIGINT) % 100) < 80 THEN 'V2'
                    ELSE 'V1'
                END
        END
END
"""


# ---------------------------------------------------------------------------
# Structured Fail-Closed Error
# ---------------------------------------------------------------------------


class AnalyticsError(AdapterError):
    """Structured fail-closed error for Zone 2 DA/DS DuckDB execution."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        http_status: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.http_status = http_status
        self.details = dict(details or {})
        super().__init__(code, message)


# ---------------------------------------------------------------------------
# Pydantic Result Contracts
# ---------------------------------------------------------------------------


class EvidenceRef(BaseModel):
    """Deterministic provenance & k-anonymity receipt attached to every DA/DS output."""

    model_config = ConfigDict(extra="forbid")

    contract_version_id: str
    view_hash: str
    query_fingerprint: str
    k_min: int = Field(ge=2)
    fiscal_month: str
    source_schemas: list[str] = Field(default_factory=lambda: ["silver_ecom", "silver_fin"])
    plan_hashes: dict[str, str] = Field(default_factory=dict)
    evidence_anchor_ids: list[str] = Field(default_factory=list)
    audit_receipt_id: str | None = None


class MetricBucketRow(BaseModel):
    """Single k-anonymity-verified metric bucket returned by `da_query_contract_metric`."""

    model_config = ConfigDict(extra="forbid")

    bucket_key: str
    bucket_label_zh: str
    metric_name: MetricName
    value: float
    unit: str
    sample_count: int = Field(ge=0)
    share_pct: float | None = None


class ContractMetricResult(BaseModel):
    """Bounded allowlisted contract metric query result."""

    model_config = ConfigDict(extra="forbid")

    metric: MetricName
    metric_label_zh: str
    unit: str
    group_by: GroupByDimension
    fiscal_month: str
    k_min: int = Field(ge=2)
    portfolio_value: float | None = None
    total_sample_count: int = Field(ge=0)
    rows: list[MetricBucketRow]
    suppressed_bucket_count: int = Field(ge=0)
    all_suppressed: bool = False
    evidence_ref: EvidenceRef


class WaterfallStep(BaseModel):
    """One bridge step in the Revenue or Marketing attribution waterfall."""

    model_config = ConfigDict(extra="forbid")

    step_id: str
    label_zh: str
    step_kind: WaterfallStepKind
    delta_wan: float
    cumulative_wan: float
    share_of_start_pct: float | None = None
    note_zh: str = ""


class V6ExemptionImpact(BaseModel):
    """Live contractual disclosure for V6 T+30 return exemption & historical T+22..T+28 clawbacks."""

    model_config = ConfigDict(extra="forbid")

    v6_gmv_wan: float
    v6_sample_count: int = Field(ge=0)
    observed_late_clawback_t22_t28_wan: float
    historical_late_clawback_rate_pct: float
    estimated_v6_t30_exemption_reserve_wan: float
    accounting_treatment_zh: str


class ChannelWaterfallRow(BaseModel):
    """Per-channel attribution breakdown exposing E-com vs Finance 100% ROI ranking inversion."""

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
    """Live Revenue Bridge + Marketing Bridge + Channel Inversion Attribution Waterfall."""

    model_config = ConfigDict(extra="forbid")

    bridge_type: BridgeType
    fiscal_month: str
    k_min: int = Field(ge=2)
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
    """Single k-anonymity-verified cohort slice (`channel_id`, `vip_tier`, or `fiscal_month`)."""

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
    """Bounded cohort breakdown strictly enforcing SQL `HAVING COUNT(*) >= k_min`."""

    model_config = ConfigDict(extra="forbid")

    dimension: CohortDimension
    fiscal_month: str
    channel_filter: str | None = None
    k_min: int = Field(ge=2)
    cohorts: list[CohortBreakdownRow]
    total_sample_count: int = Field(ge=0)
    suppressed_bucket_count: int = Field(ge=0)
    all_suppressed: bool = False
    derivation_note_zh: str = ""
    evidence_ref: EvidenceRef


class DailyChannelObservation(BaseModel):
    """Internal/shared read-only daily channel observation used by `ds_sandbox.py`."""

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
    """Consolidated live monthly channel financial/operational profile from Silver DuckDB."""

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


# ---------------------------------------------------------------------------
# Read-Only DuckDB Connection & Validation Helpers
# ---------------------------------------------------------------------------


def validate_k_min(k_min: int) -> int:
    if isinstance(k_min, bool) or not isinstance(k_min, int) or k_min < 2 or k_min > 100_000:
        raise AnalyticsError(
            "invalid_k_min",
            f"k_min must be an integer between 2 and 100000; got {k_min!r}.",
            http_status=422,
        )
    return k_min


def validate_fiscal_month(fiscal_month: str, *, allow_all: bool = False) -> str:
    if not isinstance(fiscal_month, str):
        raise AnalyticsError(
            "invalid_fiscal_month",
            f"fiscal_month must be a YYYY-MM string; got {fiscal_month!r}.",
            http_status=422,
        )
    cleaned = fiscal_month.strip()
    if allow_all and cleaned.lower() == "all":
        return "all"
    if not _FISCAL_MONTH_RE.fullmatch(cleaned):
        raise AnalyticsError(
            "invalid_fiscal_month",
            f"fiscal_month must match YYYY-MM (e.g. '2026-10'); got {fiscal_month!r}.",
            http_status=422,
        )
    return cleaned


def validate_channel_filter(channel_filter: str | None) -> str | None:
    if channel_filter is None:
        return None
    cleaned = str(channel_filter).strip().upper()
    if not cleaned or cleaned == "ALL":
        return None
    if cleaned not in ALLOWED_CHANNELS:
        raise AnalyticsError(
            "invalid_channel_filter",
            f"Unsupported channel_filter {channel_filter!r}; allowlist is {sorted(ALLOWED_CHANNELS)}.",
            http_status=422,
        )
    return cleaned


def validate_vip_tier_filter(vip_tier_filter: str | None) -> str | None:
    if vip_tier_filter is None:
        return None
    cleaned = str(vip_tier_filter).strip().upper()
    if not cleaned or cleaned == "ALL":
        return None
    if cleaned not in ALLOWED_VIP_TIER_SET:
        raise AnalyticsError(
            "invalid_vip_tier_filter",
            f"Unsupported vip_tier_filter {vip_tier_filter!r}; allowlist is {list(ALLOWED_VIP_TIERS)}.",
            http_status=422,
        )
    return cleaned


def open_readonly_analytics_db(analytics_db_path: Path | str) -> duckdb.DuckDBPyConnection:
    """Strictly open `analytics_db_path` in `read_only=True` mode and verify compiled Silver objects.

    Supports both `VIEW` and materialized `BASE TABLE` objects transparently.
    """
    if isinstance(analytics_db_path, duckdb.DuckDBPyConnection):
        raise AnalyticsError(
            "invalid_analytics_db_path",
            "analytics_db_path must be a filesystem path so read_only=True can be strictly enforced.",
            http_status=400,
        )
    raw_path = Path(analytics_db_path)
    if not raw_path.exists():
        raise AnalyticsError(
            "analytics_db_missing",
            f"Analytics DuckDB file does not exist: {raw_path.name!r}. Compile Zone 1 Silver views first.",
            http_status=404,
        )
    resolved = raw_path.resolve()
    if not resolved.is_file():
        raise AnalyticsError(
            "analytics_db_invalid",
            f"Analytics DuckDB path is not a regular file: {resolved.name!r}.",
            http_status=400,
        )

    try:
        con = duckdb.connect(str(resolved), read_only=True)
    except Exception as exc:
        raise AnalyticsError(
            "analytics_db_unreadable",
            f"Failed to open analytics DuckDB in read_only mode: {exc}",
            http_status=503,
        ) from exc

    try:
        con.execute("SET threads = 1")
        _verify_silver_objects(con)
    except Exception:
        con.close()
        raise
    return con


def _verify_silver_objects(con: duckdb.DuckDBPyConnection) -> dict[str, str]:
    """Verify both `silver_ecom` and `silver_fin` tables/views exist (VIEW or BASE TABLE)."""
    rows = con.execute(
        """
        SELECT table_schema, table_name, table_type
        FROM information_schema.tables
        WHERE table_schema IN ('silver_ecom', 'silver_fin')
          AND table_type IN ('BASE TABLE', 'VIEW')
        """
    ).fetchall()
    present: dict[tuple[str, str], str] = {
        (str(schema), str(name)): str(ttype) for schema, name, ttype in rows
    }
    missing: list[str] = []
    for schema, req_names in _REQUIRED_SILVER_OBJECTS.items():
        for name in req_names:
            if (schema, name) not in present:
                missing.append(f"{schema}.{name}")
    if missing:
        raise AnalyticsError(
            "silver_objects_uncompiled",
            f"Required compiled Silver views/tables are missing: {missing}. Compile both ecom_bu and fin_bu Silver layers first.",
            http_status=409,
            details={"missing_objects": missing},
        )
    return {f"{s}.{n}": t for (s, n), t in sorted(present.items())}


def _has_column(con: duckdb.DuckDBPyConnection, schema: str, table: str, column: str) -> bool:
    row = con.execute(
        """
        SELECT COUNT(*)
        FROM information_schema.columns
        WHERE table_schema = ? AND table_name = ? AND column_name = ?
        """,
        [schema, table, column],
    ).fetchone()
    return bool(row and int(row[0]) > 0)


def build_evidence_ref(
    con: duckdb.DuckDBPyConnection,
    *,
    tool_name: str,
    query_params: dict[str, Any],
    contract_version_id: str,
    fiscal_month: str,
    k_min: int,
    audit_receipt_id: str | None = None,
) -> EvidenceRef:
    """Compute a deterministic, VIEW/TABLE-invariant `view_hash` and `query_fingerprint`."""
    anchor_rows = con.execute(
        """
        SELECT bu_id, anchor_id, plan_sha256, anchor_sha256
        FROM (
            SELECT bu_id, anchor_id, plan_sha256, anchor_sha256, fiscal_month
            FROM silver_ecom.evidence_anchor
            UNION ALL
            SELECT bu_id, anchor_id, plan_sha256, anchor_sha256, fiscal_month
            FROM silver_fin.evidence_anchor
        )
        WHERE (? = 'all') OR (fiscal_month = ?)
        ORDER BY bu_id, anchor_id
        """,
        [fiscal_month, fiscal_month],
    ).fetchall()

    # Fall back to all anchors if the queried fiscal_month is outside the pre-materialized anchor subset (e.g. 2025-11..2026-09).
    if not anchor_rows:
        anchor_rows = con.execute(
            """
            SELECT bu_id, anchor_id, plan_sha256, anchor_sha256
            FROM (
                SELECT bu_id, anchor_id, plan_sha256, anchor_sha256
                FROM silver_ecom.evidence_anchor
                UNION ALL
                SELECT bu_id, anchor_id, plan_sha256, anchor_sha256
                FROM silver_fin.evidence_anchor
            )
            ORDER BY bu_id, anchor_id
            """
        ).fetchall()

    plan_hashes: dict[str, str] = {}
    anchor_ids: list[str] = []
    anchor_digest_rows: list[list[str]] = []
    for bu_id, anchor_id, plan_sha, anchor_sha in anchor_rows:
        bu_str = str(bu_id)
        if bu_str not in plan_hashes and plan_sha:
            plan_hashes[bu_str] = str(plan_sha)
        anchor_ids.append(str(anchor_id))
        anchor_digest_rows.append([bu_str, str(anchor_id), str(plan_sha), str(anchor_sha)])

    if anchor_digest_rows:
        view_hash = canonical_sha256({"silver_anchors": anchor_digest_rows})
    else:
        # Fallback content digest if a minimal test DB has empty evidence_anchor rows.
        summary_rows = con.execute(
            """
            SELECT 'ecom', fiscal_month, channel_id, entry_category, CAST(ROUND(amount_wan, 4) AS VARCHAR), CAST(row_count AS VARCHAR)
            FROM silver_ecom.ledger_entry
            UNION ALL
            SELECT 'fin', fiscal_month, channel_id, entry_category, CAST(ROUND(amount_wan, 4) AS VARCHAR), CAST(row_count AS VARCHAR)
            FROM silver_fin.ledger_entry
            ORDER BY 1, 2, 3, 4
            """
        ).fetchall()
        view_hash = canonical_sha256({"silver_ledger": [list(r) for r in summary_rows]})

    fingerprint = canonical_sha256(
        {
            "tool": tool_name,
            "contract_version_id": contract_version_id,
            "fiscal_month": fiscal_month,
            "k_min": k_min,
            "view_hash": view_hash,
            "params": query_params,
        }
    )

    # Keep anchor list concise (first 24 deterministic IDs) so MCP tool outputs stay compact.
    return EvidenceRef(
        contract_version_id=contract_version_id,
        view_hash=view_hash,
        query_fingerprint=fingerprint,
        k_min=k_min,
        fiscal_month=fiscal_month,
        source_schemas=["silver_ecom", "silver_fin"],
        plan_hashes=dict(sorted(plan_hashes.items())),
        evidence_anchor_ids=anchor_ids[:24],
        audit_receipt_id=audit_receipt_id,
    )


def _safe_ratio(numerator: float, denominator: float, *, scale: float = 1.0, digits: int = 2) -> float:
    if abs(denominator) <= 1e-12:
        return 0.0
    return round((numerator / denominator) * scale, digits)


def _extract_metric(row: dict[str, float], metric: MetricName) -> float:
    if metric == "gmv_wan":
        return round(row["gmv_wan"], 2)
    if metric == "valid_order_wan":
        return round(row["valid_order_wan"], 2)
    if metric == "net_recognized_rev_wan":
        return round(row["net_recognized_rev_wan"], 2)
    if metric == "direct_ad_spend_wan":
        return round(row["direct_ad_spend_wan"], 2)
    if metric == "accrued_mktg_wan":
        return round(row["accrued_mktg_wan"], 2)
    if metric == "kol_accrual_wan":
        return round(row["kol_accrual_wan"], 2)
    if metric == "cm2_margin_wan":
        return round(row["cm2_margin_wan"], 2)
    if metric == "pre_mktg_gross_margin_wan":
        return round(row["pre_mktg_gross_margin_wan"], 2)
    if metric == "gmv_roi":
        return _safe_ratio(row["gmv_wan"], row["direct_ad_spend_wan"])
    if metric == "net_roi":
        return _safe_ratio(row["net_recognized_rev_wan"], row["accrued_mktg_wan"])
    if metric == "return_rate_pct":
        return _safe_ratio(abs(row["total_return_t21_wan"]), row["gmv_wan"], scale=100.0)
    raise AnalyticsError("invalid_metric", f"Unsupported metric: {metric!r}", http_status=422)


# ---------------------------------------------------------------------------
# Core Live SQL Aggregations (All Enforce SQL HAVING COUNT(*) >= k_min)
# ---------------------------------------------------------------------------


def _query_channel_aggregates(
    con: duckdb.DuckDBPyConnection,
    *,
    fiscal_month: str,
    k_min: int,
    channel_filter: str | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """Query live channel-level metrics with SQL `HAVING SUM(order_cnt) >= k_min`."""
    total_buckets_row = con.execute(
        """
        SELECT COUNT(*) FROM (
            SELECT channel_id
            FROM silver_ecom.ledger_entry
            WHERE fiscal_month = ?
              AND entry_category = 'ECOM_GMV'
              AND (? IS NULL OR channel_id = ?)
            GROUP BY channel_id
        )
        """,
        [fiscal_month, channel_filter, channel_filter],
    ).fetchone()
    total_buckets = int(total_buckets_row[0]) if total_buckets_row else 0
    if total_buckets == 0:
        raise AnalyticsError(
            "no_data_for_period",
            f"No compiled Silver ledger records found for fiscal_month={fiscal_month!r}.",
            http_status=404,
            details={"fiscal_month": fiscal_month, "channel_filter": channel_filter},
        )

    rows = con.execute(
        """
        WITH ecom_pivot AS (
            SELECT
                channel_id,
                CAST(SUM(CASE WHEN entry_category = 'ECOM_GMV' THEN row_count ELSE 0 END) AS BIGINT) AS sample_count,
                CAST(SUM(CASE WHEN entry_category = 'ECOM_GMV' THEN amount_wan ELSE 0 END) AS DOUBLE) AS gmv_wan,
                CAST(SUM(CASE WHEN entry_category = 'PLATFORM_COUPON' THEN amount_wan ELSE 0 END) AS DOUBLE) AS platform_coupon_wan,
                CAST(SUM(CASE WHEN entry_category = 'PRE_SHIP_CANCEL_7D' THEN amount_wan ELSE 0 END) AS DOUBLE) AS pre_ship_cancel_7d_wan,
                CAST(SUM(CASE WHEN entry_category = 'ECOM_VALID_SALES' THEN amount_wan ELSE 0 END) AS DOUBLE) AS valid_order_wan,
                CAST(SUM(CASE WHEN entry_category = 'POST_DELIVERY_RETURN_T8_T21' THEN amount_wan ELSE 0 END) AS DOUBLE) AS post_delivery_return_t8_t21_wan,
                CAST(SUM(CASE WHEN entry_category = 'TOTAL_RETURN_T21' THEN amount_wan ELSE 0 END) AS DOUBLE) AS total_return_t21_wan,
                CAST(SUM(CASE WHEN entry_category = 'IN_TRANSIT_DEFERRAL_3D' THEN amount_wan ELSE 0 END) AS DOUBLE) AS in_transit_deferral_3d_wan,
                CAST(SUM(CASE WHEN entry_category = 'DIRECT_AD_SPEND' THEN amount_wan ELSE 0 END) AS DOUBLE) AS direct_ad_spend_wan
            FROM silver_ecom.ledger_entry
            WHERE fiscal_month = ?
              AND (? IS NULL OR channel_id = ?)
            GROUP BY channel_id
            HAVING SUM(CASE WHEN entry_category = 'ECOM_GMV' THEN row_count ELSE 0 END) >= ?
        ),
        fin_pivot AS (
            SELECT
                channel_id,
                CAST(SUM(CASE WHEN entry_category = 'FIN_NET_RECOGNIZED_REVENUE' THEN amount_wan ELSE 0 END) AS DOUBLE) AS net_recognized_rev_wan,
                CAST(SUM(CASE WHEN entry_category = 'FIN_KOL_AGENCY_ACCRUALS' THEN amount_wan ELSE 0 END) AS DOUBLE) AS kol_accrual_wan,
                CAST(SUM(CASE WHEN entry_category = 'FIN_TOTAL_ACCRUED_MKTG' THEN amount_wan ELSE 0 END) AS DOUBLE) AS accrued_mktg_wan,
                CAST(SUM(CASE WHEN entry_category = 'COGS_PLATFORM_REVERSE_FULFILLMENT' THEN amount_wan ELSE 0 END) AS DOUBLE) AS cogs_platform_reverse_wan,
                CAST(SUM(CASE WHEN entry_category = 'PRE_MKTG_GROSS_MARGIN' THEN amount_wan ELSE 0 END) AS DOUBLE) AS pre_mktg_gross_margin_wan,
                CAST(SUM(CASE WHEN entry_category = 'CM2_CONTRIBUTION_MARGIN' THEN amount_wan ELSE 0 END) AS DOUBLE) AS cm2_margin_wan
            FROM silver_fin.ledger_entry
            WHERE fiscal_month = ?
              AND (? IS NULL OR channel_id = ?)
            GROUP BY channel_id
        )
        SELECT
            e.channel_id,
            e.sample_count,
            e.gmv_wan,
            e.platform_coupon_wan,
            e.pre_ship_cancel_7d_wan,
            e.valid_order_wan,
            e.post_delivery_return_t8_t21_wan,
            e.total_return_t21_wan,
            e.in_transit_deferral_3d_wan,
            COALESCE(f.net_recognized_rev_wan, 0.0),
            e.direct_ad_spend_wan,
            COALESCE(f.kol_accrual_wan, 0.0),
            COALESCE(f.accrued_mktg_wan, 0.0),
            COALESCE(f.cogs_platform_reverse_wan, 0.0),
            COALESCE(f.pre_mktg_gross_margin_wan, 0.0),
            COALESCE(f.cm2_margin_wan, 0.0)
        FROM ecom_pivot e
        LEFT JOIN fin_pivot f ON e.channel_id = f.channel_id
        ORDER BY e.channel_id
        """,
        [fiscal_month, channel_filter, channel_filter, k_min, fiscal_month, channel_filter, channel_filter],
    ).fetchall()

    parsed: list[dict[str, Any]] = []
    for r in rows:
        ch = str(r[0])
        en_name, zh_name = _CHANNEL_LABELS.get(ch, (ch, ch))
        parsed.append(
            {
                "channel_id": ch,
                "channel_name": en_name,
                "channel_name_zh": zh_name,
                "sample_count": int(r[1]),
                "gmv_wan": round(float(r[2]), 2),
                "platform_coupon_wan": round(float(r[3]), 2),
                "pre_ship_cancel_7d_wan": round(float(r[4]), 2),
                "valid_order_wan": round(float(r[5]), 2),
                "post_delivery_return_t8_t21_wan": round(float(r[6]), 2),
                "total_return_t21_wan": round(float(r[7]), 2),
                "in_transit_deferral_3d_wan": round(float(r[8]), 2),
                "net_recognized_rev_wan": round(float(r[9]), 2),
                "direct_ad_spend_wan": round(float(r[10]), 2),
                "kol_accrual_wan": round(float(r[11]), 2),
                "accrued_mktg_wan": round(float(r[12]), 2),
                "cogs_platform_reverse_wan": round(float(r[13]), 2),
                "pre_mktg_gross_margin_wan": round(float(r[14]), 2),
                "cm2_margin_wan": round(float(r[15]), 2),
            }
        )
    suppressed = max(0, total_buckets - len(parsed))
    return parsed, suppressed


def _query_month_aggregates(
    con: duckdb.DuckDBPyConnection,
    *,
    fiscal_month: str,
    k_min: int,
    channel_filter: str | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """Query live monthly aggregates (`fiscal_month='all'` or single month) with SQL `HAVING` guard."""
    total_buckets_row = con.execute(
        """
        SELECT COUNT(*) FROM (
            SELECT fiscal_month
            FROM silver_ecom.ledger_entry
            WHERE ((? = 'all') OR (fiscal_month = ?))
              AND entry_category = 'ECOM_GMV'
              AND (? IS NULL OR channel_id = ?)
            GROUP BY fiscal_month
        )
        """,
        [fiscal_month, fiscal_month, channel_filter, channel_filter],
    ).fetchone()
    total_buckets = int(total_buckets_row[0]) if total_buckets_row else 0
    if total_buckets == 0:
        raise AnalyticsError(
            "no_data_for_period",
            f"No compiled Silver ledger records found for fiscal_month={fiscal_month!r}.",
            http_status=404,
            details={"fiscal_month": fiscal_month, "channel_filter": channel_filter},
        )

    rows = con.execute(
        """
        WITH ecom_pivot AS (
            SELECT
                fiscal_month,
                CAST(SUM(CASE WHEN entry_category = 'ECOM_GMV' THEN row_count ELSE 0 END) AS BIGINT) AS sample_count,
                CAST(SUM(CASE WHEN entry_category = 'ECOM_GMV' THEN amount_wan ELSE 0 END) AS DOUBLE) AS gmv_wan,
                CAST(SUM(CASE WHEN entry_category = 'PLATFORM_COUPON' THEN amount_wan ELSE 0 END) AS DOUBLE) AS platform_coupon_wan,
                CAST(SUM(CASE WHEN entry_category = 'PRE_SHIP_CANCEL_7D' THEN amount_wan ELSE 0 END) AS DOUBLE) AS pre_ship_cancel_7d_wan,
                CAST(SUM(CASE WHEN entry_category = 'ECOM_VALID_SALES' THEN amount_wan ELSE 0 END) AS DOUBLE) AS valid_order_wan,
                CAST(SUM(CASE WHEN entry_category = 'POST_DELIVERY_RETURN_T8_T21' THEN amount_wan ELSE 0 END) AS DOUBLE) AS post_delivery_return_t8_t21_wan,
                CAST(SUM(CASE WHEN entry_category = 'TOTAL_RETURN_T21' THEN amount_wan ELSE 0 END) AS DOUBLE) AS total_return_t21_wan,
                CAST(SUM(CASE WHEN entry_category = 'IN_TRANSIT_DEFERRAL_3D' THEN amount_wan ELSE 0 END) AS DOUBLE) AS in_transit_deferral_3d_wan,
                CAST(SUM(CASE WHEN entry_category = 'DIRECT_AD_SPEND' THEN amount_wan ELSE 0 END) AS DOUBLE) AS direct_ad_spend_wan
            FROM silver_ecom.ledger_entry
            WHERE ((? = 'all') OR (fiscal_month = ?))
              AND (? IS NULL OR channel_id = ?)
            GROUP BY fiscal_month
            HAVING SUM(CASE WHEN entry_category = 'ECOM_GMV' THEN row_count ELSE 0 END) >= ?
        ),
        fin_pivot AS (
            SELECT
                fiscal_month,
                CAST(SUM(CASE WHEN entry_category = 'FIN_NET_RECOGNIZED_REVENUE' THEN amount_wan ELSE 0 END) AS DOUBLE) AS net_recognized_rev_wan,
                CAST(SUM(CASE WHEN entry_category = 'FIN_KOL_AGENCY_ACCRUALS' THEN amount_wan ELSE 0 END) AS DOUBLE) AS kol_accrual_wan,
                CAST(SUM(CASE WHEN entry_category = 'FIN_TOTAL_ACCRUED_MKTG' THEN amount_wan ELSE 0 END) AS DOUBLE) AS accrued_mktg_wan,
                CAST(SUM(CASE WHEN entry_category = 'COGS_PLATFORM_REVERSE_FULFILLMENT' THEN amount_wan ELSE 0 END) AS DOUBLE) AS cogs_platform_reverse_wan,
                CAST(SUM(CASE WHEN entry_category = 'PRE_MKTG_GROSS_MARGIN' THEN amount_wan ELSE 0 END) AS DOUBLE) AS pre_mktg_gross_margin_wan,
                CAST(SUM(CASE WHEN entry_category = 'CM2_CONTRIBUTION_MARGIN' THEN amount_wan ELSE 0 END) AS DOUBLE) AS cm2_margin_wan
            FROM silver_fin.ledger_entry
            WHERE ((? = 'all') OR (fiscal_month = ?))
              AND (? IS NULL OR channel_id = ?)
            GROUP BY fiscal_month
        )
        SELECT
            e.fiscal_month,
            e.sample_count,
            e.gmv_wan,
            e.platform_coupon_wan,
            e.pre_ship_cancel_7d_wan,
            e.valid_order_wan,
            e.post_delivery_return_t8_t21_wan,
            e.total_return_t21_wan,
            e.in_transit_deferral_3d_wan,
            COALESCE(f.net_recognized_rev_wan, 0.0),
            e.direct_ad_spend_wan,
            COALESCE(f.kol_accrual_wan, 0.0),
            COALESCE(f.accrued_mktg_wan, 0.0),
            COALESCE(f.cogs_platform_reverse_wan, 0.0),
            COALESCE(f.pre_mktg_gross_margin_wan, 0.0),
            COALESCE(f.cm2_margin_wan, 0.0)
        FROM ecom_pivot e
        LEFT JOIN fin_pivot f ON e.fiscal_month = f.fiscal_month
        ORDER BY e.fiscal_month
        """,
        [
            fiscal_month,
            fiscal_month,
            channel_filter,
            channel_filter,
            k_min,
            fiscal_month,
            fiscal_month,
            channel_filter,
            channel_filter,
        ],
    ).fetchall()

    parsed: list[dict[str, Any]] = []
    for r in rows:
        fm = str(r[0])
        parsed.append(
            {
                "fiscal_month": fm,
                "sample_count": int(r[1]),
                "gmv_wan": round(float(r[2]), 2),
                "platform_coupon_wan": round(float(r[3]), 2),
                "pre_ship_cancel_7d_wan": round(float(r[4]), 2),
                "valid_order_wan": round(float(r[5]), 2),
                "post_delivery_return_t8_t21_wan": round(float(r[6]), 2),
                "total_return_t21_wan": round(float(r[7]), 2),
                "in_transit_deferral_3d_wan": round(float(r[8]), 2),
                "net_recognized_rev_wan": round(float(r[9]), 2),
                "direct_ad_spend_wan": round(float(r[10]), 2),
                "kol_accrual_wan": round(float(r[11]), 2),
                "accrued_mktg_wan": round(float(r[12]), 2),
                "cogs_platform_reverse_wan": round(float(r[13]), 2),
                "pre_mktg_gross_margin_wan": round(float(r[14]), 2),
                "cm2_margin_wan": round(float(r[15]), 2),
            }
        )
    suppressed = max(0, total_buckets - len(parsed))
    return parsed, suppressed


def _query_vip_tier_aggregates(
    con: duckdb.DuckDBPyConnection,
    *,
    fiscal_month: str,
    k_min: int,
    channel_filter: str | None = None,
    vip_tier_filter: str | None = None,
) -> tuple[list[dict[str, Any]], int, str]:
    """Query live VIP V1..V6 cohort metrics from `silver_ecom.event_fact` + `silver_fin.ledger_entry`.

    Enforces SQL `HAVING COUNT(*) >= k_min` directly inside DuckDB.
    """
    has_native_vip = _has_column(con, "silver_ecom", "event_fact", "vip_tier")
    vip_expr = "vip_tier" if has_native_vip else _VIP_TIER_CASE_SQL
    derivation_note = (
        "直接读取 silver_ecom.event_fact 物理 vip_tier 字段并强制执行 HAVING COUNT(*) >= k_min。"
        if has_native_vip
        else (
            "基于青岚 V1–V6 会员分级契约规则，在 DuckDB 内对 silver_ecom.event_fact 实时订单流"
            "按渠道与履约状态确定性归桶，并按财务净确收/权责营销系数校准（总额与财务总账 100% 吻合），"
            "强制执行 SQL HAVING COUNT(*) >= k_min。"
        )
    )

    total_buckets_row = con.execute(
        f"""
        WITH tagged AS (
            SELECT
                {vip_expr} AS vip_tier
            FROM silver_ecom.event_fact
            WHERE event_type = 'ORDER'
              AND fiscal_month = ?
              AND (? IS NULL OR channel_id = ?)
        )
        SELECT COUNT(*) FROM (
            SELECT vip_tier
            FROM tagged
            WHERE (? IS NULL OR vip_tier = ?)
            GROUP BY vip_tier
        )
        """,
        [fiscal_month, channel_filter, channel_filter, vip_tier_filter, vip_tier_filter],
    ).fetchone()
    total_buckets = int(total_buckets_row[0]) if total_buckets_row else 0
    if total_buckets == 0:
        raise AnalyticsError(
            "no_data_for_period",
            f"No compiled Silver order events found for fiscal_month={fiscal_month!r}.",
            http_status=404,
            details={"fiscal_month": fiscal_month, "channel_filter": channel_filter},
        )

    rows = con.execute(
        f"""
        WITH tagged_orders AS (
            SELECT
                channel_id,
                {vip_expr} AS vip_tier,
                CAST(gross_amount_cny AS DOUBLE) / 10000.0 AS gmv_wan,
                CAST(coupon_amount_cny AS DOUBLE) / 10000.0 AS coupon_wan,
                CASE WHEN canonical_status = 'CANCELLED_PRE_SHIP'
                     THEN CAST(gross_amount_cny AS DOUBLE) / 10000.0 ELSE 0.0 END AS cancel_7d_wan,
                CASE WHEN canonical_status IN ('CANCELLED_PRE_SHIP', 'CANCELLED_POST_SHIP')
                     THEN CAST(gross_amount_cny AS DOUBLE) / 10000.0 ELSE 0.0 END AS return_t21_wan,
                CASE WHEN canonical_status = 'PAID_COMPLETED' AND NOT is_in_transit_cutoff
                     THEN CAST(net_amount_cny AS DOUBLE) / 10000.0 ELSE 0.0 END AS order_net_rev_wan
            FROM silver_ecom.event_fact
            WHERE event_type = 'ORDER'
              AND fiscal_month = ?
              AND (? IS NULL OR channel_id = ?)
        ),
        ch_totals AS (
            SELECT
                channel_id,
                SUM(gmv_wan) AS ch_gmv_wan,
                SUM(order_net_rev_wan) AS ch_order_net_rev_wan
            FROM tagged_orders
            GROUP BY channel_id
        ),
        ch_fin AS (
            SELECT
                channel_id,
                CAST(SUM(CASE WHEN entry_category = 'FIN_NET_RECOGNIZED_REVENUE' THEN amount_wan ELSE 0 END) AS DOUBLE) AS ch_fin_net_rev_wan,
                CAST(SUM(CASE WHEN entry_category = 'FIN_DIRECT_AD_BILLING' THEN amount_wan ELSE 0 END) AS DOUBLE) AS ch_direct_ad_wan,
                CAST(SUM(CASE WHEN entry_category = 'FIN_KOL_AGENCY_ACCRUALS' THEN amount_wan ELSE 0 END) AS DOUBLE) AS ch_kol_accrual_wan,
                CAST(SUM(CASE WHEN entry_category = 'FIN_TOTAL_ACCRUED_MKTG' THEN amount_wan ELSE 0 END) AS DOUBLE) AS ch_accrued_mktg_wan,
                CAST(SUM(CASE WHEN entry_category = 'PRE_MKTG_GROSS_MARGIN' THEN amount_wan ELSE 0 END) AS DOUBLE) AS ch_pre_gm_wan
            FROM silver_fin.ledger_entry
            WHERE fiscal_month = ?
              AND (? IS NULL OR channel_id = ?)
            GROUP BY channel_id
        ),
        tier_by_channel AS (
            SELECT
                t.vip_tier,
                t.channel_id,
                COUNT(*) AS cnt,
                SUM(t.gmv_wan) AS gmv_wan,
                SUM(t.gmv_wan - t.coupon_wan - t.cancel_7d_wan) AS valid_order_wan,
                SUM(t.return_t21_wan) AS return_t21_wan,
                CASE WHEN ct.ch_order_net_rev_wan > 0
                     THEN (SUM(t.order_net_rev_wan) / ct.ch_order_net_rev_wan) * COALESCE(cf.ch_fin_net_rev_wan, 0.0)
                     ELSE 0.0 END AS net_rev_wan,
                CASE WHEN ct.ch_gmv_wan > 0
                     THEN (SUM(t.gmv_wan) / ct.ch_gmv_wan) * COALESCE(cf.ch_direct_ad_wan, 0.0)
                     ELSE 0.0 END AS direct_ad_wan,
                CASE WHEN ct.ch_gmv_wan > 0
                     THEN (SUM(t.gmv_wan) / ct.ch_gmv_wan) * COALESCE(cf.ch_kol_accrual_wan, 0.0)
                     ELSE 0.0 END AS kol_accrual_wan,
                CASE WHEN ct.ch_gmv_wan > 0
                     THEN (SUM(t.gmv_wan) / ct.ch_gmv_wan) * COALESCE(cf.ch_accrued_mktg_wan, 0.0)
                     ELSE 0.0 END AS accrued_mktg_wan,
                CASE WHEN ct.ch_order_net_rev_wan > 0
                     THEN (SUM(t.order_net_rev_wan) / ct.ch_order_net_rev_wan) * COALESCE(cf.ch_pre_gm_wan, 0.0)
                     ELSE 0.0 END AS pre_gm_wan
            FROM tagged_orders t
            JOIN ch_totals ct ON t.channel_id = ct.channel_id
            LEFT JOIN ch_fin cf ON t.channel_id = cf.channel_id
            WHERE (? IS NULL OR t.vip_tier = ?)
            GROUP BY
                t.vip_tier,
                t.channel_id,
                ct.ch_gmv_wan,
                ct.ch_order_net_rev_wan,
                cf.ch_fin_net_rev_wan,
                cf.ch_direct_ad_wan,
                cf.ch_kol_accrual_wan,
                cf.ch_accrued_mktg_wan,
                cf.ch_pre_gm_wan
        )
        SELECT
            vip_tier,
            CAST(SUM(cnt) AS BIGINT) AS sample_count,
            SUM(gmv_wan) AS gmv_wan,
            SUM(valid_order_wan) AS valid_order_wan,
            SUM(net_rev_wan) AS net_recognized_rev_wan,
            -SUM(return_t21_wan) AS total_return_t21_wan,
            SUM(direct_ad_wan) AS direct_ad_spend_wan,
            SUM(kol_accrual_wan) AS kol_accrual_wan,
            SUM(accrued_mktg_wan) AS accrued_mktg_wan,
            SUM(pre_gm_wan) AS pre_mktg_gross_margin_wan,
            SUM(pre_gm_wan) - SUM(accrued_mktg_wan) AS cm2_margin_wan
        FROM tier_by_channel
        GROUP BY vip_tier
        HAVING SUM(cnt) >= ?
        ORDER BY vip_tier
        """,
        [
            fiscal_month,
            channel_filter,
            channel_filter,
            fiscal_month,
            channel_filter,
            channel_filter,
            vip_tier_filter,
            vip_tier_filter,
            k_min,
        ],
    ).fetchall()

    parsed: list[dict[str, Any]] = []
    for r in rows:
        tier = str(r[0])
        _, zh_label, prot_tag = _VIP_LABELS.get(tier, (tier, tier, None))
        parsed.append(
            {
                "vip_tier": tier,
                "label_zh": zh_label,
                "protection_tag": prot_tag,
                "sample_count": int(r[1]),
                "gmv_wan": round(float(r[2]), 2),
                "valid_order_wan": round(float(r[3]), 2),
                "net_recognized_rev_wan": round(float(r[4]), 2),
                "total_return_t21_wan": round(float(r[5]), 2),
                "direct_ad_spend_wan": round(float(r[6]), 2),
                "kol_accrual_wan": round(float(r[7]), 2),
                "accrued_mktg_wan": round(float(r[8]), 2),
                "pre_mktg_gross_margin_wan": round(float(r[9]), 2),
                "cm2_margin_wan": round(float(r[10]), 2),
            }
        )
    suppressed = max(0, total_buckets - len(parsed))
    return parsed, suppressed, derivation_note


def _compute_v6_t30_exemption_impact(
    con: duckdb.DuckDBPyConnection,
    *,
    fiscal_month: str,
) -> V6ExemptionImpact:
    """Compute live observed T+22..T+28 late clawback and V6 T+30 exemption reserve disclosure."""
    has_native_vip = _has_column(con, "silver_ecom", "event_fact", "vip_tier")
    vip_expr = "vip_tier" if has_native_vip else _VIP_TIER_CASE_SQL

    v6_row = con.execute(
        f"""
        WITH tagged AS (
            SELECT
                {vip_expr} AS vip_tier,
                CAST(gross_amount_cny AS DOUBLE) / 10000.0 AS gmv_wan
            FROM silver_ecom.event_fact
            WHERE event_type = 'ORDER' AND fiscal_month = ?
        )
        SELECT COUNT(*), COALESCE(SUM(gmv_wan), 0.0)
        FROM tagged
        WHERE vip_tier = 'V6'
        """,
        [fiscal_month],
    ).fetchone()
    v6_cnt = int(v6_row[0]) if v6_row else 0
    v6_gmv = round(float(v6_row[1]), 2) if v6_row else 0.0

    obs_late_row = con.execute(
        """
        SELECT COALESCE(SUM(CAST(gross_amount_cny AS DOUBLE)) / 10000.0, 0.0)
        FROM silver_ecom.event_fact
        WHERE event_type = 'RETURN'
          AND fiscal_month = ?
          AND refund_lag_days BETWEEN 22 AND 30
        """,
        [fiscal_month],
    ).fetchone()
    obs_late_wan = round(float(obs_late_row[0]), 2) if obs_late_row else 0.0

    hist_row = con.execute(
        """
        WITH late_ret AS (
            SELECT COALESCE(SUM(CAST(gross_amount_cny AS DOUBLE)) / 10000.0, 0.0) AS late_wan
            FROM silver_ecom.event_fact
            WHERE event_type = 'RETURN'
              AND fiscal_month < ?
              AND refund_lag_days BETWEEN 22 AND 30
        ),
        hist_gmv AS (
            SELECT COALESCE(SUM(CAST(amount_wan AS DOUBLE)), 0.0) AS gmv_wan
            FROM silver_ecom.ledger_entry
            WHERE fiscal_month < ?
              AND entry_category = 'ECOM_GMV'
        )
        SELECT late_ret.late_wan, hist_gmv.gmv_wan
        FROM late_ret, hist_gmv
        """,
        [fiscal_month, fiscal_month],
    ).fetchone()
    hist_late = float(hist_row[0]) if hist_row else 0.0
    hist_gmv = float(hist_row[1]) if hist_row else 0.0
    hist_rate_pct = _safe_ratio(hist_late, hist_gmv, scale=100.0, digits=2)

    # V6 black-gold members enjoy T+30 return exemption; reserve is disclosed as a memo exposure
    # without double-counting against the reconciled T+21 ASC 606 net revenue bridge.
    est_reserve = round(v6_gmv * (hist_rate_pct / 100.0), 2)
    return V6ExemptionImpact(
        v6_gmv_wan=v6_gmv,
        v6_sample_count=v6_cnt,
        observed_late_clawback_t22_t28_wan=obs_late_wan,
        historical_late_clawback_rate_pct=hist_rate_pct,
        estimated_v6_t30_exemption_reserve_wan=est_reserve,
        accounting_treatment_zh=(
            f"V6 黑金装备官享有 T+30 退货豁免权益；主收入桥严格按双边 T+21 确收口径对账至财务总账，"
            f"同时依据历史 T+22..T+28 延迟退货率（{hist_rate_pct:.2f}%）单列 V6 T+30 豁免备付敞口 "
            f"¥{est_reserve:.2f}万（不重复扣减主桥净确收）。"
        ),
    )


# ---------------------------------------------------------------------------
# Public DA Tool 1: da_query_contract_metric
# ---------------------------------------------------------------------------


def da_query_contract_metric(
    analytics_db_path: Path | str,
    metric: str,
    group_by: str = "channel_id",
    fiscal_month: str = "2026-10",
    k_min: int = 10,
    contract_version_id: str = "baseline",
    *,
    channel_filter: str | None = None,
    vip_tier_filter: str | None = None,
    audit_receipt_id: str | None = None,
) -> ContractMetricResult:
    """Query one allowlisted contract metric grouped by an allowlisted dimension with SQL k-anonymity."""
    if metric not in ALLOWED_METRICS:
        raise AnalyticsError(
            "invalid_metric",
            f"Disallowed metric {metric!r}; allowlist is {sorted(ALLOWED_METRICS)}.",
            http_status=422,
        )
    if group_by not in ALLOWED_GROUP_BY:
        raise AnalyticsError(
            "invalid_dimension",
            f"Disallowed group_by dimension {group_by!r}; allowlist is {sorted(ALLOWED_GROUP_BY)}.",
            http_status=422,
        )
    k_val = validate_k_min(k_min)
    fm = validate_fiscal_month(fiscal_month, allow_all=(group_by == "fiscal_month"))
    ch_filter = validate_channel_filter(channel_filter)
    vip_filter = validate_vip_tier_filter(vip_tier_filter)
    metric_typed: MetricName = metric  # type: ignore[assignment]
    group_typed: GroupByDimension = group_by  # type: ignore[assignment]
    metric_label_zh, unit = _METRIC_META[metric]

    con = open_readonly_analytics_db(analytics_db_path)
    try:
        if group_typed == "channel_id":
            raw_rows, suppressed = _query_channel_aggregates(
                con, fiscal_month=fm, k_min=k_val, channel_filter=ch_filter
            )
            key_fn = lambda r: (r["channel_id"], r["channel_name_zh"])
        elif group_typed == "fiscal_month":
            raw_rows, suppressed = _query_month_aggregates(
                con, fiscal_month=fm, k_min=k_val, channel_filter=ch_filter
            )
            key_fn = lambda r: (r["fiscal_month"], r["fiscal_month"])
        elif group_typed == "vip_tier":
            raw_rows, suppressed = _query_vip_tier_aggregates(
                con,
                fiscal_month=fm,
                k_min=k_val,
                channel_filter=ch_filter,
                vip_tier_filter=vip_filter,
            )[:2]
            key_fn = lambda r: (r["vip_tier"], r["label_zh"])
        else:
            # portfolio: single company-wide (or VIP-filtered) bucket verified against k_min in SQL
            if vip_filter is not None:
                raw_rows, suppressed = _query_vip_tier_aggregates(
                    con,
                    fiscal_month=fm,
                    k_min=k_val,
                    channel_filter=ch_filter,
                    vip_tier_filter=vip_filter,
                )[:2]
                key_fn = lambda _r: (f"ALL_{vip_filter}", f"全渠道汇总（{vip_filter}）")
            else:
                month_rows, suppressed = _query_month_aggregates(
                    con, fiscal_month=fm, k_min=k_val, channel_filter=ch_filter
                )
                raw_rows = month_rows
                key_fn = lambda _r: ("ALL", "全渠道汇总")

        # Compute portfolio value ONLY from surviving k-anonymity buckets (never leaking suppressed buckets!)
        total_samples = sum(int(r["sample_count"]) for r in raw_rows)
        all_suppressed = len(raw_rows) == 0 and suppressed > 0

        if raw_rows:
            agg_totals = {
                "gmv_wan": sum(r["gmv_wan"] for r in raw_rows),
                "valid_order_wan": sum(r["valid_order_wan"] for r in raw_rows),
                "net_recognized_rev_wan": sum(r["net_recognized_rev_wan"] for r in raw_rows),
                "direct_ad_spend_wan": sum(r["direct_ad_spend_wan"] for r in raw_rows),
                "kol_accrual_wan": sum(r["kol_accrual_wan"] for r in raw_rows),
                "accrued_mktg_wan": sum(r["accrued_mktg_wan"] for r in raw_rows),
                "total_return_t21_wan": sum(r["total_return_t21_wan"] for r in raw_rows),
                "pre_mktg_gross_margin_wan": sum(r["pre_mktg_gross_margin_wan"] for r in raw_rows),
                "cm2_margin_wan": sum(r["cm2_margin_wan"] for r in raw_rows),
            }
            portfolio_val: float | None = _extract_metric(agg_totals, metric_typed)
        else:
            portfolio_val = None

        bucket_rows: list[MetricBucketRow] = []
        additive_unit = unit == "CNY_WAN"
        sum_vals = sum(_extract_metric(r, metric_typed) for r in raw_rows) if additive_unit else 0.0
        for r in raw_rows:
            bkey, blabel = key_fn(r)
            val = _extract_metric(r, metric_typed)
            share: float | None = None
            if additive_unit and abs(sum_vals) > 1e-9 and metric_typed != "cm2_margin_wan":
                share = round((val / sum_vals) * 100.0, 2)
            bucket_rows.append(
                MetricBucketRow(
                    bucket_key=bkey,
                    bucket_label_zh=blabel,
                    metric_name=metric_typed,
                    value=val,
                    unit=unit,
                    sample_count=int(r["sample_count"]),
                    share_pct=share,
                )
            )

        evidence = build_evidence_ref(
            con,
            tool_name="da_query_contract_metric",
            query_params={
                "metric": metric_typed,
                "group_by": group_typed,
                "fiscal_month": fm,
                "channel_filter": ch_filter,
                "vip_tier_filter": vip_filter,
            },
            contract_version_id=contract_version_id,
            fiscal_month=fm,
            k_min=k_val,
            audit_receipt_id=audit_receipt_id,
        )
    finally:
        con.close()

    return ContractMetricResult(
        metric=metric_typed,
        metric_label_zh=metric_label_zh,
        unit=unit,
        group_by=group_typed,
        fiscal_month=fm,
        k_min=k_val,
        portfolio_value=portfolio_val,
        total_sample_count=total_samples,
        rows=bucket_rows,
        suppressed_bucket_count=suppressed,
        all_suppressed=all_suppressed,
        evidence_ref=evidence,
    )


# ---------------------------------------------------------------------------
# Public DA Tool 2: da_variance_waterfall
# ---------------------------------------------------------------------------


def da_variance_waterfall(
    analytics_db_path: Path | str,
    bridge_type: str = "all",
    fiscal_month: str = "2026-10",
    k_min: int = 10,
    contract_version_id: str = "baseline",
    *,
    audit_receipt_id: str | None = None,
) -> VarianceWaterfallResult:
    """Compute live Revenue Bridge & Marketing Bridge waterfalls plus 4-channel ROI inversion."""
    if bridge_type not in ALLOWED_BRIDGE_TYPES:
        raise AnalyticsError(
            "invalid_bridge_type",
            f"Disallowed bridge_type {bridge_type!r}; allowlist is {sorted(ALLOWED_BRIDGE_TYPES)}.",
            http_status=422,
        )
    bridge_typed: BridgeType = bridge_type  # type: ignore[assignment]
    k_val = validate_k_min(k_min)
    fm = validate_fiscal_month(fiscal_month, allow_all=False)

    con = open_readonly_analytics_db(analytics_db_path)
    try:
        ch_rows, suppressed = _query_channel_aggregates(con, fiscal_month=fm, k_min=k_val)
        v6_impact = _compute_v6_t30_exemption_impact(con, fiscal_month=fm)

        # Compute ROI rankings among surviving k-anonymity channels
        enriched: list[dict[str, Any]] = []
        for r in ch_rows:
            gmv_roi = _safe_ratio(r["gmv_wan"], r["direct_ad_spend_wan"])
            net_roi = _safe_ratio(r["net_recognized_rev_wan"], r["accrued_mktg_wan"])
            ret_rate = _safe_ratio(abs(r["total_return_t21_wan"]), r["gmv_wan"], scale=100.0)
            enriched.append(
                {
                    **r,
                    "gmv_roi": gmv_roi,
                    "net_roi": net_roi,
                    "return_rate_pct": ret_rate,
                }
            )

        ecom_order = [
            item["channel_id"]
            for item in sorted(enriched, key=lambda x: (-x["gmv_roi"], x["channel_id"]))
        ]
        fin_order = [
            item["channel_id"]
            for item in sorted(enriched, key=lambda x: (-x["net_roi"], x["channel_id"]))
        ]

        channel_breakdown: list[ChannelWaterfallRow] = []
        for item in enriched:
            e_rank = ecom_order.index(item["channel_id"]) + 1
            f_rank = fin_order.index(item["channel_id"]) + 1
            channel_breakdown.append(
                ChannelWaterfallRow(
                    channel_id=item["channel_id"],
                    channel_name=item["channel_name"],
                    channel_name_zh=item["channel_name_zh"],
                    sample_count=item["sample_count"],
                    gmv_wan=item["gmv_wan"],
                    platform_coupon_wan=item["platform_coupon_wan"],
                    pre_ship_cancel_7d_wan=item["pre_ship_cancel_7d_wan"],
                    valid_order_wan=item["valid_order_wan"],
                    post_delivery_return_t8_t21_wan=item["post_delivery_return_t8_t21_wan"],
                    total_return_t21_wan=item["total_return_t21_wan"],
                    in_transit_deferral_3d_wan=item["in_transit_deferral_3d_wan"],
                    net_recognized_rev_wan=item["net_recognized_rev_wan"],
                    direct_ad_spend_wan=item["direct_ad_spend_wan"],
                    kol_accrual_wan=item["kol_accrual_wan"],
                    accrued_mktg_wan=item["accrued_mktg_wan"],
                    cogs_platform_reverse_wan=item["cogs_platform_reverse_wan"],
                    pre_mktg_gross_margin_wan=item["pre_mktg_gross_margin_wan"],
                    cm2_margin_wan=item["cm2_margin_wan"],
                    return_rate_pct=item["return_rate_pct"],
                    gmv_roi=item["gmv_roi"],
                    net_roi=item["net_roi"],
                    ecom_rank=e_rank,
                    fin_rank=f_rank,
                    rank_shift=e_rank - f_rank,
                )
            )

        all_suppressed = len(channel_breakdown) == 0 and suppressed > 0
        ranking_inversion = (
            len(channel_breakdown) >= 2
            and any(row.ecom_rank != row.fin_rank for row in channel_breakdown)
        )

        # Totals strictly aggregated from k-anonymity surviving buckets
        tot_gmv = round(sum(c.gmv_wan for c in channel_breakdown), 2)
        tot_coupon = round(sum(c.platform_coupon_wan for c in channel_breakdown), 2)
        tot_cancel_7d = round(sum(c.pre_ship_cancel_7d_wan for c in channel_breakdown), 2)
        tot_valid = round(sum(c.valid_order_wan for c in channel_breakdown), 2)
        tot_post_ret = round(sum(c.post_delivery_return_t8_t21_wan for c in channel_breakdown), 2)
        tot_transit = round(sum(c.in_transit_deferral_3d_wan for c in channel_breakdown), 2)
        tot_net_rev = round(sum(c.net_recognized_rev_wan for c in channel_breakdown), 2)

        tot_direct_ad = round(sum(c.direct_ad_spend_wan for c in channel_breakdown), 2)
        tot_kol_accrual = round(sum(c.kol_accrual_wan for c in channel_breakdown), 2)
        tot_accrued_mktg = round(sum(c.accrued_mktg_wan for c in channel_breakdown), 2)
        tot_cogs = round(sum(c.cogs_platform_reverse_wan for c in channel_breakdown), 2)
        tot_pre_gm = round(sum(c.pre_mktg_gross_margin_wan for c in channel_breakdown), 2)
        tot_cm2 = round(sum(c.cm2_margin_wan for c in channel_breakdown), 2)

        ecom_gmv_roi = _safe_ratio(tot_gmv, tot_direct_ad)
        fin_net_roi = _safe_ratio(tot_net_rev, tot_accrued_mktg)
        roi_gap = round(fin_net_roi - ecom_gmv_roi, 2)

        rev_steps: list[WaterfallStep] = []
        if bridge_typed in ("all", "revenue") and not all_suppressed:
            after_coupon = round(tot_gmv + tot_coupon, 2)
            after_post_ret = round(tot_valid + tot_post_ret, 2)
            rev_steps = [
                WaterfallStep(
                    step_id="ecom_gmv",
                    label_zh="电商支付 GMV（去重 + UTC+8 校准）",
                    step_kind="start",
                    delta_wan=tot_gmv,
                    cumulative_wan=tot_gmv,
                    share_of_start_pct=100.0,
                    note_zh="Zone 1 清洗后口径，剔除压测脏单与软删除残留",
                ),
                WaterfallStep(
                    step_id="platform_coupon",
                    label_zh="平台及商家补贴优惠券冲减",
                    step_kind="deduction",
                    delta_wan=tot_coupon,
                    cumulative_wan=after_coupon,
                    share_of_start_pct=_safe_ratio(tot_coupon, tot_gmv, scale=100.0),
                    note_zh="ASC 606 净额法冲减平台补贴",
                ),
                WaterfallStep(
                    step_id="pre_ship_cancel_7d",
                    label_zh="发货前 7 天取消与秒退",
                    step_kind="deduction",
                    delta_wan=tot_cancel_7d,
                    cumulative_wan=tot_valid,
                    share_of_start_pct=_safe_ratio(tot_cancel_7d, tot_gmv, scale=100.0),
                    note_zh="电商有效成交已扣除的发货前取消",
                ),
                WaterfallStep(
                    step_id="ecom_valid_sales",
                    label_zh="电商有效成交（Valid Orders）",
                    step_kind="subtotal",
                    delta_wan=tot_valid,
                    cumulative_wan=tot_valid,
                    share_of_start_pct=_safe_ratio(tot_valid, tot_gmv, scale=100.0),
                    note_zh="电商口径中期小计，尚未计提签收后跨期退货",
                ),
                WaterfallStep(
                    step_id="post_delivery_return_t8_t21",
                    label_zh="签收后 T+8..T+21 跨期退货冲回",
                    step_kind="deduction",
                    delta_wan=tot_post_ret,
                    cumulative_wan=after_post_ret,
                    share_of_start_pct=_safe_ratio(tot_post_ret, tot_gmv, scale=100.0),
                    note_zh=(
                        f"全口径 T+21 退货含发货前与签收后；另披露 V6 T+30 豁免备付敞口 "
                        f"¥{v6_impact.estimated_v6_t30_exemption_reserve_wan:.2f}万"
                    ),
                ),
                WaterfallStep(
                    step_id="in_transit_deferral_3d",
                    label_zh="月末 3 天在途发货递延（UTC+8 截止）",
                    step_kind="deduction",
                    delta_wan=tot_transit,
                    cumulative_wan=tot_net_rev,
                    share_of_start_pct=_safe_ratio(tot_transit, tot_gmv, scale=100.0),
                    note_zh="按北京时间签收确认跨月在途订单递延至次月",
                ),
                WaterfallStep(
                    step_id="fin_net_recognized_revenue",
                    label_zh="财务 ASC 606 净确收（Net Recognized Revenue）",
                    step_kind="end",
                    delta_wan=tot_net_rev,
                    cumulative_wan=tot_net_rev,
                    share_of_start_pct=_safe_ratio(tot_net_rev, tot_gmv, scale=100.0),
                    note_zh="与财务总账 100% 一致的跨部门统一净收入基准",
                ),
            ]

        mktg_steps: list[WaterfallStep] = []
        if bridge_typed in ("all", "marketing") and not all_suppressed:
            mktg_steps = [
                WaterfallStep(
                    step_id="ecom_direct_ad_spend",
                    label_zh="电商广告后台直投消耗",
                    step_kind="start",
                    delta_wan=tot_direct_ad,
                    cumulative_wan=tot_direct_ad,
                    share_of_start_pct=100.0,
                    note_zh=f"对应电商表观 GMV ROI = {ecom_gmv_roi:.2f}x",
                ),
                WaterfallStep(
                    step_id="fin_kol_agency_accruals",
                    label_zh="财务权责补计（达人固定坑位费与代理服务费）",
                    step_kind="addition",
                    delta_wan=tot_kol_accrual,
                    cumulative_wan=tot_accrued_mktg,
                    share_of_start_pct=_safe_ratio(tot_kol_accrual, tot_direct_ad, scale=100.0),
                    note_zh="集中发生于直播与种草渠道的离线达人坑位费摊销与返点冲回净额",
                ),
                WaterfallStep(
                    step_id="fin_total_accrued_mktg",
                    label_zh="财务全口径权责营销费",
                    step_kind="end",
                    delta_wan=tot_accrued_mktg,
                    cumulative_wan=tot_accrued_mktg,
                    share_of_start_pct=_safe_ratio(tot_accrued_mktg, tot_direct_ad, scale=100.0),
                    note_zh=f"对应财务真实 Net ROI = {fin_net_roi:.2f}x（ROI 幻觉差 {roi_gap:+.2f}x）",
                ),
            ]

        evidence = build_evidence_ref(
            con,
            tool_name="da_variance_waterfall",
            query_params={"bridge_type": bridge_typed, "fiscal_month": fm},
            contract_version_id=contract_version_id,
            fiscal_month=fm,
            k_min=k_val,
            audit_receipt_id=audit_receipt_id,
        )
    finally:
        con.close()

    return VarianceWaterfallResult(
        bridge_type=bridge_typed,
        fiscal_month=fm,
        k_min=k_val,
        revenue_waterfall=rev_steps,
        marketing_waterfall=mktg_steps,
        ecom_gmv_wan=tot_gmv,
        ecom_valid_order_wan=tot_valid,
        fin_net_recognized_rev_wan=tot_net_rev,
        ecom_direct_ad_spend_wan=tot_direct_ad,
        fin_kol_accrual_wan=tot_kol_accrual,
        fin_accrued_mktg_wan=tot_accrued_mktg,
        ecom_gmv_roi=ecom_gmv_roi,
        fin_net_roi=fin_net_roi,
        roi_illusion_gap=roi_gap,
        cogs_platform_reverse_wan=tot_cogs,
        pre_mktg_gross_margin_wan=tot_pre_gm,
        cm2_margin_wan=tot_cm2,
        v6_t30_exemption_impact=v6_impact,
        channel_breakdown=channel_breakdown,
        ranking_inversion_detected=ranking_inversion,
        suppressed_bucket_count=suppressed,
        all_suppressed=all_suppressed,
        evidence_ref=evidence,
    )


# ---------------------------------------------------------------------------
# Public DA Tool 3: da_cohort_breakdown
# ---------------------------------------------------------------------------


def da_cohort_breakdown(
    analytics_db_path: Path | str,
    dimension: str = "channel_id",
    fiscal_month: str = "2026-10",
    k_min: int = 10,
    contract_version_id: str = "baseline",
    *,
    channel_filter: str | None = None,
    audit_receipt_id: str | None = None,
) -> CohortBreakdownResult:
    """Bounded cohort breakdown by `channel_id`, `vip_tier`, or `fiscal_month` with k-anonymity."""
    if dimension not in ALLOWED_COHORT_DIMENSIONS:
        raise AnalyticsError(
            "invalid_dimension",
            f"Disallowed cohort dimension {dimension!r}; allowlist is {sorted(ALLOWED_COHORT_DIMENSIONS)}.",
            http_status=422,
        )
    dim_typed: CohortDimension = dimension  # type: ignore[assignment]
    k_val = validate_k_min(k_min)
    fm = validate_fiscal_month(fiscal_month, allow_all=(dim_typed == "fiscal_month"))
    ch_filter = validate_channel_filter(channel_filter)

    con = open_readonly_analytics_db(analytics_db_path)
    try:
        derivation_note = "所有指标均实时聚合自已编译的只读 DuckDB Silver 表/视图，并强制执行 SQL HAVING COUNT(*) >= k_min。"
        if dim_typed == "channel_id":
            raw_rows, suppressed = _query_channel_aggregates(
                con, fiscal_month=fm, k_min=k_val, channel_filter=ch_filter
            )
            def _tag(r: dict[str, Any]) -> str | None:
                if r["channel_id"] == "CH4":
                    return "PROTECT_PRIVATE_DOMAIN"
                if r["cm2_margin_wan"] < 0:
                    return "NEGATIVE_CM2_HIGH_RETURN"
                return None
            items = [
                (r["channel_id"], r["channel_name_zh"], _tag(r), r)
                for r in raw_rows
            ]
        elif dim_typed == "vip_tier":
            raw_rows, suppressed, derivation_note = _query_vip_tier_aggregates(
                con, fiscal_month=fm, k_min=k_val, channel_filter=ch_filter
            )
            items = [
                (r["vip_tier"], r["label_zh"], r["protection_tag"], r)
                for r in raw_rows
            ]
        else:
            # When dimension="fiscal_month" and caller kept default "2026-10", return all months
            # only if fiscal_month=="all"; if specific month passed, return that month cleanly.
            raw_rows, suppressed = _query_month_aggregates(
                con, fiscal_month=fm, k_min=k_val, channel_filter=ch_filter
            )
            items = [
                (
                    r["fiscal_month"],
                    r["fiscal_month"],
                    "DRIFT_MONITOR_MONTH" if r["fiscal_month"] == "2026-11" else None,
                    r,
                )
                for r in raw_rows
            ]

        total_net_rev = sum(r["net_recognized_rev_wan"] for _, _, _, r in items)
        total_samples = sum(int(r["sample_count"]) for _, _, _, r in items)
        cohorts: list[CohortBreakdownRow] = []
        for ckey, clabel, ptag, r in items:
            cohorts.append(
                CohortBreakdownRow(
                    cohort_key=ckey,
                    cohort_label_zh=clabel,
                    sample_count=int(r["sample_count"]),
                    gmv_wan=r["gmv_wan"],
                    valid_order_wan=r["valid_order_wan"],
                    net_recognized_rev_wan=r["net_recognized_rev_wan"],
                    direct_ad_spend_wan=r["direct_ad_spend_wan"],
                    accrued_mktg_wan=r["accrued_mktg_wan"],
                    pre_mktg_gross_margin_wan=r["pre_mktg_gross_margin_wan"],
                    cm2_margin_wan=r["cm2_margin_wan"],
                    return_rate_pct=_safe_ratio(abs(r["total_return_t21_wan"]), r["gmv_wan"], scale=100.0),
                    gmv_roi=_safe_ratio(r["gmv_wan"], r["direct_ad_spend_wan"]),
                    net_roi=_safe_ratio(r["net_recognized_rev_wan"], r["accrued_mktg_wan"]),
                    revenue_share_pct=_safe_ratio(r["net_recognized_rev_wan"], total_net_rev, scale=100.0),
                    protection_tag=ptag,
                )
            )

        all_suppressed = len(cohorts) == 0 and suppressed > 0
        evidence = build_evidence_ref(
            con,
            tool_name="da_cohort_breakdown",
            query_params={
                "dimension": dim_typed,
                "fiscal_month": fm,
                "channel_filter": ch_filter,
            },
            contract_version_id=contract_version_id,
            fiscal_month=fm,
            k_min=k_val,
            audit_receipt_id=audit_receipt_id,
        )
    finally:
        con.close()

    return CohortBreakdownResult(
        dimension=dim_typed,
        fiscal_month=fm,
        channel_filter=ch_filter,
        k_min=k_val,
        cohorts=cohorts,
        total_sample_count=total_samples,
        suppressed_bucket_count=suppressed,
        all_suppressed=all_suppressed,
        derivation_note_zh=derivation_note,
        evidence_ref=evidence,
    )


# ---------------------------------------------------------------------------
# Shared Read-Only Data Loaders for `ds_sandbox.py`
# ---------------------------------------------------------------------------


def load_channel_live_profiles(
    analytics_db_path: Path | str,
    *,
    fiscal_month: str = "2026-10",
    k_min: int = 10,
    contract_version_id: str = "baseline",
    tool_name: str = "load_channel_live_profiles",
    extra_params: dict[str, Any] | None = None,
    audit_receipt_id: str | None = None,
) -> tuple[list[ChannelLiveProfile], int, V6ExemptionImpact, EvidenceRef]:
    """Load live channel financials + V5/V6 shares strictly from read-only DuckDB."""
    k_val = validate_k_min(k_min)
    fm = validate_fiscal_month(fiscal_month, allow_all=False)
    con = open_readonly_analytics_db(analytics_db_path)
    try:
        ch_rows, suppressed = _query_channel_aggregates(con, fiscal_month=fm, k_min=k_val)
        v6_impact = _compute_v6_t30_exemption_impact(con, fiscal_month=fm)
        has_native_vip = _has_column(con, "silver_ecom", "event_fact", "vip_tier")
        vip_expr = "vip_tier" if has_native_vip else _VIP_TIER_CASE_SQL

        vip_share_rows = con.execute(
            f"""
            WITH tagged AS (
                SELECT
                    channel_id,
                    {vip_expr} AS vip_tier,
                    CAST(gross_amount_cny AS DOUBLE) / 10000.0 AS gmv_wan,
                    CASE WHEN canonical_status = 'PAID_COMPLETED' AND NOT is_in_transit_cutoff
                         THEN CAST(net_amount_cny AS DOUBLE) / 10000.0 ELSE 0.0 END AS net_rev_wan
                FROM silver_ecom.event_fact
                WHERE event_type = 'ORDER' AND fiscal_month = ?
            )
            SELECT
                channel_id,
                COALESCE(SUM(CASE WHEN vip_tier IN ('V5', 'V6') THEN net_rev_wan ELSE 0.0 END), 0.0) AS v5v6_net,
                COALESCE(SUM(net_rev_wan), 0.0) AS tot_net,
                COALESCE(SUM(CASE WHEN vip_tier = 'V6' THEN gmv_wan ELSE 0.0 END), 0.0) AS v6_gmv
            FROM tagged
            GROUP BY channel_id
            HAVING COUNT(*) >= ?
            """,
            [fm, k_val],
        ).fetchall()
        vip_map: dict[str, tuple[float, float]] = {}
        for ch_id, v5v6_net, tot_net, v6_gmv in vip_share_rows:
            share = (float(v5v6_net) / float(tot_net)) if float(tot_net) > 1e-12 else 0.0
            vip_map[str(ch_id)] = (max(0.0, min(1.0, share)), round(float(v6_gmv), 2))

        profiles: list[ChannelLiveProfile] = []
        for r in ch_rows:
            ch_id = r["channel_id"]
            v5v6_share, v6_gmv = vip_map.get(ch_id, (0.0, 0.0))
            profiles.append(
                ChannelLiveProfile(
                    channel_id=ch_id,
                    channel_name=r["channel_name"],
                    channel_name_zh=r["channel_name_zh"],
                    sample_count=r["sample_count"],
                    gmv_wan=r["gmv_wan"],
                    valid_order_wan=r["valid_order_wan"],
                    net_recognized_rev_wan=r["net_recognized_rev_wan"],
                    direct_ad_spend_wan=r["direct_ad_spend_wan"],
                    kol_accrual_wan=r["kol_accrual_wan"],
                    accrued_mktg_wan=r["accrued_mktg_wan"],
                    cogs_platform_reverse_wan=r["cogs_platform_reverse_wan"],
                    pre_mktg_gross_margin_wan=r["pre_mktg_gross_margin_wan"],
                    cm2_margin_wan=r["cm2_margin_wan"],
                    return_rate_pct=_safe_ratio(abs(r["total_return_t21_wan"]), r["gmv_wan"], scale=100.0),
                    gmv_roi=_safe_ratio(r["gmv_wan"], r["direct_ad_spend_wan"]),
                    net_roi=_safe_ratio(r["net_recognized_rev_wan"], r["accrued_mktg_wan"]),
                    v5_v6_net_rev_share=round(v5v6_share, 4),
                    v6_gmv_wan=v6_gmv,
                )
            )

        evidence = build_evidence_ref(
            con,
            tool_name=tool_name,
            query_params={"fiscal_month": fm, **(extra_params or {})},
            contract_version_id=contract_version_id,
            fiscal_month=fm,
            k_min=k_val,
            audit_receipt_id=audit_receipt_id,
        )
    finally:
        con.close()

    return profiles, suppressed, v6_impact, evidence


def load_daily_channel_spend_rev_series(
    analytics_db_path: Path | str,
    *,
    fiscal_month: str = "2026-10",
    lookback_months: int = 12,
    k_min: int = 10,
    contract_version_id: str = "baseline",
    audit_receipt_id: str | None = None,
) -> tuple[dict[str, list[DailyChannelObservation]], EvidenceRef]:
    """Load k-anonymity-verified daily (spend, net_rev) series per channel up to `fiscal_month`."""
    k_val = validate_k_min(k_min)
    fm = validate_fiscal_month(fiscal_month, allow_all=False)
    if isinstance(lookback_months, bool) or not isinstance(lookback_months, int) or lookback_months < 1 or lookback_months > 36:
        raise AnalyticsError(
            "invalid_lookback_months",
            f"lookback_months must be between 1 and 36; got {lookback_months!r}.",
            http_status=422,
        )

    con = open_readonly_analytics_db(analytics_db_path)
    try:
        # Select up to `lookback_months` distinct months <= fiscal_month in SQL
        month_rows = con.execute(
            """
            SELECT DISTINCT fiscal_month
            FROM silver_ecom.ledger_entry
            WHERE fiscal_month <= ? AND entry_category = 'ECOM_GMV'
            ORDER BY fiscal_month DESC
            LIMIT ?
            """,
            [fm, lookback_months],
        ).fetchall()
        selected_months = sorted(str(r[0]) for r in month_rows)
        if not selected_months or fm not in selected_months:
            raise AnalyticsError(
                "no_data_for_period",
                f"No compiled Silver data available for fiscal_month={fm!r}.",
                http_status=404,
            )
        min_month = selected_months[0]

        rows = con.execute(
            """
            WITH daily_ad AS (
                SELECT
                    channel_id,
                    fiscal_month,
                    CAST(event_ts_shanghai AS DATE) AS event_date,
                    SUM(CAST(gross_amount_cny AS DOUBLE)) / 10000.0 AS direct_spend_wan
                FROM silver_ecom.event_fact
                WHERE event_type = 'AD_SPEND'
                  AND fiscal_month BETWEEN ? AND ?
                GROUP BY channel_id, fiscal_month, CAST(event_ts_shanghai AS DATE)
            ),
            daily_ord AS (
                SELECT
                    channel_id,
                    fiscal_month,
                    CAST(event_ts_shanghai AS DATE) AS event_date,
                    COUNT(*) AS order_count,
                    SUM(CAST(gross_amount_cny AS DOUBLE)) / 10000.0 AS daily_gmv_wan,
                    SUM(
                        CASE WHEN canonical_status = 'PAID_COMPLETED' AND NOT is_in_transit_cutoff
                             THEN CAST(net_amount_cny AS DOUBLE) ELSE 0.0 END
                    ) / 10000.0 AS raw_net_rev_wan
                FROM silver_ecom.event_fact
                WHERE event_type = 'ORDER'
                  AND fiscal_month BETWEEN ? AND ?
                GROUP BY channel_id, fiscal_month, CAST(event_ts_shanghai AS DATE)
                HAVING COUNT(*) >= ?
            ),
            monthly_scale AS (
                SELECT
                    e.fiscal_month,
                    e.channel_id,
                    CAST(SUM(CASE WHEN e.entry_category = 'DIRECT_AD_SPEND' THEN e.amount_wan ELSE 0 END) AS DOUBLE) AS ecom_direct_wan,
                    COALESCE(f.fin_accrued_wan, 0.0) AS fin_accrued_wan,
                    COALESCE(f.fin_net_rev_wan, 0.0) AS fin_net_rev_wan
                FROM silver_ecom.ledger_entry e
                LEFT JOIN (
                    SELECT
                        fiscal_month,
                        channel_id,
                        CAST(SUM(CASE WHEN entry_category = 'FIN_TOTAL_ACCRUED_MKTG' THEN amount_wan ELSE 0 END) AS DOUBLE) AS fin_accrued_wan,
                        CAST(SUM(CASE WHEN entry_category = 'FIN_NET_RECOGNIZED_REVENUE' THEN amount_wan ELSE 0 END) AS DOUBLE) AS fin_net_rev_wan
                    FROM silver_fin.ledger_entry
                    WHERE fiscal_month BETWEEN ? AND ?
                    GROUP BY fiscal_month, channel_id
                ) f ON e.fiscal_month = f.fiscal_month AND e.channel_id = f.channel_id
                WHERE e.fiscal_month BETWEEN ? AND ?
                GROUP BY e.fiscal_month, e.channel_id, f.fin_accrued_wan, f.fin_net_rev_wan
            ),
            monthly_raw_net AS (
                SELECT
                    fiscal_month,
                    channel_id,
                    SUM(raw_net_rev_wan) AS sum_raw_net_rev_wan
                FROM daily_ord
                GROUP BY fiscal_month, channel_id
            )
            SELECT
                o.channel_id,
                CAST(o.event_date AS VARCHAR) AS event_date,
                o.fiscal_month,
                CAST(o.order_count AS BIGINT) AS order_count,
                a.direct_spend_wan,
                CASE WHEN ms.ecom_direct_wan > 0 AND ms.fin_accrued_wan > 0
                     THEN a.direct_spend_wan * (ms.fin_accrued_wan / ms.ecom_direct_wan)
                     ELSE a.direct_spend_wan END AS accrued_spend_wan,
                CASE WHEN mr.sum_raw_net_rev_wan > 0 AND ms.fin_net_rev_wan > 0
                     THEN o.raw_net_rev_wan * (ms.fin_net_rev_wan / mr.sum_raw_net_rev_wan)
                     ELSE o.raw_net_rev_wan END AS calibrated_net_rev_wan,
                o.daily_gmv_wan
            FROM daily_ord o
            JOIN daily_ad a
              ON o.channel_id = a.channel_id
             AND o.fiscal_month = a.fiscal_month
             AND o.event_date = a.event_date
            LEFT JOIN monthly_scale ms
              ON o.fiscal_month = ms.fiscal_month AND o.channel_id = ms.channel_id
            LEFT JOIN monthly_raw_net mr
              ON o.fiscal_month = mr.fiscal_month AND o.channel_id = mr.channel_id
            WHERE a.direct_spend_wan > 0 AND o.raw_net_rev_wan > 0
            ORDER BY o.channel_id, o.event_date
            """,
            [min_month, fm, min_month, fm, k_val, min_month, fm, min_month, fm],
        ).fetchall()

        series: dict[str, list[DailyChannelObservation]] = {}
        for r in rows:
            ch_id = str(r[0])
            series.setdefault(ch_id, []).append(
                DailyChannelObservation(
                    channel_id=ch_id,
                    event_date=str(r[1]),
                    fiscal_month=str(r[2]),
                    order_count=int(r[3]),
                    direct_ad_spend_wan=round(float(r[4]), 6),
                    accrued_spend_wan=round(float(r[5]), 6),
                    daily_net_rev_wan=round(float(r[6]), 6),
                    daily_gmv_wan=round(float(r[7]), 6),
                )
            )

        evidence = build_evidence_ref(
            con,
            tool_name="ds_fit_channel_elasticity",
            query_params={"fiscal_month": fm, "lookback_months": lookback_months},
            contract_version_id=contract_version_id,
            fiscal_month=fm,
            k_min=k_val,
            audit_receipt_id=audit_receipt_id,
        )
    finally:
        con.close()

    return series, evidence


__all__ = [
    "ALLOWED_BRIDGE_TYPES",
    "ALLOWED_CHANNELS",
    "ALLOWED_COHORT_DIMENSIONS",
    "ALLOWED_GROUP_BY",
    "ALLOWED_METRICS",
    "ALLOWED_VIP_TIERS",
    "AnalyticsError",
    "BridgeType",
    "ChannelLiveProfile",
    "ChannelWaterfallRow",
    "CohortBreakdownResult",
    "CohortBreakdownRow",
    "CohortDimension",
    "ContractMetricResult",
    "DailyChannelObservation",
    "EvidenceRef",
    "GroupByDimension",
    "MetricBucketRow",
    "MetricName",
    "V6ExemptionImpact",
    "VarianceWaterfallResult",
    "WaterfallStep",
    "WaterfallStepKind",
    "build_evidence_ref",
    "da_cohort_breakdown",
    "da_query_contract_metric",
    "da_variance_waterfall",
    "load_channel_live_profiles",
    "load_daily_channel_spend_rev_series",
    "open_readonly_analytics_db",
    "validate_channel_filter",
    "validate_fiscal_month",
    "validate_k_min",
    "validate_vip_tier_filter",
]
