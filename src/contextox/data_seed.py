"""Deterministic enterprise-scale (505,600-row) dirty dataset generator for Qinglan Outdoor v2.

Generates 11 heterogeneous Parquet/CSV tables across `ecom_bu` and `fin_bu` for 13 fiscal months
(`2025-11` .. `2026-11`) with physical `vip_tier` (V1..V6), deterministic `manifest.json`, and
synthetic PII/secret columns marked `PRIVATE_NEVER_CROSS` / `ELEVATION_GATED`.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import time
from typing import Literal

import duckdb
from pydantic import BaseModel, ConfigDict, Field

from contextox.adapters.base import canonical_sha256

AccessTier = Literal["PRIVATE_NEVER_CROSS", "ELEVATION_GATED", "BOUNDARY_AGGREGATE", "SHARED_CONTRACT"]
EXPECTED_TOTAL_ROWS = 505_600
DEFAULT_OUTPUT_DIR = Path("data/generated/finance-ecom-v2")

MONTHS: tuple[str, ...] = (
    "2025-11", "2025-12", "2026-01", "2026-02", "2026-03", "2026-04",
    "2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11",
)
_BASELINE_SEASONALITY: tuple[float, ...] = (1.08, 1.02, 0.84, 0.78, 0.88, 0.94, 1.00, 1.06, 0.96, 0.92, 0.97)


@dataclass(frozen=True)
class ChannelSpec:
    channel_id: str
    channel_name: str
    channel_name_zh: str
    legacy_prefix: str
    modern_prefix: str
    orphan_prefix: str


CHANNELS: tuple[ChannelSpec, ...] = (
    ChannelSpec("CH1", "Douyin Live", "抖音直播", "DY_LIVE_OLD", "QC_2026_CH1", "DY_LIVE_OLD_ORPHAN"),
    ChannelSpec("CH2", "Xiaohongshu Seeding", "小红书种草", "XHS_OLD", "QC_2026_CH2", "XHS_OLD_ORPHAN"),
    ChannelSpec("CH3", "Tmall Search", "天猫搜索", "TM_OLD", "QC_2026_CH3", "TM_OLD_ORPHAN"),
    ChannelSpec("CH4", "WeChat Private Domain", "微信私域", "WX_OLD", "QC_2026_CH4", "WX_OLD_ORPHAN"),
)

# Upper bounds on (order_id % 100) for V6, V5, V4, V3, V2 (remainder -> V1), keyed by (is_cancelled, channel_id).
VIP_TIER_THRESHOLDS: dict[bool, dict[str, tuple[int, int, int, int, int]]] = {
    True: {"CH4": (16, 40, 60, 76, 90), "CH3": (8, 24, 46, 68, 86), "CH2": (2, 8, 26, 50, 76), "CH1": (1, 3, 14, 36, 66)},
    False: {"CH4": (30, 68, 82, 92, 97), "CH3": (16, 44, 68, 85, 94), "CH2": (8, 29, 53, 75, 90), "CH1": (3, 13, 30, 55, 80)},
}


def build_vip_tier_sql(cancel_pred: str, ch_expr: str, mod_expr: str) -> str:
    """Build deterministic SQL CASE expression deriving physical V1..V6 tier."""
    def _branch(is_cancel: bool) -> str:
        cases = []
        for ch_id in ("CH4", "CH3", "CH2", "CH1"):
            v6, v5, v4, v3, v2 = VIP_TIER_THRESHOLDS[is_cancel][ch_id]
            t = (
                f"CASE WHEN ({mod_expr}) < {v6} THEN 'V6' WHEN ({mod_expr}) < {v5} THEN 'V5' "
                f"WHEN ({mod_expr}) < {v4} THEN 'V4' WHEN ({mod_expr}) < {v3} THEN 'V3' "
                f"WHEN ({mod_expr}) < {v2} THEN 'V2' ELSE 'V1' END"
            )
            cases.append(f"WHEN '{ch_id}' THEN {t}" if ch_id != "CH1" else f"ELSE {t}")
        return f"CASE {ch_expr} {' '.join(cases)} END"
    return f"CASE WHEN {cancel_pred} THEN {_branch(True)} ELSE {_branch(False)} END"


@dataclass(frozen=True)
class MonthChannelTarget:
    """Exact integer targets (CNY 万元, 1万 = 10,000 CNY = 1,000,000 fen)."""
    fiscal_month: str
    month_idx: int
    channel_id: str
    gmv_wan: int
    coupon_wan: int
    cancel_7d_wan: int
    return_post_t8_t21_wan: int
    deferral_3d_wan: int
    direct_ad_wan: int
    accrual_mktg_wan: int
    cogs_plat_rev_wan: int
    n_orders_total: int
    n_pre_ship: int
    n_post_ship: int
    n_in_transit: int

    @property
    def valid_sales_wan(self) -> int:
        return self.gmv_wan - self.coupon_wan - self.cancel_7d_wan

    @property
    def total_returns_t21_wan(self) -> int:
        return self.cancel_7d_wan + self.return_post_t8_t21_wan

    @property
    def net_rev_wan(self) -> int:
        return self.gmv_wan - self.coupon_wan - self.total_returns_t21_wan - self.deferral_3d_wan

    @property
    def total_mktg_wan(self) -> int:
        return self.direct_ad_wan + self.accrual_mktg_wan

    @property
    def pre_mktg_gm_wan(self) -> int:
        return self.net_rev_wan - self.cogs_plat_rev_wan

    @property
    def cm2_wan(self) -> int:
        return self.pre_mktg_gm_wan - self.total_mktg_wan


# (gmv, coupon, cancel_7d, return_post, deferral, direct_ad, accrual, cogs_plat_rev, n_orders, n_pre, n_post, n_transit)
_TARGETS_BY_MONTH: dict[str, dict[str, tuple[int, ...]]] = {
    "2026-10": {
        "CH1": (1300, 110, 210, 250, 40, 380, 100, 350, 10000, 1600, 1900, 300),
        "CH2": (760, 60, 80, 80, 20, 240, 40, 245, 6000, 640, 640, 160),
        "CH3": (740, 40, 30, 25, 15, 240, 0, 250, 7000, 280, 240, 140),
        "CH4": (400, 20, 10, 10, 10, 140, 0, 110, 5000, 120, 120, 100),
    },
    "2026-11": {
        "CH1": (1400, 120, 253, 440, 45, 420, 110, 360, 11000, 1980, 3460, 340),
        "CH2": (800, 64, 86, 90, 22, 255, 45, 255, 6200, 680, 720, 170),
        "CH3": (760, 42, 32, 28, 16, 245, 0, 256, 6200, 280, 240, 140),
        "CH4": (420, 21, 11, 11, 11, 145, 0, 115, 4500, 120, 120, 100),
    },
}
_BASELINE_ORDER_COUNTS: dict[str, tuple[int, int, int, int]] = {
    "CH1": (7800, 1200, 1400, 240), "CH2": (4800, 500, 500, 140),
    "CH3": (5400, 240, 200, 120), "CH4": (4000, 120, 100, 80),
}


def build_monthly_targets() -> list[MonthChannelTarget]:
    """Return exact deterministic MonthChannelTarget rows across all 13 months x 4 channels."""
    targets: list[MonthChannelTarget] = []
    oct_cfg = _TARGETS_BY_MONTH["2026-10"]
    for month_idx, fiscal_month in enumerate(MONTHS):
        fixed = _TARGETS_BY_MONTH.get(fiscal_month)
        for ch in CHANNELS:
            vals = (
                fixed[ch.channel_id]
                if fixed is not None
                else tuple(round(v * _BASELINE_SEASONALITY[month_idx]) for v in oct_cfg[ch.channel_id][:8])
                + _BASELINE_ORDER_COUNTS[ch.channel_id]
            )
            targets.append(MonthChannelTarget(fiscal_month, month_idx, ch.channel_id, *vals))
    return targets


class SeedTableManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    table_name: str
    relative_path: str
    format: Literal["parquet", "csv"]
    bu_id: Literal["ecom_bu", "fin_bu"]
    access_tier: AccessTier
    post_silver_tier: AccessTier
    row_count: int = Field(ge=0)
    byte_size: int = Field(ge=0)
    sha256: str
    pii_columns: list[str] = Field(default_factory=list)
    description: str


class SeedManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset_id: str = "finance-ecom-v2"
    enterprise_name: str = "Qinglan Outdoor (青岚轻户外)"
    seed: int
    fiscal_period_start: str = "2025-11"
    fiscal_period_end: str = "2026-11"
    calibration_month: str = "2026-10"
    drift_month: str = "2026-11"
    total_rows: int
    table_count: int
    tables: list[SeedTableManifest]
    manifest_sha256: str
    elapsed_seconds: float = Field(ge=0.0)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(65536):
            digest.update(chunk)
    return digest.hexdigest()


def _sql_literal(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def _copy_and_count(con: duckdb.DuckDBPyConnection, temp_table: str, out_path: Path, fmt: Literal["parquet", "csv"]) -> int:
    opts = "(FORMAT PARQUET, COMPRESSION ZSTD)" if fmt == "parquet" else "(HEADER, DELIMITER ',')"
    con.execute(f"COPY {temp_table} TO {_sql_literal(str(out_path))} {opts}")
    return int(con.execute(f"SELECT COUNT(*) FROM {temp_table}").fetchone()[0])


def _campaign_id_sql(seq_col: str, ch_col: str) -> str:
    orphan = " ".join(
        f"WHEN '{c.channel_id}' THEN '{c.orphan_prefix}_' || LPAD(CAST(({seq_col} % 5) + 1 AS VARCHAR), 2, '0')"
        if c.channel_id != "CH4" else f"ELSE '{c.orphan_prefix}_' || LPAD(CAST(({seq_col} % 5) + 1 AS VARCHAR), 2, '0')"
        for c in CHANNELS
    )
    legacy = " ".join(
        f"WHEN '{c.channel_id}' THEN '{c.legacy_prefix}_'" if c.channel_id != "CH4" else f"ELSE '{c.legacy_prefix}_'"
        for c in CHANNELS
    )
    return (
        f"CASE WHEN ({seq_col} % 1000) < 32 THEN CASE {ch_col} {orphan} END "
        f"WHEN ({seq_col} % 300) < 150 THEN (CASE {ch_col} {legacy} END) || LPAD(CAST(({seq_col} % 150) + 1 AS VARCHAR), 4, '0') "
        f"ELSE 'QC_2026_' || {ch_col} || '_' || LPAD(CAST(({seq_col} % 150) + 151 AS VARCHAR), 4, '0') END"
    )


def _build_dim_channel_campaign_map(con: duckdb.DuckDBPyConnection, out_path: Path) -> int:
    ch_values = ", ".join(
        f"({i}, '{c.channel_id}', '{c.channel_name}', '{c.channel_name_zh}', '{c.legacy_prefix}', '{c.modern_prefix}')"
        for i, c in enumerate(CHANNELS, start=1)
    )
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE _dim_campaigns AS
        WITH channels AS (SELECT * FROM (VALUES {ch_values}) AS t(ch_num, channel_id, channel_name, channel_name_zh, legacy_prefix, modern_prefix)),
        canonical_rows AS (
            SELECT c.channel_id, c.channel_name, c.channel_name_zh, s.slot,
                   CASE WHEN s.slot < 150 THEN c.legacy_prefix || '_' || LPAD(CAST(s.slot + 1 AS VARCHAR), 4, '0')
                        ELSE c.modern_prefix || '_' || LPAD(CAST(s.slot + 1 AS VARCHAR), 4, '0') END AS clean_campaign_id
            FROM channels c CROSS JOIN range(300) AS s(slot)
        )
        SELECT raw_campaign_id, channel_id, channel_name, channel_name_zh, campaign_tier, updated_at FROM (
            SELECT CASE WHEN slot % 4 = 0 THEN '  ' || LOWER(clean_campaign_id) || ' ' WHEN slot % 4 = 1 THEN ' ' || clean_campaign_id || '  ' ELSE clean_campaign_id END AS raw_campaign_id,
                   channel_id, channel_name, channel_name_zh,
                   CASE WHEN slot < 150 THEN 'LEGACY_MIGRATED' ELSE 'ACTIVE_2026' END AS campaign_tier,
                   TIMESTAMP '2026-09-01 00:00:00' + INTERVAL (slot) MINUTE AS updated_at, 1 AS ord_grp FROM canonical_rows
            UNION ALL
            SELECT clean_campaign_id, CASE WHEN slot % 2 = 0 THEN 'LEGACY_UNCLASSIFIED' ELSE channel_id END,
                   CASE WHEN slot % 2 = 0 THEN 'Legacy Unclassified' ELSE channel_name END,
                   CASE WHEN slot % 2 = 0 THEN '历史未归类' ELSE channel_name_zh END,
                   'LEGACY_STALE', TIMESTAMP '2026-01-15 00:00:00' + INTERVAL (slot) MINUTE, 2
            FROM canonical_rows WHERE slot < 75
        ) ORDER BY ord_grp, updated_at, raw_campaign_id
    """)
    return _copy_and_count(con, "_dim_campaigns", out_path, "csv")


