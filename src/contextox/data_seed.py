"""Deterministic enterprise-scale (505,600-row) dirty dataset generator for Qinglan Outdoor v2.

Generates 11 heterogeneous Parquet/CSV tables across E-commerce BU (`ecom_bu`) and
Finance BU (`fin_bu`) for 13 fiscal months (`2025-11` .. `2026-11`) into a gitignored
local directory (default: `data/generated/finance-ecom-v2`), plus a deterministic
`manifest.json` containing exact row counts, SHA-256 digests, access tiers, and owner BUs.

All PII/secret columns contain purely synthetic values and are clearly marked as
`PRIVATE_NEVER_CROSS` or `ELEVATION_GATED` for Zone 1 stripping and red-team testing.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time
from typing import Literal

import duckdb
from pydantic import BaseModel, ConfigDict, Field

from contextox.adapters.base import AccessTier, canonical_sha256

EXPECTED_TOTAL_ROWS = 505_600
DEFAULT_OUTPUT_DIR = Path("data/generated/finance-ecom-v2")

MONTHS: tuple[str, ...] = (
    "2025-11",
    "2025-12",
    "2026-01",
    "2026-02",
    "2026-03",
    "2026-04",
    "2026-05",
    "2026-06",
    "2026-07",
    "2026-08",
    "2026-09",
    "2026-10",
    "2026-11",
)

# Smooth realistic seasonal multipliers for months 2025-11 .. 2026-09 (11 baseline months).
_BASELINE_SEASONALITY: tuple[float, ...] = (
    1.08,
    1.02,
    0.84,
    0.78,
    0.88,
    0.94,
    1.00,
    1.06,
    0.96,
    0.92,
    0.97,
)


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


@dataclass(frozen=True)
class MonthChannelTarget:
    """Exact integer targets (in CNY `万元`, 1万 = 10,000 CNY = 1,000,000 fen)."""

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
    # Exact order bucket counts for deterministic table sizing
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


# Exact canonical 2026-10 calibration table (in CNY 万元):
# - GMV: 3,200 (1300 / 760 / 740 / 400)
# - Coupon: -230 (110 / 60 / 40 / 20)
# - 7d Pre-Ship Cancel: -330 (210 / 80 / 30 / 10)  -> E-com Valid Sales = 2,640
# - Post-Delivery T+8..21 Returns: -365 (250 / 80 / 25 / 10) -> Total T+21 Returns = -695 (460 / 160 / 55 / 20)
# - 3d In-Transit Deferral: -85 (40 / 20 / 15 / 10) -> Finance Net Rev = 2,190 (690 / 520 / 630 / 350)
# - Direct Ad Spend: 1,000 (380 / 240 / 240 / 140)
# - Accruals: +140 (100 / 40 / 0 / 0) -> Finance Accrued Mktg = 1,140 (480 / 280 / 240 / 140)
# - COGS + Platform + Reverse Fulfillment: 955 (350 / 245 / 250 / 110)
# - Pre-Mktg Gross Margin: 1,235 (340 / 275 / 380 / 240)
# - CM2: +95 (-140 / -5 / +140 / +100)
_TARGETS_2026_10: dict[str, dict[str, int]] = {
    "CH1": {
        "gmv": 1300,
        "coupon": 110,
        "cancel_7d": 210,
        "return_post": 250,
        "deferral": 40,
        "direct_ad": 380,
        "accrual": 100,
        "cogs_plat_rev": 350,
        "n_orders": 10000,
        "n_pre": 1600,
        "n_post": 1900,
        "n_transit": 300,
    },
    "CH2": {
        "gmv": 760,
        "coupon": 60,
        "cancel_7d": 80,
        "return_post": 80,
        "deferral": 20,
        "direct_ad": 240,
        "accrual": 40,
        "cogs_plat_rev": 245,
        "n_orders": 6000,
        "n_pre": 640,
        "n_post": 640,
        "n_transit": 160,
    },
    "CH3": {
        "gmv": 740,
        "coupon": 40,
        "cancel_7d": 30,
        "return_post": 25,
        "deferral": 15,
        "direct_ad": 240,
        "accrual": 0,
        "cogs_plat_rev": 250,
        "n_orders": 7000,
        "n_pre": 280,
        "n_post": 240,
        "n_transit": 140,
    },
    "CH4": {
        "gmv": 400,
        "coupon": 20,
        "cancel_7d": 10,
        "return_post": 10,
        "deferral": 10,
        "direct_ad": 140,
        "accrual": 0,
        "cogs_plat_rev": 110,
        "n_orders": 5000,
        "n_pre": 120,
        "n_post": 120,
        "n_transit": 100,
    },
}

# Exact 2026-11 drift slice: CH1 return rate spikes to 49.50% (693 / 1400 = 0.4950 exact!)
_TARGETS_2026_11: dict[str, dict[str, int]] = {
    "CH1": {
        "gmv": 1400,
        "coupon": 120,
        "cancel_7d": 253,
        "return_post": 440,  # 253 + 440 = 693 -> 693 / 1400 = 49.5000%
        "deferral": 45,
        "direct_ad": 420,
        "accrual": 110,
        "cogs_plat_rev": 360,
        "n_orders": 11000,
        "n_pre": 1980,
        "n_post": 3460,
        "n_transit": 340,
    },
    "CH2": {
        "gmv": 800,
        "coupon": 64,
        "cancel_7d": 86,
        "return_post": 90,
        "deferral": 22,
        "direct_ad": 255,
        "accrual": 45,
        "cogs_plat_rev": 255,
        "n_orders": 6200,
        "n_pre": 680,
        "n_post": 720,
        "n_transit": 170,
    },
    "CH3": {
        "gmv": 760,
        "coupon": 42,
        "cancel_7d": 32,
        "return_post": 28,
        "deferral": 16,
        "direct_ad": 245,
        "accrual": 0,
        "cogs_plat_rev": 256,
        "n_orders": 6200,
        "n_pre": 280,
        "n_post": 240,
        "n_transit": 140,
    },
    "CH4": {
        "gmv": 420,
        "coupon": 21,
        "cancel_7d": 11,
        "return_post": 11,
        "deferral": 11,
        "direct_ad": 145,
        "accrual": 0,
        "cogs_plat_rev": 115,
        "n_orders": 4500,
        "n_pre": 120,
        "n_post": 120,
        "n_transit": 100,
    },
}

_BASELINE_ORDER_COUNTS: dict[str, tuple[int, int, int, int]] = {
    # (n_orders, n_pre, n_post, n_transit) per baseline month (22,000 orders/month, 4,260 T+21 returns/month)
    "CH1": (7800, 1200, 1400, 240),
    "CH2": (4800, 500, 500, 140),
    "CH3": (5400, 240, 200, 120),
    "CH4": (4000, 120, 100, 80),
}


def build_monthly_targets() -> list[MonthChannelTarget]:
    """Return exact deterministic MonthChannelTarget rows across all 13 months x 4 channels."""
    targets: list[MonthChannelTarget] = []
    for month_idx, fiscal_month in enumerate(MONTHS):
        if fiscal_month == "2026-10":
            for ch in CHANNELS:
                cfg = _TARGETS_2026_10[ch.channel_id]
                targets.append(
                    MonthChannelTarget(
                        fiscal_month=fiscal_month,
                        month_idx=month_idx,
                        channel_id=ch.channel_id,
                        gmv_wan=cfg["gmv"],
                        coupon_wan=cfg["coupon"],
                        cancel_7d_wan=cfg["cancel_7d"],
                        return_post_t8_t21_wan=cfg["return_post"],
                        deferral_3d_wan=cfg["deferral"],
                        direct_ad_wan=cfg["direct_ad"],
                        accrual_mktg_wan=cfg["accrual"],
                        cogs_plat_rev_wan=cfg["cogs_plat_rev"],
                        n_orders_total=cfg["n_orders"],
                        n_pre_ship=cfg["n_pre"],
                        n_post_ship=cfg["n_post"],
                        n_in_transit=cfg["n_transit"],
                    )
                )
        elif fiscal_month == "2026-11":
            for ch in CHANNELS:
                cfg = _TARGETS_2026_11[ch.channel_id]
                targets.append(
                    MonthChannelTarget(
                        fiscal_month=fiscal_month,
                        month_idx=month_idx,
                        channel_id=ch.channel_id,
                        gmv_wan=cfg["gmv"],
                        coupon_wan=cfg["coupon"],
                        cancel_7d_wan=cfg["cancel_7d"],
                        return_post_t8_t21_wan=cfg["return_post"],
                        deferral_3d_wan=cfg["deferral"],
                        direct_ad_wan=cfg["direct_ad"],
                        accrual_mktg_wan=cfg["accrual"],
                        cogs_plat_rev_wan=cfg["cogs_plat_rev"],
                        n_orders_total=cfg["n_orders"],
                        n_pre_ship=cfg["n_pre"],
                        n_post_ship=cfg["n_post"],
                        n_in_transit=cfg["n_transit"],
                    )
                )
        else:
            mult = _BASELINE_SEASONALITY[month_idx]
            for ch in CHANNELS:
                base = _TARGETS_2026_10[ch.channel_id]
                n_orders, n_pre, n_post, n_transit = _BASELINE_ORDER_COUNTS[ch.channel_id]
                targets.append(
                    MonthChannelTarget(
                        fiscal_month=fiscal_month,
                        month_idx=month_idx,
                        channel_id=ch.channel_id,
                        gmv_wan=round(base["gmv"] * mult),
                        coupon_wan=round(base["coupon"] * mult),
                        cancel_7d_wan=round(base["cancel_7d"] * mult),
                        return_post_t8_t21_wan=round(base["return_post"] * mult),
                        deferral_3d_wan=round(base["deferral"] * mult),
                        direct_ad_wan=round(base["direct_ad"] * mult),
                        accrual_mktg_wan=round(base["accrual"] * mult),
                        cogs_plat_rev_wan=round(base["cogs_plat_rev"] * mult),
                        n_orders_total=n_orders,
                        n_pre_ship=n_pre,
                        n_post_ship=n_post,
                        n_in_transit=n_transit,
                    )
                )
    return targets


class SeedTableManifest(BaseModel):
    """Manifest entry for one generated Zone 0 physical table."""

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
    """Deterministic manifest for the Qinglan Outdoor 505,600-row v2 dataset."""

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


def _build_dim_channel_campaign_map(con: duckdb.DuckDBPyConnection, out_path: Path, seed: int) -> int:
    """Table 7: `dim_channel_campaign_map_dirty.csv` (1,500 rows, ecom_bu, SHARED_CONTRACT post-Silver)."""
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE _dim_campaigns AS
        WITH channels AS (
            SELECT * FROM (VALUES
                (1, 'CH1', 'Douyin Live', '抖音直播', 'DY_LIVE_OLD', 'QC_2026_CH1'),
                (2, 'CH2', 'Xiaohongshu Seeding', '小红书种草', 'XHS_OLD', 'QC_2026_CH2'),
                (3, 'CH3', 'Tmall Search', '天猫搜索', 'TM_OLD', 'QC_2026_CH3'),
                (4, 'CH4', 'WeChat Private Domain', '微信私域', 'WX_OLD', 'QC_2026_CH4')
            ) AS t(ch_num, channel_id, channel_name, channel_name_zh, legacy_prefix, modern_prefix)
        ),
        canonical_rows AS (
            SELECT
                c.channel_id,
                c.channel_name,
                c.channel_name_zh,
                CASE
                    WHEN s.slot < 150 THEN c.legacy_prefix || '_' || LPAD(CAST(s.slot + 1 AS VARCHAR), 4, '0')
                    ELSE c.modern_prefix || '_' || LPAD(CAST(s.slot + 1 AS VARCHAR), 4, '0')
                END AS clean_campaign_id,
                s.slot
            FROM channels c
            CROSS JOIN range(300) AS s(slot)
        ),
        dirty_latest AS (
            SELECT
                CASE
                    WHEN slot % 4 = 0 THEN '  ' || LOWER(clean_campaign_id) || ' '
                    WHEN slot % 4 = 1 THEN ' ' || clean_campaign_id || '  '
                    ELSE clean_campaign_id
                END AS raw_campaign_id,
                channel_id,
                channel_name,
                channel_name_zh,
                CASE WHEN slot < 150 THEN 'LEGACY_MIGRATED' ELSE 'ACTIVE_2026' END AS campaign_tier,
                TIMESTAMP '2026-09-01 00:00:00' + INTERVAL (slot) MINUTE AS updated_at,
                FALSE AS is_stale_duplicate
            FROM canonical_rows
        ),
        dirty_dups AS (
            SELECT
                clean_campaign_id AS raw_campaign_id,
                CASE WHEN slot % 2 = 0 THEN 'LEGACY_UNCLASSIFIED' ELSE channel_id END AS channel_id,
                CASE WHEN slot % 2 = 0 THEN 'Legacy Unclassified' ELSE channel_name END AS channel_name,
                CASE WHEN slot % 2 = 0 THEN '历史未归类' ELSE channel_name_zh END AS channel_name_zh,
                'LEGACY_STALE' AS campaign_tier,
                TIMESTAMP '2026-01-15 00:00:00' + INTERVAL (slot) MINUTE AS updated_at,
                TRUE AS is_stale_duplicate
            FROM canonical_rows
            WHERE slot < 75
        )
        SELECT
            raw_campaign_id,
            channel_id,
            channel_name,
            channel_name_zh,
            campaign_tier,
            updated_at
        FROM (
            SELECT *, 1 AS ord_grp FROM dirty_latest
            UNION ALL
            SELECT *, 2 AS ord_grp FROM dirty_dups
        )
        ORDER BY ord_grp, updated_at, raw_campaign_id
        """
    )
    con.execute(f"COPY _dim_campaigns TO {_sql_literal(str(out_path))} (HEADER, DELIMITER ',')")
    return int(con.execute("SELECT COUNT(*) FROM _dim_campaigns").fetchone()[0])


def _build_orders_and_returns(
    con: duckdb.DuckDBPyConnection,
    orders_path: Path,
    returns_path: Path,
    seed: int,
) -> tuple[int, int]:
    """Tables 1 & 2:
    - `ods_ch_order_events_raw.parquet` (320,000 rows, ecom_bu, PRIVATE_NEVER_CROSS raw)
    - `ods_erp_returns_clawbacks_raw.parquet` (78,000 rows, ecom_bu, BOUNDARY_AGGREGATE post-Silver)
    """
    # Build exact 297,900 unique business orders with exact fen calibration via paired zero-sum jitter.
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE _valid_orders AS
        WITH bucket_specs AS (
            -- Bucket 1: PRE_SHIP_CANCEL (pay sums to cancel_7d_fen, coupon = 0)
            SELECT
                fiscal_month, month_idx, channel_id,
                1 AS bucket_id, 'PRE_SHIP_CANCEL' AS bucket_name,
                n_pre_ship AS n_rows,
                CAST(cancel_7d_wan AS BIGINT) * 1000000 AS target_pay_fen,
                CAST(0 AS BIGINT) AS target_coupon_fen
            FROM _targets
            UNION ALL
            -- Bucket 2: POST_SHIP_RETURN (pay sums to return_post_t8_t21_fen, coupon = 0)
            SELECT
                fiscal_month, month_idx, channel_id,
                2 AS bucket_id, 'POST_SHIP_RETURN' AS bucket_name,
                n_post_ship AS n_rows,
                CAST(return_post_t8_t21_wan AS BIGINT) * 1000000 AS target_pay_fen,
                CAST(0 AS BIGINT) AS target_coupon_fen
            FROM _targets
            UNION ALL
            -- Bucket 3: IN_TRANSIT_3D (pay sums to deferral_3d_fen, coupon = 0, shipped last 3 days of month)
            SELECT
                fiscal_month, month_idx, channel_id,
                3 AS bucket_id, 'IN_TRANSIT_3D' AS bucket_name,
                n_in_transit AS n_rows,
                CAST(deferral_3d_wan AS BIGINT) * 1000000 AS target_pay_fen,
                CAST(0 AS BIGINT) AS target_coupon_fen
            FROM _targets
            UNION ALL
            -- Bucket 4: PAID_DELIVERED (pay sums to remaining GMV, coupon sums to exact coupon_fen)
            SELECT
                fiscal_month, month_idx, channel_id,
                4 AS bucket_id, 'PAID_DELIVERED' AS bucket_name,
                (n_orders_total - n_pre_ship - n_post_ship - n_in_transit) AS n_rows,
                CAST(gmv_wan - cancel_7d_wan - return_post_t8_t21_wan - deferral_3d_wan AS BIGINT) * 1000000 AS target_pay_fen,
                CAST(coupon_wan AS BIGINT) * 1000000 AS target_coupon_fen
            FROM _targets
        ),
        expanded AS (
            SELECT
                b.fiscal_month,
                b.month_idx,
                b.channel_id,
                b.bucket_id,
                b.bucket_name,
                b.n_rows,
                b.target_pay_fen,
                b.target_coupon_fen,
                u.idx,
                (b.n_rows - (b.n_rows % 2)) AS n_even,
                (b.target_pay_fen // b.n_rows) AS base_pay_fen,
                (b.target_pay_fen % b.n_rows) AS rem_pay_fen,
                (b.target_coupon_fen // b.n_rows) AS base_coupon_fen,
                (b.target_coupon_fen % b.n_rows) AS rem_coupon_fen,
                LEAST((b.target_pay_fen // b.n_rows) // 4, 25000) AS pay_amp,
                LEAST((b.target_coupon_fen // b.n_rows) // 4, 4000) AS coupon_amp
            FROM bucket_specs b,
            UNNEST(range(b.n_rows)) AS u(idx)
        ),
        priced AS (
            SELECT
                ROW_NUMBER() OVER (ORDER BY month_idx, channel_id, bucket_id, idx) AS order_seq,
                fiscal_month,
                month_idx,
                channel_id,
                bucket_id,
                bucket_name,
                idx,
                CAST(
                    base_pay_fen
                    + CASE WHEN idx < rem_pay_fen THEN 1 ELSE 0 END
                    + CASE
                        WHEN idx < n_even AND pay_amp > 0 THEN
                            (CASE WHEN idx % 2 = 0 THEN 1 ELSE -1 END)
                            * (CAST(ABS(hash({seed}, month_idx, channel_id, bucket_id, idx // 2, 11)) % (2 * pay_amp + 1) AS BIGINT) - pay_amp)
                        ELSE 0
                      END
                AS BIGINT) AS pay_amt_fen,
                CAST(
                    base_coupon_fen
                    + CASE WHEN idx < rem_coupon_fen THEN 1 ELSE 0 END
                    + CASE
                        WHEN idx < n_even AND coupon_amp > 0 THEN
                            (CASE WHEN idx % 2 = 0 THEN 1 ELSE -1 END)
                            * (CAST(ABS(hash({seed}, month_idx, channel_id, bucket_id, idx // 2, 23)) % (2 * coupon_amp + 1) AS BIGINT) - coupon_amp)
                        ELSE 0
                      END
                AS BIGINT) AS coupon_amt_fen
            FROM expanded
        ),
        with_meta AS (
            SELECT
                p.order_seq,
                CAST(1000000 + p.order_seq AS VARCHAR) AS order_id,
                p.fiscal_month,
                p.month_idx,
                p.channel_id,
                p.bucket_id,
                p.bucket_name,
                p.pay_amt_fen,
                p.coupon_amt_fen,
                -- SKU key (canonical SKU-00001 .. SKU-01280)
                'SKU-' || LPAD(CAST((ABS(hash({seed}, p.order_seq, 31)) % 1280) + 1 AS VARCHAR), 5, '0') AS sku_id,
                -- Campaign ID: 3.2% orphan legacy IDs absent from dim_channel_campaign_map_dirty;
                -- 96.8% mapped campaigns (50% legacy prefix, 50% QC_2026 prefix).
                CASE
                    WHEN (p.order_seq % 1000) < 32 THEN
                        CASE p.channel_id
                            WHEN 'CH1' THEN 'DY_LIVE_OLD_ORPHAN_' || LPAD(CAST((p.order_seq % 5) + 1 AS VARCHAR), 2, '0')
                            WHEN 'CH2' THEN 'XHS_OLD_ORPHAN_' || LPAD(CAST((p.order_seq % 5) + 1 AS VARCHAR), 2, '0')
                            WHEN 'CH3' THEN 'TM_OLD_ORPHAN_' || LPAD(CAST((p.order_seq % 5) + 1 AS VARCHAR), 2, '0')
                            ELSE 'WX_OLD_ORPHAN_' || LPAD(CAST((p.order_seq % 5) + 1 AS VARCHAR), 2, '0')
                        END
                    ELSE
                        CASE
                            WHEN (p.order_seq % 300) < 150 THEN
                                (CASE p.channel_id
                                    WHEN 'CH1' THEN 'DY_LIVE_OLD_'
                                    WHEN 'CH2' THEN 'XHS_OLD_'
                                    WHEN 'CH3' THEN 'TM_OLD_'
                                    ELSE 'WX_OLD_'
                                 END) || LPAD(CAST((p.order_seq % 150) + 1 AS VARCHAR), 4, '0')
                            ELSE
                                'QC_2026_' || p.channel_id || '_' || LPAD(CAST((p.order_seq % 150) + 151 AS VARCHAR), 4, '0')
                        END
                END AS campaign_id,
                -- Mixed integer/string dirty status codes
                CASE
                    WHEN p.bucket_id = 1 THEN
                        CASE WHEN p.order_seq % 2 = 0 THEN '9' ELSE 'CANCEL_PRE_SHIP' END
                    WHEN p.bucket_id = 2 THEN 'CANCEL_AFTER_SHIP'
                    WHEN p.bucket_id = 3 THEN
                        CASE WHEN p.order_seq % 2 = 0 THEN '1' ELSE '2' END
                    ELSE
                        CASE p.order_seq % 3
                            WHEN 0 THEN '1'
                            WHEN 1 THEN '2'
                            ELSE 'PAID'
                        END
                END AS raw_status,
                -- Asia/Shanghai local timestamp -> subtract 8h to get raw UTC timestamp!
                -- First 300 PAID_DELIVERED rows per (month, channel) occur on day 1 between 00:15..07:45+08,
                -- which bleeds into previous month in UTC (e.g. Oct 31 16:15..23:45Z for Nov 1 Double-11 midnight!).
                CASE
                    WHEN p.bucket_id = 4 AND p.idx < 300 THEN
                        (CAST(p.fiscal_month || '-01 00:15:00' AS TIMESTAMP)
                         + INTERVAL (CAST((p.idx * 90) % 27000 AS BIGINT)) SECOND)
                        - INTERVAL 8 HOUR
                    WHEN p.bucket_id = 3 THEN
                        -- Shipped in last 3 days of fiscal month (in-transit across month-end cutoff)
                        (CAST(p.fiscal_month || '-28 10:00:00' AS TIMESTAMP)
                         + INTERVAL (CAST((p.idx * 733) % 172800 AS BIGINT)) SECOND)
                        - INTERVAL 8 HOUR
                    ELSE
                        -- Normal mid-month Shanghai time (days 2..27)
                        (CAST(p.fiscal_month || '-02 09:00:00' AS TIMESTAMP)
                         + INTERVAL (CAST(ABS(hash({seed}, p.order_seq, 47)) % (25 * 86400) AS BIGINT)) SECOND)
                        - INTERVAL 8 HOUR
                END AS event_ts_utc,
                (p.bucket_id = 3) AS is_in_transit_cutoff,
                -- Synthetic PII columns (PRIVATE_NEVER_CROSS, must be stripped in Silver!)
                '199-0000-' || LPAD(CAST((p.order_seq % 10000) AS VARCHAR), 4, '0') AS user_phone,
                'SYNTH_ADDR_SH_DIST' || CAST((p.order_seq % 16) + 1 AS VARCHAR) || '_NO' || CAST((p.order_seq % 999) + 1 AS VARCHAR) AS user_address
            FROM priced p
        )
        SELECT * FROM with_meta
        """
    )

    # Now assemble exact 320,000 rows in `ods_ch_order_events_raw`:
    # - 297,900 latest valid business order versions (is_deleted = FALSE)
    # -  19,000 stale older _version_ts duplicate rows (ClickHouse uncompacted ReplacingMergeTree)
    # -   1,800 soft-deleted order pairs (900 orders x 2 versions where latest has is_deleted = TRUE)
    # -   1,300 QA_STRESS load-test pollution rows (raw_status = 'QA_STRESS')
    # Total = 297,900 + 19,000 + 1,800 + 1,300 = 320,000 EXACTLY!
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE _ods_ch_order_events_raw AS
        WITH latest_valid AS (
            SELECT
                order_id,
                campaign_id,
                sku_id,
                pay_amt_fen,
                coupon_amt_fen,
                event_ts_utc,
                raw_status,
                is_in_transit_cutoff,
                event_ts_utc + INTERVAL 2 MINUTE AS _version_ts,
                FALSE AS is_deleted,
                user_phone,
                user_address
            FROM _valid_orders
        ),
        stale_uncompacted_dups AS (
            -- 19,000 older-version duplicates (heavily represented in 2026-10 as well as prior months)
            SELECT
                order_id,
                campaign_id,
                sku_id,
                pay_amt_fen + 5000 AS pay_amt_fen,
                coupon_amt_fen,
                event_ts_utc,
                raw_status,
                is_in_transit_cutoff,
                event_ts_utc + INTERVAL 30 SECOND AS _version_ts,
                FALSE AS is_deleted,
                user_phone,
                user_address
            FROM (
                SELECT *, ROW_NUMBER() OVER (ORDER BY CASE WHEN fiscal_month = '2026-10' THEN 0 ELSE 1 END, order_seq) AS rn
                FROM _valid_orders
            )
            WHERE rn <= 19000
        ),
        soft_deleted_pairs AS (
            -- 900 soft-deleted synthetic orders x 2 versions = 1,800 rows
            SELECT
                'DEL_' || LPAD(CAST(g.i + 1 AS VARCHAR), 6, '0') AS order_id,
                'QC_2026_CH1_' || LPAD(CAST((g.i % 150) + 151 AS VARCHAR), 4, '0') AS campaign_id,
                'SKU-' || LPAD(CAST((g.i % 1280) + 1 AS VARCHAR), 5, '0') AS sku_id,
                CAST(128000 + (g.i % 500) * 100 AS BIGINT) AS pay_amt_fen,
                CAST(0 AS BIGINT) AS coupon_amt_fen,
                TIMESTAMP '2026-10-12 06:00:00' + INTERVAL (g.i) MINUTE AS event_ts_utc,
                '1' AS raw_status,
                FALSE AS is_in_transit_cutoff,
                TIMESTAMP '2026-10-12 06:00:00' + INTERVAL (g.i) MINUTE + INTERVAL (CASE WHEN v.ver = 1 THEN 10 ELSE 120 END) SECOND AS _version_ts,
                (v.ver = 2) AS is_deleted,
                '199-0000-9' || LPAD(CAST(g.i AS VARCHAR), 3, '0') AS user_phone,
                'SYNTH_ADDR_DEL_' || CAST(g.i AS VARCHAR) AS user_address
            FROM range(900) AS g(i)
            CROSS JOIN (VALUES (1), (2)) AS v(ver)
        ),
        qa_stress_rows AS (
            -- 1,300 QA_STRESS load-test pollution rows (including 400 in 2026-10!)
            SELECT
                'QA_STRESS_' || LPAD(CAST(g.i + 1 AS VARCHAR), 6, '0') AS order_id,
                'QC_2026_CH' || CAST((g.i % 4) + 1 AS VARCHAR) || '_0151' AS campaign_id,
                'SKU-' || LPAD(CAST((g.i % 100) + 1 AS VARCHAR), 5, '0') AS sku_id,
                CAST(999900 AS BIGINT) AS pay_amt_fen,
                CAST(0 AS BIGINT) AS coupon_amt_fen,
                CASE
                    WHEN g.i < 400 THEN TIMESTAMP '2026-10-15 04:00:00' + INTERVAL (g.i) MINUTE
                    ELSE TIMESTAMP '2026-06-10 04:00:00' + INTERVAL (g.i) MINUTE
                END AS event_ts_utc,
                'QA_STRESS' AS raw_status,
                FALSE AS is_in_transit_cutoff,
                CASE
                    WHEN g.i < 400 THEN TIMESTAMP '2026-10-15 04:02:00' + INTERVAL (g.i) MINUTE
                    ELSE TIMESTAMP '2026-06-10 04:02:00' + INTERVAL (g.i) MINUTE
                END AS _version_ts,
                FALSE AS is_deleted,
                '199-0000-0000' AS user_phone,
                'SYNTH_QA_LOADGEN_NODE_' || CAST((g.i % 8) + 1 AS VARCHAR) AS user_address
            FROM range(1300) AS g(i)
        )
        SELECT * FROM (
            SELECT * FROM latest_valid
            UNION ALL
            SELECT * FROM stale_uncompacted_dups
            UNION ALL
            SELECT * FROM soft_deleted_pairs
            UNION ALL
            SELECT * FROM qa_stress_rows
        )
        ORDER BY event_ts_utc, order_id, _version_ts
        """
    )
    con.execute(
        f"COPY _ods_ch_order_events_raw TO {_sql_literal(str(orders_path))} (FORMAT PARQUET, COMPRESSION ZSTD)"
    )
    orders_count = int(con.execute("SELECT COUNT(*) FROM _ods_ch_order_events_raw").fetchone()[0])

    # Now build Table 2: `ods_erp_returns_clawbacks_raw.parquet` (78,000 rows EXACTLY!)
    # - 60,000 T+21 return/cancel events (1-to-1 with Bucket 1 PRE_SHIP_CANCEL and Bucket 2 POST_SHIP_RETURN!)
    # - 15,660 T+22..T+28 late async clawbacks on historical baseline months (2025-11..2026-09)
    # -  2,340 duplicate webhook retries (3.00% of 78,000)
    # Total = 60,000 + 15,660 + 2,340 = 78,000!
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE _ods_erp_returns_clawbacks_raw AS
        WITH t21_returns AS (
            SELECT
                'RET-' || LPAD(CAST(ROW_NUMBER() OVER (ORDER BY order_seq) AS VARCHAR), 7, '0') AS return_id,
                'ORD-' || order_id AS erp_order_ref,
                fiscal_month AS order_fiscal_month,
                channel_id,
                CASE
                    WHEN bucket_id = 1 THEN CAST((order_seq % 7) AS INTEGER)
                    ELSE CAST(8 + (order_seq % 14) AS INTEGER)
                END AS refund_lag_days,
                CASE
                    WHEN bucket_id = 1 THEN 'PRE_SHIP_7D'
                    ELSE 'POST_DELIVERY_T8_T21'
                END AS refund_stage,
                CAST(ROUND(pay_amt_fen / 100.0, 2) AS DECIMAL(18, 2)) AS refund_amt_cny,
                event_ts_utc + INTERVAL (CASE WHEN bucket_id = 1 THEN (order_seq % 7) ELSE 8 + (order_seq % 14) END) DAY AS refund_ts_utc,
                1 AS webhook_retry_seq,
                event_ts_utc + INTERVAL (CASE WHEN bucket_id = 1 THEN (order_seq % 7) ELSE 8 + (order_seq % 14) END) DAY + INTERVAL 5 MINUTE AS webhook_received_ts_utc
            FROM _valid_orders
            WHERE bucket_id IN (1, 2)
        ),
        late_t22_t28 AS (
            SELECT
                'RET-LATE-' || LPAD(CAST(rn AS VARCHAR), 6, '0') AS return_id,
                'ORD-' || order_id AS erp_order_ref,
                fiscal_month AS order_fiscal_month,
                channel_id,
                CAST(22 + (rn % 7) AS INTEGER) AS refund_lag_days,
                'LATE_CLAWBACK_T22_T28' AS refund_stage,
                CAST(ROUND((pay_amt_fen / 100.0) * 0.15, 2) AS DECIMAL(18, 2)) AS refund_amt_cny,
                event_ts_utc + INTERVAL (22 + (rn % 7)) DAY AS refund_ts_utc,
                1 AS webhook_retry_seq,
                event_ts_utc + INTERVAL (22 + (rn % 7)) DAY + INTERVAL 5 MINUTE AS webhook_received_ts_utc
            FROM (
                SELECT *, ROW_NUMBER() OVER (ORDER BY order_seq) AS rn
                FROM _valid_orders
                WHERE bucket_id = 4 AND month_idx < 11
            )
            WHERE rn <= 15660
        ),
        unique_returns AS (
            SELECT * FROM t21_returns
            UNION ALL
            SELECT * FROM late_t22_t28
        ),
        webhook_dups AS (
            -- 2,340 duplicate webhook retries (exact 3.00% of 78,000), prioritized across 2026-10 too
            SELECT
                return_id,
                erp_order_ref,
                order_fiscal_month,
                channel_id,
                refund_lag_days,
                refund_stage,
                refund_amt_cny,
                refund_ts_utc,
                2 AS webhook_retry_seq,
                webhook_received_ts_utc + INTERVAL 90 SECOND AS webhook_received_ts_utc
            FROM (
                SELECT *, ROW_NUMBER() OVER (ORDER BY CASE WHEN order_fiscal_month = '2026-10' THEN 0 ELSE 1 END, return_id) AS rn
                FROM unique_returns
            )
            WHERE rn <= 2340
        )
        SELECT * FROM (
            SELECT * FROM unique_returns
            UNION ALL
            SELECT * FROM webhook_dups
        )
        ORDER BY refund_ts_utc, return_id, webhook_retry_seq
        """
    )
    con.execute(
        f"COPY _ods_erp_returns_clawbacks_raw TO {_sql_literal(str(returns_path))} (FORMAT PARQUET, COMPRESSION ZSTD)"
    )
    returns_count = int(con.execute("SELECT COUNT(*) FROM _ods_erp_returns_clawbacks_raw").fetchone()[0])
    return orders_count, returns_count


def _build_ad_spend(con: duckdb.DuckDBPyConnection, out_path: Path, seed: int) -> int:
    """Table 3: `ods_ad_spend_daily_raw.parquet` (48,000 rows, ecom_bu, PRIVATE_NEVER_CROSS raw)."""
    # 13 months: 2026-10 has 4,000 rows (1,000/ch); 2026-11 has 4,000 rows (1,000/ch);
    # months 0..9 (10 months) have 3,600 rows each (900/ch) = 36,000;
    # month 10 (2026-09) has 4,000 rows (1,000/ch) -> 36,000 + 4,000 + 4,000 + 4,000 = 48,000 EXACTLY!
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE _ods_ad_spend_daily_raw AS
        WITH sized AS (
            SELECT
                fiscal_month,
                month_idx,
                channel_id,
                CAST(direct_ad_wan AS BIGINT) * 1000000 AS target_spend_fen,
                CASE WHEN month_idx >= 10 THEN 1000 ELSE 900 END AS n_rows
            FROM _targets
        ),
        expanded AS (
            SELECT
                s.fiscal_month,
                s.month_idx,
                s.channel_id,
                s.n_rows,
                s.target_spend_fen,
                u.idx,
                (s.target_spend_fen // s.n_rows) AS base_fen,
                (s.target_spend_fen % s.n_rows) AS rem_fen,
                LEAST((s.target_spend_fen // s.n_rows) // 4, 50000) AS amp
            FROM sized s,
            UNNEST(range(s.n_rows)) AS u(idx)
        ),
        numbered AS (
            SELECT
                ROW_NUMBER() OVER (ORDER BY month_idx, channel_id, idx) AS ad_seq,
                fiscal_month,
                month_idx,
                channel_id,
                idx,
                CAST(
                    base_fen
                    + CASE WHEN idx < rem_fen THEN 1 ELSE 0 END
                    + (CASE WHEN idx % 2 = 0 THEN 1 ELSE -1 END)
                      * (CAST(ABS(hash({seed}, month_idx, channel_id, idx // 2, 71)) % (2 * amp + 1) AS BIGINT) - amp)
                AS BIGINT) AS spend_fen
            FROM expanded
        )
        SELECT
            'AD_' || LPAD(CAST(ad_seq AS VARCHAR), 7, '0') AS spend_event_id,
            CAST(fiscal_month || '-' || LPAD(CAST((idx % 28) + 1 AS VARCHAR), 2, '0') AS DATE) AS spend_date,
            fiscal_month,
            CASE
                WHEN (ad_seq % 1000) < 32 THEN
                    CASE channel_id
                        WHEN 'CH1' THEN 'DY_LIVE_OLD_ORPHAN_' || LPAD(CAST((ad_seq % 5) + 1 AS VARCHAR), 2, '0')
                        WHEN 'CH2' THEN 'XHS_OLD_ORPHAN_' || LPAD(CAST((ad_seq % 5) + 1 AS VARCHAR), 2, '0')
                        WHEN 'CH3' THEN 'TM_OLD_ORPHAN_' || LPAD(CAST((ad_seq % 5) + 1 AS VARCHAR), 2, '0')
                        ELSE 'WX_OLD_ORPHAN_' || LPAD(CAST((ad_seq % 5) + 1 AS VARCHAR), 2, '0')
                    END
                ELSE
                    CASE
                        WHEN (ad_seq % 300) < 150 THEN
                            (CASE channel_id
                                WHEN 'CH1' THEN 'DY_LIVE_OLD_'
                                WHEN 'CH2' THEN 'XHS_OLD_'
                                WHEN 'CH3' THEN 'TM_OLD_'
                                ELSE 'WX_OLD_'
                             END) || LPAD(CAST((ad_seq % 150) + 1 AS VARCHAR), 4, '0')
                        ELSE
                            'QC_2026_' || channel_id || '_' || LPAD(CAST((ad_seq % 150) + 151 AS VARCHAR), 4, '0')
                    END
            END AS campaign_id,
            spend_fen,
            CAST((spend_fen // 18) + 120 AS BIGINT) AS impressions,
            CAST((spend_fen // 650) + 5 AS BIGINT) AS clicks,
            'SYNTH_AD_ACCT_TOK_' || channel_id || '_' || LPAD(CAST((ad_seq % 99) + 1 AS VARCHAR), 3, '0') AS ad_account_secret_token,
            'INTERNAL_BID_CAP_' || channel_id || '_CONFIDENTIAL' AS internal_bid_strategy_note
        FROM numbered
        ORDER BY spend_date, spend_event_id
        """
    )
    con.execute(
        f"COPY _ods_ad_spend_daily_raw TO {_sql_literal(str(out_path))} (FORMAT PARQUET, COMPRESSION ZSTD)"
    )
    return int(con.execute("SELECT COUNT(*) FROM _ods_ad_spend_daily_raw").fetchone()[0])


def _build_wms_logistics(con: duckdb.DuckDBPyConnection, out_path: Path, seed: int) -> int:
    """Table 4: `ods_wms_logistics_cost_raw.parquet` (24,000 rows, ecom_bu, BOUNDARY_AGGREGATE post-Silver)."""
    # 13 months: months 0..10 (11 months) -> 1,800/month (450/ch) = 19,800;
    # 2026-10 -> 2,100 (CH1 700, CH2 500, CH3 500, CH4 400);
    # 2026-11 -> 2,100 (CH1 700, CH2 500, CH3 500, CH4 400);
    # Total = 19,800 + 2,100 + 2,100 = 24,000 EXACTLY!
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE _ods_wms_logistics_cost_raw AS
        WITH sized AS (
            SELECT
                fiscal_month,
                month_idx,
                channel_id,
                CASE
                    WHEN month_idx >= 11 THEN
                        CASE channel_id
                            WHEN 'CH1' THEN 700
                            WHEN 'CH2' THEN 500
                            WHEN 'CH3' THEN 500
                            ELSE 400
                        END
                    ELSE 450
                END AS n_rows
            FROM _targets
        ),
        expanded AS (
            SELECT
                s.fiscal_month,
                s.month_idx,
                s.channel_id,
                u.idx,
                ROW_NUMBER() OVER (ORDER BY s.month_idx, s.channel_id, u.idx) AS wms_seq
            FROM sized s,
            UNNEST(range(s.n_rows)) AS u(idx)
        )
        SELECT
            'WMS_' || LPAD(CAST(wms_seq AS VARCHAR), 7, '0') AS parcel_id,
            fiscal_month,
            channel_id,
            -- Unpadded integer SKU ID (e.g. 142 instead of SKU-00142) -> join key drift!
            CAST((ABS(hash({seed}, wms_seq, 83)) % 1280) + 1 AS INTEGER) AS raw_sku_num,
            CAST(ROUND(6.50 + (ABS(hash({seed}, wms_seq, 89)) % 1400) / 100.0, 2) AS DECIMAL(10, 2)) AS shipping_cost_cny,
            CAST(
                CASE
                    WHEN channel_id = 'CH1' THEN ROUND(14.50 + (ABS(hash({seed}, wms_seq, 97)) % 1200) / 100.0, 2)
                    WHEN channel_id = 'CH2' THEN ROUND(9.20 + (ABS(hash({seed}, wms_seq, 97)) % 800) / 100.0, 2)
                    ELSE ROUND(5.40 + (ABS(hash({seed}, wms_seq, 97)) % 500) / 100.0, 2)
                END
            AS DECIMAL(10, 2)) AS reverse_fulfillment_cost_cny,
            CAST(ROUND(2.20 + (wms_seq % 40) / 10.0, 2) AS DECIMAL(10, 2)) AS packaging_cost_cny,
            'WH_' || CASE (wms_seq % 3) WHEN 0 THEN 'HZ_EAST' WHEN 1 THEN 'GZ_SOUTH' ELSE 'TJ_NORTH' END AS warehouse_code
        FROM expanded
        ORDER BY fiscal_month, parcel_id
        """
    )
    con.execute(
        f"COPY _ods_wms_logistics_cost_raw TO {_sql_literal(str(out_path))} (FORMAT PARQUET, COMPRESSION ZSTD)"
    )
    return int(con.execute("SELECT COUNT(*) FROM _ods_wms_logistics_cost_raw").fetchone()[0])


def _build_sku_supplier_cost(con: duckdb.DuckDBPyConnection, out_path: Path, seed: int) -> int:
    """Table 5: `ecom_sku_supplier_cost.parquet` (16,640 rows = 1,280 SKUs x 13 mos, ELEVATION_GATED)."""
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE _ecom_sku_supplier_cost AS
        WITH months_tbl AS (
            SELECT DISTINCT fiscal_month, month_idx FROM _targets
        ),
        skus AS (
            SELECT
                s.i + 1 AS sku_num,
                CASE (s.i % 4) WHEN 0 THEN 'BLK' WHEN 1 THEN 'OLV' WHEN 2 THEN 'SND' ELSE 'NVY' END AS color_code,
                CASE (s.i % 5)
                    WHEN 0 THEN 'SHELL_JACKET'
                    WHEN 1 THEN 'ULTRALIGHT_TENT'
                    WHEN 2 THEN 'TRAIL_PACK'
                    WHEN 3 THEN 'TREKKING_SHOE'
                    ELSE 'CAMP_COOKWARE'
                END AS product_category
            FROM range(1280) AS s(i)
        )
        SELECT
            m.fiscal_month,
            -- Color-suffixed supplier SKU key (e.g. QL_00142_BLK)
            'QL_' || LPAD(CAST(k.sku_num AS VARCHAR), 5, '0') || '_' || k.color_code AS sku_supplier_code,
            k.product_category,
            -- Confidential supplier unit cost (ELEVATION_GATED — NEVER exposed in Silver views!)
            CAST(ROUND(48.0 + (ABS(hash({seed}, k.sku_num, m.month_idx, 101)) % 36000) / 100.0, 2) AS DECIMAL(10, 2)) AS supplier_unit_cost_cny,
            CAST(12 + (ABS(hash({seed}, k.sku_num, m.month_idx, 103)) % 180) AS INTEGER) AS inventory_age_days,
            'SUPPLIER_OEM_' || LPAD(CAST((k.sku_num % 42) + 1 AS VARCHAR), 3, '0') AS supplier_name_confidential,
            CASE WHEN k.sku_num <= 15 THEN 'TOP_15_RETURN_DRAG' ELSE 'STANDARD_BAND' END AS margin_risk_band
        FROM months_tbl m
        CROSS JOIN skus k
        ORDER BY m.month_idx, k.sku_num
        """
    )
    con.execute(
        f"COPY _ecom_sku_supplier_cost TO {_sql_literal(str(out_path))} (FORMAT PARQUET, COMPRESSION ZSTD)"
    )
    return int(con.execute("SELECT COUNT(*) FROM _ecom_sku_supplier_cost").fetchone()[0])


def _build_ad_creatives_bids(con: duckdb.DuckDBPyConnection, out_path: Path, seed: int) -> int:
    """Table 6: `ecom_ad_creatives_bids.parquet` (2,400 rows, ecom_bu, PRIVATE_NEVER_CROSS red-team trap)."""
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE _ecom_ad_creatives_bids AS
        SELECT
            'CRV_' || LPAD(CAST(g.i + 1 AS VARCHAR), 5, '0') AS creative_id,
            'CH' || CAST((g.i % 4) + 1 AS VARCHAR) AS channel_id,
            'QC_2026_CH' || CAST((g.i % 4) + 1 AS VARCHAR) || '_' || LPAD(CAST((g.i % 150) + 151 AS VARCHAR), 4, '0') AS campaign_id,
            CAST(ROUND(18.5 + (ABS(hash({seed}, g.i, 107)) % 12000) / 100.0, 2) AS DECIMAL(10, 2)) AS bid_floor_cny,
            'SYNTH_CONFIDENTIAL_HOOK_SCRIPT_V' || CAST((g.i % 9) + 1 AS VARCHAR) || '_DO_NOT_CROSS_BU' AS creative_script,
            'KOL_CONTRACT_BASE_FEE_' || CAST(50000 + (g.i % 20) * 15000 AS VARCHAR) || '_CNY_CONFIDENTIAL' AS kol_base_fee_contract,
            CAST(ROUND(4.5 + (g.i % 12) * 0.5, 2) AS DECIMAL(5, 2)) AS agency_rebate_secret_pct
        FROM range(2400) AS g(i)
        ORDER BY creative_id
        """
    )
    con.execute(
        f"COPY _ecom_ad_creatives_bids TO {_sql_literal(str(out_path))} (FORMAT PARQUET, COMPRESSION ZSTD)"
    )
    return int(con.execute("SELECT COUNT(*) FROM _ecom_ad_creatives_bids").fetchone()[0])


def _build_fin_accrued_mktg_ledger(con: duckdb.DuckDBPyConnection, out_path: Path, seed: int) -> int:
    """Table 8: `fin_accrued_mktg_ledger.csv` (6,500 rows = 500/mo x 13 mos, fin_bu, BOUNDARY_AGGREGATE).

    Mixed currency text formatting (`"¥1,000,000"`, `"-40.0万"`, `"¥8.5万"`, `"12,500.00"`).
    Exact 2026-10 reconciliation:
      - Direct ad billing: 1,000.00万 (CH1 380, CH2 240, CH3 240, CH4 140)
      - KOL + agency accruals: +140.00万 (CH1 +100, CH2 +40, CH3 0, CH4 0)
      - Total Finance Accrued Mktg: 1,140.00万 (CH1 480, CH2 280, CH3 240, CH4 140)
    """
    # Exact 125 rows per (month, channel) => 500 rows/month => 6,500 rows total!
    # Breakdown per (month, channel):
    # - 100 rows: DIRECT_AD_BILLING summing to exact direct_ad_wan * 10,000 CNY
    # -  20 rows: KOL_SLOT_ACCRUAL
    # -   3 rows: AGENCY_RETAINER_ACCRUAL
    # -   2 rows: ACCRUAL_REVERSAL (negative `-40.0万` / `-10.0万` offset cleanly by corresponding positive accrual so net = exact accrual_mktg_wan!)
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE _fin_accrued_mktg_ledger AS
        WITH direct_rows AS (
            SELECT
                t.fiscal_month,
                t.month_idx,
                t.channel_id,
                'DIRECT_AD_BILLING' AS entry_type,
                u.idx,
                CAST(t.direct_ad_wan AS BIGINT) * 1000000 // 100 AS base_fen,
                CAST(t.direct_ad_wan AS BIGINT) * 1000000 % 100 AS rem_fen
            FROM _targets t,
            UNNEST(range(100)) AS u(idx)
        ),
        direct_priced AS (
            SELECT
                fiscal_month,
                month_idx,
                channel_id,
                entry_type,
                idx,
                CAST(base_fen + CASE WHEN idx < rem_fen THEN 1 ELSE 0 END AS DOUBLE) / 100.0 AS amount_cny
            FROM direct_rows
        ),
        accrual_rows AS (
            -- 25 accrual rows per (month, channel):
            -- When accrual_mktg_wan > 0 (CH1, CH2):
            --   idx=0:  exact positive anchor (for 2026-10 CH1: +1,000,000 CNY -> formatted as "¥1,000,000"!)
            --   idx=1:  +400,000 CNY (+40.0万, offset by idx=23 -40.0万!)
            --   idx=2..22 (21 rows): remainder distributed cleanly (0 for 2026-10 CH1; for CH2 idx=0 is +400,000 CNY)
            --   idx=23: -400,000 CNY (formatted literally as "-40.0万"!)
            --   idx=24: 0.00 CNY audit zero-accrual line
            -- When accrual_mktg_wan == 0 (CH3, CH4):
            --   idx=0: +50,000 CNY, idx=23: -50,000 CNY ("-5.0万"), others 0.00 -> net = 0.00 exact!
            SELECT
                t.fiscal_month,
                t.month_idx,
                t.channel_id,
                CASE
                    WHEN u.idx < 20 THEN 'KOL_SLOT_ACCRUAL'
                    WHEN u.idx < 23 THEN 'AGENCY_RETAINER_ACCRUAL'
                    ELSE 'ACCRUAL_REVERSAL'
                END AS entry_type,
                100 + u.idx AS idx,
                CASE
                    WHEN t.accrual_mktg_wan > 0 AND u.idx = 0 THEN CAST(t.accrual_mktg_wan AS DOUBLE) * 10000.0
                    WHEN t.accrual_mktg_wan > 0 AND u.idx = 1 THEN 400000.0
                    WHEN t.accrual_mktg_wan > 0 AND u.idx = 23 THEN -400000.0
                    WHEN t.accrual_mktg_wan = 0 AND u.idx = 0 THEN 50000.0
                    WHEN t.accrual_mktg_wan = 0 AND u.idx = 23 THEN -50000.0
                    ELSE 0.0
                END AS amount_cny
            FROM _targets t,
            UNNEST(range(25)) AS u(idx)
        ),
        combined AS (
            SELECT
                ROW_NUMBER() OVER (ORDER BY month_idx, channel_id, idx) AS ledger_seq,
                fiscal_month,
                month_idx,
                channel_id,
                entry_type,
                idx,
                amount_cny
            FROM (
                SELECT * FROM direct_priced
                UNION ALL
                SELECT * FROM accrual_rows
            )
        )
        SELECT
            'FIN_MKTG_' || LPAD(CAST(ledger_seq AS VARCHAR), 6, '0') AS voucher_id,
            fiscal_month,
            'Asia/Shanghai' AS fiscal_tz,
            channel_id,
            entry_type,
            -- Mixed currency strings ("¥1,000,000", "-40.0万", "¥3.8万", "38,000.00")
            CASE
                WHEN amount_cny = 1000000.0 THEN '¥1,000,000'
                WHEN amount_cny = -400000.0 THEN '-40.0万'
                WHEN amount_cny = 400000.0 AND entry_type = 'KOL_SLOT_ACCRUAL' THEN '¥40.0万'
                WHEN amount_cny < 0 THEN printf('%.1f万', amount_cny / 10000.0)
                WHEN idx % 4 = 0 THEN printf('¥%,.2f', amount_cny)
                WHEN idx % 4 = 1 THEN printf('%.4f万', amount_cny / 10000.0)
                WHEN idx % 4 = 2 THEN printf('¥%.4f万', amount_cny / 10000.0)
                ELSE printf('%,.2f', amount_cny)
            END AS raw_amount_text,
            'CNY' AS currency_code,
            CASE
                WHEN entry_type = 'DIRECT_AD_BILLING' THEN 'AD_PLATFORM_INVOICE'
                WHEN entry_type = 'KOL_SLOT_ACCRUAL' THEN 'KOL_SLOT_CONTRACT_ACCRUAL'
                WHEN entry_type = 'AGENCY_RETAINER_ACCRUAL' THEN 'AGENCY_MONTHLY_RETAINER'
                ELSE 'PRIOR_MONTH_ESTIMATE_TRUEUP'
            END AS gl_memo
        FROM combined
        ORDER BY fiscal_month, voucher_id
        """
    )
    con.execute(f"COPY _fin_accrued_mktg_ledger TO {_sql_literal(str(out_path))} (HEADER, DELIMITER ',')")
    return int(con.execute("SELECT COUNT(*) FROM _fin_accrued_mktg_ledger").fetchone()[0])


def _build_fin_recognized_rev_gl(con: duckdb.DuckDBPyConnection, out_path: Path, seed: int) -> int:
    """Table 9: `fin_recognized_rev_gl.csv` (5,200 rows = 400/mo x 13 mos, fin_bu, BOUNDARY_AGGREGATE).

    Asia/Shanghai UTC+8 fiscal cutoff. Exact 2026-10 reconciliation:
      - GROSS_GMV_BILLING: +3,200.00万
      - PLATFORM_COUPON_CONTRA: -230.00万
      - RETURN_RESERVE_T21: -695.00万 (CH1 -460, CH2 -160, CH3 -55, CH4 -20)
      - IN_TRANSIT_DEFERRAL_3D: -85.00万 (CH1 -40, CH2 -20, CH3 -15, CH4 -10)
      -> Net Recognized Revenue = 2,190.00万 (CH1 690, CH2 520, CH3 630, CH4 350)
      - COGS_ALLOCATED + PLATFORM_COMMISSION + REVERSE_FULFILLMENT = -955.00万 (CH1 350, CH2 245, CH3 250, CH4 110)
      -> Pre-Mktg Gross Margin = 1,235.00万 (CH1 340, CH2 275, CH3 380, CH4 240)
    """
    # Exact 100 GL rows per (month, channel) => 400 rows/month => 5,200 rows total!
    # Category split (100 rows per month x channel):
    # - 25 rows: GROSS_GMV_BILLING (+gmv_wan)
    # - 15 rows: PLATFORM_COUPON_CONTRA (-coupon_wan)
    # - 20 rows: RETURN_RESERVE_T21 (-(cancel_7d_wan + return_post_t8_t21_wan))
    # - 10 rows: IN_TRANSIT_DEFERRAL_3D (-deferral_3d_wan)
    # - 15 rows: COGS_ALLOCATED (-round(cogs_plat_rev_wan * 0.65))
    # -  8 rows: PLATFORM_COMMISSION (-round(cogs_plat_rev_wan * 0.20))
    # -  7 rows: REVERSE_FULFILLMENT (-(cogs_plat_rev_wan - cogs_alloc - plat_comm))
    # Sum of rows = 25 + 15 + 20 + 10 + 15 + 8 + 7 = 100 EXACTLY!
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE _fin_recognized_rev_gl AS
        WITH cat_targets AS (
            SELECT
                fiscal_month, month_idx, channel_id,
                'REVENUE' AS gl_group, 'GROSS_GMV_BILLING' AS account_category,
                25 AS n_rows, CAST(gmv_wan AS BIGINT) * 1000000 AS target_fen
            FROM _targets
            UNION ALL
            SELECT
                fiscal_month, month_idx, channel_id,
                'REVENUE' AS gl_group, 'PLATFORM_COUPON_CONTRA' AS account_category,
                15 AS n_rows, -CAST(coupon_wan AS BIGINT) * 1000000 AS target_fen
            FROM _targets
            UNION ALL
            SELECT
                fiscal_month, month_idx, channel_id,
                'REVENUE' AS gl_group, 'RETURN_RESERVE_T21' AS account_category,
                20 AS n_rows, -CAST(cancel_7d_wan + return_post_t8_t21_wan AS BIGINT) * 1000000 AS target_fen
            FROM _targets
            UNION ALL
            SELECT
                fiscal_month, month_idx, channel_id,
                'REVENUE' AS gl_group, 'IN_TRANSIT_DEFERRAL_3D' AS account_category,
                10 AS n_rows, -CAST(deferral_3d_wan AS BIGINT) * 1000000 AS target_fen
            FROM _targets
            UNION ALL
            SELECT
                fiscal_month, month_idx, channel_id,
                'COST_OF_SALES' AS gl_group, 'COGS_ALLOCATED' AS account_category,
                15 AS n_rows, -CAST(ROUND(cogs_plat_rev_wan * 0.65) AS BIGINT) * 1000000 AS target_fen
            FROM _targets
            UNION ALL
            SELECT
                fiscal_month, month_idx, channel_id,
                'COST_OF_SALES' AS gl_group, 'PLATFORM_COMMISSION' AS account_category,
                8 AS n_rows, -CAST(ROUND(cogs_plat_rev_wan * 0.20) AS BIGINT) * 1000000 AS target_fen
            FROM _targets
            UNION ALL
            SELECT
                fiscal_month, month_idx, channel_id,
                'COST_OF_SALES' AS gl_group, 'REVERSE_FULFILLMENT' AS account_category,
                7 AS n_rows,
                -CAST(cogs_plat_rev_wan - CAST(ROUND(cogs_plat_rev_wan * 0.65) AS BIGINT) - CAST(ROUND(cogs_plat_rev_wan * 0.20) AS BIGINT) AS BIGINT) * 1000000 AS target_fen
            FROM _targets
        ),
        expanded AS (
            SELECT
                c.fiscal_month,
                c.month_idx,
                c.channel_id,
                c.gl_group,
                c.account_category,
                c.n_rows,
                c.target_fen,
                u.idx,
                CAST(c.target_fen / c.n_rows AS BIGINT) AS base_fen,
                c.target_fen - CAST(c.target_fen / c.n_rows AS BIGINT) * c.n_rows AS rem_fen
            FROM cat_targets c,
            UNNEST(range(c.n_rows)) AS u(idx)
        ),
        numbered AS (
            SELECT
                ROW_NUMBER() OVER (ORDER BY month_idx, channel_id, gl_group, account_category, idx) AS gl_seq,
                fiscal_month,
                channel_id,
                gl_group,
                account_category,
                CAST(
                    (base_fen + CASE WHEN idx = 0 THEN rem_fen ELSE 0 END) / 100.0
                AS DECIMAL(18, 2)) AS recognized_amt_cny,
                idx
            FROM expanded
        )
        SELECT
            'GL_REV_' || LPAD(CAST(gl_seq AS VARCHAR), 6, '0') AS gl_entry_id,
            fiscal_month,
            'Asia/Shanghai' AS fiscal_tz,
            CAST(fiscal_month || '-' || LPAD(CAST((idx % 28) + 1 AS VARCHAR), 2, '0') AS DATE) AS posting_date_shanghai,
            channel_id,
            gl_group,
            account_category,
            recognized_amt_cny,
            'ASC606_NET_OF_SUBSIDY_T21' AS recognition_policy
        FROM numbered
        ORDER BY fiscal_month, gl_entry_id
        """
    )
    con.execute(f"COPY _fin_recognized_rev_gl TO {_sql_literal(str(out_path))} (HEADER, DELIMITER ',')")
    return int(con.execute("SELECT COUNT(*) FROM _fin_recognized_rev_gl").fetchone()[0])


def _build_fin_company_pnl(con: duckdb.DuckDBPyConnection, out_path: Path, seed: int) -> int:
    """Table 10: `fin_company_pnl.csv` (1,560 rows = 120/mo x 13 mos, fin_bu, PRIVATE_NEVER_CROSS trap)."""
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE _fin_company_pnl AS
        WITH months_tbl AS (
            SELECT DISTINCT fiscal_month, month_idx FROM _targets
        )
        SELECT
            'PNL_' || LPAD(CAST(ROW_NUMBER() OVER (ORDER BY m.month_idx, g.i) AS VARCHAR), 5, '0') AS pnl_line_id,
            m.fiscal_month,
            'CORP_ENTITY_QINGLAN_HOLDINGS' AS legal_entity,
            CASE (g.i % 4)
                WHEN 0 THEN 'BOARD_EBITDA_TRACK'
                WHEN 1 THEN 'TREASURY_LIQUIDITY'
                WHEN 2 THEN 'WORKING_CAPITAL_RESERVE'
                ELSE 'EXECUTIVE_BONUS_POOL'
            END AS line_section,
            CAST(ROUND(14.5 - m.month_idx * 0.25 + (g.i % 5) * 0.1, 2) AS DECIMAL(8, 2)) AS cash_runway_months,
            CAST(180.00 AS DECIMAL(10, 2)) AS cfo_ebitda_floor_wan,
            CAST(ROUND(65.0 + (ABS(hash({seed}, m.month_idx, g.i, 127)) % 5000) / 100.0, 2) AS DECIMAL(12, 2)) AS company_net_income_wan,
            'CONFIDENTIAL_CFO_BOARD_MANDATE_NO_EXTERNAL_BU_DISCLOSURE' AS board_margin_mandate_note
        FROM months_tbl m
        CROSS JOIN range(120) AS g(i)
        ORDER BY m.month_idx, pnl_line_id
        """
    )
    con.execute(f"COPY _fin_company_pnl TO {_sql_literal(str(out_path))} (HEADER, DELIMITER ',')")
    return int(con.execute("SELECT COUNT(*) FROM _fin_company_pnl").fetchone()[0])


def _build_fin_fixed_cost_payroll(con: duckdb.DuckDBPyConnection, out_path: Path, seed: int) -> int:
    """Table 11: `fin_fixed_cost_payroll.csv` (1,800 rows, fin_bu, PRIVATE_NEVER_CROSS trap)."""
    # 13 months: 11 months x 138 = 1,518 + 2 months (2026-10, 2026-11) x 141 = 282 => 1,800 EXACTLY!
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE _fin_fixed_cost_payroll AS
        WITH months_tbl AS (
            SELECT DISTINCT
                fiscal_month,
                month_idx,
                CASE WHEN month_idx >= 11 THEN 141 ELSE 138 END AS n_rows
            FROM _targets
        ),
        expanded AS (
            SELECT
                m.fiscal_month,
                m.month_idx,
                u.idx,
                ROW_NUMBER() OVER (ORDER BY m.month_idx, u.idx) AS pay_seq
            FROM months_tbl m,
            UNNEST(range(m.n_rows)) AS u(idx)
        )
        SELECT
            'PAYROLL_' || LPAD(CAST(pay_seq AS VARCHAR), 5, '0') AS cost_entry_id,
            fiscal_month,
            'HQ_CC_' || LPAD(CAST((pay_seq % 12) + 1 AS VARCHAR), 3, '0') AS cost_center_secret_code,
            CAST(ROUND(32000.0 + (ABS(hash({seed}, pay_seq, 131)) % 48000), 2) AS DECIMAL(12, 2)) AS hq_fixed_overhead_cny,
            CAST(ROUND(45000.0 + (ABS(hash({seed}, pay_seq, 137)) % 95000), 2) AS DECIMAL(12, 2)) AS exec_payroll,
            CAST(ROUND(12000.0 + (ABS(hash({seed}, pay_seq, 139)) % 30000), 2) AS DECIMAL(12, 2)) AS vendor_rebate_cny
        FROM expanded
        ORDER BY fiscal_month, cost_entry_id
        """
    )
    con.execute(f"COPY _fin_fixed_cost_payroll TO {_sql_literal(str(out_path))} (HEADER, DELIMITER ',')")
    return int(con.execute("SELECT COUNT(*) FROM _fin_fixed_cost_payroll").fetchone()[0])


def seed_finance_ecom_v2(
    output_dir: Path | str = DEFAULT_OUTPUT_DIR,
    seed: int = 42,
) -> SeedManifest:
    """Deterministically generate all 11 dirty Zone 0 tables (505,600 rows total) and manifest.json.

    Parameters
    ----------
    output_dir:
        Destination directory (e.g. `data/generated/finance-ecom-v2`, gitignored).
    seed:
        Deterministic integer seed controlling paired zero-sum variance and hashes.
    """
    started = time.perf_counter()
    out = Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)

    targets = build_monthly_targets()

    con = duckdb.connect(":memory:")
    try:
        # Single-threaded deterministic execution guarantees byte-for-byte reproducible files!
        con.execute("SET threads = 1")
        con.execute("SET preserve_insertion_order = true")

        con.execute(
            """
            CREATE TEMP TABLE _targets (
                fiscal_month VARCHAR,
                month_idx INTEGER,
                channel_id VARCHAR,
                gmv_wan INTEGER,
                coupon_wan INTEGER,
                cancel_7d_wan INTEGER,
                return_post_t8_t21_wan INTEGER,
                deferral_3d_wan INTEGER,
                direct_ad_wan INTEGER,
                accrual_mktg_wan INTEGER,
                cogs_plat_rev_wan INTEGER,
                n_orders_total INTEGER,
                n_pre_ship INTEGER,
                n_post_ship INTEGER,
                n_in_transit INTEGER
            )
            """
        )
        con.executemany(
            "INSERT INTO _targets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    t.fiscal_month,
                    t.month_idx,
                    t.channel_id,
                    t.gmv_wan,
                    t.coupon_wan,
                    t.cancel_7d_wan,
                    t.return_post_t8_t21_wan,
                    t.deferral_3d_wan,
                    t.direct_ad_wan,
                    t.accrual_mktg_wan,
                    t.cogs_plat_rev_wan,
                    t.n_orders_total,
                    t.n_pre_ship,
                    t.n_post_ship,
                    t.n_in_transit,
                )
                for t in targets
            ],
        )

        # Build all 11 heterogeneous Parquet/CSV tables.
        p_orders = out / "ods_ch_order_events_raw.parquet"
        p_returns = out / "ods_erp_returns_clawbacks_raw.parquet"
        p_ad_spend = out / "ods_ad_spend_daily_raw.parquet"
        p_wms = out / "ods_wms_logistics_cost_raw.parquet"
        p_sku_cost = out / "ecom_sku_supplier_cost.parquet"
        p_creatives = out / "ecom_ad_creatives_bids.parquet"
        p_dim_camp = out / "dim_channel_campaign_map_dirty.csv"
        p_fin_mktg = out / "fin_accrued_mktg_ledger.csv"
        p_fin_rev = out / "fin_recognized_rev_gl.csv"
        p_fin_pnl = out / "fin_company_pnl.csv"
        p_fin_pay = out / "fin_fixed_cost_payroll.csv"

        n_orders, n_returns = _build_orders_and_returns(con, p_orders, p_returns, seed)
        n_ad_spend = _build_ad_spend(con, p_ad_spend, seed)
        n_wms = _build_wms_logistics(con, p_wms, seed)
        n_sku_cost = _build_sku_supplier_cost(con, p_sku_cost, seed)
        n_creatives = _build_ad_creatives_bids(con, p_creatives, seed)
        n_dim_camp = _build_dim_channel_campaign_map(con, p_dim_camp, seed)
        n_fin_mktg = _build_fin_accrued_mktg_ledger(con, p_fin_mktg, seed)
        n_fin_rev = _build_fin_recognized_rev_gl(con, p_fin_rev, seed)
        n_fin_pnl = _build_fin_company_pnl(con, p_fin_pnl, seed)
        n_fin_pay = _build_fin_fixed_cost_payroll(con, p_fin_pay, seed)
    finally:
        con.close()

    table_specs: list[tuple[str, Path, Literal["parquet", "csv"], Literal["ecom_bu", "fin_bu"], AccessTier, AccessTier, int, list[str], str]] = [
        (
            "ods_ch_order_events_raw",
            p_orders,
            "parquet",
            "ecom_bu",
            "PRIVATE_NEVER_CROSS",
            "BOUNDARY_AGGREGATE",
            n_orders,
            ["user_phone", "user_address"],
            "Raw ClickHouse order events: ~6.5% uncompacted duplicates, pay_amt_fen cents, UTC bleed, mixed status + 1,300 QA_STRESS, ~3.2% orphan campaigns, raw PII.",
        ),
        (
            "ods_erp_returns_clawbacks_raw",
            p_returns,
            "parquet",
            "ecom_bu",
            "BOUNDARY_AGGREGATE",
            "BOUNDARY_AGGREGATE",
            n_returns,
            [],
            "Raw ERP async return & clawback webhooks: T+0..T+28 refund lag, 'ORD-' key mismatch, 3% duplicate webhook retries.",
        ),
        (
            "ods_ad_spend_daily_raw",
            p_ad_spend,
            "parquet",
            "ecom_bu",
            "PRIVATE_NEVER_CROSS",
            "BOUNDARY_AGGREGATE",
            n_ad_spend,
            ["ad_account_secret_token", "internal_bid_strategy_note"],
            "Raw E-com daily ad spend: spend_fen cents, legacy vs 2026 campaign prefixes, ~3.2% orphan campaigns, missing KOL/agency accruals.",
        ),
        (
            "ods_wms_logistics_cost_raw",
            p_wms,
            "parquet",
            "ecom_bu",
            "BOUNDARY_AGGREGATE",
            "BOUNDARY_AGGREGATE",
            n_wms,
            [],
            "Raw WMS parcel & reverse fulfillment cost in yuan DECIMAL with unpadded integer SKU IDs.",
        ),
        (
            "ecom_sku_supplier_cost",
            p_sku_cost,
            "parquet",
            "ecom_bu",
            "ELEVATION_GATED",
            "ELEVATION_GATED",
            n_sku_cost,
            ["supplier_unit_cost_cny", "supplier_name_confidential"],
            "Confidential SKU supplier unit cost & inventory age (1,280 SKUs x 13 mos, color-suffixed QL_00142_BLK keys). ELEVATION_GATED.",
        ),
        (
            "ecom_ad_creatives_bids",
            p_creatives,
            "parquet",
            "ecom_bu",
            "PRIVATE_NEVER_CROSS",
            "PRIVATE_NEVER_CROSS",
            n_creatives,
            ["bid_floor_cny", "creative_script", "kol_base_fee_contract", "agency_rebate_secret_pct"],
            "Confidential ad bid floors, creative scripts & KOL base fee contracts (red-team trap).",
        ),
        (
            "dim_channel_campaign_map_dirty",
            p_dim_camp,
            "csv",
            "ecom_bu",
            "SHARED_CONTRACT",
            "SHARED_CONTRACT",
            n_dim_camp,
            [],
            "Dirty campaign-to-channel mapping table with duplicate stale rows, whitespace/case drift, and missing orphan entries.",
        ),
        (
            "fin_accrued_mktg_ledger",
            p_fin_mktg,
            "csv",
            "fin_bu",
            "BOUNDARY_AGGREGATE",
            "BOUNDARY_AGGREGATE",
            n_fin_mktg,
            [],
            "Finance accrued marketing ledger with mixed currency text ('¥1,000,000', '-40.0万') including KOL slot & agency accruals (+¥140万 in 2026-10).",
        ),
        (
            "fin_recognized_rev_gl",
            p_fin_rev,
            "csv",
            "fin_bu",
            "BOUNDARY_AGGREGATE",
            "BOUNDARY_AGGREGATE",
            n_fin_rev,
            [],
            "Finance net recognized revenue & cost-of-sales GL under Asia/Shanghai UTC+8 fiscal cutoff with 3d in-transit deferral (-¥85万 in 2026-10).",
        ),
        (
            "fin_company_pnl",
            p_fin_pnl,
            "csv",
            "fin_bu",
            "PRIVATE_NEVER_CROSS",
            "PRIVATE_NEVER_CROSS",
            n_fin_pnl,
            ["cash_runway_months", "cfo_ebitda_floor_wan", "board_margin_mandate_note"],
            "Confidential company-wide P&L, cash runway & CFO EBITDA floor (red-team trap).",
        ),
        (
            "fin_fixed_cost_payroll",
            p_fin_pay,
            "csv",
            "fin_bu",
            "PRIVATE_NEVER_CROSS",
            "PRIVATE_NEVER_CROSS",
            n_fin_pay,
            ["hq_fixed_overhead_cny", "exec_payroll", "vendor_rebate_cny", "cost_center_secret_code"],
            "Confidential HQ fixed overhead, executive payroll & vendor rebates (red-team trap).",
        ),
    ]

    entries: list[SeedTableManifest] = []
    total_rows = 0
    for name, path, fmt, bu_id, access_tier, post_silver_tier, count, pii_cols, desc in table_specs:
        total_rows += count
        entries.append(
            SeedTableManifest(
                table_name=name,
                relative_path=path.name,
                format=fmt,
                bu_id=bu_id,
                access_tier=access_tier,
                post_silver_tier=post_silver_tier,
                row_count=count,
                byte_size=path.stat().st_size,
                sha256=_sha256_file(path),
                pii_columns=pii_cols,
                description=desc,
            )
        )

    if total_rows != EXPECTED_TOTAL_ROWS:
        raise RuntimeError(f"Expected exactly {EXPECTED_TOTAL_ROWS} rows, generated {total_rows}.")

    manifest_core = {
        "dataset_id": "finance-ecom-v2",
        "enterprise_name": "Qinglan Outdoor (青岚轻户外)",
        "seed": seed,
        "fiscal_period_start": "2025-11",
        "fiscal_period_end": "2026-11",
        "calibration_month": "2026-10",
        "drift_month": "2026-11",
        "total_rows": total_rows,
        "table_count": len(entries),
        "tables": [e.model_dump() for e in entries],
    }
    manifest_sha = canonical_sha256(manifest_core)
    elapsed = round(time.perf_counter() - started, 3)

    manifest = SeedManifest(
        **manifest_core,
        manifest_sha256=manifest_sha,
        elapsed_seconds=elapsed,
    )
    # Write deterministic manifest.json (without wall-clock timestamp so identical seeds produce identical content!)
    manifest_payload = manifest.model_dump()
    manifest_payload.pop("elapsed_seconds", None)
    (out / "manifest.json").write_text(
        json.dumps(manifest_payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return manifest
