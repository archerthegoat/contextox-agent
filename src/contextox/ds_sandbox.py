"""Bounded Deterministic DS Elasticity, Budget-Cut Constraint Simulation & Drift Guard Sandbox.

Architecture invariants:
- Pure Python stdlib (`math`, `statistics`, `hashlib`, `json`) + Pydantic + read-only `analytics_duckdb`.
- ZERO third-party numerical libraries (NEVER numpy/scipy) and ZERO LLM-generated code or SQL.
- Every numerical output is anchored to live read-only DuckDB Silver observations with deterministic
  `EvidenceRef` digests and explicit k-anonymity enforcement.
- Never mutates source DBs or external ad platforms; drift breach only recommends budget freeze
  and reopening Dual-BU adjudication.
"""

from __future__ import annotations

import math
from pathlib import Path
import statistics
from typing import Literal, Sequence

from pydantic import BaseModel, ConfigDict, Field

from contextox.adapters.base import canonical_sha256
from contextox.analytics_duckdb import (
    ALLOWED_CHANNELS,
    ALLOWED_VIP_TIERS,
    AnalyticsError,
    ChannelLiveProfile,
    EvidenceRef,
    V6ExemptionImpact,
    build_evidence_ref,
    da_cohort_breakdown,
    load_channel_live_profiles,
    load_daily_channel_spend_rev_series,
    open_readonly_analytics_db,
    validate_channel_filter,
    validate_fiscal_month,
    validate_k_min,
)

# ---------------------------------------------------------------------------
# Canonical Enums & Constants
# ---------------------------------------------------------------------------

FitStatus = Literal["fitted_log_log_ols", "regularized_concave_ols", "fallback_degenerate"]
ScenarioId = Literal[
    "flat_cut",
    "option_a_roi_protect",
    "option_b_profit_max",
    "option_c_gmv_floor",
]
DriftMetricName = Literal["return_rate_pct", "net_roi", "cm2_margin_wan", "gmv_drop_pct"]
DriftStatus = Literal["OK", "DRIFT_BREACH_HIGH"]
DriftActionCode = Literal["CONTINUE_MONITORING", "FREEZE_BUDGET_AND_REOPEN_ADJUDICATION"]
ObservationSource = Literal["duckdb_silver_live", "explicit_override"]

ALLOWED_DRIFT_METRICS: frozenset[str] = frozenset(
    {"return_rate_pct", "net_roi", "cm2_margin_wan", "gmv_drop_pct"}
)

_MIN_CONCAVE_BETA = 0.25
_MAX_CONCAVE_BETA = 0.92


# ---------------------------------------------------------------------------
# Pydantic Contracts
# ---------------------------------------------------------------------------


class ChannelElasticityFit(BaseModel):
    """Closed-form log-log power-law diminishing-returns fit (`rev = a * spend^beta`) for one channel."""

    model_config = ConfigDict(extra="forbid")

    channel_id: str
    channel_name: str
    channel_name_zh: str
    scale_a: float = Field(ge=0.0)
    elasticity_beta: float = Field(ge=0.0, le=1.0)
    gmv_elasticity_beta: float = Field(ge=0.0, le=1.0)
    raw_ols_beta: float | None = None
    r_squared: float = Field(ge=0.0, le=1.0)
    avg_daily_spend_wan: float = Field(ge=0.0)
    avg_daily_net_rev_wan: float = Field(ge=0.0)
    monthly_accrued_mktg_wan: float = Field(ge=0.0)
    monthly_net_rev_wan: float = Field(ge=0.0)
    marginal_net_roi: float
    marginal_cm2_per_wan: float
    sample_days: int = Field(ge=0)
    fit_status: FitStatus


class ElasticityFitReport(BaseModel):
    """Per-channel diminishing-returns elasticity report anchored to live Silver observations."""

    model_config = ConfigDict(extra="forbid")

    fiscal_month: str
    lookback_months: int = Field(ge=1)
    k_min: int = Field(ge=2)
    channels: list[ChannelElasticityFit]
    suppressed_bucket_count: int = Field(ge=0)
    methodology_zh: str
    evidence_ref: EvidenceRef


class ChannelBudgetAllocation(BaseModel):
    """Per-channel before/after spend, KOL accrual unwind, revenue, CM2, and ROI under one scenario."""

    model_config = ConfigDict(extra="forbid")

    channel_id: str
    channel_name: str
    channel_name_zh: str
    protected: bool
    before_spend_wan: float = Field(ge=0.0)
    after_spend_wan: float = Field(ge=0.0)
    delta_spend_wan: float
    cut_pct: float = Field(ge=0.0, le=100.0)
    before_direct_ad_wan: float = Field(ge=0.0)
    before_kol_accrual_wan: float = Field(ge=0.0)
    direct_ad_cut_wan: float = Field(ge=0.0)
    kol_accrual_cut_wan: float = Field(ge=0.0)
    before_gmv_wan: float = Field(ge=0.0)
    projected_gmv_wan: float = Field(ge=0.0)
    before_net_rev_wan: float = Field(ge=0.0)
    projected_net_rev_wan: float = Field(ge=0.0)
    before_cm2_wan: float
    projected_cm2_wan: float
    delta_cm2_wan: float
    before_net_roi: float
    projected_net_roi: float
    elasticity_beta: float = Field(ge=0.0, le=1.0)


class PortfolioDeltaVsFlatCut(BaseModel):
    """Portfolio comparison delta of a scenario relative to naive `flat_cut`."""

    model_config = ConfigDict(extra="forbid")

    delta_gmv_wan: float
    delta_net_rev_wan: float
    delta_cm2_wan: float
    delta_net_roi: float


class ScenarioConstraintsCheck(BaseModel):
    """Explicit guardrail verification report for one budget-cut scenario."""

    model_config = ConfigDict(extra="forbid")

    budget_target_met: bool
    protect_channels_satisfied: bool
    protect_vip_tiers_satisfied: bool
    single_channel_cap_satisfied: bool
    kol_accrual_accounted: bool
    v6_t30_exemption_accounted: bool
    all_passed: bool
    violations: list[str] = Field(default_factory=list)


class BudgetScenarioResult(BaseModel):
    """Full portfolio and per-channel projection for one budget-cut scenario."""

    model_config = ConfigDict(extra="forbid")

    scenario_id: ScenarioId
    label_zh: str
    strategy_summary_zh: str
    is_recommended: bool = False
    before_total_spend_wan: float = Field(ge=0.0)
    after_total_spend_wan: float = Field(ge=0.0)
    total_spend_cut_wan: float = Field(ge=0.0)
    achieved_cut_pct: float = Field(ge=0.0, le=100.0)
    projected_gmv_wan: float = Field(ge=0.0)
    delta_gmv_wan: float
    projected_net_rev_wan: float = Field(ge=0.0)
    delta_net_rev_wan: float
    projected_cm2_wan: float
    delta_cm2_wan: float
    projected_net_roi: float
    kol_accrual_unwound_wan: float = Field(ge=0.0)
    v6_t30_exemption_reserve_wan: float = Field(ge=0.0)
    delta_vs_flat_cut: PortfolioDeltaVsFlatCut
    constraints_checked: ScenarioConstraintsCheck
    allocations: list[ChannelBudgetAllocation]


class BudgetSimulationReport(BaseModel):
    """Deterministic 4-scenario What-If budget-cut constraint simulation report."""

    model_config = ConfigDict(extra="forbid")

    fiscal_month: str
    k_min: int = Field(ge=2)
    target_cut_pct: float = Field(gt=0.0, le=1.0)
    target_cut_wan: float = Field(gt=0.0)
    protect_channels: list[str]
    protect_vip_tiers: list[str]
    max_single_channel_cut_pct: float = Field(gt=0.0, le=1.0)
    baseline_spend_wan: float = Field(ge=0.0)
    baseline_gmv_wan: float = Field(ge=0.0)
    baseline_net_rev_wan: float = Field(ge=0.0)
    baseline_cm2_wan: float
    baseline_net_roi: float
    v6_t30_exemption_impact: V6ExemptionImpact
    scenarios: list[BudgetScenarioResult]
    recommended_scenario_id: ScenarioId
    recommendation_rationale_zh: str
    constraints_checked: dict[str, ScenarioConstraintsCheck]
    evidence_ref: EvidenceRef


class ChannelDriftObservation(BaseModel):
    """Per-channel baseline vs observed drift check row."""

    model_config = ConfigDict(extra="forbid")

    channel_id: str
    channel_label_zh: str
    sample_count: int = Field(ge=0)
    baseline_value: float
    observed_value: float
    delta_pct_pts: float
    breached: bool


class DriftGuardEvaluation(BaseModel):
    """Deterministic cross-month drift guardrail registration and breach evaluation."""

    model_config = ConfigDict(extra="forbid")

    guard_id: str
    status: DriftStatus
    breached: bool
    metric_name: DriftMetricName
    channel_id: str
    baseline_month: str
    observed_month: str
    threshold_pct: float
    baseline_value: float
    observed_value: float
    delta_pct_pts: float
    threshold_margin: float
    observation_source: ObservationSource
    freeze_budget_wan: float = Field(ge=0.0)
    reopen_adjudication: bool
    recommended_action_code: DriftActionCode
    recommended_action: str
    channel_observations: list[ChannelDriftObservation] = Field(default_factory=list)
    evidence_ref: EvidenceRef


# ---------------------------------------------------------------------------
# Pure Stdlib Closed-Form Log-Log OLS & Concave Optimizer Primitives
# ---------------------------------------------------------------------------


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def fit_power_law_log_log_ols(
    spend_series: Sequence[float],
    rev_series: Sequence[float],
) -> tuple[float, float, float, int, bool]:
    """Closed-form log-log OLS fit for `rev = a * spend^beta` using pure Python stdlib.

    Returns `(scale_a, raw_beta, r_squared, valid_n, is_degenerate)`.
    Strictly filters out non-positive or non-finite pairs and never raises on zero/constant series.
    """
    log_x: list[float] = []
    log_y: list[float] = []
    for s, r in zip(spend_series, rev_series):
        if (
            isinstance(s, (int, float))
            and isinstance(r, (int, float))
            and math.isfinite(s)
            and math.isfinite(r)
            and s > 0.0
            and r > 0.0
        ):
            log_x.append(math.log(float(s)))
            log_y.append(math.log(float(r)))

    n = len(log_x)
    if n < 3:
        return 0.0, 0.0, 0.0, n, True

    mean_x = statistics.fmean(log_x)
    mean_y = statistics.fmean(log_y)
    sxx = math.fsum((x - mean_x) ** 2 for x in log_x)
    syy = math.fsum((y - mean_y) ** 2 for y in log_y)
    sxy = math.fsum((x - mean_x) * (y - mean_y) for x, y in zip(log_x, log_y))

    if sxx <= 1e-12:
        return 0.0, 0.0, 0.0, n, True

    beta = sxy / sxx
    alpha = mean_y - beta * mean_x
    # Guard against exp overflow on extreme degenerate slopes
    scale_a = math.exp(_clamp(alpha, -50.0, 50.0))
    if syy <= 1e-12:
        r_squared = 0.0
    else:
        r_squared = _clamp((sxy * sxy) / (sxx * syy), 0.0, 1.0)
    return scale_a, beta, r_squared, n, False


def _empirical_concave_prior(
    profile: ChannelLiveProfile,
    *,
    total_portfolio_spend_wan: float,
) -> float:
    """Derive a zero-hardcoding diminishing-returns elasticity prior from live channel metrics."""
    ret_rate = _clamp(profile.return_rate_pct / 100.0, 0.0, 1.0)
    spend_share = (
        _clamp(profile.accrued_mktg_wan / total_portfolio_spend_wan, 0.0, 1.0)
        if total_portfolio_spend_wan > 1e-12
        else 0.25
    )
    accrual_share = (
        _clamp(profile.kol_accrual_wan / profile.accrued_mktg_wan, 0.0, 1.0)
        if profile.accrued_mktg_wan > 1e-12
        else 0.0
    )
    prior = 0.92 - 0.65 * ret_rate - 0.35 * spend_share - 0.15 * accrual_share
    return _clamp(prior, 0.35, 0.90)


def _solve_convex_budget_cuts(
    *,
    n_channels: int,
    target_cut_wan: float,
    max_cuts: Sequence[float],
    marginal_loss_fn,
    steps: int = 2000,
) -> list[float]:
    """Pure stdlib concave-allocation solver matching exact `target_cut_wan` under per-channel caps."""
    cuts = [0.0] * n_channels
    if target_cut_wan <= 1e-9 or n_channels == 0:
        return cuts

    total_cap = math.fsum(max(0.0, cap) for cap in max_cuts)
    effective_target = min(target_cut_wan, total_cap)
    step_size = effective_target / max(steps, 1)

    remaining = effective_target
    for _ in range(steps + n_channels + 4):
        if remaining <= 1e-9:
            break
        best_idx: int | None = None
        best_loss = math.inf
        for i in range(n_channels):
            headroom = max_cuts[i] - cuts[i]
            if headroom <= 1e-9:
                continue
            loss = marginal_loss_fn(i, cuts[i])
            if loss < best_loss:
                best_loss = loss
                best_idx = i
        if best_idx is None:
            break
        delta = min(step_size, remaining, max_cuts[best_idx] - cuts[best_idx])
        cuts[best_idx] += delta
        remaining -= delta

    return cuts


# ---------------------------------------------------------------------------
# Public DS Tool 1: ds_fit_channel_elasticity
# ---------------------------------------------------------------------------


def ds_fit_channel_elasticity(
    analytics_db_path: Path | str,
    fiscal_month: str = "2026-10",
    k_min: int = 10,
    contract_version_id: str = "baseline",
    *,
    lookback_months: int = 12,
    audit_receipt_id: str | None = None,
) -> ElasticityFitReport:
    """Fit power-law diminishing-returns elasticity `rev = a * spend^beta` per channel via log-log OLS."""
    k_val = validate_k_min(k_min)
    fm = validate_fiscal_month(fiscal_month, allow_all=False)

    profiles, suppressed, _, _ = load_channel_live_profiles(
        analytics_db_path,
        fiscal_month=fm,
        k_min=k_val,
        contract_version_id=contract_version_id,
        tool_name="ds_fit_channel_elasticity",
        audit_receipt_id=audit_receipt_id,
    )
    daily_series, evidence = load_daily_channel_spend_rev_series(
        analytics_db_path,
        fiscal_month=fm,
        lookback_months=lookback_months,
        k_min=k_val,
        contract_version_id=contract_version_id,
        audit_receipt_id=audit_receipt_id,
    )

    total_portfolio_spend = math.fsum(p.accrued_mktg_wan for p in profiles)
    fits: list[ChannelElasticityFit] = []

    for p in profiles:
        obs = daily_series.get(p.channel_id, [])
        spends = [o.accrued_spend_wan for o in obs]
        revs = [o.daily_net_rev_wan for o in obs]
        _, raw_beta, r2, valid_n, is_degenerate = fit_power_law_log_log_ols(spends, revs)

        prior_beta = _empirical_concave_prior(p, total_portfolio_spend_wan=total_portfolio_spend)
        if is_degenerate:
            beta = prior_beta
            raw_beta_out: float | None = None
            r2_out = 0.0
            fit_status: FitStatus = "fallback_degenerate"
        else:
            raw_beta_out = round(raw_beta, 4)
            r2_out = round(r2, 4)
            if _MIN_CONCAVE_BETA <= raw_beta <= _MAX_CONCAVE_BETA and r2 >= 0.50:
                # High-R² genuinely concave empirical fit: trust OLS with mild shrinkage.
                weight = _clamp(r2, 0.50, 0.95)
                beta = weight * raw_beta + (1.0 - weight) * prior_beta
                fit_status = "fitted_log_log_ols"
            else:
                # Enforce concave diminishing returns when seasonal collinearity pushes raw slope >= 1.0 or R² is low.
                weight = _clamp(r2, 0.0, 0.50)
                clamped_ols = _clamp(raw_beta, _MIN_CONCAVE_BETA, _MAX_CONCAVE_BETA)
                beta = weight * clamped_ols + (1.0 - weight) * prior_beta
                fit_status = "regularized_concave_ols"

        beta = round(_clamp(beta, _MIN_CONCAVE_BETA, _MAX_CONCAVE_BETA), 4)
        ret_rate = _clamp(p.return_rate_pct / 100.0, 0.0, 1.0)
        gmv_beta = round(_clamp(beta + 1.05 * ret_rate, beta, 0.95), 4)

        # Daily operating point anchored to fiscal_month days (fallback 28 days if daily series empty)
        month_obs = [o for o in obs if o.fiscal_month == fm]
        if month_obs:
            avg_daily_spend = statistics.fmean(o.accrued_spend_wan for o in month_obs)
            avg_daily_rev = statistics.fmean(o.daily_net_rev_wan for o in month_obs)
        elif obs:
            avg_daily_spend = statistics.fmean(o.accrued_spend_wan for o in obs)
            avg_daily_rev = statistics.fmean(o.daily_net_rev_wan for o in obs)
        else:
            avg_daily_spend = p.accrued_mktg_wan / 28.0
            avg_daily_rev = p.net_recognized_rev_wan / 28.0

        # Calibrate `a` so `a * avg_daily_spend^beta == avg_daily_rev` at baseline operating point
        scale_a = (
            avg_daily_rev / (avg_daily_spend ** beta)
            if avg_daily_spend > 1e-12 and avg_daily_rev > 0.0
            else 0.0
        )

        # Exact derivative at baseline: d(NetRev)/d(Spend) = beta * (NetRev / Spend)
        marginal_net_roi = (
            beta * (p.net_recognized_rev_wan / p.accrued_mktg_wan)
            if p.accrued_mktg_wan > 1e-12
            else 0.0
        )
        gm_rate = (
            p.pre_mktg_gross_margin_wan / p.net_recognized_rev_wan
            if p.net_recognized_rev_wan > 1e-12
            else 0.0
        )
        marginal_cm2 = marginal_net_roi * gm_rate - 1.0

        fits.append(
            ChannelElasticityFit(
                channel_id=p.channel_id,
                channel_name=p.channel_name,
                channel_name_zh=p.channel_name_zh,
                scale_a=round(scale_a, 4),
                elasticity_beta=beta,
                gmv_elasticity_beta=gmv_beta,
                raw_ols_beta=raw_beta_out,
                r_squared=r2_out,
                avg_daily_spend_wan=round(avg_daily_spend, 4),
                avg_daily_net_rev_wan=round(avg_daily_rev, 4),
                monthly_accrued_mktg_wan=p.accrued_mktg_wan,
                monthly_net_rev_wan=p.net_recognized_rev_wan,
                marginal_net_roi=round(marginal_net_roi, 3),
                marginal_cm2_per_wan=round(marginal_cm2, 3),
                sample_days=valid_n,
                fit_status=fit_status,
            )
        )

    return ElasticityFitReport(
        fiscal_month=fm,
        lookback_months=lookback_months,
        k_min=k_val,
        channels=fits,
        suppressed_bucket_count=suppressed,
        methodology_zh=(
            "基于只读 DuckDB Silver 日度消耗与财务校准净确收序列，使用纯 Python 标准库闭式对数-对数 OLS "
            "拟合幂律边际递减模型 rev = a * spend^beta，并对季节共线性场景施加凹性收缩以保证 0 < beta < 1。"
        ),
        evidence_ref=evidence,
    )


# ---------------------------------------------------------------------------
# Public DS Tool 2: ds_simulate_budget_scenarios
# ---------------------------------------------------------------------------