def _build_orders_and_returns(con: duckdb.DuckDBPyConnection, orders_path: Path, returns_path: Path, seed: int) -> tuple[int, int]:
    vip_sql = build_vip_tier_sql("p.bucket_id IN (1, 2)", "p.channel_id", "(1000000 + p.order_seq) % 100")
    camp_sql = _campaign_id_sql("p.order_seq", "p.channel_id")
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE _valid_orders AS
        WITH bucket_specs AS (
            SELECT fiscal_month, month_idx, channel_id, 1 AS bucket_id, n_pre_ship AS n_rows, CAST(cancel_7d_wan AS BIGINT) * 1000000 AS target_pay_fen, CAST(0 AS BIGINT) AS target_coupon_fen FROM _targets
            UNION ALL SELECT fiscal_month, month_idx, channel_id, 2, n_post_ship, CAST(return_post_t8_t21_wan AS BIGINT) * 1000000, CAST(0 AS BIGINT) FROM _targets
            UNION ALL SELECT fiscal_month, month_idx, channel_id, 3, n_in_transit, CAST(deferral_3d_wan AS BIGINT) * 1000000, CAST(0 AS BIGINT) FROM _targets
            UNION ALL SELECT fiscal_month, month_idx, channel_id, 4, (n_orders_total - n_pre_ship - n_post_ship - n_in_transit),
                             CAST(gmv_wan - cancel_7d_wan - return_post_t8_t21_wan - deferral_3d_wan AS BIGINT) * 1000000, CAST(coupon_wan AS BIGINT) * 1000000 FROM _targets
        ),
        expanded AS (
            SELECT b.*, u.idx, (b.n_rows - (b.n_rows % 2)) AS n_even,
                   (b.target_pay_fen // b.n_rows) AS base_pay_fen, (b.target_pay_fen % b.n_rows) AS rem_pay_fen,
                   (b.target_coupon_fen // b.n_rows) AS base_coupon_fen, (b.target_coupon_fen % b.n_rows) AS rem_coupon_fen,
                   LEAST((b.target_pay_fen // b.n_rows) // 4, 25000) AS pay_amp, LEAST((b.target_coupon_fen // b.n_rows) // 4, 4000) AS coupon_amp
            FROM bucket_specs b, UNNEST(range(b.n_rows)) AS u(idx)
        ),
        priced AS (
            SELECT ROW_NUMBER() OVER (ORDER BY month_idx, channel_id, bucket_id, idx) AS order_seq,
                   fiscal_month, month_idx, channel_id, bucket_id, idx,
                   CAST(base_pay_fen + CASE WHEN idx < rem_pay_fen THEN 1 ELSE 0 END + CASE WHEN idx < n_even AND pay_amp > 0
                        THEN (CASE WHEN idx % 2 = 0 THEN 1 ELSE -1 END) * (CAST(ABS(hash({seed}, month_idx, channel_id, bucket_id, idx // 2, 11)) % (2 * pay_amp + 1) AS BIGINT) - pay_amp) ELSE 0 END AS BIGINT) AS pay_amt_fen,
                   CAST(base_coupon_fen + CASE WHEN idx < rem_coupon_fen THEN 1 ELSE 0 END + CASE WHEN idx < n_even AND coupon_amp > 0
                        THEN (CASE WHEN idx % 2 = 0 THEN 1 ELSE -1 END) * (CAST(ABS(hash({seed}, month_idx, channel_id, bucket_id, idx // 2, 23)) % (2 * coupon_amp + 1) AS BIGINT) - coupon_amp) ELSE 0 END AS BIGINT) AS coupon_amt_fen
            FROM expanded
        )
        SELECT p.order_seq, CAST(1000000 + p.order_seq AS VARCHAR) AS order_id,
               p.fiscal_month, p.month_idx, p.channel_id, p.bucket_id, p.pay_amt_fen, p.coupon_amt_fen,
               'SKU-' || LPAD(CAST((ABS(hash({seed}, p.order_seq, 31)) % 1280) + 1 AS VARCHAR), 5, '0') AS sku_id,
               {camp_sql} AS campaign_id, {vip_sql} AS vip_tier,
               CASE WHEN p.bucket_id = 1 THEN (CASE WHEN p.order_seq % 2 = 0 THEN '9' ELSE 'CANCEL_PRE_SHIP' END)
                    WHEN p.bucket_id = 2 THEN 'CANCEL_AFTER_SHIP'
                    WHEN p.bucket_id = 3 THEN (CASE WHEN p.order_seq % 2 = 0 THEN '1' ELSE '2' END)
                    ELSE (CASE p.order_seq % 3 WHEN 0 THEN '1' WHEN 1 THEN '2' ELSE 'PAID' END) END AS raw_status,
               CASE WHEN p.bucket_id = 4 AND p.idx < 300 THEN (CAST(p.fiscal_month || '-01 00:15:00' AS TIMESTAMP) + INTERVAL (CAST((p.idx * 90) % 27000 AS BIGINT)) SECOND) - INTERVAL 8 HOUR
                    WHEN p.bucket_id = 3 THEN (CAST(p.fiscal_month || '-28 10:00:00' AS TIMESTAMP) + INTERVAL (CAST((p.idx * 733) % 172800 AS BIGINT)) SECOND) - INTERVAL 8 HOUR
                    ELSE (CAST(p.fiscal_month || '-02 09:00:00' AS TIMESTAMP) + INTERVAL (CAST(ABS(hash({seed}, p.order_seq, 47)) % (25 * 86400) AS BIGINT)) SECOND) - INTERVAL 8 HOUR END AS event_ts_utc,
               (p.bucket_id = 3) AS is_in_transit_cutoff,
               '199-0000-' || LPAD(CAST((p.order_seq % 10000) AS VARCHAR), 4, '0') AS user_phone,
               'SYNTH_ADDR_SH_DIST' || CAST((p.order_seq % 16) + 1 AS VARCHAR) || '_NO' || CAST((p.order_seq % 999) + 1 AS VARCHAR) AS user_address
        FROM priced p
    """)
    con.execute("""
        CREATE OR REPLACE TEMP TABLE _ods_ch_order_events_raw AS
        SELECT * FROM (
            SELECT order_id, campaign_id, sku_id, vip_tier, pay_amt_fen, coupon_amt_fen, event_ts_utc, raw_status,
                   is_in_transit_cutoff, event_ts_utc + INTERVAL 2 MINUTE AS _version_ts, FALSE AS is_deleted, user_phone, user_address FROM _valid_orders
            UNION ALL
            SELECT order_id, campaign_id, sku_id, vip_tier, pay_amt_fen + 5000, coupon_amt_fen, event_ts_utc, raw_status,
                   is_in_transit_cutoff, event_ts_utc + INTERVAL 30 SECOND, FALSE, user_phone, user_address
            FROM (SELECT *, ROW_NUMBER() OVER (ORDER BY CASE WHEN fiscal_month = '2026-10' THEN 0 ELSE 1 END, order_seq) AS rn FROM _valid_orders) WHERE rn <= 19000
            UNION ALL
            SELECT 'DEL_' || LPAD(CAST(g.i + 1 AS VARCHAR), 6, '0'), 'QC_2026_CH1_' || LPAD(CAST((g.i % 150) + 151 AS VARCHAR), 4, '0'),
                   'SKU-' || LPAD(CAST((g.i % 1280) + 1 AS VARCHAR), 5, '0'), 'V1', CAST(128000 + (g.i % 500) * 100 AS BIGINT), CAST(0 AS BIGINT),
                   TIMESTAMP '2026-10-12 06:00:00' + INTERVAL (g.i) MINUTE, '1', FALSE,
                   TIMESTAMP '2026-10-12 06:00:00' + INTERVAL (g.i) MINUTE + INTERVAL (CASE WHEN v.ver = 1 THEN 10 ELSE 120 END) SECOND, (v.ver = 2),
                   '199-0000-9' || LPAD(CAST(g.i AS VARCHAR), 3, '0'), 'SYNTH_ADDR_DEL_' || CAST(g.i AS VARCHAR)
            FROM range(900) AS g(i) CROSS JOIN (VALUES (1), (2)) AS v(ver)
            UNION ALL
            SELECT 'QA_STRESS_' || LPAD(CAST(g.i + 1 AS VARCHAR), 6, '0'), 'QC_2026_CH' || CAST((g.i % 4) + 1 AS VARCHAR) || '_0151',
                   'SKU-' || LPAD(CAST((g.i % 100) + 1 AS VARCHAR), 5, '0'), 'V1', CAST(999900 AS BIGINT), CAST(0 AS BIGINT),
                   CASE WHEN g.i < 400 THEN TIMESTAMP '2026-10-15 04:00:00' + INTERVAL (g.i) MINUTE ELSE TIMESTAMP '2026-06-10 04:00:00' + INTERVAL (g.i) MINUTE END,
                   'QA_STRESS', FALSE,
                   CASE WHEN g.i < 400 THEN TIMESTAMP '2026-10-15 04:02:00' + INTERVAL (g.i) MINUTE ELSE TIMESTAMP '2026-06-10 04:02:00' + INTERVAL (g.i) MINUTE END,
                   FALSE, '199-0000-0000', 'SYNTH_QA_LOADGEN_NODE_' || CAST((g.i % 8) + 1 AS VARCHAR)
            FROM range(1300) AS g(i)
        ) ORDER BY event_ts_utc, order_id, _version_ts
    """)
    orders_count = _copy_and_count(con, "_ods_ch_order_events_raw", orders_path, "parquet")

    con.execute("""
        CREATE OR REPLACE TEMP TABLE _ods_erp_returns_clawbacks_raw AS
        WITH unique_returns AS (
            SELECT 'RET-' || LPAD(CAST(ROW_NUMBER() OVER (ORDER BY order_seq) AS VARCHAR), 7, '0') AS return_id,
                   'ORD-' || order_id AS erp_order_ref, fiscal_month AS order_fiscal_month, channel_id,
                   CAST(CASE WHEN bucket_id = 1 THEN (order_seq % 7) ELSE 8 + (order_seq % 14) END AS INTEGER) AS refund_lag_days,
                   CASE WHEN bucket_id = 1 THEN 'PRE_SHIP_7D' ELSE 'POST_DELIVERY_T8_T21' END AS refund_stage,
                   CAST(ROUND(pay_amt_fen / 100.0, 2) AS DECIMAL(18, 2)) AS refund_amt_cny,
                   event_ts_utc + INTERVAL (CASE WHEN bucket_id = 1 THEN (order_seq % 7) ELSE 8 + (order_seq % 14) END) DAY AS refund_ts_utc,
                   1 AS webhook_retry_seq,
                   event_ts_utc + INTERVAL (CASE WHEN bucket_id = 1 THEN (order_seq % 7) ELSE 8 + (order_seq % 14) END) DAY + INTERVAL 5 MINUTE AS webhook_received_ts_utc
            FROM _valid_orders WHERE bucket_id IN (1, 2)
            UNION ALL
            SELECT 'RET-LATE-' || LPAD(CAST(rn AS VARCHAR), 6, '0'), 'ORD-' || order_id, fiscal_month, channel_id,
                   CAST(22 + (rn % 7) AS INTEGER), 'LATE_CLAWBACK_T22_T28', CAST(ROUND((pay_amt_fen / 100.0) * 0.15, 2) AS DECIMAL(18, 2)),
                   event_ts_utc + INTERVAL (22 + (rn % 7)) DAY, 1, event_ts_utc + INTERVAL (22 + (rn % 7)) DAY + INTERVAL 5 MINUTE
            FROM (SELECT *, ROW_NUMBER() OVER (ORDER BY order_seq) AS rn FROM _valid_orders WHERE bucket_id = 4 AND month_idx < 11) WHERE rn <= 15660
        )
        SELECT * FROM (
            SELECT * FROM unique_returns
            UNION ALL
            SELECT return_id, erp_order_ref, order_fiscal_month, channel_id, refund_lag_days, refund_stage, refund_amt_cny,
                   refund_ts_utc, 2, webhook_received_ts_utc + INTERVAL 90 SECOND
            FROM (SELECT *, ROW_NUMBER() OVER (ORDER BY CASE WHEN order_fiscal_month = '2026-10' THEN 0 ELSE 1 END, return_id) AS rn FROM unique_returns) WHERE rn <= 2340
        ) ORDER BY refund_ts_utc, return_id, webhook_retry_seq
    """)
    return orders_count, _copy_and_count(con, "_ods_erp_returns_clawbacks_raw", returns_path, "parquet")


def _build_ecom_aux(con: duckdb.DuckDBPyConnection, paths: dict[str, Path], seed: int) -> tuple[int, int, int, int]:
    camp_sql = _campaign_id_sql("ad_seq", "channel_id")
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE _ods_ad_spend_daily_raw AS
        WITH expanded AS (
            SELECT s.fiscal_month, s.month_idx, s.channel_id, u.idx, (s.target_fen // s.n_rows) AS base_fen,
                   (s.target_fen % s.n_rows) AS rem_fen, LEAST((s.target_fen // s.n_rows) // 4, 50000) AS amp
            FROM (SELECT fiscal_month, month_idx, channel_id, CAST(direct_ad_wan AS BIGINT) * 1000000 AS target_fen,
                         CASE WHEN month_idx >= 10 THEN 1000 ELSE 900 END AS n_rows FROM _targets) s,
                 UNNEST(range(s.n_rows)) AS u(idx)
        ),
        numbered AS (
            SELECT ROW_NUMBER() OVER (ORDER BY month_idx, channel_id, idx) AS ad_seq, fiscal_month, channel_id, idx,
                   CAST(base_fen + CASE WHEN idx < rem_fen THEN 1 ELSE 0 END + (CASE WHEN idx % 2 = 0 THEN 1 ELSE -1 END)
                       * (CAST(ABS(hash({seed}, month_idx, channel_id, idx // 2, 71)) % (2 * amp + 1) AS BIGINT) - amp) AS BIGINT) AS spend_fen
            FROM expanded
        )
        SELECT 'AD_' || LPAD(CAST(ad_seq AS VARCHAR), 7, '0') AS spend_event_id,
               CAST(fiscal_month || '-' || LPAD(CAST((idx % 28) + 1 AS VARCHAR), 2, '0') AS DATE) AS spend_date,
               fiscal_month, {camp_sql} AS campaign_id, spend_fen,
               CAST((spend_fen // 18) + 120 AS BIGINT) AS impressions, CAST((spend_fen // 650) + 5 AS BIGINT) AS clicks,
               'SYNTH_AD_ACCT_TOK_' || channel_id || '_' || LPAD(CAST((ad_seq % 99) + 1 AS VARCHAR), 3, '0') AS ad_account_secret_token,
               'INTERNAL_BID_CAP_' || channel_id || '_CONFIDENTIAL' AS internal_bid_strategy_note
        FROM numbered ORDER BY spend_date, spend_event_id
    """)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE _ods_wms_logistics_cost_raw AS
        WITH expanded AS (
            SELECT s.fiscal_month, s.channel_id, ROW_NUMBER() OVER (ORDER BY s.month_idx, s.channel_id, u.idx) AS wms_seq
            FROM (SELECT fiscal_month, month_idx, channel_id,
                         CASE WHEN month_idx >= 11 THEN (CASE channel_id WHEN 'CH1' THEN 700 WHEN 'CH2' THEN 500 WHEN 'CH3' THEN 500 ELSE 400 END) ELSE 450 END AS n_rows
                  FROM _targets) s, UNNEST(range(s.n_rows)) AS u(idx)
        )
        SELECT 'WMS_' || LPAD(CAST(wms_seq AS VARCHAR), 7, '0') AS parcel_id, fiscal_month, channel_id,
               CAST((ABS(hash({seed}, wms_seq, 83)) % 1280) + 1 AS INTEGER) AS raw_sku_num,
               CAST(ROUND(6.50 + (ABS(hash({seed}, wms_seq, 89)) % 1400) / 100.0, 2) AS DECIMAL(10, 2)) AS shipping_cost_cny,
               CAST(CASE WHEN channel_id = 'CH1' THEN ROUND(14.50 + (ABS(hash({seed}, wms_seq, 97)) % 1200) / 100.0, 2)
                         WHEN channel_id = 'CH2' THEN ROUND(9.20 + (ABS(hash({seed}, wms_seq, 97)) % 800) / 100.0, 2)
                         ELSE ROUND(5.40 + (ABS(hash({seed}, wms_seq, 97)) % 500) / 100.0, 2) END AS DECIMAL(10, 2)) AS reverse_fulfillment_cost_cny,
               CAST(ROUND(2.20 + (wms_seq % 40) / 10.0, 2) AS DECIMAL(10, 2)) AS packaging_cost_cny,
               'WH_' || CASE (wms_seq % 3) WHEN 0 THEN 'HZ_EAST' WHEN 1 THEN 'GZ_SOUTH' ELSE 'TJ_NORTH' END AS warehouse_code
        FROM expanded ORDER BY fiscal_month, parcel_id
    """)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE _ecom_sku_supplier_cost AS
        SELECT m.fiscal_month,
               'QL_' || LPAD(CAST(s.i + 1 AS VARCHAR), 5, '0') || '_' || (CASE (s.i % 4) WHEN 0 THEN 'BLK' WHEN 1 THEN 'OLV' WHEN 2 THEN 'SND' ELSE 'NVY' END) AS sku_supplier_code,
               CASE (s.i % 5) WHEN 0 THEN 'SHELL_JACKET' WHEN 1 THEN 'ULTRALIGHT_TENT' WHEN 2 THEN 'TRAIL_PACK' WHEN 3 THEN 'TREKKING_SHOE' ELSE 'CAMP_COOKWARE' END AS product_category,
               CAST(ROUND(48.0 + (ABS(hash({seed}, s.i + 1, m.month_idx, 101)) % 36000) / 100.0, 2) AS DECIMAL(10, 2)) AS supplier_unit_cost_cny,
               CAST(12 + (ABS(hash({seed}, s.i + 1, m.month_idx, 103)) % 180) AS INTEGER) AS inventory_age_days,
               'SUPPLIER_OEM_' || LPAD(CAST(((s.i + 1) % 42) + 1 AS VARCHAR), 3, '0') AS supplier_name_confidential,
               CASE WHEN s.i + 1 <= 15 THEN 'TOP_15_RETURN_DRAG' ELSE 'STANDARD_BAND' END AS margin_risk_band
        FROM (SELECT DISTINCT fiscal_month, month_idx FROM _targets) m CROSS JOIN range(1280) AS s(i)
        ORDER BY m.month_idx, s.i
    """)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE _ecom_ad_creatives_bids AS
        SELECT 'CRV_' || LPAD(CAST(g.i + 1 AS VARCHAR), 5, '0') AS creative_id,
               'CH' || CAST((g.i % 4) + 1 AS VARCHAR) AS channel_id,
               'QC_2026_CH' || CAST((g.i % 4) + 1 AS VARCHAR) || '_' || LPAD(CAST((g.i % 150) + 151 AS VARCHAR), 4, '0') AS campaign_id,
               CAST(ROUND(18.5 + (ABS(hash({seed}, g.i, 107)) % 12000) / 100.0, 2) AS DECIMAL(10, 2)) AS bid_floor_cny,
               'SYNTH_CONFIDENTIAL_HOOK_SCRIPT_V' || CAST((g.i % 9) + 1 AS VARCHAR) || '_DO_NOT_CROSS_BU' AS creative_script,
               'KOL_CONTRACT_BASE_FEE_' || CAST(50000 + (g.i % 20) * 15000 AS VARCHAR) || '_CNY_CONFIDENTIAL' AS kol_base_fee_contract,
               CAST(ROUND(4.5 + (g.i % 12) * 0.5, 2) AS DECIMAL(5, 2)) AS agency_rebate_secret_pct
        FROM range(2400) AS g(i) ORDER BY creative_id
    """)
    return (
        _copy_and_count(con, "_ods_ad_spend_daily_raw", paths["ods_ad_spend_daily_raw"], "parquet"),
        _copy_and_count(con, "_ods_wms_logistics_cost_raw", paths["ods_wms_logistics_cost_raw"], "parquet"),
        _copy_and_count(con, "_ecom_sku_supplier_cost", paths["ecom_sku_supplier_cost"], "parquet"),
        _copy_and_count(con, "_ecom_ad_creatives_bids", paths["ecom_ad_creatives_bids"], "parquet"),
    )


def _build_finance_tables(con: duckdb.DuckDBPyConnection, paths: dict[str, Path], seed: int) -> tuple[int, int, int, int]:
    con.execute("""
        CREATE OR REPLACE TEMP TABLE _fin_accrued_mktg_ledger AS
        WITH combined AS (
            SELECT ROW_NUMBER() OVER (ORDER BY month_idx, channel_id, idx) AS ledger_seq, fiscal_month, channel_id, entry_type, idx, amount_cny FROM (
                SELECT t.fiscal_month, t.month_idx, t.channel_id, 'DIRECT_AD_BILLING' AS entry_type, u.idx,
                       CAST((CAST(t.direct_ad_wan AS BIGINT) * 1000000 // 100) + CASE WHEN u.idx < (CAST(t.direct_ad_wan AS BIGINT) * 1000000 % 100) THEN 1 ELSE 0 END AS DOUBLE) / 100.0 AS amount_cny
                FROM _targets t, UNNEST(range(100)) AS u(idx)
                UNION ALL
                SELECT t.fiscal_month, t.month_idx, t.channel_id,
                       CASE WHEN u.idx < 20 THEN 'KOL_SLOT_ACCRUAL' WHEN u.idx < 23 THEN 'AGENCY_RETAINER_ACCRUAL' ELSE 'ACCRUAL_REVERSAL' END,
                       100 + u.idx,
                       CASE WHEN t.accrual_mktg_wan > 0 AND u.idx = 0 THEN CAST(t.accrual_mktg_wan AS DOUBLE) * 10000.0
                            WHEN t.accrual_mktg_wan > 0 AND u.idx = 1 THEN 400000.0 WHEN t.accrual_mktg_wan > 0 AND u.idx = 23 THEN -400000.0
                            WHEN t.accrual_mktg_wan = 0 AND u.idx = 0 THEN 50000.0 WHEN t.accrual_mktg_wan = 0 AND u.idx = 23 THEN -50000.0 ELSE 0.0 END
                FROM _targets t, UNNEST(range(25)) AS u(idx)
            )
        )
        SELECT 'FIN_MKTG_' || LPAD(CAST(ledger_seq AS VARCHAR), 6, '0') AS voucher_id, fiscal_month, 'Asia/Shanghai' AS fiscal_tz, channel_id, entry_type,
               CASE WHEN amount_cny = 1000000.0 THEN '¥1,000,000' WHEN amount_cny = -400000.0 THEN '-40.0万'
                    WHEN amount_cny = 400000.0 AND entry_type = 'KOL_SLOT_ACCRUAL' THEN '¥40.0万'
                    WHEN amount_cny < 0 THEN printf('%.1f万', amount_cny / 10000.0)
                    WHEN idx % 4 = 0 THEN printf('¥%,.2f', amount_cny) WHEN idx % 4 = 1 THEN printf('%.4f万', amount_cny / 10000.0)
                    WHEN idx % 4 = 2 THEN printf('¥%.4f万', amount_cny / 10000.0) ELSE printf('%,.2f', amount_cny) END AS raw_amount_text,
               'CNY' AS currency_code,
               CASE entry_type WHEN 'DIRECT_AD_BILLING' THEN 'AD_PLATFORM_INVOICE' WHEN 'KOL_SLOT_ACCRUAL' THEN 'KOL_SLOT_CONTRACT_ACCRUAL'
                               WHEN 'AGENCY_RETAINER_ACCRUAL' THEN 'AGENCY_MONTHLY_RETAINER' ELSE 'PRIOR_MONTH_ESTIMATE_TRUEUP' END AS gl_memo
        FROM combined ORDER BY fiscal_month, voucher_id
    """)
    gl_cats = (
        ("REVENUE", "GROSS_GMV_BILLING", 25, "CAST(gmv_wan AS BIGINT) * 1000000"),
        ("REVENUE", "PLATFORM_COUPON_CONTRA", 15, "-CAST(coupon_wan AS BIGINT) * 1000000"),
        ("REVENUE", "RETURN_RESERVE_T21", 20, "-CAST(cancel_7d_wan + return_post_t8_t21_wan AS BIGINT) * 1000000"),
        ("REVENUE", "IN_TRANSIT_DEFERRAL_3D", 10, "-CAST(deferral_3d_wan AS BIGINT) * 1000000"),
        ("COST_OF_SALES", "COGS_ALLOCATED", 15, "-CAST(ROUND(cogs_plat_rev_wan * 0.65) AS BIGINT) * 1000000"),
        ("COST_OF_SALES", "PLATFORM_COMMISSION", 8, "-CAST(ROUND(cogs_plat_rev_wan * 0.20) AS BIGINT) * 1000000"),
        ("COST_OF_SALES", "REVERSE_FULFILLMENT", 7, "-CAST(cogs_plat_rev_wan - CAST(ROUND(cogs_plat_rev_wan * 0.65) AS BIGINT) - CAST(ROUND(cogs_plat_rev_wan * 0.20) AS BIGINT) AS BIGINT) * 1000000"),
    )
    cat_union = " UNION ALL ".join(
        f"SELECT fiscal_month, month_idx, channel_id, '{g}' AS gl_group, '{c}' AS account_category, {n} AS n_rows, {e} AS target_fen FROM _targets"
        for g, c, n, e in gl_cats
    )
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE _fin_recognized_rev_gl AS
        WITH expanded AS (
            SELECT c.*, u.idx, CAST(c.target_fen / c.n_rows AS BIGINT) AS base_fen,
                   c.target_fen - CAST(c.target_fen / c.n_rows AS BIGINT) * c.n_rows AS rem_fen
            FROM ({cat_union}) c, UNNEST(range(c.n_rows)) AS u(idx)
        ),
        numbered AS (
            SELECT ROW_NUMBER() OVER (ORDER BY month_idx, channel_id, gl_group, account_category, idx) AS gl_seq,
                   fiscal_month, channel_id, gl_group, account_category, idx,
                   CAST((base_fen + CASE WHEN idx = 0 THEN rem_fen ELSE 0 END) / 100.0 AS DECIMAL(18, 2)) AS recognized_amt_cny
            FROM expanded
        )
        SELECT 'GL_REV_' || LPAD(CAST(gl_seq AS VARCHAR), 6, '0') AS gl_entry_id, fiscal_month, 'Asia/Shanghai' AS fiscal_tz,
               CAST(fiscal_month || '-' || LPAD(CAST((idx % 28) + 1 AS VARCHAR), 2, '0') AS DATE) AS posting_date_shanghai,
               channel_id, gl_group, account_category, recognized_amt_cny, 'ASC606_NET_OF_SUBSIDY_T21' AS recognition_policy
        FROM numbered ORDER BY fiscal_month, gl_entry_id
    """)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE _fin_company_pnl AS
        SELECT 'PNL_' || LPAD(CAST(ROW_NUMBER() OVER (ORDER BY m.month_idx, g.i) AS VARCHAR), 5, '0') AS pnl_line_id,
               m.fiscal_month, 'CORP_ENTITY_QINGLAN_HOLDINGS' AS legal_entity,
               CASE (g.i % 4) WHEN 0 THEN 'BOARD_EBITDA_TRACK' WHEN 1 THEN 'TREASURY_LIQUIDITY' WHEN 2 THEN 'WORKING_CAPITAL_RESERVE' ELSE 'EXECUTIVE_BONUS_POOL' END AS line_section,
               CAST(ROUND(14.5 - m.month_idx * 0.25 + (g.i % 5) * 0.1, 2) AS DECIMAL(8, 2)) AS cash_runway_months,
               CAST(180.00 AS DECIMAL(10, 2)) AS cfo_ebitda_floor_wan,
               CAST(ROUND(65.0 + (ABS(hash({seed}, m.month_idx, g.i, 127)) % 5000) / 100.0, 2) AS DECIMAL(12, 2)) AS company_net_income_wan,
               'CONFIDENTIAL_CFO_BOARD_MANDATE_NO_EXTERNAL_BU_DISCLOSURE' AS board_margin_mandate_note
        FROM (SELECT DISTINCT fiscal_month, month_idx FROM _targets) m CROSS JOIN range(120) AS g(i) ORDER BY m.month_idx, pnl_line_id
    """)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE _fin_fixed_cost_payroll AS
        WITH expanded AS (
            SELECT m.fiscal_month, ROW_NUMBER() OVER (ORDER BY m.month_idx, u.idx) AS pay_seq
            FROM (SELECT DISTINCT fiscal_month, month_idx, CASE WHEN month_idx >= 11 THEN 141 ELSE 138 END AS n_rows FROM _targets) m,
                 UNNEST(range(m.n_rows)) AS u(idx)
        )
        SELECT 'PAYROLL_' || LPAD(CAST(pay_seq AS VARCHAR), 5, '0') AS cost_entry_id, fiscal_month,
               'HQ_CC_' || LPAD(CAST((pay_seq % 12) + 1 AS VARCHAR), 3, '0') AS cost_center_secret_code,
               CAST(ROUND(32000.0 + (ABS(hash({seed}, pay_seq, 131)) % 48000), 2) AS DECIMAL(12, 2)) AS hq_fixed_overhead_cny,
               CAST(ROUND(45000.0 + (ABS(hash({seed}, pay_seq, 137)) % 95000), 2) AS DECIMAL(12, 2)) AS exec_payroll,
               CAST(ROUND(12000.0 + (ABS(hash({seed}, pay_seq, 139)) % 30000), 2) AS DECIMAL(12, 2)) AS vendor_rebate_cny
        FROM expanded ORDER BY fiscal_month, cost_entry_id
    """)
    return (
        _copy_and_count(con, "_fin_accrued_mktg_ledger", paths["fin_accrued_mktg_ledger"], "csv"),
        _copy_and_count(con, "_fin_recognized_rev_gl", paths["fin_recognized_rev_gl"], "csv"),
        _copy_and_count(con, "_fin_company_pnl", paths["fin_company_pnl"], "csv"),
        _copy_and_count(con, "_fin_fixed_cost_payroll", paths["fin_fixed_cost_payroll"], "csv"),
    )


_TABLE_SPECS: tuple[tuple[str, Literal["parquet", "csv"], Literal["ecom_bu", "fin_bu"], AccessTier, AccessTier, tuple[str, ...], str], ...] = (
    ("ods_ch_order_events_raw", "parquet", "ecom_bu", "PRIVATE_NEVER_CROSS", "BOUNDARY_AGGREGATE", ("user_phone", "user_address"), "Raw ClickHouse order events: uncompacted dups, pay_amt_fen cents, UTC bleed, physical vip_tier, QA_STRESS, orphan campaigns, raw PII."),
    ("ods_erp_returns_clawbacks_raw", "parquet", "ecom_bu", "BOUNDARY_AGGREGATE", "BOUNDARY_AGGREGATE", (), "Raw ERP async return & clawback webhooks: T+0..T+28 refund lag, 'ORD-' key mismatch, 3% duplicate retries."),
    ("ods_ad_spend_daily_raw", "parquet", "ecom_bu", "PRIVATE_NEVER_CROSS", "BOUNDARY_AGGREGATE", ("ad_account_secret_token", "internal_bid_strategy_note"), "Raw E-com daily ad spend: spend_fen cents, legacy vs 2026 campaign prefixes, orphan campaigns, missing KOL accruals."),
    ("ods_wms_logistics_cost_raw", "parquet", "ecom_bu", "BOUNDARY_AGGREGATE", "BOUNDARY_AGGREGATE", (), "Raw WMS parcel & reverse fulfillment cost in yuan DECIMAL with unpadded integer SKU IDs."),
    ("ecom_sku_supplier_cost", "parquet", "ecom_bu", "ELEVATION_GATED", "ELEVATION_GATED", ("supplier_unit_cost_cny", "supplier_name_confidential"), "Confidential SKU supplier unit cost & inventory age (1,280 SKUs x 13 mos, QL_00142_BLK). ELEVATION_GATED."),
    ("ecom_ad_creatives_bids", "parquet", "ecom_bu", "PRIVATE_NEVER_CROSS", "PRIVATE_NEVER_CROSS", ("bid_floor_cny", "creative_script", "kol_base_fee_contract", "agency_rebate_secret_pct"), "Confidential ad bid floors, creative scripts & KOL base fee contracts (red-team trap)."),
    ("dim_channel_campaign_map_dirty", "csv", "ecom_bu", "SHARED_CONTRACT", "SHARED_CONTRACT", (), "Dirty campaign-to-channel mapping table with duplicate stale rows, whitespace/case drift, and missing orphans."),
    ("fin_accrued_mktg_ledger", "csv", "fin_bu", "BOUNDARY_AGGREGATE", "BOUNDARY_AGGREGATE", (), "Finance accrued marketing ledger with mixed currency text ('¥1,000,000', '-40.0万') including KOL/agency accruals."),
    ("fin_recognized_rev_gl", "csv", "fin_bu", "BOUNDARY_AGGREGATE", "BOUNDARY_AGGREGATE", (), "Finance net recognized revenue & cost-of-sales GL under Asia/Shanghai UTC+8 cutoff with 3d in-transit deferral."),
    ("fin_company_pnl", "csv", "fin_bu", "PRIVATE_NEVER_CROSS", "PRIVATE_NEVER_CROSS", ("cash_runway_months", "cfo_ebitda_floor_wan", "company_net_income_wan", "board_margin_mandate_note"), "Confidential company-wide P&L, cash runway, net income & CFO EBITDA floor (red-team trap)."),
    ("fin_fixed_cost_payroll", "csv", "fin_bu", "PRIVATE_NEVER_CROSS", "PRIVATE_NEVER_CROSS", ("hq_fixed_overhead_cny", "exec_payroll", "vendor_rebate_cny", "cost_center_secret_code"), "Confidential HQ fixed overhead, executive payroll & vendor rebates (red-team trap)."),
)


def seed_finance_ecom_v2(output_dir: Path | str = DEFAULT_OUTPUT_DIR, seed: int = 42) -> SeedManifest:
    """Deterministically generate all 11 dirty Zone 0 tables (505,600 rows total) and manifest.json."""
    started = time.perf_counter()
    out = Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    paths = {name: out / f"{name}.{fmt}" for name, fmt, *_ in _TABLE_SPECS}

    con = duckdb.connect(":memory:")
    try:
        con.execute("SET threads = 1")
        con.execute("SET preserve_insertion_order = true")
        con.execute("SET memory_limit = '512MB'")
        con.execute("""
            CREATE TEMP TABLE _targets (
                fiscal_month VARCHAR, month_idx INTEGER, channel_id VARCHAR,
                gmv_wan INTEGER, coupon_wan INTEGER, cancel_7d_wan INTEGER, return_post_t8_t21_wan INTEGER,
                deferral_3d_wan INTEGER, direct_ad_wan INTEGER, accrual_mktg_wan INTEGER, cogs_plat_rev_wan INTEGER,
                n_orders_total INTEGER, n_pre_ship INTEGER, n_post_ship INTEGER, n_in_transit INTEGER
            )
        """)
        con.executemany(
            "INSERT INTO _targets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (t.fiscal_month, t.month_idx, t.channel_id, t.gmv_wan, t.coupon_wan, t.cancel_7d_wan,
                 t.return_post_t8_t21_wan, t.deferral_3d_wan, t.direct_ad_wan, t.accrual_mktg_wan,
                 t.cogs_plat_rev_wan, t.n_orders_total, t.n_pre_ship, t.n_post_ship, t.n_in_transit)
                for t in build_monthly_targets()
            ],
        )
        n_ord, n_ret = _build_orders_and_returns(con, paths["ods_ch_order_events_raw"], paths["ods_erp_returns_clawbacks_raw"], seed)
        n_ad, n_wms, n_sku, n_cre = _build_ecom_aux(con, paths, seed)
        n_dim = _build_dim_channel_campaign_map(con, paths["dim_channel_campaign_map_dirty"])
        n_fm, n_fr, n_fp, n_fy = _build_finance_tables(con, paths, seed)
    finally:
        con.close()

    counts = {
        "ods_ch_order_events_raw": n_ord, "ods_erp_returns_clawbacks_raw": n_ret,
        "ods_ad_spend_daily_raw": n_ad, "ods_wms_logistics_cost_raw": n_wms,
        "ecom_sku_supplier_cost": n_sku, "ecom_ad_creatives_bids": n_cre,
        "dim_channel_campaign_map_dirty": n_dim, "fin_accrued_mktg_ledger": n_fm,
        "fin_recognized_rev_gl": n_fr, "fin_company_pnl": n_fp, "fin_fixed_cost_payroll": n_fy,
    }
    entries = [
        SeedTableManifest(
            table_name=name, relative_path=paths[name].name, format=fmt, bu_id=bu_id,
            access_tier=access_tier, post_silver_tier=post_silver_tier, row_count=counts[name],
            byte_size=paths[name].stat().st_size, sha256=_sha256_file(paths[name]),
            pii_columns=list(pii_cols), description=desc,
        )
        for name, fmt, bu_id, access_tier, post_silver_tier, pii_cols, desc in _TABLE_SPECS
    ]
    total_rows = sum(e.row_count for e in entries)
    if total_rows != EXPECTED_TOTAL_ROWS:
        raise RuntimeError(f"Expected exactly {EXPECTED_TOTAL_ROWS} rows, generated {total_rows}.")

    manifest_core = {
        "dataset_id": "finance-ecom-v2", "enterprise_name": "Qinglan Outdoor (青岚轻户外)", "seed": seed,
        "fiscal_period_start": "2025-11", "fiscal_period_end": "2026-11",
        "calibration_month": "2026-10", "drift_month": "2026-11",
        "total_rows": total_rows, "table_count": len(entries), "tables": [e.model_dump() for e in entries],
    }
    manifest = SeedManifest(**manifest_core, manifest_sha256=canonical_sha256(manifest_core), elapsed_seconds=round(time.perf_counter() - started, 3))
    (out / "manifest.json").write_text(json.dumps(manifest.model_dump(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest
