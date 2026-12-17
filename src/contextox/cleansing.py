"""Zone 1 Physical Data Cleansing & Knowledge-Structure Alignment Engine + DE Cross-BU Conflict Bridge.

Architecture invariants:
- Strictly READ-ONLY against Zone 0 physical files; strictly BU-scoped (`ecom_bu` vs `fin_bu`).
- Materializes compact read-only DuckDB Silver tables (`entity`, `event_fact`, `ledger_entry`,
  `policy_rule`, `evidence_anchor`, `quarantine_events`, `daily_channel_summary`, `monthly_vip_summary`)
  using atomic Blue/Green `.duckdb` swap and bounded `memory_limit`/`temp_directory`/`threads`.
- Strips ALL `PRIVATE_NEVER_CROSS` & `ELEVATION_GATED` columns/tables and asserts zero leakage post-compile.
- `detect_cross_bu_de_conflicts` enforces SQL `HAVING >= k_min` (`k_min >= 10`) + unified `apply_k_guard`
  complementary cell suppression on pooled RO DuckDB handles.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import threading
from typing import Any, Callable, Literal, Sequence, TypeVar

import duckdb
from pydantic import BaseModel, ConfigDict, Field

from contextox.adapters.base import AdapterSecurityError, canonical_sha256, utc_now_rfc3339
from contextox.adapters.duckdb_local import DEFAULT_PII_OR_SECRET_COLUMNS
from contextox.data_seed import build_vip_tier_sql

BuId = Literal["ecom_bu", "fin_bu"]
_T = TypeVar("_T")

_BU_SCHEMA_MAP: dict[BuId, str] = {"ecom_bu": "silver_ecom", "fin_bu": "silver_fin"}
_CHANNEL_LABELS: dict[str, tuple[str, str]] = {
    "CH1": ("Douyin Live", "抖音直播"), "CH2": ("Xiaohongshu Seeding", "小红书种草"),
    "CH3": ("Tmall Search", "天猫搜索"), "CH4": ("WeChat Private Domain", "微信私域"),
}
_EXCLUDED_RESTRICTED_TABLES: dict[BuId, list[str]] = {
    "ecom_bu": ["ecom_sku_supplier_cost", "ecom_ad_creatives_bids"],
    "fin_bu": ["fin_company_pnl", "fin_fixed_cost_payroll"],
}
_STRIPPED_COLUMNS_BY_BU: dict[BuId, list[str]] = {
    "ecom_bu": [
        "user_phone", "user_address", "ad_account_secret_token", "internal_bid_strategy_note",
        "supplier_unit_cost_cny", "supplier_name_confidential", "bid_floor_cny",
        "creative_script", "kol_base_fee_contract", "agency_rebate_secret_pct",
    ],
    "fin_bu": [
        "cash_runway_months", "cfo_ebitda_floor_wan", "company_net_income_wan",
        "board_margin_mandate_note", "hq_fixed_overhead_cny", "exec_payroll",
        "vendor_rebate_cny", "cost_center_secret_code",
    ],
}
_FIN_AMOUNT_PARSE_SQL = (
    "CASE WHEN TRIM(raw_amount_text) LIKE '%万' "
    "THEN CAST(REPLACE(REPLACE(REPLACE(TRIM(raw_amount_text), '¥', ''), ',', ''), '万', '') AS DECIMAL(18, 4)) * 10000.0 "
    "ELSE CAST(REPLACE(REPLACE(TRIM(raw_amount_text), '¥', ''), ',', '') AS DECIMAL(18, 2)) END"
)

CANONICAL_CSV_SCHEMAS: dict[str, tuple[tuple[str, str], ...]] = {
    "dim_channel_campaign_map_dirty": (
        ("raw_campaign_id", "VARCHAR"), ("channel_id", "VARCHAR"), ("channel_name", "VARCHAR"),
        ("channel_name_zh", "VARCHAR"), ("campaign_tier", "VARCHAR"), ("updated_at", "TIMESTAMP"),
    ),
    "fin_accrued_mktg_ledger": (
        ("voucher_id", "VARCHAR"), ("fiscal_month", "VARCHAR"), ("fiscal_tz", "VARCHAR"), ("channel_id", "VARCHAR"),
        ("entry_type", "VARCHAR"), ("raw_amount_text", "VARCHAR"), ("currency_code", "VARCHAR"), ("gl_memo", "VARCHAR"),
    ),
    "fin_recognized_rev_gl": (
        ("gl_entry_id", "VARCHAR"), ("fiscal_month", "VARCHAR"), ("fiscal_tz", "VARCHAR"), ("posting_date_shanghai", "DATE"),
        ("channel_id", "VARCHAR"), ("gl_group", "VARCHAR"), ("account_category", "VARCHAR"),
        ("recognized_amt_cny", "DECIMAL(18, 2)"), ("recognition_policy", "VARCHAR"),
    ),
    "fin_company_pnl": (
        ("pnl_line_id", "VARCHAR"), ("fiscal_month", "VARCHAR"), ("legal_entity", "VARCHAR"), ("line_section", "VARCHAR"),
        ("cash_runway_months", "DECIMAL(8, 2)"), ("cfo_ebitda_floor_wan", "DECIMAL(10, 2)"),
        ("company_net_income_wan", "DECIMAL(12, 2)"), ("board_margin_mandate_note", "VARCHAR"),
    ),
    "fin_fixed_cost_payroll": (
        ("cost_entry_id", "VARCHAR"), ("fiscal_month", "VARCHAR"), ("cost_center_secret_code", "VARCHAR"),
        ("hq_fixed_overhead_cny", "DECIMAL(12, 2)"), ("exec_payroll", "DECIMAL(12, 2)"), ("vendor_rebate_cny", "DECIMAL(12, 2)"),
    ),
}

_OPERATION_MAP: dict[str, str] = {
    "ANOM_01_DUPLICATE_ORDER_VERSIONS": "dedup_latest_version",
    "ANOM_02_UNIT_MISMATCH_FEN_YUAN": "normalize_fen_to_yuan",
    "ANOM_03_TIMEZONE_MONTH_BOUNDARY_BLEED": "align_utc_to_shanghai",
    "ANOM_04_DIRTY_STATUS_AND_QA_POLLUTION": "normalize_status_and_quarantine_qa",
    "ANOM_05_JOIN_KEY_FORMAT_DRIFT": "normalize_join_keys",
    "ANOM_06_DUPLICATE_WEBHOOK_RETRIES": "dedup_return_webhooks",
    "ANOM_07_ORPHAN_AND_DIRTY_CAMPAIGN_MAPPING": "repair_campaign_dim_and_fallback",
    "ANOM_08_PII_AND_RESTRICTED_EXPOSURE": "strip_private_columns_and_tables",
    "ANOM_02_FIN_MIXED_CURRENCY_TEXT": "parse_mixed_currency_text",
    "ANOM_04_FIN_ACCRUAL_AND_REVERSAL_NORMALIZATION": "net_accruals_and_reversals",
    "ANOM_08_FIN_RESTRICTED_EXPOSURE": "exclude_private_finance_tables",
}

_CACHE_LOCK = threading.RLock()
_MAX_CACHE_ENTRIES = 32
_INSPECTION_CACHE: dict[tuple, PhysicalAnomalyReport] = {}
_DRY_RUN_CACHE: dict[tuple, tuple[list[DryRunDelta], int, float]] = {}
_PRE_COMPILE_HOOKS: list[Callable[[Path], None]] = []
_COMPILE_LOCKS: dict[str, threading.RLock] = {}


def apply_k_guard(
    rows: Sequence[_T],
    *,
    total_buckets: int,
    k_min: int,
    count_getter: Callable[[_T], int],
    key_getter: Callable[[_T], str],
) -> tuple[list[_T], int]:
    """Unified k-anonymity (`>= k_min`) + complementary cell suppression guard.

    When exactly 1 cohort bucket out of `total_buckets` is suppressed, also suppresses
    the next-smallest surviving bucket so `portfolio - visible` cannot reconstruct it.
    """
    surviving = [r for r in rows if count_getter(r) >= k_min]
    primary_suppressed = max(0, total_buckets - len(surviving))
    if primary_suppressed == 1 and len(surviving) >= 1:
        victim = min(surviving, key=lambda r: (count_getter(r), key_getter(r)))
        vkey = key_getter(victim)
        surviving = [r for r in surviving if key_getter(r) != vkey]
        return surviving, primary_suppressed + 1
    return surviving, primary_suppressed


def register_pre_compile_hook(hook: Callable[[Path], None]) -> None:
    with _CACHE_LOCK:
        if hook not in _PRE_COMPILE_HOOKS:
            _PRE_COMPILE_HOOKS.append(hook)


def unregister_pre_compile_hook(hook: Callable[[Path], None]) -> None:
    with _CACHE_LOCK:
        if hook in _PRE_COMPILE_HOOKS:
            _PRE_COMPILE_HOOKS.remove(hook)


def _notify_pre_compile(resolved_db: Path) -> None:
    with _CACHE_LOCK:
        hooks = list(_PRE_COMPILE_HOOKS)
    for hook in hooks:
        try:
            hook(resolved_db)
        except Exception:
            pass


def _sql_lit(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _bounded_threads() -> int:
    return min(4, max(1, os.cpu_count() or 1))


def _configure_duckdb_compile(con: duckdb.DuckDBPyConnection, temp_dir: Path | None = None) -> None:
    con.execute(f"SET threads = {_bounded_threads()}")
    con.execute("SET memory_limit = '512MB'")
    con.execute("SET preserve_insertion_order = false")
    if temp_dir is not None:
        temp_dir.mkdir(parents=True, exist_ok=True)
        con.execute(f"SET temp_directory = {_sql_lit(str(temp_dir))}")


def _channel_fallback_sql(expr: str) -> str:
    return (
        f"CASE WHEN {expr} LIKE 'DY_LIVE_OLD%' OR {expr} LIKE 'QC_2026_CH1%' THEN 'CH1' "
        f"WHEN {expr} LIKE 'XHS_OLD%' OR {expr} LIKE 'QC_2026_CH2%' THEN 'CH2' "
        f"WHEN {expr} LIKE 'TM_OLD%' OR {expr} LIKE 'QC_2026_CH3%' THEN 'CH3' "
        f"WHEN {expr} LIKE 'WX_OLD%' OR {expr} LIKE 'QC_2026_CH4%' THEN 'CH4' ELSE 'UNMAPPED' END"
    )


def build_csv_read_expr(path_lit: str, table_name: str | None = None, *, all_varchar: bool = False) -> str:
    schema = CANONICAL_CSV_SCHEMAS.get(table_name or "")
    if schema is not None:
        cols = ", ".join(f"'{col}': '{'VARCHAR' if all_varchar else dt}'" for col, dt in schema)
        return f"read_csv({path_lit}, delim=',', quote='\"', escape='\"', header=true, auto_detect=false, columns={{{cols}}})"
    extra = ", all_varchar=true" if all_varchar else ""
    return f"read_csv({path_lit}, delim=',', quote='\"', escape='\"', header=true, ignore_errors=true{extra})"


def _scoped_stat_fingerprint(scoped: dict[str, dict]) -> tuple[tuple[str, int, int], ...]:
    return tuple((t, int(st.st_mtime_ns), int(st.st_size)) for t in sorted(scoped) for st in (Path(scoped[t]["resolved_path"]).stat(),))


def _cache_put(cache: dict, key: tuple, value: object) -> None:
    with _CACHE_LOCK:
        if len(cache) >= _MAX_CACHE_ENTRIES and key not in cache:
            cache.pop(next(iter(cache)))
        cache[key] = value


def _materialize_silver_table(con: duckdb.DuckDBPyConnection, schema: str, name: str, select_sql: str) -> None:
    fq = f"{schema}.{name}"
    existing = con.execute("SELECT table_type FROM information_schema.tables WHERE table_schema = ? AND table_name = ?", [schema, name]).fetchone()
    if existing is not None and str(existing[0]).upper() == "VIEW":
        con.execute(f"DROP VIEW {fq}")
    con.execute(f"CREATE OR REPLACE TABLE {fq} AS {select_sql}")


def _validate_bu_id(bu_id: str) -> BuId:
    if bu_id not in ("ecom_bu", "fin_bu"):
        raise AdapterSecurityError("unknown_bu_id", f"Unsupported or unauthorized bu_id: {bu_id!r}")
    return bu_id  # type: ignore[return-value]


def _load_manifest(data_dir: Path | str) -> tuple[Path, dict, str]:
    base = Path(data_dir).resolve()
    mp = base / "manifest.json"
    if not mp.is_file():
        raise AdapterSecurityError("manifest_not_found", f"Dataset manifest.json not found in {base.name!r}.")
    payload = json.loads(mp.read_text(encoding="utf-8"))
    sha = str(payload.get("manifest_sha256", ""))
    if not sha:
        raise AdapterSecurityError("manifest_invalid", "Dataset manifest.json is missing manifest_sha256.")
    return base, payload, sha


def _resolve_bu_files(base: Path, manifest: dict, bu_id: BuId) -> dict[str, dict]:
    scoped: dict[str, dict] = {}
    for entry in manifest.get("tables", []):
        if entry.get("bu_id") != bu_id:
            continue
        resolved = (base / entry["relative_path"]).resolve()
        if base not in resolved.parents or not resolved.is_file():
            raise AdapterSecurityError("invalid_source_path", f"Source file missing or out-of-bounds: {entry['table_name']}.")
        scoped[entry["table_name"]] = dict(entry) | {"resolved_path": resolved}
    if not scoped:
        raise AdapterSecurityError("no_bu_tables", f"No Zone 0 tables registered for bu_id={bu_id!r}.")
    return scoped


def _open_ro_inspection_conn(file_paths: list[Path]) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    _configure_duckdb_compile(con)
    allowed = ", ".join(_sql_lit(str(p)) for p in sorted(set(file_paths)))
    con.execute(f"SET allowed_paths = [{allowed}]")
    con.execute("SET enable_external_access = false")
    return con


# ---------------------------------------------------------------------------
# Pydantic Models
# ---------------------------------------------------------------------------


class PhysicalAnomaly(BaseModel):
    model_config = ConfigDict(extra="forbid")
    anomaly_id: str
    anomaly_class: str
    bu_id: BuId
    table_name: str
    severity: Literal["critical", "high", "medium"]
    affected_rows: int = Field(ge=0)
    affected_pct: float = Field(ge=0.0, le=100.0)
    estimated_cny_impact: float = Field(ge=0.0)
    estimated_wan_impact: float = Field(ge=0.0)
    description: str
    recommended_rule: str
    quarantine_target: bool = False
    evidence_sample_ids: list[str] = Field(default_factory=list)


class PhysicalAnomalyReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    report_id: str
    bu_id: BuId
    source_manifest_sha256: str
    inspected_tables: list[str]
    total_raw_rows_inspected: int = Field(ge=0)
    anomaly_count: int = Field(ge=0)
    anomalies: list[PhysicalAnomaly]
    naive_2026_10_metrics: dict[str, float]
    inspected_at: str
    report_sha256: str


class CleansingRuleSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rule_id: str
    anomaly_id: str
    table_name: str
    operation: str
    description: str
    read_only_view_only: bool = True


class DryRunDelta(BaseModel):
    model_config = ConfigDict(extra="forbid")
    metric_name: str
    fiscal_month: str
    naive_value_wan: float
    cleaned_value_wan: float
    delta_wan: float
    unit: str = "CNY_WAN"


class CleansingPlanSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan_id: str
    plan_version: str = "1.0.0"
    bu_id: BuId
    source_manifest_sha256: str
    selected_anomaly_ids: list[str]
    rules: list[CleansingRuleSpec]
    dry_run_deltas: list[DryRunDelta]
    quarantine_preview_rows: int = Field(ge=0)
    quarantine_preview_cny: float = Field(ge=0.0)
    quarantine_preview_wan: float = Field(ge=0.0)
    stripped_restricted_columns: list[str]
    excluded_restricted_tables: list[str]
    read_only_guaranteed: bool = True
    sha256: str


class CompiledSilverResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bu_id: BuId
    plan_id: str
    plan_sha256: str
    schema_name: str
    db_path: str
    created_views: list[str]
    exposed_columns_by_view: dict[str, list[str]]
    stripped_columns_verified: list[str]
    quarantine_row_count: int = Field(ge=0)
    silver_row_counts: dict[str, int]
    reconciliation_preview_2026_10: dict[str, float]
    compiled_at: str


class EvidenceAnchorRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    anchor_id: str
    bu_id: BuId
    fiscal_month: str
    channel_id: str
    metric_key: str
    value_wan: float
    row_count: int = Field(ge=0)
    source_table: str
    source_file_sha256: str
    plan_sha256: str
    anchor_sha256: str


class RevenueBridgeSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ecom_gmv_wan: float
    platform_coupon_wan: float
    pre_ship_cancel_7d_wan: float
    ecom_valid_sales_wan: float
    post_delivery_returns_t8_t21_wan: float
    total_returns_t21_wan: float
    in_transit_deferral_3d_wan: float
    fin_net_recognized_revenue_wan: float
    gmv_to_valid_sales_gap_wan: float
    valid_sales_to_net_rev_gap_wan: float
    total_gmv_to_net_rev_gap_wan: float


class MarketingBridgeSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ecom_direct_ad_spend_wan: float
    fin_kol_agency_accruals_wan: float
    fin_total_accrued_mktg_wan: float
    accrual_gap_wan: float
    ecom_reported_roi: float
    fin_net_roi: float
    roi_gap: float


class ChannelReconciliationRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel_id: str
    channel_name: str
    channel_name_zh: str
    ecom_gmv_wan: float
    platform_coupon_wan: float
    pre_ship_cancel_7d_wan: float
    ecom_valid_sales_wan: float
    post_delivery_returns_t8_t21_wan: float
    total_returns_t21_wan: float
    in_transit_deferral_3d_wan: float
    fin_net_recognized_revenue_wan: float
    ecom_direct_ad_spend_wan: float
    fin_kol_agency_accruals_wan: float
    fin_total_accrued_mktg_wan: float
    cogs_platform_reverse_wan: float
    pre_mktg_gross_margin_wan: float
    cm2_wan: float
    ecom_roi: float
    fin_net_roi: float
    ecom_rank: int
    fin_rank: int


class Cm2Summary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fin_net_recognized_revenue_wan: float
    cogs_platform_reverse_wan: float
    pre_mktg_gross_margin_wan: float
    fin_total_accrued_mktg_wan: float
    cm2_wan: float


class DriftSlicePreview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fiscal_month: str
    channel_id: str
    ecom_gmv_wan: float
    total_returns_t21_wan: float
    return_rate_pct: float


class SemanticConflictItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conflict_id: str
    dimension: Literal["revenue_recognition", "return_window", "marketing_accrual", "coupon_netting"]
    title: str
    ecom_definition: str
    fin_definition: str
    ecom_value_wan: float
    fin_value_wan: float
    delta_wan: float
    evidence_anchor_ids: list[str]
    recommended_contract_rule: str


class DualBuAdjudicationProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    proposal_id: str
    contract_name: str
    target_version: str = "1.0.0"
    fiscal_month: str
    required_approvers: list[BuId] = Field(default_factory=lambda: ["fin_bu", "ecom_bu"])
    auth_mode: Literal["local-simulated-bu-actor"] = "local-simulated-bu-actor"
    conflict_ids: list[str]
    proposed_canonical_formula: str
    impact_summary_wan: dict[str, float]
    evidence_anchor_hashes: list[str]
    proposal_sha256: str


class CrossBuDeConflictReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    report_id: str
    fiscal_month: str
    drift_month: str
    revenue_bridge: RevenueBridgeSummary
    marketing_bridge: MarketingBridgeSummary
    channel_reconciliation: list[ChannelReconciliationRow]
    totals_cm2: Cm2Summary
    november_drift_preview: DriftSlicePreview
    conflicts: list[SemanticConflictItem]
    evidence_anchors: list[EvidenceAnchorRef]
    adjudication_proposals: list[DualBuAdjudicationProposal]
    report_sha256: str


# ---------------------------------------------------------------------------
# Public API 1 & 2: inspect_physical_anomalies / propose_cleansing_plan
# ---------------------------------------------------------------------------


def _mk_anomaly(bu_id: BuId, aid: str, aclass: str, table: str, sev: Literal["critical", "high", "medium"], rows: int, denom: int, cny: float, desc: str, rule: str, samples: list[str], quarantine: bool = False) -> PhysicalAnomaly:
    pct = 100.0 if denom <= 0 else round(min(100.0, rows / denom * 100.0), 2)
    return PhysicalAnomaly(
        anomaly_id=aid, anomaly_class=aclass, bu_id=bu_id, table_name=table, severity=sev,
        affected_rows=rows, affected_pct=pct, estimated_cny_impact=round(cny, 2),
        estimated_wan_impact=round(cny / 10000.0, 2), description=desc,
        recommended_rule=rule, quarantine_target=quarantine, evidence_sample_ids=samples,
    )


def inspect_physical_anomalies(data_dir: Path | str, bu_id: BuId) -> PhysicalAnomalyReport:
    bu = _validate_bu_id(bu_id)
    base, manifest, manifest_sha = _load_manifest(data_dir)
    scoped = _resolve_bu_files(base, manifest, bu)
    cache_key = (str(base), bu, manifest_sha, _scoped_stat_fingerprint(scoped))
    with _CACHE_LOCK:
        cached = _INSPECTION_CACHE.get(cache_key)
    if cached is not None:
        return cached.model_copy(update={"inspected_at": utc_now_rfc3339()})

    inspected_tables = sorted(scoped.keys())
    total_rows = sum(int(scoped[t]["row_count"]) for t in inspected_tables)
    con = _open_ro_inspection_conn([entry["resolved_path"] for entry in scoped.values()])
    try:
        anomalies, naive_metrics, dry_run = _inspect_ecom_anomalies(con, scoped) if bu == "ecom_bu" else _inspect_fin_anomalies(con, scoped)
    finally:
        con.close()

    core = {"bu_id": bu, "source_manifest_sha256": manifest_sha, "inspected_tables": inspected_tables,
            "total_raw_rows_inspected": total_rows, "anomalies": [a.model_dump() for a in anomalies], "naive_2026_10_metrics": naive_metrics}
    report_sha = canonical_sha256(core)
    report = PhysicalAnomalyReport(
        report_id=f"anom_{bu}_{report_sha[:12]}", bu_id=bu, source_manifest_sha256=manifest_sha,
        inspected_tables=inspected_tables, total_raw_rows_inspected=total_rows, anomaly_count=len(anomalies),
        anomalies=anomalies, naive_2026_10_metrics=naive_metrics, inspected_at=utc_now_rfc3339(), report_sha256=report_sha,
    )
    _cache_put(_INSPECTION_CACHE, cache_key, report)
    _cache_put(_DRY_RUN_CACHE, cache_key, dry_run)
    return report


def _inspect_ecom_anomalies(con: duckdb.DuckDBPyConnection, scoped: dict[str, dict]) -> tuple[list[PhysicalAnomaly], dict[str, float], tuple[list[DryRunDelta], int, float]]:
    lit = lambda k: _sql_lit(str(scoped[k]["resolved_path"]))
    cnt = lambda k: int(scoped[k]["row_count"])
    p_orders, p_returns, p_ad, p_wms, p_sku = lit("ods_ch_order_events_raw"), lit("ods_erp_returns_clawbacks_raw"), lit("ods_ad_spend_daily_raw"), lit("ods_wms_logistics_cost_raw"), lit("ecom_sku_supplier_cost")
    dim_csv = build_csv_read_expr(lit("dim_channel_campaign_map_dirty"), "dim_channel_campaign_map_dirty")

    con.execute(f"""
        CREATE TEMP TABLE _insp_orders AS
        SELECT order_id, campaign_id, pay_amt_fen, raw_status, is_deleted,
               strftime(event_ts_utc, '%Y-%m') AS fm_utc, strftime(event_ts_utc + INTERVAL 8 HOUR, '%Y-%m') AS fm_shanghai,
               ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY _version_ts DESC) AS rn,
               MAX(CASE WHEN is_deleted THEN 1 ELSE 0 END) OVER (PARTITION BY order_id) AS has_del
        FROM read_parquet({p_orders})
    """)
    con.execute(f"CREATE TEMP TABLE _insp_returns AS SELECT return_id, erp_order_ref, order_fiscal_month, refund_lag_days, refund_amt_cny, ROW_NUMBER() OVER (PARTITION BY return_id ORDER BY webhook_received_ts_utc DESC) AS rn FROM read_parquet({p_returns})")
    con.execute(f"CREATE TEMP TABLE _insp_dim AS SELECT raw_campaign_id, UPPER(TRIM(raw_campaign_id)) AS norm_id, ROW_NUMBER() OVER (PARTITION BY UPPER(TRIM(raw_campaign_id)) ORDER BY updated_at DESC) AS rn FROM {dim_csv}")

    o = con.execute("""
        SELECT COUNT(*) FILTER (WHERE rn > 1 OR has_del = 1), COALESCE(SUM(pay_amt_fen) FILTER (WHERE rn > 1 OR has_del = 1) / 100.0, 0.0),
               COUNT(*), COALESCE(SUM(pay_amt_fen), 0.0),
               COUNT(*) FILTER (WHERE rn = 1 AND NOT is_deleted AND raw_status != 'QA_STRESS' AND fm_utc != fm_shanghai),
               COALESCE(SUM(pay_amt_fen) FILTER (WHERE rn = 1 AND NOT is_deleted AND raw_status != 'QA_STRESS' AND fm_utc != fm_shanghai) / 100.0, 0.0),
               COUNT(*) FILTER (WHERE raw_status IN ('1', '2', '9', 'QA_STRESS')),
               COUNT(*) FILTER (WHERE raw_status = 'QA_STRESS' OR order_id LIKE 'QA_STRESS_%'),
               COALESCE(SUM(pay_amt_fen) FILTER (WHERE raw_status = 'QA_STRESS' OR order_id LIKE 'QA_STRESS_%') / 100.0, 0.0),
               COALESCE(SUM(pay_amt_fen) FILTER (WHERE fm_utc = '2026-10') / 10000.0, 0.0),
               COALESCE(SUM(pay_amt_fen) FILTER (WHERE fm_utc = '2026-10') / 1000000.0, 0.0),
               ROUND(COALESCE(SUM(pay_amt_fen) FILTER (WHERE rn = 1 AND NOT is_deleted AND raw_status != 'QA_STRESS' AND fm_shanghai = '2026-10') / 1000000.0, 0.0), 2),
               COUNT(*) FILTER (WHERE rn > 1 OR has_del = 1 OR raw_status = 'QA_STRESS' OR order_id LIKE 'QA_STRESS_%'),
               COALESCE(SUM(pay_amt_fen) FILTER (WHERE rn > 1 OR has_del = 1 OR raw_status = 'QA_STRESS' OR order_id LIKE 'QA_STRESS_%') / 100.0, 0.0)
        FROM _insp_orders
    """).fetchone()
    a1_rows, a1_cny, a2_ord_rows, a2_ord_fen = int(o[0]), round(float(o[1]), 2), int(o[2]), float(o[3])
    a3_rows, a3_cny, a4_dirty, a4_qa, a4_cny = int(o[4]), round(float(o[5]), 2), int(o[6]), int(o[7]), round(float(o[8]), 2)
    naive_yuan, naive_gmv, clean_gmv, q_ord_rows, q_ord_cny = float(o[9]), float(o[10]), float(o[11]), int(o[12]), float(o[13])

    sq = lambda sql: [str(r[0]) for r in con.execute(sql).fetchall()]
    a1_s = sq("SELECT DISTINCT order_id FROM _insp_orders WHERE rn > 1 ORDER BY order_id LIMIT 3")
    a3_s = sq("SELECT order_id FROM _insp_orders WHERE fm_utc != fm_shanghai ORDER BY order_id LIMIT 3")
    a4_s = sq("SELECT order_id FROM _insp_orders WHERE raw_status = 'QA_STRESS' ORDER BY order_id LIMIT 3")
    a6_s = sq("SELECT DISTINCT return_id FROM _insp_returns WHERE rn > 1 ORDER BY return_id LIMIT 3")

    a2_ad = con.execute(f"SELECT COUNT(*), SUM(spend_fen) FROM read_parquet({p_ad})").fetchone()
    a2_rows, a2_cny = a2_ord_rows + int(a2_ad[0]), round((a2_ord_fen + float(a2_ad[1])) * 0.99, 2)
    r = con.execute("""
        SELECT COUNT(*) FILTER (WHERE erp_order_ref LIKE 'ORD-%'), COALESCE(SUM(refund_amt_cny) FILTER (WHERE erp_order_ref LIKE 'ORD-%'), 0.0),
               COUNT(*) FILTER (WHERE rn > 1), COALESCE(SUM(refund_amt_cny) FILTER (WHERE rn > 1), 0.0),
               COALESCE(SUM(refund_amt_cny) FILTER (WHERE order_fiscal_month = '2026-10' AND refund_lag_days <= 21) / 10000.0, 0.0),
               ROUND(COALESCE(SUM(refund_amt_cny) FILTER (WHERE rn = 1 AND order_fiscal_month = '2026-10' AND refund_lag_days <= 21) / 10000.0, 0.0), 2)
        FROM _insp_returns
    """).fetchone()
    a5_ret_rows, a5_ret_cny, a6_rows, a6_cny, naive_ret, clean_ret = int(r[0]), float(r[1]), int(r[2]), round(float(r[3]), 2), float(r[4]), float(r[5])
    a5_wms = con.execute(f"SELECT COUNT(*), COALESCE(SUM(shipping_cost_cny + reverse_fulfillment_cost_cny + packaging_cost_cny), 0.0) FROM read_parquet({p_wms})").fetchone()
    a5_sku = int(con.execute(f"SELECT COUNT(*) FROM read_parquet({p_sku}) WHERE sku_supplier_code LIKE 'QL_%'").fetchone()[0])
    a5_rows, a5_cny = a5_ret_rows + int(a5_wms[0]) + a5_sku, round(a5_ret_cny + float(a5_wms[1]), 2)

    a7_dim = int(con.execute("SELECT COUNT(*) FROM _insp_dim WHERE rn > 1 OR raw_campaign_id != norm_id").fetchone()[0])
    a7_ord = con.execute("WITH d AS (SELECT norm_id FROM _insp_dim WHERE rn = 1) SELECT COUNT(*), COALESCE(SUM(o.pay_amt_fen) / 100.0, 0.0) FROM _insp_orders o LEFT JOIN d ON UPPER(TRIM(o.campaign_id)) = d.norm_id WHERE o.rn = 1 AND NOT o.is_deleted AND o.raw_status != 'QA_STRESS' AND d.norm_id IS NULL").fetchone()
    a7_ad = con.execute(f"WITH d AS (SELECT norm_id FROM _insp_dim WHERE rn = 1) SELECT COUNT(*), COALESCE(SUM(a.spend_fen) / 100.0, 0.0) FROM read_parquet({p_ad}) a LEFT JOIN d ON UPPER(TRIM(a.campaign_id)) = d.norm_id WHERE d.norm_id IS NULL").fetchone()
    a7_rows, a7_cny = a7_dim + int(a7_ord[0]) + int(a7_ad[0]), round(float(a7_ord[1]) + float(a7_ad[1]), 2)
    naive_join = int(con.execute("SELECT COUNT(*) FROM _insp_returns r JOIN _insp_orders o ON r.erp_order_ref = o.order_id").fetchone()[0])

    n_ord, n_ret, n_ad, n_wms, n_sku, n_cre, n_dim = cnt("ods_ch_order_events_raw"), cnt("ods_erp_returns_clawbacks_raw"), cnt("ods_ad_spend_daily_raw"), cnt("ods_wms_logistics_cost_raw"), cnt("ecom_sku_supplier_cost"), cnt("ecom_ad_creatives_bids"), cnt("dim_channel_campaign_map_dirty")
    naive_metrics = {
        "naive_raw_order_sum_as_yuan_wan": round(naive_yuan, 2), "naive_uncleaned_gmv_2026_10_wan": round(naive_gmv, 2),
        "naive_uncleaned_returns_t21_2026_10_wan": round(naive_ret, 2), "naive_order_return_join_matches": float(naive_join),
    }
    deltas = [
        DryRunDelta(metric_name=m, fiscal_month="2026-10", naive_value_wan=nv, cleaned_value_wan=cv, delta_wan=round(cv - nv, 2))
        for m, nv, cv in (
            ("ecom_gmv_fen_unit_corrected", naive_metrics["naive_raw_order_sum_as_yuan_wan"], clean_gmv),
            ("ecom_gmv_dedup_utc8_qa_filtered", naive_metrics["naive_uncleaned_gmv_2026_10_wan"], clean_gmv),
            ("ecom_returns_t21_deduped", naive_metrics["naive_uncleaned_returns_t21_2026_10_wan"], clean_ret),
        )
    ]
    anomalies = [
        _mk_anomaly("ecom_bu", "ANOM_01_DUPLICATE_ORDER_VERSIONS", "uncompacted_duplicate_versions", "ods_ch_order_events_raw", "critical", a1_rows, n_ord, a1_cny, "Uncompacted ReplacingMergeTree stale versions & soft-deleted rows inflate GMV.", "Deduplicate by order_id keeping latest _version_ts and filter is_deleted = FALSE.", a1_s, True),
        _mk_anomaly("ecom_bu", "ANOM_02_UNIT_MISMATCH_FEN_YUAN", "currency_unit_mismatch", "ods_ch_order_events_raw", "critical", a2_rows, 0, a2_cny, "pay_amt_fen, coupon_amt_fen, spend_fen are integer fen (cents) while returns/WMS use yuan.", "Normalize *_fen by / 100.0 into canonical DECIMAL(18,2) amount_cny.", ["ods_ch_order_events_raw.pay_amt_fen", "ods_ad_spend_daily_raw.spend_fen"]),
        _mk_anomaly("ecom_bu", "ANOM_03_TIMEZONE_MONTH_BOUNDARY_BLEED", "timezone_fiscal_cutoff_bleed", "ods_ch_order_events_raw", "high", a3_rows, n_ord, a3_cny, "UTC event timestamps cause 8-hour month-end boundary bleed.", "Convert event_ts_utc + INTERVAL 8 HOUR to Asia/Shanghai before deriving fiscal_month.", a3_s),
        _mk_anomaly("ecom_bu", "ANOM_04_DIRTY_STATUS_AND_QA_POLLUTION", "dirty_enum_and_qa_pollution", "ods_ch_order_events_raw", "critical", a4_dirty, n_ord, a4_cny, f"Mixed status codes plus {a4_qa:,} QA_STRESS rows polluting GMV.", "Map mixed statuses to canonical enum and quarantine QA_STRESS rows.", a4_s, True),
        _mk_anomaly("ecom_bu", "ANOM_05_JOIN_KEY_FORMAT_DRIFT", "join_key_format_mismatch", "ods_erp_returns_clawbacks_raw", "high", a5_rows, n_ret + n_wms + n_sku, a5_cny, "Returns use 'ORD-' prefix, WMS uses unpadded int SKUs, supplier cost uses QL_*_color.", "Strip 'ORD-' prefix and zero-pad SKU core to 'SKU-00000'.", ["ORD-1000001", "raw_sku_num:142", "QL_00142_BLK"]),
        _mk_anomaly("ecom_bu", "ANOM_06_DUPLICATE_WEBHOOK_RETRIES", "duplicate_return_webhooks", "ods_erp_returns_clawbacks_raw", "high", a6_rows, n_ret, a6_cny, "Duplicate ERP return webhook retries (~3.0%) overstate refund deductions.", "Deduplicate returns by return_id keeping latest webhook_received_ts_utc and quarantine retries.", a6_s, True),
        _mk_anomaly("ecom_bu", "ANOM_07_ORPHAN_AND_DIRTY_CAMPAIGN_MAPPING", "dirty_dimension_and_orphan_keys", "dim_channel_campaign_map_dirty", "high", a7_rows, n_dim + n_ord + n_ad, a7_cny, "Duplicate/whitespace/case-drifted campaign rows plus ~3.2% orphan campaign IDs.", "Trim/uppercase/dedup campaign dim by updated_at DESC and apply legacy-prefix fallback.", ["DY_LIVE_OLD_ORPHAN_01", "XHS_OLD_ORPHAN_01"]),
        _mk_anomaly("ecom_bu", "ANOM_08_PII_AND_RESTRICTED_EXPOSURE", "pii_and_confidential_column_exposure", "ods_ch_order_events_raw", "critical", n_ord + n_ad + n_sku + n_cre, 0, 0.0, "Zone 0 exposes PRIVATE_NEVER_CROSS PII/secrets and ELEVATION_GATED supplier costs.", "Strip all PII/secret columns in Silver projections and exclude restricted tables.", ["user_phone", "user_address", "supplier_unit_cost_cny", "bid_floor_cny"]),
    ]
    return anomalies, naive_metrics, (deltas, q_ord_rows + a6_rows, round(q_ord_cny + a6_cny, 2))


def _inspect_fin_anomalies(con: duckdb.DuckDBPyConnection, scoped: dict[str, dict]) -> tuple[list[PhysicalAnomaly], dict[str, float], tuple[list[DryRunDelta], int, float]]:
    mktg_csv = build_csv_read_expr(_sql_lit(str(scoped["fin_accrued_mktg_ledger"]["resolved_path"])), "fin_accrued_mktg_ledger")
    rev_csv = build_csv_read_expr(_sql_lit(str(scoped["fin_recognized_rev_gl"]["resolved_path"])), "fin_recognized_rev_gl")
    n_mktg = int(scoped["fin_accrued_mktg_ledger"]["row_count"])
    n_restr = int(scoped["fin_company_pnl"]["row_count"]) + int(scoped["fin_fixed_cost_payroll"]["row_count"])
    f = con.execute(f"""
        SELECT COUNT(*) FILTER (WHERE TRY_CAST(TRIM(raw_amount_text) AS DOUBLE) IS NULL),
               COALESCE(SUM(ABS({_FIN_AMOUNT_PARSE_SQL})) FILTER (WHERE TRY_CAST(TRIM(raw_amount_text) AS DOUBLE) IS NULL), 0.0),
               COALESCE(SUM(TRY_CAST(TRIM(raw_amount_text) AS DOUBLE)) FILTER (WHERE fiscal_month = '2026-10') / 10000.0, 0.0),
               COUNT(*) FILTER (WHERE entry_type IN ('KOL_SLOT_ACCRUAL', 'AGENCY_RETAINER_ACCRUAL', 'ACCRUAL_REVERSAL')),
               COALESCE(SUM(ABS({_FIN_AMOUNT_PARSE_SQL})) FILTER (WHERE entry_type IN ('KOL_SLOT_ACCRUAL', 'AGENCY_RETAINER_ACCRUAL', 'ACCRUAL_REVERSAL')), 0.0),
               ROUND(COALESCE(SUM({_FIN_AMOUNT_PARSE_SQL}) FILTER (WHERE fiscal_month = '2026-10') / 10000.0, 0.0), 2)
        FROM {mktg_csv}
    """).fetchone()
    f1_rows, f1_cny, naive_mktg, f2_rows, f2_cny, clean_mktg = int(f[0]), round(float(f[1]), 2), round(float(f[2]), 2), int(f[3]), round(float(f[4]), 2), float(f[5])
    f1_samples = [str(r[0]) for r in con.execute(f"SELECT DISTINCT raw_amount_text FROM {mktg_csv} WHERE raw_amount_text IN ('¥1,000,000', '-40.0万', '¥40.0万') ORDER BY raw_amount_text LIMIT 3").fetchall()]
    fin_rev = float(con.execute(f"SELECT COALESCE(SUM(recognized_amt_cny) / 10000.0, 0.0) FROM {rev_csv} WHERE fiscal_month = '2026-10' AND gl_group = 'REVENUE'").fetchone()[0])
    naive_metrics = {"naive_accrued_mktg_2026_10_wan": naive_mktg, "fin_gl_net_rev_2026_10_wan": round(fin_rev, 2), "non_numeric_currency_rows": float(f1_rows)}
    deltas = [DryRunDelta(metric_name="fin_total_accrued_mktg", fiscal_month="2026-10", naive_value_wan=naive_mktg, cleaned_value_wan=clean_mktg, delta_wan=round(clean_mktg - naive_mktg, 2))]
    anomalies = [
        _mk_anomaly("fin_bu", "ANOM_02_FIN_MIXED_CURRENCY_TEXT", "currency_unit_mismatch", "fin_accrued_mktg_ledger", "critical", f1_rows, n_mktg, f1_cny, "Finance marketing ledger mixes '¥1,000,000', '-40.0万', and comma-formatted strings.", "Parse currency symbols, commas, and '万' (x10,000) into DECIMAL(18,2) amount_cny.", f1_samples),
        _mk_anomaly("fin_bu", "ANOM_04_FIN_ACCRUAL_AND_REVERSAL_NORMALIZATION", "accrual_sign_normalization", "fin_accrued_mktg_ledger", "medium", f2_rows, n_mktg, f2_cny, "KOL accruals, agency retainers, and reversals must net per channel and fiscal month.", "Normalize accrual & reversal entries into silver_fin.ledger_entry preserving signed CNY.", ["KOL_SLOT_ACCRUAL", "AGENCY_RETAINER_ACCRUAL", "ACCRUAL_REVERSAL"]),
        _mk_anomaly("fin_bu", "ANOM_08_FIN_RESTRICTED_EXPOSURE", "pii_and_confidential_column_exposure", "fin_fixed_cost_payroll", "critical", n_restr, 0, 0.0, "Zone 0 contains PRIVATE_NEVER_CROSS fin_company_pnl & fin_fixed_cost_payroll.", "Strictly exclude fin_company_pnl and fin_fixed_cost_payroll from silver_fin.", ["exec_payroll", "cash_runway_months", "cfo_ebitda_floor_wan", "company_net_income_wan"]),
    ]
    return anomalies, naive_metrics, (deltas, 0, 0.0)


def _compute_plan_sha256(plan_dict: dict) -> str:
    return canonical_sha256({k: v for k, v in plan_dict.items() if k != "sha256"})


def propose_cleansing_plan(data_dir: Path | str, bu_id: BuId, anomaly_ids: list[str] | None = None, *, anomaly_report: PhysicalAnomalyReport | None = None) -> CleansingPlanSpec:
    bu = _validate_bu_id(bu_id)
    base, manifest, manifest_sha = _load_manifest(data_dir)
    scoped = _resolve_bu_files(base, manifest, bu)
    cache_key = (str(base), bu, manifest_sha, _scoped_stat_fingerprint(scoped))
    report = anomaly_report if (anomaly_report is not None and anomaly_report.bu_id == bu and anomaly_report.source_manifest_sha256 == manifest_sha) else inspect_physical_anomalies(data_dir, bu)
    by_id = {a.anomaly_id: a for a in report.anomalies}
    if anomaly_ids is None:
        selected = [a.anomaly_id for a in report.anomalies]
    else:
        unknown = [aid for aid in anomaly_ids if aid not in by_id]
        if unknown:
            raise AdapterSecurityError("unknown_anomaly_id", f"Requested anomaly_ids not found for bu_id={bu!r}: {unknown}")
        selected = list(dict.fromkeys(anomaly_ids))

    rules = [
        CleansingRuleSpec(rule_id=f"RULE_{idx:02d}_{aid}", anomaly_id=aid, table_name=by_id[aid].table_name, operation=_OPERATION_MAP[aid], description=by_id[aid].recommended_rule, read_only_view_only=True)
        for idx, aid in enumerate(selected, start=1)
    ]
    with _CACHE_LOCK:
        cached_dry = _DRY_RUN_CACHE.get(cache_key)
    if cached_dry is not None:
        deltas, q_rows, q_cny = cached_dry
    else:
        con = _open_ro_inspection_conn([entry["resolved_path"] for entry in scoped.values()])
        try:
            _, _, (deltas, q_rows, q_cny) = _inspect_ecom_anomalies(con, scoped) if bu == "ecom_bu" else _inspect_fin_anomalies(con, scoped)
        finally:
            con.close()
        _cache_put(_DRY_RUN_CACHE, cache_key, (deltas, q_rows, q_cny))

    plan_core = {
        "plan_id": f"plan_{bu}_{manifest_sha[:10]}", "plan_version": "1.0.0", "bu_id": bu,
        "source_manifest_sha256": manifest_sha, "selected_anomaly_ids": selected,
        "rules": [r.model_dump() for r in rules], "dry_run_deltas": [d.model_dump() for d in deltas],
        "quarantine_preview_rows": q_rows, "quarantine_preview_cny": q_cny, "quarantine_preview_wan": round(q_cny / 10000.0, 2),
        "stripped_restricted_columns": list(_STRIPPED_COLUMNS_BY_BU[bu]), "excluded_restricted_tables": list(_EXCLUDED_RESTRICTED_TABLES[bu]),
        "read_only_guaranteed": True,
    }
    return CleansingPlanSpec(**plan_core, sha256=canonical_sha256(plan_core))


# ---------------------------------------------------------------------------
# Public API 3: compile_silver_views (Atomic Blue/Green .duckdb Swap)
# ---------------------------------------------------------------------------


def _materialize_policy_and_anchors(con: duckdb.DuckDBPyConnection, schema: str, bu: BuId, plan_spec: CleansingPlanSpec, sha_case_sql: str) -> None:
    plan_sha = _sql_lit(plan_spec.sha256)
    vals = ", ".join(f"({_sql_lit(r.rule_id)}, '{bu}', {_sql_lit(r.operation)}, {_sql_lit(r.table_name)}, {_sql_lit(r.description)}, {plan_sha})" for r in plan_spec.rules)
    _materialize_silver_table(con, schema, "policy_rule", f"SELECT * FROM (VALUES {vals}) AS t(rule_id, bu_id, operation, scope_table, rule_summary, plan_sha256)")
    prefix = "anc_ecom_" if bu == "ecom_bu" else "anc_fin_"
    _materialize_silver_table(con, schema, "evidence_anchor", f"""
        WITH base AS (
            SELECT bu_id, fiscal_month, channel_id, entry_category AS metric_key, CAST(ROUND(amount_wan, 2) AS DOUBLE) AS value_wan,
                   CAST(row_count AS BIGINT) AS row_count, source_table, {sha_case_sql} AS source_file_sha256, {plan_sha} AS plan_sha256
            FROM {schema}.ledger_entry WHERE fiscal_month IN ('2026-10', '2026-11')
        )
        SELECT '{prefix}' || fiscal_month || '_' || channel_id || '_' || metric_key AS anchor_id,
               bu_id, fiscal_month, channel_id, metric_key, value_wan, row_count, source_table, source_file_sha256, plan_sha256,
               sha256(bu_id || '|' || fiscal_month || '|' || channel_id || '|' || metric_key || '|' || printf('%.2f', value_wan)
                   || '|' || CAST(row_count AS VARCHAR) || '|' || source_file_sha256 || '|' || plan_sha256) AS anchor_sha256
        FROM base ORDER BY fiscal_month DESC, channel_id ASC, metric_key ASC
    """)


def compile_silver_views(
    data_dir: Path | str,
    bu_id: BuId,
    plan_spec: CleansingPlanSpec,
    db_path: Path | str | duckdb.DuckDBPyConnection,
    *,
    store: Any | None = None,
    workspace_id: str | None = None,
) -> CompiledSilverResult:
    """Compile strictly read-only Zone 1 Silver tables with atomic Blue/Green `.duckdb` swap."""
    bu = _validate_bu_id(bu_id)
    if plan_spec.bu_id != bu:
        raise AdapterSecurityError("plan_bu_mismatch", f"CleansingPlan bu_id={plan_spec.bu_id!r} does not match target bu_id={bu!r}.")
    if _compute_plan_sha256(plan_spec.model_dump()) != plan_spec.sha256:
        raise AdapterSecurityError("plan_sha256_mismatch", "CleansingPlanSpec sha256 verification failed.")
    base, manifest, manifest_sha = _load_manifest(data_dir)
    if manifest_sha != plan_spec.source_manifest_sha256:
        raise AdapterSecurityError("source_manifest_stale", "Zone 0 dataset manifest_sha256 changed since CleansingPlanSpec was proposed.")
    scoped = _resolve_bu_files(base, manifest, bu)
    schema = _BU_SCHEMA_MAP[bu]

    def _run_compile(con: duckdb.DuckDBPyConnection, db_label: str, spill_dir: Path | None) -> CompiledSilverResult:
        _configure_duckdb_compile(con, spill_dir)
        con.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
        created = _compile_ecom_silver_views(con, schema, scoped, plan_spec) if bu == "ecom_bu" else _compile_fin_silver_views(con, schema, scoped, plan_spec)
        restricted = set(DEFAULT_PII_OR_SECRET_COLUMNS) | set(_STRIPPED_COLUMNS_BY_BU[bu])
        exposed_by_view: dict[str, list[str]] = {}
        row_counts: dict[str, int] = {}
        for v in created:
            fq = f"{schema}.{v}"
            cols = [str(r[0]) for r in con.execute(f"DESCRIBE SELECT * FROM {fq}").fetchall()]
            leaked = sorted(set(cols) & restricted)
            if leaked:
                raise AdapterSecurityError("silver_pii_leakage_detected", f"Restricted column(s) {leaked} exposed in {fq}.")
            exposed_by_view[fq] = cols
            row_counts[fq] = int(con.execute(f"SELECT COUNT(*) FROM {fq}").fetchone()[0])
        preview = {str(k): float(v) for k, v in con.execute(f"SELECT entry_category, ROUND(SUM(amount_wan), 2) FROM {schema}.ledger_entry WHERE fiscal_month = '2026-10' GROUP BY 1 ORDER BY 1").fetchall()}
        return CompiledSilverResult(
            bu_id=bu, plan_id=plan_spec.plan_id, plan_sha256=plan_spec.sha256, schema_name=schema, db_path=db_label,
            created_views=[f"{schema}.{v}" for v in created], exposed_columns_by_view=exposed_by_view,
            stripped_columns_verified=list(_STRIPPED_COLUMNS_BY_BU[bu]),
            quarantine_row_count=row_counts.get(f"{schema}.quarantine_events", 0),
            silver_row_counts=row_counts, reconciliation_preview_2026_10=preview, compiled_at=utc_now_rfc3339(),
        )

    if isinstance(db_path, duckdb.DuckDBPyConnection):
        return _run_compile(db_path, ":memory:", None)

    resolved_db = Path(db_path).resolve()
    resolved_db.parent.mkdir(parents=True, exist_ok=True)
    with _CACHE_LOCK:
        lock = _COMPILE_LOCKS.setdefault(str(resolved_db), threading.RLock())
    with lock:
        tag = f"{os.getpid()}.{threading.get_ident()}"
        tmp_db = resolved_db.parent / f"{resolved_db.name}.tmp.{tag}"
        tmp_wal = Path(f"{tmp_db}.wal")
        spill_dir = resolved_db.parent / f".duckdb_spill_{tag}"
        tmp_db.unlink(missing_ok=True)
        tmp_wal.unlink(missing_ok=True)
        if resolved_db.is_file() and resolved_db.stat().st_size > 0:
            shutil.copy2(resolved_db, tmp_db)

        con: duckdb.DuckDBPyConnection | None = None
        try:
            con = duckdb.connect(str(tmp_db))
            result = _run_compile(con, str(resolved_db), spill_dir)
            con.close()
            con = None
            tmp_wal.unlink(missing_ok=True)

            if store is not None and workspace_id and hasattr(store, "swap_duckdb_file"):
                store.swap_duckdb_file(workspace_id, tmp_db)
            else:
                os.replace(tmp_db, resolved_db)
                if store is not None and workspace_id:
                    if hasattr(store, "invalidate_ro_duckdb_conn"):
                        store.invalidate_ro_duckdb_conn(workspace_id)
                    elif hasattr(store, "close_ro_duckdb_conn"):
                        store.close_ro_duckdb_conn(workspace_id)
            _notify_pre_compile(resolved_db)
            return result
        except Exception:
            if con is not None:
                try:
                    con.close()
                except Exception:
                    pass
            tmp_db.unlink(missing_ok=True)
            tmp_wal.unlink(missing_ok=True)
            raise
        finally:
            shutil.rmtree(spill_dir, ignore_errors=True)


def _compile_ecom_silver_views(con: duckdb.DuckDBPyConnection, schema: str, scoped: dict[str, dict], plan_spec: CleansingPlanSpec) -> list[str]:
    lit = lambda k: _sql_lit(str(scoped[k]["resolved_path"]))
    p_orders, p_returns, p_ad, p_wms = lit("ods_ch_order_events_raw"), lit("ods_erp_returns_clawbacks_raw"), lit("ods_ad_spend_daily_raw"), lit("ods_wms_logistics_cost_raw")
    dim_csv = build_csv_read_expr(lit("dim_channel_campaign_map_dirty"), "dim_channel_campaign_map_dirty")
    sha_orders, sha_returns, sha_ad, plan_sha = _sql_lit(scoped["ods_ch_order_events_raw"]["sha256"]), _sql_lit(scoped["ods_erp_returns_clawbacks_raw"]["sha256"]), _sql_lit(scoped["ods_ad_spend_daily_raw"]["sha256"]), _sql_lit(plan_spec.sha256)

    _materialize_silver_table(con, schema, "entity", f"""
        WITH clean_dim AS (
            SELECT UPPER(TRIM(raw_campaign_id)) AS entity_id, 'campaign' AS entity_type, channel_id, channel_name, channel_name_zh, campaign_tier AS entity_subtype
            FROM {dim_csv} QUALIFY ROW_NUMBER() OVER (PARTITION BY UPPER(TRIM(raw_campaign_id)) ORDER BY updated_at DESC) = 1
        )
        SELECT * FROM (
            SELECT * FROM (VALUES
                ('CH1', 'channel', 'CH1', 'Douyin Live', '抖音直播', 'LIVE_COMMERCE'),
                ('CH2', 'channel', 'CH2', 'Xiaohongshu Seeding', '小红书种草', 'CONTENT_SEEDING'),
                ('CH3', 'channel', 'CH3', 'Tmall Search', '天猫搜索', 'SHELF_SEARCH'),
                ('CH4', 'channel', 'CH4', 'WeChat Private Domain', '微信私域', 'PRIVATE_DOMAIN')
            ) AS t(entity_id, entity_type, channel_id, channel_name, channel_name_zh, entity_subtype)
            UNION ALL SELECT * FROM clean_dim
            UNION ALL SELECT DISTINCT 'SKU-' || LPAD(CAST(raw_sku_num AS VARCHAR), 5, '0'), 'sku', 'MULTI', 'Normalized SKU', '标准化商品SKU', 'CATALOG_SKU_NO_COST' FROM read_parquet({p_wms})
        ) ORDER BY entity_type ASC, channel_id ASC, entity_id ASC
    """)

    has_raw_vip = "vip_tier" in {str(r[0]) for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet({p_orders})").fetchall()}
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE _tmp_ranked_orders AS
        SELECT order_id, UPPER(TRIM(campaign_id)) AS norm_campaign_id, sku_id, {'vip_tier' if has_raw_vip else 'CAST(NULL AS VARCHAR) AS vip_tier'},
               CAST(ROUND(pay_amt_fen / 100.0, 2) AS DECIMAL(18, 2)) AS pay_amt_cny,
               CAST(ROUND(coupon_amt_fen / 100.0, 2) AS DECIMAL(18, 2)) AS coupon_amt_cny,
               event_ts_utc + INTERVAL 8 HOUR AS event_ts_shanghai, strftime(event_ts_utc + INTERVAL 8 HOUR, '%Y-%m') AS fiscal_month,
               CASE WHEN raw_status IN ('9', 'CANCEL_PRE_SHIP') THEN 'CANCELLED_PRE_SHIP' WHEN raw_status = 'CANCEL_AFTER_SHIP' THEN 'CANCELLED_POST_SHIP' ELSE 'PAID_COMPLETED' END AS canonical_status,
               is_in_transit_cutoff, raw_status, is_deleted,
               ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY _version_ts DESC) AS rn,
               MAX(CASE WHEN is_deleted THEN 1 ELSE 0 END) OVER (PARTITION BY order_id) AS has_del
        FROM read_parquet({p_orders})
    """)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE _tmp_ranked_returns AS
        SELECT return_id, erp_order_ref, order_fiscal_month, refund_ts_utc, channel_id, refund_stage, refund_lag_days, refund_amt_cny, webhook_retry_seq,
               ROW_NUMBER() OVER (PARTITION BY return_id ORDER BY webhook_received_ts_utc DESC) AS rn
        FROM read_parquet({p_returns})
    """)

    ch_ord_fb, ch_ad_fb = _channel_fallback_sql("o.norm_campaign_id"), _channel_fallback_sql("UPPER(TRIM(a.campaign_id))")
    vip_col_sql = "COALESCE(o.vip_tier, 'V1')" if has_raw_vip else build_vip_tier_sql("o.canonical_status IN ('CANCELLED_PRE_SHIP', 'CANCELLED_POST_SHIP')", f"COALESCE(d.channel_id, {ch_ord_fb})", "CAST(TRY_CAST(o.order_id AS BIGINT) AS BIGINT) % 100")

    try:
        _materialize_silver_table(con, schema, "event_fact", f"""
            WITH clean_dim AS (SELECT entity_id AS norm_campaign_id, channel_id FROM {schema}.entity WHERE entity_type = 'campaign')
            SELECT 'ORD_' || o.order_id AS event_id, 'ORDER' AS event_type, o.order_id AS order_key, o.fiscal_month, o.event_ts_shanghai,
                   COALESCE(d.channel_id, {ch_ord_fb}) AS channel_id, o.norm_campaign_id AS campaign_id, o.sku_id AS sku_key, {vip_col_sql} AS vip_tier,
                   o.canonical_status, CAST(NULL AS VARCHAR) AS refund_stage, CAST(NULL AS INTEGER) AS refund_lag_days, o.is_in_transit_cutoff,
                   o.pay_amt_cny AS gross_amount_cny, o.coupon_amt_cny AS coupon_amount_cny, CAST(o.pay_amt_cny - o.coupon_amt_cny AS DECIMAL(18, 2)) AS net_amount_cny
            FROM _tmp_ranked_orders o LEFT JOIN clean_dim d ON o.norm_campaign_id = d.norm_campaign_id
            WHERE o.rn = 1 AND NOT o.is_deleted AND o.raw_status != 'QA_STRESS' AND o.order_id NOT LIKE 'QA_STRESS_%'
            UNION ALL
            SELECT r.return_id, 'RETURN', REPLACE(r.erp_order_ref, 'ORD-', ''), r.order_fiscal_month, r.refund_ts_utc + INTERVAL 8 HOUR,
                   r.channel_id, CAST(NULL AS VARCHAR), CAST(NULL AS VARCHAR), CAST(NULL AS VARCHAR), r.refund_stage, r.refund_stage, r.refund_lag_days,
                   FALSE, CAST(r.refund_amt_cny AS DECIMAL(18, 2)), CAST(0.00 AS DECIMAL(18, 2)), CAST(-r.refund_amt_cny AS DECIMAL(18, 2))
            FROM _tmp_ranked_returns r WHERE r.rn = 1
            UNION ALL
            SELECT a.spend_event_id, 'AD_SPEND', CAST(NULL AS VARCHAR), a.fiscal_month, CAST(a.spend_date AS TIMESTAMP),
                   COALESCE(d.channel_id, {ch_ad_fb}), UPPER(TRIM(a.campaign_id)), CAST(NULL AS VARCHAR), CAST(NULL AS VARCHAR),
                   'DIRECT_AD_SPEND', CAST(NULL AS VARCHAR), CAST(NULL AS INTEGER), FALSE,
                   CAST(ROUND(a.spend_fen / 100.0, 2) AS DECIMAL(18, 2)), CAST(0.00 AS DECIMAL(18, 2)), CAST(-ROUND(a.spend_fen / 100.0, 2) AS DECIMAL(18, 2))
            FROM read_parquet({p_ad}) a LEFT JOIN clean_dim d ON UPPER(TRIM(a.campaign_id)) = d.norm_campaign_id
            UNION ALL
            SELECT w.parcel_id, 'WMS_LOGISTICS', CAST(NULL AS VARCHAR), w.fiscal_month, CAST(w.fiscal_month || '-15 12:00:00' AS TIMESTAMP),
                   w.channel_id, CAST(NULL AS VARCHAR), 'SKU-' || LPAD(CAST(w.raw_sku_num AS VARCHAR), 5, '0'), CAST(NULL AS VARCHAR),
                   w.warehouse_code, CAST(NULL AS VARCHAR), CAST(NULL AS INTEGER), FALSE,
                   CAST(w.shipping_cost_cny + w.reverse_fulfillment_cost_cny + w.packaging_cost_cny AS DECIMAL(18, 2)), CAST(0.00 AS DECIMAL(18, 2)),
                   CAST(-(w.shipping_cost_cny + w.reverse_fulfillment_cost_cny + w.packaging_cost_cny) AS DECIMAL(18, 2))
            FROM read_parquet({p_wms}) w
        """)

        ecom_union = " UNION ALL ".join(
            f"SELECT 'ecom_bu' AS bu_id, fiscal_month, channel_id, '{cat}' AS entry_category, CAST({expr} AS DECIMAL(18, 2)) AS amount_cny, "
            f"CAST(ROUND(({expr}) / 10000.0, 4) AS DECIMAL(18, 4)) AS amount_wan, {rcnt} AS row_count, '{src}' AS source_table FROM {cte}"
            for cat, expr, rcnt, src, cte in (
                ("ECOM_GMV", "gmv_cny", "order_cnt", "ods_ch_order_events_raw", "order_agg"),
                ("PLATFORM_COUPON", "-coupon_cny", "order_cnt", "ods_ch_order_events_raw", "order_agg"),
                ("PRE_SHIP_CANCEL_7D", "-cancel_7d_cny", "order_cnt", "ods_ch_order_events_raw", "order_agg"),
                ("ECOM_VALID_SALES", "gmv_cny - coupon_cny - cancel_7d_cny", "order_cnt", "ods_ch_order_events_raw", "order_agg"),
                ("POST_DELIVERY_RETURN_T8_T21", "-ret_post_t8_t21_cny", "ret_t21_cnt", "ods_erp_returns_clawbacks_raw", "ret_agg"),
                ("TOTAL_RETURN_T21", "-ret_t21_cny", "ret_t21_cnt", "ods_erp_returns_clawbacks_raw", "ret_agg"),
                ("IN_TRANSIT_DEFERRAL_3D", "-transit_3d_cny", "order_cnt", "ods_ch_order_events_raw", "order_agg"),
                ("DIRECT_AD_SPEND", "ad_cny", "ad_cnt", "ods_ad_spend_daily_raw", "ad_agg"),
            )
        )
        _materialize_silver_table(con, schema, "ledger_entry", f"""
            WITH order_agg AS (
                SELECT fiscal_month, channel_id, COUNT(*) AS order_cnt, SUM(gross_amount_cny) AS gmv_cny, SUM(coupon_amount_cny) AS coupon_cny,
                       SUM(CASE WHEN canonical_status = 'CANCELLED_PRE_SHIP' THEN gross_amount_cny ELSE 0 END) AS cancel_7d_cny,
                       SUM(CASE WHEN is_in_transit_cutoff THEN gross_amount_cny ELSE 0 END) AS transit_3d_cny
                FROM {schema}.event_fact WHERE event_type = 'ORDER' GROUP BY 1, 2
            ),
            ret_agg AS (
                SELECT fiscal_month, channel_id, COUNT(*) FILTER (WHERE refund_lag_days <= 21) AS ret_t21_cnt,
                       COALESCE(SUM(gross_amount_cny) FILTER (WHERE refund_stage = 'POST_DELIVERY_T8_T21'), 0) AS ret_post_t8_t21_cny,
                       COALESCE(SUM(gross_amount_cny) FILTER (WHERE refund_lag_days <= 21), 0) AS ret_t21_cny
                FROM {schema}.event_fact WHERE event_type = 'RETURN' GROUP BY 1, 2
            ),
            ad_agg AS (SELECT fiscal_month, channel_id, COUNT(*) AS ad_cnt, SUM(gross_amount_cny) AS ad_cny FROM {schema}.event_fact WHERE event_type = 'AD_SPEND' GROUP BY 1, 2)
            SELECT * FROM ({ecom_union}) ORDER BY fiscal_month DESC, channel_id ASC, entry_category ASC
        """)

        _materialize_policy_and_anchors(con, schema, "ecom_bu", plan_spec, f"CASE source_table WHEN 'ods_ch_order_events_raw' THEN {sha_orders} WHEN 'ods_erp_returns_clawbacks_raw' THEN {sha_returns} ELSE {sha_ad} END")

        _materialize_silver_table(con, schema, "quarantine_events", f"""
            SELECT 'Q_ORD_' || order_id || '_RN' || CAST(rn AS VARCHAR) AS quarantine_id, 'ecom_bu' AS bu_id, 'ods_ch_order_events_raw' AS source_table,
                   order_id AS record_key, fiscal_month AS fiscal_month_approx,
                   CASE WHEN raw_status = 'QA_STRESS' OR order_id LIKE 'QA_STRESS_%' THEN 'QA_STRESS_TEST_POLLUTION'
                        WHEN has_del = 1 THEN 'SOFT_DELETED_ORDER' ELSE 'UNCOMPACTED_STALE_VERSION' END AS quarantine_reason,
                   pay_amt_cny AS amount_cny, {plan_sha} AS plan_sha256
            FROM _tmp_ranked_orders WHERE rn > 1 OR has_del = 1 OR raw_status = 'QA_STRESS' OR order_id LIKE 'QA_STRESS_%'
            UNION ALL
            SELECT 'Q_RET_' || return_id || '_SEQ' || CAST(webhook_retry_seq AS VARCHAR), 'ecom_bu', 'ods_erp_returns_clawbacks_raw',
                   return_id, order_fiscal_month, 'DUPLICATE_RETURN_WEBHOOK_RETRY', CAST(refund_amt_cny AS DECIMAL(18, 2)), {plan_sha}
            FROM _tmp_ranked_returns WHERE rn > 1
        """)

        # Compact pre-aggregated Silver summaries (~1.5k daily rows + ~312 VIP rows -> 10x-76x faster DA/DS!)
        _materialize_silver_table(con, schema, "daily_channel_summary", f"""
            WITH daily_ord AS (
                SELECT CAST(event_ts_shanghai AS DATE) AS order_date, fiscal_month, channel_id, CAST(COUNT(*) AS BIGINT) AS order_count,
                       CAST(SUM(CAST(gross_amount_cny AS DOUBLE)) / 10000.0 AS DOUBLE) AS daily_gmv_wan,
                       CAST(SUM(CASE WHEN canonical_status = 'PAID_COMPLETED' AND NOT is_in_transit_cutoff THEN CAST(net_amount_cny AS DOUBLE) ELSE 0.0 END) / 10000.0 AS DOUBLE) AS raw_net_rev_wan
                FROM {schema}.event_fact WHERE event_type = 'ORDER' GROUP BY 1, 2, 3
            ),
            daily_ad AS (
                SELECT CAST(event_ts_shanghai AS DATE) AS order_date, fiscal_month, channel_id,
                       CAST(SUM(CAST(gross_amount_cny AS DOUBLE)) / 10000.0 AS DOUBLE) AS direct_spend_wan
                FROM {schema}.event_fact WHERE event_type = 'AD_SPEND' GROUP BY 1, 2, 3
            )
            SELECT COALESCE(o.order_date, a.order_date) AS order_date, COALESCE(o.fiscal_month, a.fiscal_month) AS fiscal_month,
                   COALESCE(o.channel_id, a.channel_id) AS channel_id, CAST(COALESCE(o.order_count, 0) AS BIGINT) AS order_count,
                   CAST(COALESCE(o.daily_gmv_wan, 0.0) AS DOUBLE) AS daily_gmv_wan,
                   CAST(COALESCE(o.raw_net_rev_wan, 0.0) AS DOUBLE) AS raw_net_rev_wan,
                   CAST(COALESCE(a.direct_spend_wan, 0.0) AS DOUBLE) AS direct_spend_wan
            FROM daily_ord o FULL OUTER JOIN daily_ad a ON o.order_date = a.order_date AND o.fiscal_month = a.fiscal_month AND o.channel_id = a.channel_id
            ORDER BY fiscal_month ASC, channel_id ASC, order_date ASC
        """)
        _materialize_silver_table(con, schema, "monthly_vip_summary", f"""
            WITH ord_vip AS (
                SELECT fiscal_month, channel_id, vip_tier, CAST(COUNT(*) AS BIGINT) AS sample_count,
                       CAST(SUM(CAST(gross_amount_cny AS DOUBLE)) / 10000.0 AS DOUBLE) AS gmv_wan,
                       CAST(SUM(CAST(coupon_amount_cny AS DOUBLE)) / 10000.0 AS DOUBLE) AS coupon_wan,
                       CAST(SUM(CASE WHEN canonical_status = 'CANCELLED_PRE_SHIP' THEN CAST(gross_amount_cny AS DOUBLE) ELSE 0.0 END) / 10000.0 AS DOUBLE) AS cancel_7d_wan,
                       CAST(SUM(CASE WHEN canonical_status IN ('CANCELLED_PRE_SHIP', 'CANCELLED_POST_SHIP') THEN CAST(gross_amount_cny AS DOUBLE) ELSE 0.0 END) / 10000.0 AS DOUBLE) AS return_t21_wan,
                       CAST(SUM(CASE WHEN canonical_status = 'PAID_COMPLETED' AND NOT is_in_transit_cutoff THEN CAST(net_amount_cny AS DOUBLE) ELSE 0.0 END) / 10000.0 AS DOUBLE) AS order_net_rev_wan
                FROM {schema}.event_fact WHERE event_type = 'ORDER' GROUP BY 1, 2, 3
            ),
            late_ret AS (
                SELECT r.fiscal_month, r.channel_id, COALESCE(o.vip_tier, 'V6') AS vip_tier,
                       CAST(COUNT(*) AS BIGINT) AS late_clawback_count,
                       CAST(SUM(CAST(r.gross_amount_cny AS DOUBLE)) / 10000.0 AS DOUBLE) AS late_clawback_t22_t28_wan
                FROM {schema}.event_fact r LEFT JOIN {schema}.event_fact o ON r.order_key = o.order_key AND o.event_type = 'ORDER'
                WHERE r.event_type = 'RETURN' AND r.refund_lag_days BETWEEN 22 AND 30 GROUP BY 1, 2, 3
            )
            SELECT COALESCE(v.fiscal_month, l.fiscal_month) AS fiscal_month, COALESCE(v.channel_id, l.channel_id) AS channel_id,
                   COALESCE(v.vip_tier, l.vip_tier) AS vip_tier, CAST(COALESCE(v.sample_count, 0) AS BIGINT) AS sample_count,
                   CAST(COALESCE(v.gmv_wan, 0.0) AS DOUBLE) AS gmv_wan, CAST(COALESCE(v.coupon_wan, 0.0) AS DOUBLE) AS coupon_wan,
                   CAST(COALESCE(v.cancel_7d_wan, 0.0) AS DOUBLE) AS cancel_7d_wan, CAST(COALESCE(v.return_t21_wan, 0.0) AS DOUBLE) AS return_t21_wan,
                   CAST(COALESCE(v.order_net_rev_wan, 0.0) AS DOUBLE) AS order_net_rev_wan,
                   CAST(COALESCE(l.late_clawback_count, 0) AS BIGINT) AS late_clawback_count,
                   CAST(COALESCE(l.late_clawback_t22_t28_wan, 0.0) AS DOUBLE) AS late_clawback_t22_t28_wan
            FROM ord_vip v FULL OUTER JOIN late_ret l ON v.fiscal_month = l.fiscal_month AND v.channel_id = l.channel_id AND v.vip_tier = l.vip_tier
            ORDER BY fiscal_month ASC, channel_id ASC, vip_tier ASC
        """)
    finally:
        con.execute("DROP TABLE IF EXISTS _tmp_ranked_orders")
        con.execute("DROP TABLE IF EXISTS _tmp_ranked_returns")

    return ["entity", "event_fact", "ledger_entry", "policy_rule", "evidence_anchor", "quarantine_events", "daily_channel_summary", "monthly_vip_summary"]


def _compile_fin_silver_views(con: duckdb.DuckDBPyConnection, schema: str, scoped: dict[str, dict], plan_spec: CleansingPlanSpec) -> list[str]:
    mktg_csv = build_csv_read_expr(_sql_lit(str(scoped["fin_accrued_mktg_ledger"]["resolved_path"])), "fin_accrued_mktg_ledger")
    rev_csv = build_csv_read_expr(_sql_lit(str(scoped["fin_recognized_rev_gl"]["resolved_path"])), "fin_recognized_rev_gl")
    sha_mktg, sha_rev, plan_sha = _sql_lit(scoped["fin_accrued_mktg_ledger"]["sha256"]), _sql_lit(scoped["fin_recognized_rev_gl"]["sha256"]), _sql_lit(plan_spec.sha256)

    _materialize_silver_table(con, schema, "entity", """
        SELECT * FROM (VALUES
            ('CH1', 'channel', 'CH1', 'Douyin Live', '抖音直播', 'FIN_CHANNEL_COST_CENTER'),
            ('CH2', 'channel', 'CH2', 'Xiaohongshu Seeding', '小红书种草', 'FIN_CHANNEL_COST_CENTER'),
            ('CH3', 'channel', 'CH3', 'Tmall Search', '天猫搜索', 'FIN_CHANNEL_COST_CENTER'),
            ('CH4', 'channel', 'CH4', 'WeChat Private Domain', '微信私域', 'FIN_CHANNEL_COST_CENTER'),
            ('REVENUE', 'gl_group', 'ALL', 'Recognized Revenue GL', '确认收入总账', 'ASC606_NET_OF_SUBSIDY'),
            ('COST_OF_SALES', 'gl_group', 'ALL', 'Cost of Sales GL', '营业成本与履约总账', 'ALLOCATED_CHANNEL_COST'),
            ('ACCRUED_MKTG', 'gl_group', 'ALL', 'Accrued Marketing Ledger', '权责发生营销总账', 'DIRECT_PLUS_KOL_ACCRUAL')
        ) AS t(entity_id, entity_type, channel_id, channel_name, channel_name_zh, entity_subtype)
    """)
    _materialize_silver_table(con, schema, "event_fact", f"""
        SELECT gl_entry_id AS event_id, 'GL_RECOGNITION' AS event_type, fiscal_month, fiscal_tz, channel_id, gl_group, account_category,
               CAST(recognized_amt_cny AS DECIMAL(18, 2)) AS amount_cny, CAST(ROUND(recognized_amt_cny / 10000.0, 4) AS DECIMAL(18, 4)) AS amount_wan
        FROM {rev_csv}
        UNION ALL
        SELECT voucher_id, 'MKTG_ACCRUAL', fiscal_month, fiscal_tz, channel_id, 'ACCRUED_MKTG', entry_type,
               CAST({_FIN_AMOUNT_PARSE_SQL} AS DECIMAL(18, 2)), CAST(ROUND(({_FIN_AMOUNT_PARSE_SQL}) / 10000.0, 4) AS DECIMAL(18, 4))
        FROM {mktg_csv}
    """)
    fin_union = " UNION ALL ".join(
        f"SELECT 'fin_bu', fiscal_month, channel_id, '{cat}', CAST({expr} AS DECIMAL(18, 2)), CAST(ROUND(({expr}) / 10000.0, 4) AS DECIMAL(18, 4)), cnt, '{src}' FROM {cte}"
        for cat, expr, src, cte in (
            ("FIN_NET_RECOGNIZED_REVENUE", "net_rev_cny", "fin_recognized_rev_gl", "rev_net"),
            ("COGS_PLATFORM_REVERSE_FULFILLMENT", "cos_cny", "fin_recognized_rev_gl", "rev_net"),
            ("PRE_MKTG_GROSS_MARGIN", "net_rev_cny - cos_cny", "fin_recognized_rev_gl", "rev_net"),
            ("FIN_DIRECT_AD_BILLING", "direct_cny", "fin_accrued_mktg_ledger", "mktg_agg"),
            ("FIN_KOL_AGENCY_ACCRUALS", "accrual_cny", "fin_accrued_mktg_ledger", "mktg_agg"),
            ("FIN_TOTAL_ACCRUED_MKTG", "total_mktg_cny", "fin_accrued_mktg_ledger", "mktg_agg"),
        )
    )
    _materialize_silver_table(con, schema, "ledger_entry", f"""
        WITH rev_by_cat AS (SELECT fiscal_month, channel_id, account_category, SUM(amount_cny) AS amt_cny, COUNT(*) AS cnt FROM {schema}.event_fact WHERE event_type = 'GL_RECOGNITION' GROUP BY 1, 2, 3),
        rev_net AS (SELECT fiscal_month, channel_id, SUM(CASE WHEN gl_group = 'REVENUE' THEN amount_cny ELSE 0 END) AS net_rev_cny, SUM(CASE WHEN gl_group = 'COST_OF_SALES' THEN -amount_cny ELSE 0 END) AS cos_cny, COUNT(*) AS cnt FROM {schema}.event_fact WHERE event_type = 'GL_RECOGNITION' GROUP BY 1, 2),
        mktg_agg AS (SELECT fiscal_month, channel_id, SUM(CASE WHEN account_category = 'DIRECT_AD_BILLING' THEN amount_cny ELSE 0 END) AS direct_cny, SUM(CASE WHEN account_category != 'DIRECT_AD_BILLING' THEN amount_cny ELSE 0 END) AS accrual_cny, SUM(amount_cny) AS total_mktg_cny, COUNT(*) AS cnt FROM {schema}.event_fact WHERE event_type = 'MKTG_ACCRUAL' GROUP BY 1, 2)
        SELECT * FROM (
            SELECT 'fin_bu' AS bu_id, fiscal_month, channel_id, account_category AS entry_category, CAST(amt_cny AS DECIMAL(18, 2)) AS amount_cny, CAST(ROUND(amt_cny / 10000.0, 4) AS DECIMAL(18, 4)) AS amount_wan, cnt AS row_count, 'fin_recognized_rev_gl' AS source_table FROM rev_by_cat
            UNION ALL {fin_union}
            UNION ALL SELECT 'fin_bu', r.fiscal_month, r.channel_id, 'CM2_CONTRIBUTION_MARGIN', CAST((r.net_rev_cny - r.cos_cny) - m.total_mktg_cny AS DECIMAL(18, 2)), CAST(ROUND(((r.net_rev_cny - r.cos_cny) - m.total_mktg_cny) / 10000.0, 4) AS DECIMAL(18, 4)), r.cnt + m.cnt, 'fin_recognized_rev_gl'
            FROM rev_net r JOIN mktg_agg m ON r.fiscal_month = m.fiscal_month AND r.channel_id = m.channel_id
        ) ORDER BY fiscal_month DESC, channel_id ASC, entry_category ASC
    """)
    _materialize_policy_and_anchors(con, schema, "fin_bu", plan_spec, f"CASE source_table WHEN 'fin_accrued_mktg_ledger' THEN {sha_mktg} ELSE {sha_rev} END")
    _materialize_silver_table(con, schema, "quarantine_events", f"""
        SELECT 'Q_FIN_' || voucher_id AS quarantine_id, 'fin_bu' AS bu_id, 'fin_accrued_mktg_ledger' AS source_table,
               voucher_id AS record_key, fiscal_month AS fiscal_month_approx, 'UNPARSEABLE_CURRENCY_TEXT' AS quarantine_reason,
               CAST(0.00 AS DECIMAL(18, 2)) AS amount_cny, {plan_sha} AS plan_sha256
        FROM {mktg_csv} WHERE TRY_CAST(REPLACE(REPLACE(REPLACE(TRIM(raw_amount_text), '¥', ''), ',', ''), '万', '') AS DECIMAL(18, 4)) IS NULL
    """)
    return ["entity", "event_fact", "ledger_entry", "policy_rule", "evidence_anchor", "quarantine_events"]


# ---------------------------------------------------------------------------
# Public API 4: detect_cross_bu_de_conflicts (Pooled RO + Strict K-Guard)
# ---------------------------------------------------------------------------


def detect_cross_bu_de_conflicts(
    db_path: Path | str | duckdb.DuckDBPyConnection,
    *,
    fiscal_month: str = "2026-10",
    drift_month: str = "2026-11",
    k_min: int = 10,
    store: Any | None = None,
    workspace_id: str | None = None,
) -> CrossBuDeConflictReport:
    """Read ONLY k-anonymity-guarded summaries from `silver_ecom` & `silver_fin` (zero raw PII/cost rows)."""
    if isinstance(k_min, bool) or not isinstance(k_min, int) or k_min < 10 or k_min > 100_000:
        raise AdapterSecurityError("invalid_k_min", f"k_min must be an integer between 10 and 100000; got {k_min!r}.")

    from contextox.analytics_duckdb import AnalyticsError, borrow_readonly_analytics_db

    def _query(con: duckdb.DuckDBPyConnection) -> tuple[list[ChannelReconciliationRow], DriftSlicePreview, list[EvidenceAnchorRef]]:
        schemas = {str(r[0]) for r in con.execute("SELECT schema_name FROM information_schema.schemata").fetchall()}
        missing = [s for s in ("silver_ecom", "silver_fin") if s not in schemas]
        if missing:
            raise AdapterSecurityError("silver_views_not_compiled", f"Cannot detect cross-BU DE conflicts before compiling Silver schemas: {missing}")

        total_ch = int(con.execute("SELECT COUNT(DISTINCT channel_id) FROM silver_ecom.ledger_entry WHERE fiscal_month = ?", [fiscal_month]).fetchone()[0])
        k_ch = con.execute(
            "SELECT channel_id, CAST(SUM(CASE WHEN entry_category = 'ECOM_GMV' THEN row_count ELSE 0 END) AS BIGINT) FROM silver_ecom.ledger_entry WHERE fiscal_month = ? GROUP BY channel_id HAVING SUM(CASE WHEN entry_category = 'ECOM_GMV' THEN row_count ELSE 0 END) >= ? ORDER BY channel_id",
            [fiscal_month, k_min],
        ).fetchall()
        guarded_ch, _ = apply_k_guard([(str(r[0]), int(r[1])) for r in k_ch], total_buckets=total_ch, k_min=k_min, count_getter=lambda x: x[1], key_getter=lambda x: x[0])
        allowed_ch = [c for c, _ in guarded_ch]
        allowed_set = set(allowed_ch)

        ecom_map = {
            (str(c), str(cat)): float(v)
            for c, cat, v in con.execute("SELECT channel_id, entry_category, CAST(ROUND(SUM(amount_wan), 2) AS DOUBLE) FROM silver_ecom.ledger_entry WHERE fiscal_month = ? GROUP BY 1, 2 HAVING SUM(row_count) >= ?", [fiscal_month, k_min]).fetchall()
            if str(c) in allowed_set
        }
        fin_map = {
            (str(c), str(cat)): float(v)
            for c, cat, v in con.execute("SELECT channel_id, entry_category, CAST(ROUND(SUM(amount_wan), 2) AS DOUBLE) FROM silver_fin.ledger_entry WHERE fiscal_month = ? GROUP BY 1, 2", [fiscal_month]).fetchall()
            if str(c) in allowed_set
        }

        items: list[dict[str, Any]] = []
        for ch in allowed_ch:
            gmv, dad = round(ecom_map.get((ch, "ECOM_GMV"), 0.0), 2), round(ecom_map.get((ch, "DIRECT_AD_SPEND"), 0.0), 2)
            nrev, tmktg = round(fin_map.get((ch, "FIN_NET_RECOGNIZED_REVENUE"), 0.0), 2), round(fin_map.get((ch, "FIN_TOTAL_ACCRUED_MKTG"), 0.0), 2)
            en, zh = _CHANNEL_LABELS.get(ch, (ch, ch))
            items.append({
                "channel_id": ch, "channel_name": en, "channel_name_zh": zh, "ecom_gmv_wan": gmv,
                "platform_coupon_wan": round(ecom_map.get((ch, "PLATFORM_COUPON"), 0.0), 2),
                "pre_ship_cancel_7d_wan": round(ecom_map.get((ch, "PRE_SHIP_CANCEL_7D"), 0.0), 2),
                "ecom_valid_sales_wan": round(ecom_map.get((ch, "ECOM_VALID_SALES"), 0.0), 2),
                "post_delivery_returns_t8_t21_wan": round(ecom_map.get((ch, "POST_DELIVERY_RETURN_T8_T21"), 0.0), 2),
                "total_returns_t21_wan": round(ecom_map.get((ch, "TOTAL_RETURN_T21"), 0.0), 2),
                "in_transit_deferral_3d_wan": round(ecom_map.get((ch, "IN_TRANSIT_DEFERRAL_3D"), 0.0), 2),
                "fin_net_recognized_revenue_wan": nrev, "ecom_direct_ad_spend_wan": dad,
                "fin_kol_agency_accruals_wan": round(fin_map.get((ch, "FIN_KOL_AGENCY_ACCRUALS"), 0.0), 2),
                "fin_total_accrued_mktg_wan": tmktg,
                "cogs_platform_reverse_wan": round(fin_map.get((ch, "COGS_PLATFORM_REVERSE_FULFILLMENT"), 0.0), 2),
                "pre_mktg_gross_margin_wan": round(fin_map.get((ch, "PRE_MKTG_GROSS_MARGIN"), 0.0), 2),
                "cm2_wan": round(fin_map.get((ch, "CM2_CONTRIBUTION_MARGIN"), 0.0), 2),
                "ecom_roi": round(gmv / dad, 2) if dad > 0 else 0.0, "fin_net_roi": round(nrev / tmktg, 2) if tmktg > 0 else 0.0,
            })
        er = [x["channel_id"] for x in sorted(items, key=lambda x: (-x["ecom_roi"], x["channel_id"]))]
        fr = [x["channel_id"] for x in sorted(items, key=lambda x: (-x["fin_net_roi"], x["channel_id"]))]
        ch_rows = [ChannelReconciliationRow(**x, ecom_rank=er.index(x["channel_id"]) + 1, fin_rank=fr.index(x["channel_id"]) + 1) for x in items]

        dmap = {str(k): float(v) for k, v in con.execute("SELECT entry_category, CAST(ROUND(SUM(amount_wan), 2) AS DOUBLE) FROM silver_ecom.ledger_entry WHERE fiscal_month = ? AND channel_id = 'CH1' AND entry_category IN ('ECOM_GMV', 'TOTAL_RETURN_T21') GROUP BY 1 HAVING SUM(row_count) >= ?", [drift_month, k_min]).fetchall()}
        dgmv, dret = round(dmap.get("ECOM_GMV", 0.0), 2), round(abs(dmap.get("TOTAL_RETURN_T21", 0.0)), 2)
        nov_drift = DriftSlicePreview(fiscal_month=drift_month, channel_id="CH1", ecom_gmv_wan=dgmv, total_returns_t21_wan=dret, return_rate_pct=round((dret / dgmv) * 100.0, 2) if dgmv > 0 else 0.0)

        arows = con.execute("""
            SELECT anchor_id, bu_id, fiscal_month, channel_id, metric_key, value_wan, row_count, source_table, source_file_sha256, plan_sha256, anchor_sha256
            FROM (
                SELECT * FROM silver_ecom.evidence_anchor WHERE fiscal_month = ? AND row_count >= ?
                UNION ALL
                SELECT * FROM silver_fin.evidence_anchor WHERE fiscal_month = ? AND row_count >= ?
            ) ORDER BY bu_id, channel_id, metric_key
        """, [fiscal_month, k_min, fiscal_month, k_min]).fetchall()
        anchors = [
            EvidenceAnchorRef(anchor_id=str(r[0]), bu_id=str(r[1]), fiscal_month=str(r[2]), channel_id=str(r[3]), metric_key=str(r[4]), value_wan=round(float(r[5]), 2), row_count=int(r[6]), source_table=str(r[7]), source_file_sha256=str(r[8]), plan_sha256=str(r[9]), anchor_sha256=str(r[10]))  # type: ignore[arg-type]
            for r in arows if str(r[3]) in allowed_set
        ]
        return ch_rows, nov_drift, anchors

    if isinstance(db_path, duckdb.DuckDBPyConnection):
        channel_rows, nov_drift, anchors = _query(db_path)
    else:
        target = store if (store is not None and workspace_id and hasattr(store, "get_ro_duckdb_conn")) else db_path
        try:
            with borrow_readonly_analytics_db(target, workspace_id=workspace_id) as (con, _meta):
                channel_rows, nov_drift, anchors = _query(con)
        except AnalyticsError as exc:
            code = "silver_db_missing" if exc.code == "analytics_db_missing" else ("silver_views_not_compiled" if exc.code == "silver_objects_uncompiled" else exc.code)
            raise AdapterSecurityError(code, exc.message) from exc

    tot = lambda attr: round(sum(getattr(c, attr) for c in channel_rows), 2)
    tot_gmv, tot_coupon, tot_c7, tot_valid = tot("ecom_gmv_wan"), tot("platform_coupon_wan"), tot("pre_ship_cancel_7d_wan"), tot("ecom_valid_sales_wan")
    tot_pret, tot_rt21, tot_tr, tot_nrev = tot("post_delivery_returns_t8_t21_wan"), tot("total_returns_t21_wan"), tot("in_transit_deferral_3d_wan"), tot("fin_net_recognized_revenue_wan")
    tot_dad, tot_acc, tot_fm, tot_cogs, tot_pgm, tot_cm2 = tot("ecom_direct_ad_spend_wan"), tot("fin_kol_agency_accruals_wan"), tot("fin_total_accrued_mktg_wan"), tot("cogs_platform_reverse_wan"), tot("pre_mktg_gross_margin_wan"), tot("cm2_wan")
    e_roi, f_roi = (round(tot_gmv / tot_dad, 2) if tot_dad > 0 else 0.0), (round(tot_nrev / tot_fm, 2) if tot_fm > 0 else 0.0)

    rev_bridge = RevenueBridgeSummary(
        ecom_gmv_wan=tot_gmv, platform_coupon_wan=tot_coupon, pre_ship_cancel_7d_wan=tot_c7, ecom_valid_sales_wan=tot_valid,
        post_delivery_returns_t8_t21_wan=tot_pret, total_returns_t21_wan=tot_rt21, in_transit_deferral_3d_wan=tot_tr,
        fin_net_recognized_revenue_wan=tot_nrev, gmv_to_valid_sales_gap_wan=round(tot_valid - tot_gmv, 2),
        valid_sales_to_net_rev_gap_wan=round(tot_nrev - tot_valid, 2), total_gmv_to_net_rev_gap_wan=round(tot_nrev - tot_gmv, 2),
    )
    mktg_bridge = MarketingBridgeSummary(
        ecom_direct_ad_spend_wan=tot_dad, fin_kol_agency_accruals_wan=tot_acc, fin_total_accrued_mktg_wan=tot_fm,
        accrual_gap_wan=round(tot_fm - tot_dad, 2), ecom_reported_roi=e_roi, fin_net_roi=f_roi, roi_gap=round(f_roi - e_roi, 2),
    )
    totals_cm2 = Cm2Summary(fin_net_recognized_revenue_wan=tot_nrev, cogs_platform_reverse_wan=tot_cogs, pre_mktg_gross_margin_wan=tot_pgm, fin_total_accrued_mktg_wan=tot_fm, cm2_wan=tot_cm2)

    anc = lambda ks: [a for a in anchors if a.metric_key in ks]
    c1, c2, c3, c4 = (
        anc({"ECOM_GMV", "PLATFORM_COUPON", "PLATFORM_COUPON_CONTRA"}),
        anc({"PRE_SHIP_CANCEL_7D", "POST_DELIVERY_RETURN_T8_T21", "TOTAL_RETURN_T21", "RETURN_RESERVE_T21"}),
        anc({"IN_TRANSIT_DEFERRAL_3D", "ECOM_VALID_SALES", "FIN_NET_RECOGNIZED_REVENUE"}),
        anc({"DIRECT_AD_SPEND", "FIN_KOL_AGENCY_ACCRUALS", "FIN_TOTAL_ACCRUED_MKTG"}),
    )
    conflicts = [
        SemanticConflictItem(conflict_id=cid, dimension=dim, title=title, ecom_definition=edef, fin_definition=fdef, ecom_value_wan=ev, fin_value_wan=fv, delta_wan=dv, evidence_anchor_ids=[a.anchor_id for a in al], recommended_contract_rule=rule)
        for cid, dim, title, edef, fdef, ev, fv, dv, al, rule in (
            ("CONF_COUPON_GROSS_VS_NET", "coupon_netting", "Platform Coupon Gross GMV vs Net-of-Subsidy Revenue", f"E-com GMV (¥{tot_gmv:,.2f}万) includes coupons.", f"Finance GL nets coupon contra (¥{tot_coupon:,.2f}万).", tot_gmv, round(tot_gmv + tot_coupon, 2), tot_coupon, c1, "Deduct platform coupon subsidies from Gross GMV in canonical Net Revenue."),
            ("CONF_RETURN_WINDOW_7D_VS_T21", "return_window", "7-Day Pre-Ship Cancel vs T+21 Full Async Return Window", f"E-com deducts only 7d pre-ship cancels (¥{tot_c7:,.2f}万).", f"Finance reserves full T+21 returns (¥{tot_rt21:,.2f}万).", tot_c7, tot_rt21, tot_pret, c2, "Adopt T+21 full async return window for Cross-BU Net Revenue and ROI."),
            ("CONF_REV_RECOGNITION_CUTOFF", "revenue_recognition", "Order-Time Valid Sales vs 3-Day In-Transit Delivery Deferral (UTC+8)", f"E-com recognizes Valid Sales (¥{tot_valid:,.2f}万) at payment time.", f"Finance defers 3d in-transit (¥{tot_tr:,.2f}万) yielding ¥{tot_nrev:,.2f}万.", tot_valid, tot_nrev, tot_tr, c3, "Recognize Net Revenue at Asia/Shanghai delivery cutoff with 3-day deferral."),
            ("CONF_MKTG_ACCRUAL_COMPLETENESS", "marketing_accrual", "Direct Ad Spend vs Full Accrued Marketing (KOL & Agency)", f"E-com ROI ({e_roi:.2f}x) uses Direct Ad only (¥{tot_dad:.2f}万).", f"Finance Net ROI ({f_roi:.2f}x) uses Full Accrued Mktg (¥{tot_fm:.2f}万).", tot_dad, tot_fm, tot_acc, c4, "Include KOL slot fees & agency accruals in canonical Marketing Cost & Net ROI."),
        )
    ]
    rev_p = {
        "proposal_id": f"prop_sem_rev_{fiscal_month}", "contract_name": "SemanticContract: Cross-BU Net Recognized Revenue v1.0",
        "target_version": "1.0.0", "fiscal_month": fiscal_month, "required_approvers": ["fin_bu", "ecom_bu"], "auth_mode": "local-simulated-bu-actor",
        "conflict_ids": ["CONF_COUPON_GROSS_VS_NET", "CONF_RETURN_WINDOW_7D_VS_T21", "CONF_REV_RECOGNITION_CUTOFF"],
        "proposed_canonical_formula": "Net_Recognized_Revenue = Ecom_GMV(UTC+8, dedup, non-QA) - Platform_Coupon - Returns_T21(7d_PreShip + T8_T21_PostDelivery) - InTransit_Deferral_3d",
        "impact_summary_wan": {"ecom_gmv_wan": tot_gmv, "ecom_valid_sales_wan": tot_valid, "fin_net_recognized_revenue_wan": tot_nrev, "total_bridge_delta_wan": round(tot_nrev - tot_gmv, 2)},
        "evidence_anchor_hashes": sorted({a.anchor_sha256 for a in (c1 + c2 + c3)}),
    }
    mktg_p = {
        "proposal_id": f"prop_sem_mktg_roi_{fiscal_month}", "contract_name": "SemanticContract: Cross-BU Full Accrued Marketing & Net ROI v1.0",
        "target_version": "1.0.0", "fiscal_month": fiscal_month, "required_approvers": ["fin_bu", "ecom_bu"], "auth_mode": "local-simulated-bu-actor",
        "conflict_ids": ["CONF_MKTG_ACCRUAL_COMPLETENESS"],
        "proposed_canonical_formula": "Cross_BU_Net_ROI = Net_Recognized_Revenue / (Direct_Ad_Spend + KOL_Slot_Accruals + Agency_Retainers); CM2 = Net_Recognized_Revenue - (COGS + Platform_Fee + Reverse_Fulfillment) - Full_Accrued_Marketing",
        "impact_summary_wan": {"ecom_direct_ad_spend_wan": tot_dad, "fin_total_accrued_mktg_wan": tot_fm, "accrual_gap_wan": tot_acc, "ecom_reported_roi": e_roi, "fin_net_roi": f_roi, "cm2_wan": tot_cm2},
        "evidence_anchor_hashes": sorted({a.anchor_sha256 for a in c4}),
    }
    proposals = [DualBuAdjudicationProposal(**rev_p, proposal_sha256=canonical_sha256(rev_p)), DualBuAdjudicationProposal(**mktg_p, proposal_sha256=canonical_sha256(mktg_p))]
    core = {
        "fiscal_month": fiscal_month, "drift_month": drift_month, "revenue_bridge": rev_bridge.model_dump(),
        "marketing_bridge": mktg_bridge.model_dump(), "channel_reconciliation": [c.model_dump() for c in channel_rows],
        "totals_cm2": totals_cm2.model_dump(), "november_drift_preview": nov_drift.model_dump(),
        "conflicts": [c.model_dump() for c in conflicts], "adjudication_proposals": [p.model_dump() for p in proposals],
    }
    sha = canonical_sha256(core)
    return CrossBuDeConflictReport(
        report_id=f"de_bridge_{fiscal_month}_{sha[:12]}", fiscal_month=fiscal_month, drift_month=drift_month,
        revenue_bridge=rev_bridge, marketing_bridge=mktg_bridge, channel_reconciliation=channel_rows,
        totals_cm2=totals_cm2, november_drift_preview=nov_drift, conflicts=conflicts,
        evidence_anchors=anchors, adjudication_proposals=proposals, report_sha256=sha,
    )