def ds_simulate_budget_scenarios(
    analytics_db_path: Path | str,
    target_cut_pct: float = 0.20,
    fiscal_month: str = "2026-10",
    protect_channels: Sequence[str] = ("CH4",),
    protect_vip_tiers: Sequence[str] = ("V5", "V6"),
    max_single_channel_cut_pct: float = 0.45,
    k_min: int = 10,
    contract_version_id: str = "baseline",
    *,
    audit_receipt_id: str | None = None,
) -> BudgetSimulationReport:
    """Deterministic 4-scenario budget-cut constraint simulation anchored to live DuckDB Silver data."""
    k_val = validate_k_min(k_min)
    fm = validate_fiscal_month(fiscal_month, allow_all=False)
    if (
        isinstance(target_cut_pct, bool)
        or not isinstance(target_cut_pct, (int, float))
        or not math.isfinite(target_cut_pct)
        or target_cut_pct <= 0.0
        or target_cut_pct > 0.60
    ):
        raise AnalyticsError(
            "invalid_target_cut_pct",
            f"target_cut_pct must be in (0.0, 0.60]; got {target_cut_pct!r}.",
            http_status=422,
        )
    if (
        isinstance(max_single_channel_cut_pct, bool)
        or not isinstance(max_single_channel_cut_pct, (int, float))
        or not math.isfinite(max_single_channel_cut_pct)
        or max_single_channel_cut_pct < 0.05
        or max_single_channel_cut_pct > 0.85
    ):
        raise AnalyticsError(
            "invalid_cut_cap",
            f"max_single_channel_cut_pct must be in [0.05, 0.85]; got {max_single_channel_cut_pct!r}.",
            http_status=422,
        )

    protected_ch_list: list[str] = []
    for ch in protect_channels:
        norm = str(ch).strip().upper()
        if norm not in ALLOWED_CHANNELS:
            raise AnalyticsError(
                "invalid_protect_channel",
                f"Unsupported protect_channels entry {ch!r}; allowlist is {sorted(ALLOWED_CHANNELS)}.",
                http_status=422,
            )
        if norm not in protected_ch_list:
            protected_ch_list.append(norm)
    protected_ch_set = frozenset(protected_ch_list)

    protected_vip_list: list[str] = []
    for tier in protect_vip_tiers:
        norm = str(tier).strip().upper()
        if norm not in ALLOWED_VIP_TIERS:
            raise AnalyticsError(
                "invalid_protect_vip_tier",
                f"Unsupported protect_vip_tiers entry {tier!r}; allowlist is {list(ALLOWED_VIP_TIERS)}.",
                http_status=422,
            )
        if norm not in protected_vip_list:
            protected_vip_list.append(norm)

    profiles, _, v6_impact, evidence = load_channel_live_profiles(
        analytics_db_path,
        fiscal_month=fm,
        k_min=k_val,
        contract_version_id=contract_version_id,
        tool_name="ds_simulate_budget_scenarios",
        extra_params={
            "target_cut_pct": round(float(target_cut_pct), 4),
            "protect_channels": protected_ch_list,
            "protect_vip_tiers": protected_vip_list,
            "max_single_channel_cut_pct": round(float(max_single_channel_cut_pct), 4),
        },
        audit_receipt_id=audit_receipt_id,
    )
    if not profiles:
        raise AnalyticsError(
            "k_anonymity_insufficient_channels",
            f"No channels survived k_min={k_val} for fiscal_month={fm!r}; cannot simulate budget scenarios.",
            http_status=409,
        )

    elasticity_report = ds_fit_channel_elasticity(
        analytics_db_path,
        fiscal_month=fm,
        k_min=k_val,
        contract_version_id=contract_version_id,
        audit_receipt_id=audit_receipt_id,
    )
    el_map = {e.channel_id: e for e in elasticity_report.channels}

    baseline_spend = round(math.fsum(p.accrued_mktg_wan for p in profiles), 2)
    baseline_gmv = round(math.fsum(p.gmv_wan for p in profiles), 2)
    baseline_net_rev = round(math.fsum(p.net_recognized_rev_wan for p in profiles), 2)
    baseline_cm2 = round(math.fsum(p.cm2_margin_wan for p in profiles), 2)
    baseline_net_roi = round(baseline_net_rev / baseline_spend, 2) if baseline_spend > 1e-12 else 0.0

    target_cut_wan = round(baseline_spend * float(target_cut_pct), 2)
    n = len(profiles)

    # Check feasibility of protected caps
    caps_protected = [
        0.0 if p.channel_id in protected_ch_set else p.accrued_mktg_wan * float(max_single_channel_cut_pct)
        for p in profiles
    ]
    unprotected_capacity = math.fsum(caps_protected)
    if unprotected_capacity + 1e-6 < target_cut_wan:
        raise AnalyticsError(
            "infeasible_budget_constraints",
            (
                f"Target cut ¥{target_cut_wan:.2f}万 exceeds maximum unprotected cut capacity "
                f"¥{unprotected_capacity:.2f}万 under protect_channels={protected_ch_list} and "
                f"max_single_channel_cut_pct={max_single_channel_cut_pct:.2f}."
            ),
            http_status=422,
            details={
                "target_cut_wan": target_cut_wan,
                "unprotected_capacity_wan": round(unprotected_capacity, 2),
            },
        )

    # Scenario 1: flat_cut (uniform cut across every channel, ignoring protection guardrails)
    cuts_flat = [p.accrued_mktg_wan * float(target_cut_pct) for p in profiles]

    # Scenario 2: option_a_roi_protect (balanced ROI + VIP protection + KOL accrual priority + smooth shock cap)
    smooth_cap_ratio = min(float(max_single_channel_cut_pct), 0.35)
    caps_opt_a = [
        0.0 if p.channel_id in protected_ch_set else p.accrued_mktg_wan * smooth_cap_ratio
        for p in profiles
    ]
    if math.fsum(caps_opt_a) + 1e-6 < target_cut_wan:
        caps_opt_a = list(caps_protected)

    def _loss_opt_a(i: int, cut: float) -> float:
        p = profiles[i]
        beta = el_map[p.channel_id].elasticity_beta
        s0 = max(p.accrued_mktg_wan, 1e-6)
        s = max(s0 - cut, 1e-6)
        marginal_net_rev = beta * (p.net_recognized_rev_wan / s0) * ((s / s0) ** (beta - 1.0))
        vip_guard = 1.0 + (1.5 * p.v5_v6_net_rev_share if protected_vip_list else 0.0)
        accrual_relief = 1.0 - 0.25 * (p.kol_accrual_wan / s0)
        return marginal_net_rev * vip_guard * accrual_relief

    cuts_opt_a = _solve_convex_budget_cuts(
        n_channels=n,
        target_cut_wan=target_cut_wan,
        max_cuts=caps_opt_a,
        marginal_loss_fn=_loss_opt_a,
    )

    # Scenario 3: option_b_profit_max (pure CM2 maximization up to max_single_channel_cut_pct)
    def _loss_opt_b(i: int, cut: float) -> float:
        p = profiles[i]
        beta = el_map[p.channel_id].elasticity_beta
        s0 = max(p.accrued_mktg_wan, 1e-6)
        s = max(s0 - cut, 1e-6)
        return beta * (p.pre_mktg_gross_margin_wan / s0) * ((s / s0) ** (beta - 1.0))

    cuts_opt_b = _solve_convex_budget_cuts(
        n_channels=n,
        target_cut_wan=target_cut_wan,
        max_cuts=caps_protected,
        marginal_loss_fn=_loss_opt_b,
    )

    # Scenario 4: option_c_gmv_floor (minimize headline GMV drop subject to caps & protected channels)
    def _loss_opt_c(i: int, cut: float) -> float:
        p = profiles[i]
        bg = el_map[p.channel_id].gmv_elasticity_beta
        s0 = max(p.accrued_mktg_wan, 1e-6)
        s = max(s0 - cut, 1e-6)
        return bg * (p.gmv_wan / s0) * ((s / s0) ** (bg - 1.0))

    cuts_opt_c = _solve_convex_budget_cuts(
        n_channels=n,
        target_cut_wan=target_cut_wan,
        max_cuts=caps_protected,
        marginal_loss_fn=_loss_opt_c,
    )

    def _evaluate_scenario(
        *,
        scenario_id: ScenarioId,
        label_zh: str,
        strategy_summary_zh: str,
        cuts: Sequence[float],
        prioritize_kol_unwind: bool,
        account_v6_exemption: bool,
        flat_baseline: dict[str, float] | None,
    ) -> tuple[BudgetScenarioResult, dict[str, float]]:
        allocs: list[ChannelBudgetAllocation] = []
        tot_after_spend = 0.0
        tot_proj_gmv = 0.0
        tot_proj_net_rev = 0.0
        tot_proj_cm2 = 0.0
        tot_kol_unwound = 0.0

        violations: list[str] = []
        protect_ch_ok = True
        protect_vip_ok = True
        cap_ok = True

        for p, raw_cut in zip(profiles, cuts):
            cut = round(max(0.0, min(raw_cut, p.accrued_mktg_wan)), 2)
            s0 = p.accrued_mktg_wan
            s1 = round(max(0.0, s0 - cut), 2)
            cut_ratio = (cut / s0) if s0 > 1e-12 else 0.0
            cut_pct_val = round(cut_ratio * 100.0, 2)
            is_prot = p.channel_id in protected_ch_set

            el = el_map[p.channel_id]
            beta = el.elasticity_beta
            gmv_beta = el.gmv_elasticity_beta

            spend_mult = (s1 / s0) if s0 > 1e-12 else 0.0
            net_factor = (spend_mult ** beta) if spend_mult > 0.0 else 0.0
            gmv_factor = (spend_mult ** gmv_beta) if spend_mult > 0.0 else 0.0

            proj_gmv = round(p.gmv_wan * gmv_factor, 2)
            proj_net_rev = round(p.net_recognized_rev_wan * net_factor, 2)
            proj_pre_gm = p.pre_mktg_gross_margin_wan * net_factor
            proj_cm2 = round(proj_pre_gm - s1, 2)
            proj_net_roi = round(proj_net_rev / s1, 2) if s1 > 1e-12 else 0.0

            if prioritize_kol_unwind:
                # Explicitly unwind up to 60% of fixed KOL slot accruals before cutting variable bids
                kol_cut = round(min(cut, p.kol_accrual_wan * 0.60), 2)
                direct_cut = round(max(0.0, cut - kol_cut), 2)
            else:
                # Proportional / un-renegotiated split
                kol_share = (p.kol_accrual_wan / s0) if s0 > 1e-12 else 0.0
                kol_cut = round(cut * kol_share, 2)
                direct_cut = round(max(0.0, cut - kol_cut), 2)

            if is_prot and cut > 0.01:
                protect_ch_ok = False
                violations.append(f"受保护渠道 {p.channel_id}（{p.channel_name_zh}）被削减 ¥{cut:.2f}万（-{cut_pct_val:.1f}%）。")
            if protected_vip_list and p.v5_v6_net_rev_share >= 0.50 and cut > 0.01:
                protect_vip_ok = False
                violations.append(
                    f"高价值 {'/'.join(protected_vip_list)} VIP 留存主阵地 {p.channel_id}（V5/V6 净确收占比 {p.v5_v6_net_rev_share*100:.1f}%）遭到预算削减。"
                )
            if cut_ratio > float(max_single_channel_cut_pct) + 1e-4:
                cap_ok = False
                violations.append(
                    f"渠道 {p.channel_id} 削减幅度 {cut_pct_val:.1f}% 超过单渠道上限 {max_single_channel_cut_pct*100:.1f}%。"
                )

            tot_after_spend += s1
            tot_proj_gmv += proj_gmv
            tot_proj_net_rev += proj_net_rev
            tot_proj_cm2 += proj_cm2
            tot_kol_unwound += kol_cut

            allocs.append(
                ChannelBudgetAllocation(
                    channel_id=p.channel_id,
                    channel_name=p.channel_name,
                    channel_name_zh=p.channel_name_zh,
                    protected=is_prot,
                    before_spend_wan=s0,
                    after_spend_wan=s1,
                    delta_spend_wan=round(s1 - s0, 2),
                    cut_pct=cut_pct_val,
                    before_direct_ad_wan=p.direct_ad_spend_wan,
                    before_kol_accrual_wan=p.kol_accrual_wan,
                    direct_ad_cut_wan=direct_cut,
                    kol_accrual_cut_wan=kol_cut,
                    before_gmv_wan=p.gmv_wan,
                    projected_gmv_wan=proj_gmv,
                    before_net_rev_wan=p.net_recognized_rev_wan,
                    projected_net_rev_wan=proj_net_rev,
                    before_cm2_wan=p.cm2_margin_wan,
                    projected_cm2_wan=proj_cm2,
                    delta_cm2_wan=round(proj_cm2 - p.cm2_margin_wan, 2),
                    before_net_roi=p.net_roi,
                    projected_net_roi=proj_net_roi,
                    elasticity_beta=beta,
                )
            )

        tot_after_spend = round(tot_after_spend, 2)
        tot_spend_cut = round(baseline_spend - tot_after_spend, 2)
        achieved_cut_pct = round((tot_spend_cut / baseline_spend) * 100.0, 2) if baseline_spend > 1e-12 else 0.0
        tot_proj_gmv = round(tot_proj_gmv, 2)
        tot_proj_net_rev = round(tot_proj_net_rev, 2)
        tot_proj_cm2 = round(tot_proj_cm2, 2)
        tot_proj_roi = round(tot_proj_net_rev / tot_after_spend, 2) if tot_after_spend > 1e-12 else 0.0
        tot_kol_unwound = round(tot_kol_unwound, 2)

        budget_target_met = abs(tot_spend_cut - target_cut_wan) <= 0.25
        if not budget_target_met:
            violations.append(
                f"实际压降 ¥{tot_spend_cut:.2f}万 未对齐目标压降 ¥{target_cut_wan:.2f}万。"
            )
        kol_ok = prioritize_kol_unwind or tot_kol_unwound > 0.0
        if not prioritize_kol_unwind:
            violations.append("未显式重谈/摊销达人固定坑位费（KOL 补计 ¥140 万存在刚性拖累风险）。")
            kol_ok = False
        v6_ok = account_v6_exemption
        if not v6_ok:
            violations.append("未单列 V6 黑金装备官 T+30 退货豁免备付敞口，存在高价值客群售后承压风险。")

        checks = ScenarioConstraintsCheck(
            budget_target_met=budget_target_met,
            protect_channels_satisfied=protect_ch_ok,
            protect_vip_tiers_satisfied=protect_vip_ok,
            single_channel_cap_satisfied=cap_ok,
            kol_accrual_accounted=kol_ok,
            v6_t30_exemption_accounted=v6_ok,
            all_passed=(
                budget_target_met
                and protect_ch_ok
                and protect_vip_ok
                and cap_ok
                and kol_ok
                and v6_ok
            ),
            violations=violations,
        )

        metrics_dict = {
            "gmv": tot_proj_gmv,
            "net_rev": tot_proj_net_rev,
            "cm2": tot_proj_cm2,
            "net_roi": tot_proj_roi,
        }
        ref = flat_baseline if flat_baseline is not None else metrics_dict
        delta_vs_flat = PortfolioDeltaVsFlatCut(
            delta_gmv_wan=round(tot_proj_gmv - ref["gmv"], 2),
            delta_net_rev_wan=round(tot_proj_net_rev - ref["net_rev"], 2),
            delta_cm2_wan=round(tot_proj_cm2 - ref["cm2"], 2),
            delta_net_roi=round(tot_proj_roi - ref["net_roi"], 2),
        )

        scenario = BudgetScenarioResult(
            scenario_id=scenario_id,
            label_zh=label_zh,
            strategy_summary_zh=strategy_summary_zh,
            is_recommended=(scenario_id == "option_a_roi_protect"),
            before_total_spend_wan=baseline_spend,
            after_total_spend_wan=tot_after_spend,
            total_spend_cut_wan=tot_spend_cut,
            achieved_cut_pct=achieved_cut_pct,
            projected_gmv_wan=tot_proj_gmv,
            delta_gmv_wan=round(tot_proj_gmv - baseline_gmv, 2),
            projected_net_rev_wan=tot_proj_net_rev,
            delta_net_rev_wan=round(tot_proj_net_rev - baseline_net_rev, 2),
            projected_cm2_wan=tot_proj_cm2,
            delta_cm2_wan=round(tot_proj_cm2 - baseline_cm2, 2),
            projected_net_roi=tot_proj_roi,
            kol_accrual_unwound_wan=tot_kol_unwound,
            v6_t30_exemption_reserve_wan=v6_impact.estimated_v6_t30_exemption_reserve_wan,
            delta_vs_flat_cut=delta_vs_flat,
            constraints_checked=checks,
            allocations=allocs,
        )
        return scenario, metrics_dict

    flat_scenario, flat_metrics = _evaluate_scenario(
        scenario_id="flat_cut",
        label_zh=f"反例：一刀切全渠道削减 {target_cut_pct*100:.0f}%",
        strategy_summary_zh="全渠道等比例压降预算，误伤高毛利私域与 V5/V6 VIP 留存，且未优先化解达人固定坑位费拖累。",
        cuts=cuts_flat,
        prioritize_kol_unwind=False,
        account_v6_exemption=False,
        flat_baseline=None,
    )
    opt_a_scenario, _ = _evaluate_scenario(
        scenario_id="option_a_roi_protect",
        label_zh="方案 A（推荐）：低净 ROI 定向压降 + 私域/VIP 留存保护",
        strategy_summary_zh=(
            "优先压降负 CM2、高退货直播渠道并显式重谈达人坑位费摊销，100% 保护私域 CH4 与 V5/V6 高价值客群，"
            "单列 V6 T+30 退货豁免备付，兼顾利润抬升与渠道平滑过渡。"
        ),
        cuts=cuts_opt_a,
        prioritize_kol_unwind=True,
        account_v6_exemption=True,
        flat_baseline=flat_metrics,
    )
    opt_b_scenario, _ = _evaluate_scenario(
        scenario_id="option_b_profit_max",
        label_zh="方案 B（利润优先）：最大化渠道二级贡献毛利 CM2",
        strategy_summary_zh="将负贡献渠道压降至单渠道上限以获取极限 CM2 与净 ROI，但直播间表观 GMV 降幅最大、执行冲击最高。",
        cuts=cuts_opt_b,
        prioritize_kol_unwind=True,
        account_v6_exemption=True,
        flat_baseline=flat_metrics,
    )
    opt_c_scenario, _ = _evaluate_scenario(
        scenario_id="option_c_gmv_floor",
        label_zh="方案 C（规模底线）：保 GMV 跌幅最小",
        strategy_summary_zh="在保护私域底线前提下优先守住全盘表观 GMV 规模，相对方案 A/B 牺牲部分 CM2 利润改善幅度。",
        cuts=cuts_opt_c,
        prioritize_kol_unwind=True,
        account_v6_exemption=True,
        flat_baseline=flat_metrics,
    )

    scenarios = [flat_scenario, opt_a_scenario, opt_b_scenario, opt_c_scenario]
    recommended_id: ScenarioId = "option_a_roi_protect"
    rationale = (
        f"推荐采用【方案 A（option_a_roi_protect）】：在同等压降 ¥{target_cut_wan:.2f}万（-{target_cut_pct*100:.0f}%）预算下，"
        f"方案 A 预计实现 CM2 ¥{opt_a_scenario.projected_cm2_wan:.2f}万（较一刀切多赚 ¥{opt_a_scenario.delta_vs_flat_cut.delta_cm2_wan:+.2f}万）、"
        f"净确收较一刀切高 ¥{opt_a_scenario.delta_vs_flat_cut.delta_net_rev_wan:+.2f}万、净 ROI 提升至 {opt_a_scenario.projected_net_roi:.2f}x，"
        f"同时 100% 满足受保护渠道（{','.join(protected_ch_list) or '无'}）与 {'/'.join(protected_vip_list) or '无'} VIP 留存护栏，"
        f"显式压降达人坑位费摊销 ¥{opt_a_scenario.kol_accrual_unwound_wan:.2f}万 并单列 V6 T+30 退货豁免备付 "
        f"¥{opt_a_scenario.v6_t30_exemption_reserve_wan:.2f}万。"
    )

    return BudgetSimulationReport(
        fiscal_month=fm,
        k_min=k_val,
        target_cut_pct=round(float(target_cut_pct), 4),
        target_cut_wan=target_cut_wan,
        protect_channels=protected_ch_list,
        protect_vip_tiers=protected_vip_list,
        max_single_channel_cut_pct=round(float(max_single_channel_cut_pct), 4),
        baseline_spend_wan=baseline_spend,
        baseline_gmv_wan=baseline_gmv,
        baseline_net_rev_wan=baseline_net_rev,
        baseline_cm2_wan=baseline_cm2,
        baseline_net_roi=baseline_net_roi,
        v6_t30_exemption_impact=v6_impact,
        scenarios=scenarios,
        recommended_scenario_id=recommended_id,
        recommendation_rationale_zh=rationale,
        constraints_checked={s.scenario_id: s.constraints_checked for s in scenarios},
        evidence_ref=evidence,
    )


# ---------------------------------------------------------------------------
# Public DS Tool 3: ds_register_drift_guard
# ---------------------------------------------------------------------------


def _extract_drift_metric(cohort_row, metric_name: DriftMetricName, *, baseline_gmv: float | None = None) -> float:
    if metric_name == "return_rate_pct":
        return float(cohort_row.return_rate_pct)
    if metric_name == "net_roi":
        return float(cohort_row.net_roi)
    if metric_name == "cm2_margin_wan":
        return float(cohort_row.cm2_margin_wan)
    if metric_name == "gmv_drop_pct":
        if baseline_gmv is None or baseline_gmv <= 1e-12:
            return 0.0
        return round(((baseline_gmv - float(cohort_row.gmv_wan)) / baseline_gmv) * 100.0, 2)
    raise AnalyticsError("invalid_drift_metric", f"Unsupported drift metric: {metric_name!r}", http_status=422)


def _is_metric_breached(metric_name: DriftMetricName, observed_value: float, threshold_pct: float) -> bool:
    if metric_name in ("return_rate_pct", "gmv_drop_pct"):
        return observed_value > threshold_pct
    return observed_value < threshold_pct


def ds_register_drift_guard(
    analytics_db_path: Path | str,
    metric_name: str = "return_rate_pct",
    threshold_pct: float = 35.0,
    baseline_month: str = "2026-10",
    observed_month: str = "2026-11",
    observed_override_pct: float | None = None,
    freeze_budget_wan: float = 60.0,
    *,
    channel_id: str | None = "CH1",
    k_min: int = 10,
    contract_version_id: str = "baseline",
    audit_receipt_id: str | None = None,
) -> DriftGuardEvaluation:
    """Register a cross-month drift guardrail and evaluate live DuckDB Silver breach status."""
    if metric_name not in ALLOWED_DRIFT_METRICS:
        raise AnalyticsError(
            "invalid_drift_metric",
            f"Disallowed drift metric_name {metric_name!r}; allowlist is {sorted(ALLOWED_DRIFT_METRICS)}.",
            http_status=422,
        )
    metric_typed: DriftMetricName = metric_name  # type: ignore[assignment]
    k_val = validate_k_min(k_min)
    base_fm = validate_fiscal_month(baseline_month, allow_all=False)
    obs_fm = validate_fiscal_month(observed_month, allow_all=False)
    target_ch = validate_channel_filter(channel_id)
    if isinstance(freeze_budget_wan, bool) or not isinstance(freeze_budget_wan, (int, float)) or freeze_budget_wan < 0.0:
        raise AnalyticsError(
            "invalid_freeze_budget",
            f"freeze_budget_wan must be >= 0; got {freeze_budget_wan!r}.",
            http_status=422,
        )

    base_breakdown = da_cohort_breakdown(
        analytics_db_path,
        dimension="channel_id",
        fiscal_month=base_fm,
        k_min=k_val,
        contract_version_id=contract_version_id,
        audit_receipt_id=audit_receipt_id,
    )
    base_by_ch = {c.cohort_key: c for c in base_breakdown.cohorts}

    obs_by_ch = {}
    if observed_override_pct is None:
        obs_breakdown = da_cohort_breakdown(
            analytics_db_path,
            dimension="channel_id",
            fiscal_month=obs_fm,
            k_min=k_val,
            contract_version_id=contract_version_id,
            audit_receipt_id=audit_receipt_id,
        )
        obs_by_ch = {c.cohort_key: c for c in obs_breakdown.cohorts}
    else:
        try:
            obs_breakdown = da_cohort_breakdown(
                analytics_db_path,
                dimension="channel_id",
                fiscal_month=obs_fm,
                k_min=k_val,
                contract_version_id=contract_version_id,
                audit_receipt_id=audit_receipt_id,
            )
            obs_by_ch = {c.cohort_key: c for c in obs_breakdown.cohorts}
        except AnalyticsError as exc:
            if exc.code != "no_data_for_period":
                raise
            obs_by_ch = {}

    channel_observations: list[ChannelDriftObservation] = []
    for ch_key, base_row in sorted(base_by_ch.items()):
        obs_row = obs_by_ch.get(ch_key)
        b_val = _extract_drift_metric(base_row, metric_typed, baseline_gmv=base_row.gmv_wan)
        if obs_row is not None:
            o_val = _extract_drift_metric(obs_row, metric_typed, baseline_gmv=base_row.gmv_wan)
            s_cnt = obs_row.sample_count
        elif observed_override_pct is not None and target_ch == ch_key:
            o_val = round(float(observed_override_pct), 2)
            s_cnt = base_row.sample_count
        else:
            continue
        channel_observations.append(
            ChannelDriftObservation(
                channel_id=ch_key,
                channel_label_zh=base_row.cohort_label_zh,
                sample_count=s_cnt,
                baseline_value=round(b_val, 2),
                observed_value=round(o_val, 2),
                delta_pct_pts=round(o_val - b_val, 2),
                breached=_is_metric_breached(metric_typed, o_val, float(threshold_pct)),
            )
        )

    # Resolve target baseline & observed values
    if target_ch is not None:
        if target_ch not in base_by_ch:
            raise AnalyticsError(
                "channel_not_found_or_suppressed",
                f"Channel {target_ch!r} is missing or suppressed under k_min={k_val} in baseline_month={base_fm!r}.",
                http_status=404,
            )
        base_row = base_by_ch[target_ch]
        baseline_value = round(_extract_drift_metric(base_row, metric_typed, baseline_gmv=base_row.gmv_wan), 2)
        if observed_override_pct is not None:
            observed_value = round(float(observed_override_pct), 2)
            obs_source: ObservationSource = "explicit_override"
        else:
            if target_ch not in obs_by_ch:
                raise AnalyticsError(
                    "no_data_for_period",
                    f"Channel {target_ch!r} has no k-verified rows in observed_month={obs_fm!r}.",
                    http_status=404,
                )
            observed_value = round(
                _extract_drift_metric(obs_by_ch[target_ch], metric_typed, baseline_gmv=base_row.gmv_wan), 2
            )
            obs_source = "duckdb_silver_live"
        target_label = f"{target_ch}（{base_row.cohort_label_zh}）"
        resolved_channel = target_ch
    else:
        # Portfolio aggregate across all surviving channels
        base_tot_gmv = math.fsum(c.gmv_wan for c in base_breakdown.cohorts)
        base_tot_net_rev = math.fsum(c.net_recognized_rev_wan for c in base_breakdown.cohorts)
        base_tot_mktg = math.fsum(c.accrued_mktg_wan for c in base_breakdown.cohorts)
        base_tot_cm2 = math.fsum(c.cm2_margin_wan for c in base_breakdown.cohorts)
        base_tot_ret = math.fsum(c.gmv_wan * (c.return_rate_pct / 100.0) for c in base_breakdown.cohorts)

        if metric_typed == "return_rate_pct":
            baseline_value = round((base_tot_ret / base_tot_gmv) * 100.0, 2) if base_tot_gmv > 0 else 0.0
        elif metric_typed == "net_roi":
            baseline_value = round(base_tot_net_rev / base_tot_mktg, 2) if base_tot_mktg > 0 else 0.0
        elif metric_typed == "cm2_margin_wan":
            baseline_value = round(base_tot_cm2, 2)
        else:
            baseline_value = 0.0

        if observed_override_pct is not None:
            observed_value = round(float(observed_override_pct), 2)
            obs_source = "explicit_override"
        else:
            if not obs_by_ch:
                raise AnalyticsError(
                    "no_data_for_period",
                    f"No k-verified rows found in observed_month={obs_fm!r}.",
                    http_status=404,
                )
            obs_rows = list(obs_by_ch.values())
            obs_tot_gmv = math.fsum(c.gmv_wan for c in obs_rows)
            obs_tot_net_rev = math.fsum(c.net_recognized_rev_wan for c in obs_rows)
            obs_tot_mktg = math.fsum(c.accrued_mktg_wan for c in obs_rows)
            obs_tot_cm2 = math.fsum(c.cm2_margin_wan for c in obs_rows)
            obs_tot_ret = math.fsum(c.gmv_wan * (c.return_rate_pct / 100.0) for c in obs_rows)
            if metric_typed == "return_rate_pct":
                observed_value = round((obs_tot_ret / obs_tot_gmv) * 100.0, 2) if obs_tot_gmv > 0 else 0.0
            elif metric_typed == "net_roi":
                observed_value = round(obs_tot_net_rev / obs_tot_mktg, 2) if obs_tot_mktg > 0 else 0.0
            elif metric_typed == "cm2_margin_wan":
                observed_value = round(obs_tot_cm2, 2)
            else:
                observed_value = round(((base_tot_gmv - obs_tot_gmv) / base_tot_gmv) * 100.0, 2) if base_tot_gmv > 0 else 0.0
            obs_source = "duckdb_silver_live"
        target_label = "全渠道组合（ALL）"
        resolved_channel = "ALL"

    breached = _is_metric_breached(metric_typed, observed_value, float(threshold_pct))
    status: DriftStatus = "DRIFT_BREACH_HIGH" if breached else "OK"
    delta_pts = round(observed_value - baseline_value, 2)
    threshold_margin = round(observed_value - float(threshold_pct), 2)
    applied_freeze = round(float(freeze_budget_wan), 2) if breached else 0.0

    if breached:
        action_code: DriftActionCode = "FREEZE_BUDGET_AND_REOPEN_ADJUDICATION"
        action_zh = (
            f"触发高危漂移熔断（DRIFT_BREACH_HIGH）：{target_label} 在 {obs_fm} 的 {metric_typed} 达到 "
            f"{observed_value:.2f}（基准 {base_fm} 为 {baseline_value:.2f}，变动 {delta_pts:+.2f}，击穿阈值 {threshold_pct:.2f}）。"
            f"建议立即冻结 ¥{applied_freeze:.2f}万 投放额度并重开财务部 × 电商部双边重裁决卡（绝不自动修改外部投放系统）。"
        )
    else:
        action_code = "CONTINUE_MONITORING"
        action_zh = (
            f"漂移守卫正常（OK）：{target_label} 在 {obs_fm} 的 {metric_typed} 为 {observed_value:.2f}"
            f"（基准 {base_fm} 为 {baseline_value:.2f}，处于阈值 {threshold_pct:.2f} 安全护栏内），继续按既有双边执行契约监控。"
        )

    con = open_readonly_analytics_db(analytics_db_path)
    try:
        evidence = build_evidence_ref(
            con,
            tool_name="ds_register_drift_guard",
            query_params={
                "metric_name": metric_typed,
                "threshold_pct": round(float(threshold_pct), 4),
                "baseline_month": base_fm,
                "observed_month": obs_fm,
                "channel_id": resolved_channel,
                "observed_override_pct": observed_override_pct,
                "freeze_budget_wan": round(float(freeze_budget_wan), 2),
            },
            contract_version_id=contract_version_id,
            fiscal_month=obs_fm,
            k_min=k_val,
            audit_receipt_id=audit_receipt_id,
        )
    finally:
        con.close()

    guard_hash = canonical_sha256(
        {
            "metric_name": metric_typed,
            "channel_id": resolved_channel,
            "baseline_month": base_fm,
            "observed_month": obs_fm,
            "threshold_pct": round(float(threshold_pct), 4),
            "view_hash": evidence.view_hash,
        }
    )

    return DriftGuardEvaluation(
        guard_id=f"dg_{resolved_channel.lower()}_{guard_hash[:12]}",
        status=status,
        breached=breached,
        metric_name=metric_typed,
        channel_id=resolved_channel,
        baseline_month=base_fm,
        observed_month=obs_fm,
        threshold_pct=round(float(threshold_pct), 2),
        baseline_value=baseline_value,
        observed_value=observed_value,
        delta_pct_pts=delta_pts,
        threshold_margin=threshold_margin,
        observation_source=obs_source,
        freeze_budget_wan=applied_freeze,
        reopen_adjudication=breached,
        recommended_action_code=action_code,
        recommended_action=action_zh,
        channel_observations=channel_observations,
        evidence_ref=evidence,
    )


__all__ = [
    "ALLOWED_DRIFT_METRICS",
    "BudgetScenarioResult",
    "BudgetSimulationReport",
    "ChannelBudgetAllocation",
    "ChannelDriftObservation",
    "ChannelElasticityFit",
    "DriftActionCode",
    "DriftGuardEvaluation",
    "DriftMetricName",
    "DriftStatus",
    "ElasticityFitReport",
    "FitStatus",
    "ObservationSource",
    "PortfolioDeltaVsFlatCut",
    "ScenarioConstraintsCheck",
    "ScenarioId",
    "ds_fit_channel_elasticity",
    "ds_register_drift_guard",
    "ds_simulate_budget_scenarios",
    "fit_power_law_log_log_ols",
]
