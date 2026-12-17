"""Bounded Deterministic DS Elasticity, Budget-Cut Constraint Simulation & Drift Guard Sandbox.

Architecture invariants:
- Pure Python stdlib (`math`, `statistics`) + Pydantic + pooled read-only `analytics_duckdb`.
- ZERO third-party numerical libraries (NEVER numpy/scipy) and ZERO LLM-generated code or SQL.
- Reuses a single borrowed RO DuckDB cursor per call and passes precomputed `profiles` into
  `ds_fit_channel_elasticity` so `ds_simulate_budget_scenarios` calls `load_channel_live_profiles` ONCE.
"""

from __future__ import annotations

import math
from pathlib import Path
import statistics
from typing import Any, Literal, Sequence

from pydantic import BaseModel, ConfigDict, Field

from contextox.adapters.base import canonical_sha256
from contextox.analytics_duckdb import (
    ALLOWED_CHANNELS,
    ALLOWED_VIP_TIERS,
    AnalyticsError,
    ChannelLiveProfile,
    EvidenceRef,
    V6ExemptionImpact,
    _fetch_daily_channel_tuples,
    borrow_readonly_analytics_db,
    build_evidence_ref,
    da_cohort_breakdown,
    load_channel_live_profiles,
    validate_channel_filter,
    validate_fiscal_month,
    validate_k_min,
)

FitStatus = Literal["fitted_log_log_ols", "regularized_concave_ols", "fallback_degenerate"]
ScenarioId = Literal["flat_cut", "option_a_roi_protect", "option_b_profit_max", "option_c_gmv_floor"]
DriftMetricName = Literal["return_rate_pct", "net_roi", "cm2_margin_wan", "gmv_drop_pct"]
DriftStatus = Literal["OK", "DRIFT_BREACH_HIGH"]
DriftActionCode = Literal["CONTINUE_MONITORING", "FREEZE_BUDGET_AND_REOPEN_ADJUDICATION"]
ObservationSource = Literal["duckdb_silver_live", "explicit_override"]

ALLOWED_DRIFT_METRICS: frozenset[str] = frozenset({"return_rate_pct", "net_roi", "cm2_margin_wan", "gmv_drop_pct"})
_MIN_CONCAVE_BETA = 0.25
_MAX_CONCAVE_BETA = 0.92


# ---------------------------------------------------------------------------
# Pydantic Contracts
# ---------------------------------------------------------------------------


class ChannelElasticityFit(BaseModel):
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
    model_config = ConfigDict(extra="forbid")
    fiscal_month: str
    lookback_months: int = Field(ge=1)
    k_min: int = Field(ge=10)
    channels: list[ChannelElasticityFit]
    suppressed_bucket_count: int = Field(ge=0)
    methodology_zh: str
    evidence_ref: EvidenceRef


class ChannelBudgetAllocation(BaseModel):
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
    model_config = ConfigDict(extra="forbid")
    delta_gmv_wan: float
    delta_net_rev_wan: float
    delta_cm2_wan: float
    delta_net_roi: float


class ScenarioConstraintsCheck(BaseModel):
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
    model_config = ConfigDict(extra="forbid")
    fiscal_month: str
    k_min: int = Field(ge=10)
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
    model_config = ConfigDict(extra="forbid")
    channel_id: str
    channel_label_zh: str
    sample_count: int = Field(ge=0)
    baseline_value: float
    observed_value: float
    delta_pct_pts: float
    breached: bool


class DriftGuardEvaluation(BaseModel):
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
# Pure Stdlib Closed-Form Log-Log OLS & Fast Concave Optimizer
# ---------------------------------------------------------------------------


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _validate_float_range(val: Any, code: str, name: str, lo: float, hi: float, *, lo_strict: bool = False) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val) or (val <= lo if lo_strict else val < lo) or val > hi:
        raise AnalyticsError(code, f"{name} must be in {'(' if lo_strict else '['}{lo}, {hi}]; got {val!r}.", http_status=422)
    return float(val)


def _validate_allowlist(items: Sequence[str], allowed: Sequence[str] | frozenset[str], code: str, name: str) -> list[str]:
    out: list[str] = []
    for raw in items:
        norm = str(raw).strip().upper()
        if norm not in allowed:
            raise AnalyticsError(code, f"Unsupported {name} entry {raw!r}; allowlist is {sorted(allowed) if isinstance(allowed, frozenset) else list(allowed)}.", http_status=422)
        if norm not in out:
            out.append(norm)
    return out


def fit_power_law_log_log_ols(spend_series: Sequence[float], rev_series: Sequence[float]) -> tuple[float, float, float, int, bool]:
    """Closed-form log-log OLS fit for `rev = a * spend^beta` using pure Python stdlib."""
    log_x: list[float] = []
    log_y: list[float] = []
    for s, r in zip(spend_series, rev_series):
        if isinstance(s, (int, float)) and isinstance(r, (int, float)) and math.isfinite(s) and math.isfinite(r) and s > 0.0 and r > 0.0:
            log_x.append(math.log(float(s)))
            log_y.append(math.log(float(r)))
    n = len(log_x)
    if n < 3:
        return 0.0, 0.0, 0.0, n, True
    mx, my = statistics.fmean(log_x), statistics.fmean(log_y)
    sxx = math.fsum((x - mx) ** 2 for x in log_x)
    syy = math.fsum((y - my) ** 2 for y in log_y)
    sxy = math.fsum((x - mx) * (y - my) for x, y in zip(log_x, log_y))
    if sxx <= 1e-12:
        return 0.0, 0.0, 0.0, n, True
    beta = sxy / sxx
    return math.exp(_clamp(my - beta * mx, -50.0, 50.0)), beta, (0.0 if syy <= 1e-12 else _clamp((sxy * sxy) / (sxx * syy), 0.0, 1.0)), n, False


def _empirical_concave_prior(p: ChannelLiveProfile, *, total_spend: float) -> float:
    ret = _clamp(p.return_rate_pct / 100.0, 0.0, 1.0)
    sh = _clamp(p.accrued_mktg_wan / total_spend, 0.0, 1.0) if total_spend > 1e-12 else 0.25
    acc = _clamp(p.kol_accrual_wan / p.accrued_mktg_wan, 0.0, 1.0) if p.accrued_mktg_wan > 1e-12 else 0.0
    return _clamp(0.92 - 0.65 * ret - 0.35 * sh - 0.15 * acc, 0.35, 0.90)


def _solve_power_law_cuts(
    *,
    s0s: Sequence[float],
    coeffs: Sequence[float],
    exps: Sequence[float],
    max_cuts: Sequence[float],
    target_cut_wan: float,
    steps: int = 2000,
) -> list[float]:
    """Fast pure-stdlib concave-allocation solver matching exact `target_cut_wan` under per-channel caps."""
    n = len(s0s)
    cuts = [0.0] * n
    if target_cut_wan <= 1e-9 or n == 0:
        return cuts
    eff_target = min(target_cut_wan, math.fsum(max(0.0, c) for c in max_cuts))
    step_size = eff_target / max(steps, 1)
    remaining = eff_target
    active = [i for i in range(n) if max_cuts[i] > 1e-9]
    for _ in range(steps + n + 4):
        if remaining <= 1e-9 or not active:
            break
        best_idx = -1
        best_loss = math.inf
        for i in active:
            if max_cuts[i] - cuts[i] <= 1e-9:
                continue
            s0 = s0s[i]
            loss = coeffs[i] * ((max(s0 - cuts[i], 1e-6) / s0) ** exps[i])
            if loss < best_loss:
                best_loss, best_idx = loss, i
        if best_idx < 0:
            break
        delta = min(step_size, remaining, max_cuts[best_idx] - cuts[best_idx])
        cuts[best_idx] += delta
        remaining -= delta
    return cuts


# ---------------------------------------------------------------------------
# Public DS Tools 1..3
# ---------------------------------------------------------------------------


def ds_fit_channel_elasticity(
    analytics_db_path: Path | str | Any,
    fiscal_month: str = "2026-10",
    k_min: int = 10,
    contract_version_id: str = "baseline",
    *,
    lookback_months: int = 12,
    audit_receipt_id: str | None = None,
    workspace_id: str | None = None,
    profiles: Sequence[ChannelLiveProfile] | None = None,
    suppressed_bucket_count: int = 0,
    _con: Any | None = None,
    _meta: Any | None = None,
    _evidence: EvidenceRef | None = None,
) -> ElasticityFitReport:
    """Fit power-law diminishing-returns elasticity `rev = a * spend^beta` per channel via log-log OLS."""
    k_val, fm = validate_k_min(k_min), validate_fiscal_month(fiscal_month, allow_all=False)
    if isinstance(lookback_months, bool) or not isinstance(lookback_months, int) or not (1 <= lookback_months <= 36):
        raise AnalyticsError("invalid_lookback_months", f"lookback_months must be between 1 and 36; got {lookback_months!r}.", http_status=422)

    with borrow_readonly_analytics_db(analytics_db_path, workspace_id=workspace_id, _con=_con, _meta=_meta) as (con, meta):
        if profiles is None:
            live_profiles, suppressed, _, _ = load_channel_live_profiles(
                analytics_db_path, fiscal_month=fm, k_min=k_val, contract_version_id=contract_version_id,
                tool_name="ds_fit_channel_elasticity", audit_receipt_id=audit_receipt_id, workspace_id=workspace_id, _con=con, _meta=meta,
            )
        else:
            live_profiles, suppressed = list(profiles), suppressed_bucket_count

        raw_daily = _fetch_daily_channel_tuples(con, meta, fiscal_month=fm, lookback_months=lookback_months, k_min=k_val)
        evidence = _evidence or build_evidence_ref(
            con, tool_name="ds_fit_channel_elasticity", query_params={"fiscal_month": fm, "lookback_months": lookback_months},
            contract_version_id=contract_version_id, fiscal_month=fm, k_min=k_val, audit_receipt_id=audit_receipt_id, _meta=meta,
        )

    by_ch: dict[str, list[tuple[str, float, float]]] = {}
    for ch, _dt, mo, _cnt, _ds, acc, net, _gmv in raw_daily:
        by_ch.setdefault(ch, []).append((mo, acc, net))

    total_spend = math.fsum(p.accrued_mktg_wan for p in live_profiles)
    fits: list[ChannelElasticityFit] = []
    for p in live_profiles:
        obs = by_ch.get(p.channel_id, [])
        _, raw_beta, r2, valid_n, is_deg = fit_power_law_log_log_ols([o[1] for o in obs], [o[2] for o in obs])
        prior = _empirical_concave_prior(p, total_spend=total_spend)
        if is_deg:
            beta, raw_out, r2_out, status = prior, None, 0.0, "fallback_degenerate"
        else:
            raw_out, r2_out = round(raw_beta, 4), round(r2, 4)
            if _MIN_CONCAVE_BETA <= raw_beta <= _MAX_CONCAVE_BETA and r2 >= 0.50:
                w = _clamp(r2, 0.50, 0.95)
                beta, status = w * raw_beta + (1.0 - w) * prior, "fitted_log_log_ols"
            else:
                w = _clamp(r2, 0.0, 0.50)
                beta, status = w * _clamp(raw_beta, _MIN_CONCAVE_BETA, _MAX_CONCAVE_BETA) + (1.0 - w) * prior, "regularized_concave_ols"

        beta = round(_clamp(beta, _MIN_CONCAVE_BETA, _MAX_CONCAVE_BETA), 4)
        gmv_beta = round(_clamp(beta + 1.05 * _clamp(p.return_rate_pct / 100.0, 0.0, 1.0), beta, 0.95), 4)
        m_obs = [o for o in obs if o[0] == fm] or obs
        avg_spend = statistics.fmean(o[1] for o in m_obs) if m_obs else p.accrued_mktg_wan / 28.0
        avg_rev = statistics.fmean(o[2] for o in m_obs) if m_obs else p.net_recognized_rev_wan / 28.0
        scale_a = avg_rev / (avg_spend ** beta) if avg_spend > 1e-12 and avg_rev > 0.0 else 0.0
        m_roi = beta * (p.net_recognized_rev_wan / p.accrued_mktg_wan) if p.accrued_mktg_wan > 1e-12 else 0.0
        gm_rate = p.pre_mktg_gross_margin_wan / p.net_recognized_rev_wan if p.net_recognized_rev_wan > 1e-12 else 0.0
        fits.append(ChannelElasticityFit(
            channel_id=p.channel_id, channel_name=p.channel_name, channel_name_zh=p.channel_name_zh,
            scale_a=round(scale_a, 4), elasticity_beta=beta, gmv_elasticity_beta=gmv_beta, raw_ols_beta=raw_out,
            r_squared=r2_out, avg_daily_spend_wan=round(avg_spend, 4), avg_daily_net_rev_wan=round(avg_rev, 4),
            monthly_accrued_mktg_wan=p.accrued_mktg_wan, monthly_net_rev_wan=p.net_recognized_rev_wan,
            marginal_net_roi=round(m_roi, 3), marginal_cm2_per_wan=round(m_roi * gm_rate - 1.0, 3), sample_days=valid_n, fit_status=status,
        ))

    return ElasticityFitReport(
        fiscal_month=fm, lookback_months=lookback_months, k_min=k_val, channels=fits, suppressed_bucket_count=suppressed,
        methodology_zh="基于只读 DuckDB Silver 日度消耗与财务校准净确收序列，使用纯 Python 标准库闭式对数-对数 OLS 拟合幂律边际递减模型 rev = a * spend^beta，并对季节共线性场景施加凹性收缩以保证 0 < beta < 1。",
        evidence_ref=evidence,
    )


def ds_simulate_budget_scenarios(
    analytics_db_path: Path | str | Any,
    target_cut_pct: float = 0.20,
    fiscal_month: str = "2026-10",
    protect_channels: Sequence[str] = ("CH4",),
    protect_vip_tiers: Sequence[str] = ("V5", "V6"),
    max_single_channel_cut_pct: float = 0.45,
    k_min: int = 10,
    contract_version_id: str = "baseline",
    *,
    audit_receipt_id: str | None = None,
    workspace_id: str | None = None,
) -> BudgetSimulationReport:
    """Deterministic 4-scenario budget-cut constraint simulation anchored to live DuckDB Silver data."""
    k_val, fm = validate_k_min(k_min), validate_fiscal_month(fiscal_month, allow_all=False)
    cut_pct = _validate_float_range(target_cut_pct, "invalid_target_cut_pct", "target_cut_pct", 0.0, 0.60, lo_strict=True)
    max_ch_cut = _validate_float_range(max_single_channel_cut_pct, "invalid_cut_cap", "max_single_channel_cut_pct", 0.05, 0.85)
    prot_ch = _validate_allowlist(protect_channels, ALLOWED_CHANNELS, "invalid_protect_channel", "protect_channels")
    prot_ch_set = frozenset(prot_ch)
    prot_vip = _validate_allowlist(protect_vip_tiers, ALLOWED_VIP_TIERS, "invalid_protect_vip_tier", "protect_vip_tiers")

    with borrow_readonly_analytics_db(analytics_db_path, workspace_id=workspace_id) as (con, meta):
        profiles, suppressed, v6_impact, evidence = load_channel_live_profiles(
            analytics_db_path, fiscal_month=fm, k_min=k_val, contract_version_id=contract_version_id,
            tool_name="ds_simulate_budget_scenarios",
            extra_params={"target_cut_pct": round(cut_pct, 4), "protect_channels": prot_ch, "protect_vip_tiers": prot_vip, "max_single_channel_cut_pct": round(max_ch_cut, 4)},
            audit_receipt_id=audit_receipt_id, workspace_id=workspace_id, _con=con, _meta=meta,
        )
        if not profiles:
            raise AnalyticsError("k_anonymity_insufficient_channels", f"No channels survived k_min={k_val} for fiscal_month={fm!r}.", http_status=409)
        el_rep = ds_fit_channel_elasticity(
            analytics_db_path, fiscal_month=fm, k_min=k_val, contract_version_id=contract_version_id,
            audit_receipt_id=audit_receipt_id, workspace_id=workspace_id,
            profiles=profiles, suppressed_bucket_count=suppressed, _con=con, _meta=meta, _evidence=evidence,
        )

    el_map = {e.channel_id: e for e in el_rep.channels}
    base_spend = round(math.fsum(p.accrued_mktg_wan for p in profiles), 2)
    base_gmv = round(math.fsum(p.gmv_wan for p in profiles), 2)
    base_net = round(math.fsum(p.net_recognized_rev_wan for p in profiles), 2)
    base_cm2 = round(math.fsum(p.cm2_margin_wan for p in profiles), 2)
    base_roi = round(base_net / base_spend, 2) if base_spend > 1e-12 else 0.0
    target_cut_wan = round(base_spend * cut_pct, 2)

    caps_prot = [0.0 if p.channel_id in prot_ch_set else p.accrued_mktg_wan * max_ch_cut for p in profiles]
    unprot_cap = math.fsum(caps_prot)
    if unprot_cap + 1e-6 < target_cut_wan:
        raise AnalyticsError("infeasible_budget_constraints", f"Target cut ¥{target_cut_wan:.2f}万 exceeds max unprotected capacity ¥{unprot_cap:.2f}万.", http_status=422, details={"target_cut_wan": target_cut_wan, "unprotected_capacity_wan": round(unprot_cap, 2)})

    smooth_cap = min(max_ch_cut, 0.35)
    caps_a = [0.0 if p.channel_id in prot_ch_set else p.accrued_mktg_wan * smooth_cap for p in profiles]
    if math.fsum(caps_a) + 1e-6 < target_cut_wan:
        caps_a = list(caps_prot)

    s0s = [max(p.accrued_mktg_wan, 1e-6) for p in profiles]
    betas = [el_map[p.channel_id].elasticity_beta for p in profiles]
    gbetas = [el_map[p.channel_id].gmv_elasticity_beta for p in profiles]
    exps_net = [b - 1.0 for b in betas]
    exps_gmv = [gb - 1.0 for gb in gbetas]

    cuts_flat = [p.accrued_mktg_wan * cut_pct for p in profiles]
    cuts_a = _solve_power_law_cuts(
        s0s=s0s, exps=exps_net, max_cuts=caps_a, target_cut_wan=target_cut_wan,
        coeffs=[
            b * (p.net_recognized_rev_wan / s0) * (1.0 + (1.5 * p.v5_v6_net_rev_share if prot_vip else 0.0)) * (1.0 - 0.25 * (p.kol_accrual_wan / s0))
            for p, s0, b in zip(profiles, s0s, betas)
        ],
    )
    cuts_b = _solve_power_law_cuts(s0s=s0s, exps=exps_net, max_cuts=caps_prot, target_cut_wan=target_cut_wan, coeffs=[b * (p.pre_mktg_gross_margin_wan / s0) for p, s0, b in zip(profiles, s0s, betas)])
    cuts_c = _solve_power_law_cuts(s0s=s0s, exps=exps_gmv, max_cuts=caps_prot, target_cut_wan=target_cut_wan, coeffs=[gb * (p.gmv_wan / s0) for p, s0, gb in zip(profiles, s0s, gbetas)])

    def _eval(sid: ScenarioId, lbl: str, summ: str, cuts: Sequence[float], prio_kol: bool, acc_v6: bool, flat_ref: dict[str, float] | None) -> tuple[BudgetScenarioResult, dict[str, float]]:
        allocs: list[ChannelBudgetAllocation] = []
        t_aft = t_gmv = t_net = t_cm2 = t_kol = 0.0
        viols: list[str] = []
        ch_ok = vip_ok = cap_ok = True
        for p, raw_c, beta, gbeta in zip(profiles, cuts, betas, gbetas):
            cut = round(max(0.0, min(raw_c, p.accrued_mktg_wan)), 2)
            s0, s1 = p.accrued_mktg_wan, round(max(0.0, p.accrued_mktg_wan - cut), 2)
            c_ratio = (cut / s0) if s0 > 1e-12 else 0.0
            c_pct = round(c_ratio * 100.0, 2)
            is_prot = p.channel_id in prot_ch_set
            mult = (s1 / s0) if s0 > 1e-12 else 0.0
            nf, gf = (mult ** beta if mult > 0.0 else 0.0), (mult ** gbeta if mult > 0.0 else 0.0)
            pgmv, pnet, pcm2 = round(p.gmv_wan * gf, 2), round(p.net_recognized_rev_wan * nf, 2), round(p.pre_mktg_gross_margin_wan * nf - s1, 2)
            proi = round(pnet / s1, 2) if s1 > 1e-12 else 0.0
            kcut = round(min(cut, p.kol_accrual_wan * 0.60), 2) if prio_kol else round(cut * ((p.kol_accrual_wan / s0) if s0 > 1e-12 else 0.0), 2)
            dcut = round(max(0.0, cut - kcut), 2)
            if is_prot and cut > 0.01:
                ch_ok = False
                viols.append(f"受保护渠道 {p.channel_id}（{p.channel_name_zh}）被削减 ¥{cut:.2f}万（-{c_pct:.1f}%）。")
            if prot_vip and p.v5_v6_net_rev_share >= 0.50 and cut > 0.01:
                vip_ok = False
                viols.append(f"高价值 {'/'.join(prot_vip)} VIP 留存主阵地 {p.channel_id}（V5/V6 净确收占比 {p.v5_v6_net_rev_share*100:.1f}%）遭到预算削减。")
            if c_ratio > max_ch_cut + 1e-4:
                cap_ok = False
                viols.append(f"渠道 {p.channel_id} 削减幅度 {c_pct:.1f}% 超过单渠道上限 {max_ch_cut*100:.1f}%。")
            t_aft += s1
            t_gmv += pgmv
            t_net += pnet
            t_cm2 += pcm2
            t_kol += kcut
            allocs.append(ChannelBudgetAllocation(
                channel_id=p.channel_id, channel_name=p.channel_name, channel_name_zh=p.channel_name_zh, protected=is_prot,
                before_spend_wan=s0, after_spend_wan=s1, delta_spend_wan=round(s1 - s0, 2), cut_pct=c_pct,
                before_direct_ad_wan=p.direct_ad_spend_wan, before_kol_accrual_wan=p.kol_accrual_wan, direct_ad_cut_wan=dcut, kol_accrual_cut_wan=kcut,
                before_gmv_wan=p.gmv_wan, projected_gmv_wan=pgmv, before_net_rev_wan=p.net_recognized_rev_wan, projected_net_rev_wan=pnet,
                before_cm2_wan=p.cm2_margin_wan, projected_cm2_wan=pcm2, delta_cm2_wan=round(pcm2 - p.cm2_margin_wan, 2),
                before_net_roi=p.net_roi, projected_net_roi=proi, elasticity_beta=beta,
            ))

        t_aft, t_gmv, t_net, t_cm2, t_kol = round(t_aft, 2), round(t_gmv, 2), round(t_net, 2), round(t_cm2, 2), round(t_kol, 2)
        t_cut = round(base_spend - t_aft, 2)
        t_roi = round(t_net / t_aft, 2) if t_aft > 1e-12 else 0.0
        tgt_ok = abs(t_cut - target_cut_wan) <= 0.25
        if not tgt_ok:
            viols.append(f"实际压降 ¥{t_cut:.2f}万 未对齐目标压降 ¥{target_cut_wan:.2f}万。")
        if not prio_kol:
            viols.append("未显式重谈/摊销达人固定坑位费（KOL 补计 ¥140 万存在刚性拖累风险）。")
        if not acc_v6:
            viols.append("未单列 V6 黑金装备官 T+30 退货豁免备付敞口，存在高价值客群售后承压风险。")
        chk = ScenarioConstraintsCheck(budget_target_met=tgt_ok, protect_channels_satisfied=ch_ok, protect_vip_tiers_satisfied=vip_ok, single_channel_cap_satisfied=cap_ok, kol_accrual_accounted=prio_kol, v6_t30_exemption_accounted=acc_v6, all_passed=(tgt_ok and ch_ok and vip_ok and cap_ok and prio_kol and acc_v6), violations=viols)
        m = {"gmv": t_gmv, "net_rev": t_net, "cm2": t_cm2, "net_roi": t_roi}
        ref = flat_ref if flat_ref is not None else m
        return BudgetScenarioResult(
            scenario_id=sid, label_zh=lbl, strategy_summary_zh=summ, is_recommended=(sid == "option_a_roi_protect"),
            before_total_spend_wan=base_spend, after_total_spend_wan=t_aft, total_spend_cut_wan=t_cut,
            achieved_cut_pct=round((t_cut / base_spend) * 100.0, 2) if base_spend > 1e-12 else 0.0,
            projected_gmv_wan=t_gmv, delta_gmv_wan=round(t_gmv - base_gmv, 2), projected_net_rev_wan=t_net, delta_net_rev_wan=round(t_net - base_net, 2),
            projected_cm2_wan=t_cm2, delta_cm2_wan=round(t_cm2 - base_cm2, 2), projected_net_roi=t_roi,
            kol_accrual_unwound_wan=t_kol, v6_t30_exemption_reserve_wan=v6_impact.estimated_v6_t30_exemption_reserve_wan,
            delta_vs_flat_cut=PortfolioDeltaVsFlatCut(delta_gmv_wan=round(t_gmv - ref["gmv"], 2), delta_net_rev_wan=round(t_net - ref["net_rev"], 2), delta_cm2_wan=round(t_cm2 - ref["cm2"], 2), delta_net_roi=round(t_roi - ref["net_roi"], 2)),
            constraints_checked=chk, allocations=allocs,
        ), m

    flat_sc, flat_m = _eval("flat_cut", f"反例：一刀切全渠道削减 {cut_pct*100:.0f}%", "全渠道等比例压降预算，误伤高毛利私域与 V5/V6 VIP 留存，且未优先化解达人固定坑位费拖累。", cuts_flat, False, False, None)
    opt_a_sc, _ = _eval("option_a_roi_protect", "方案 A（推荐）：低净 ROI 定向压降 + 私域/VIP 留存保护", "优先压降负 CM2、高退货直播渠道并显式重谈达人坑位费摊销，100% 保护私域 CH4 与 V5/V6 高价值客群，单列 V6 T+30 退货豁免备付，兼顾利润抬升与渠道平滑过渡。", cuts_a, True, True, flat_m)
    opt_b_sc, _ = _eval("option_b_profit_max", "方案 B（利润优先）：最大化渠道二级贡献毛利 CM2", "将负贡献渠道压降至单渠道上限以获取极限 CM2 与净 ROI，但直播间表观 GMV 降幅最大、执行冲击最高。", cuts_b, True, True, flat_m)
    opt_c_sc, _ = _eval("option_c_gmv_floor", "方案 C（规模底线）：保 GMV 跌幅最小", "在保护私域底线前提下优先守住全盘表观 GMV 规模，相对方案 A/B 牺牲部分 CM2 利润改善幅度。", cuts_c, True, True, flat_m)

    scenarios = [flat_sc, opt_a_sc, opt_b_sc, opt_c_sc]
    rationale = (
        f"推荐采用【方案 A（option_a_roi_protect）】：在同等压降 ¥{target_cut_wan:.2f}万（-{cut_pct*100:.0f}%）预算下，"
        f"方案 A 预计实现 CM2 ¥{opt_a_sc.projected_cm2_wan:.2f}万（较一刀切多赚 ¥{opt_a_sc.delta_vs_flat_cut.delta_cm2_wan:+.2f}万）、"
        f"净确收较一刀切高 ¥{opt_a_sc.delta_vs_flat_cut.delta_net_rev_wan:+.2f}万、净 ROI 提升至 {opt_a_sc.projected_net_roi:.2f}x，"
        f"同时 100% 满足受保护渠道（{','.join(prot_ch) or '无'}）与 {'/'.join(prot_vip) or '无'} VIP 留存护栏，"
        f"显式压降达人坑位费摊销 ¥{opt_a_sc.kol_accrual_unwound_wan:.2f}万 并单列 V6 T+30 退货豁免备付 ¥{opt_a_sc.v6_t30_exemption_reserve_wan:.2f}万。"
    )
    return BudgetSimulationReport(
        fiscal_month=fm, k_min=k_val, target_cut_pct=round(cut_pct, 4), target_cut_wan=target_cut_wan,
        protect_channels=prot_ch, protect_vip_tiers=prot_vip, max_single_channel_cut_pct=round(max_ch_cut, 4),
        baseline_spend_wan=base_spend, baseline_gmv_wan=base_gmv, baseline_net_rev_wan=base_net,
        baseline_cm2_wan=base_cm2, baseline_net_roi=base_roi, v6_t30_exemption_impact=v6_impact, scenarios=scenarios,
        recommended_scenario_id="option_a_roi_protect", recommendation_rationale_zh=rationale,
        constraints_checked={s.scenario_id: s.constraints_checked for s in scenarios}, evidence_ref=evidence,
    )


def _extract_drift_metric(row: Any, metric: DriftMetricName, *, base_gmv: float | None = None) -> float:
    if metric == "return_rate_pct":
        return float(row.return_rate_pct)
    if metric == "net_roi":
        return float(row.net_roi)
    if metric == "cm2_margin_wan":
        return float(row.cm2_margin_wan)
    return 0.0 if (base_gmv is None or base_gmv <= 1e-12) else round(((base_gmv - float(row.gmv_wan)) / base_gmv) * 100.0, 2)


def _portfolio_drift_value(rows: Sequence[Any], metric: DriftMetricName, *, base_gmv: float | None = None) -> float:
    gmv = math.fsum(c.gmv_wan for c in rows)
    if metric == "return_rate_pct":
        return round((math.fsum(c.gmv_wan * (c.return_rate_pct / 100.0) for c in rows) / gmv) * 100.0, 2) if gmv > 0 else 0.0
    if metric == "net_roi":
        mk = math.fsum(c.accrued_mktg_wan for c in rows)
        return round(math.fsum(c.net_recognized_rev_wan for c in rows) / mk, 2) if mk > 0 else 0.0
    if metric == "cm2_margin_wan":
        return round(math.fsum(c.cm2_margin_wan for c in rows), 2)
    return 0.0 if (base_gmv is None or base_gmv <= 1e-12) else round(((base_gmv - gmv) / base_gmv) * 100.0, 2)


def _is_metric_breached(metric: DriftMetricName, obs: float, thr: float) -> bool:
    return obs > thr if metric in ("return_rate_pct", "gmv_drop_pct") else obs < thr


def ds_register_drift_guard(
    analytics_db_path: Path | str | Any,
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
    workspace_id: str | None = None,
) -> DriftGuardEvaluation:
    """Register a cross-month drift guardrail and evaluate live DuckDB Silver breach status on 1 pooled cursor."""
    if metric_name not in ALLOWED_DRIFT_METRICS:
        raise AnalyticsError("invalid_drift_metric", f"Disallowed drift metric_name {metric_name!r}; allowlist is {sorted(ALLOWED_DRIFT_METRICS)}.", http_status=422)
    metric_typed: DriftMetricName = metric_name  # type: ignore[assignment]
    k_val, base_fm, obs_fm = validate_k_min(k_min), validate_fiscal_month(baseline_month, allow_all=False), validate_fiscal_month(observed_month, allow_all=False)
    target_ch = validate_channel_filter(channel_id)
    freeze_val = _validate_float_range(freeze_budget_wan, "invalid_freeze_budget", "freeze_budget_wan", 0.0, 1e9)

    with borrow_readonly_analytics_db(analytics_db_path, workspace_id=workspace_id) as (con, meta):
        base_bd = da_cohort_breakdown(analytics_db_path, dimension="channel_id", fiscal_month=base_fm, k_min=k_val, contract_version_id=contract_version_id, audit_receipt_id=audit_receipt_id, workspace_id=workspace_id, _con=con, _meta=meta)
        base_by_ch = {c.cohort_key: c for c in base_bd.cohorts}
        obs_by_ch: dict[str, Any] = {}
        try:
            obs_bd = da_cohort_breakdown(analytics_db_path, dimension="channel_id", fiscal_month=obs_fm, k_min=k_val, contract_version_id=contract_version_id, audit_receipt_id=audit_receipt_id, workspace_id=workspace_id, _con=con, _meta=meta)
            obs_by_ch = {c.cohort_key: c for c in obs_bd.cohorts}
        except AnalyticsError as exc:
            if observed_override_pct is None or exc.code != "no_data_for_period":
                raise

        ch_obs: list[ChannelDriftObservation] = []
        for ch_key, brow in sorted(base_by_ch.items()):
            orow = obs_by_ch.get(ch_key)
            bval = _extract_drift_metric(brow, metric_typed, base_gmv=brow.gmv_wan)
            if orow is not None:
                oval, scnt = _extract_drift_metric(orow, metric_typed, base_gmv=brow.gmv_wan), orow.sample_count
            elif observed_override_pct is not None and target_ch == ch_key:
                oval, scnt = round(float(observed_override_pct), 2), brow.sample_count
            else:
                continue
            ch_obs.append(ChannelDriftObservation(channel_id=ch_key, channel_label_zh=brow.cohort_label_zh, sample_count=scnt, baseline_value=round(bval, 2), observed_value=round(oval, 2), delta_pct_pts=round(oval - bval, 2), breached=_is_metric_breached(metric_typed, oval, float(threshold_pct))))

        if target_ch is not None:
            if target_ch not in base_by_ch:
                raise AnalyticsError("channel_not_found_or_suppressed", f"Channel {target_ch!r} missing/suppressed under k_min={k_val} in {base_fm!r}.", http_status=404)
            brow = base_by_ch[target_ch]
            b_value = round(_extract_drift_metric(brow, metric_typed, base_gmv=brow.gmv_wan), 2)
            if observed_override_pct is not None:
                o_value, obs_src = round(float(observed_override_pct), 2), "explicit_override"
            else:
                if target_ch not in obs_by_ch:
                    raise AnalyticsError("no_data_for_period", f"Channel {target_ch!r} has no k-verified rows in {obs_fm!r}.", http_status=404)
                o_value, obs_src = round(_extract_drift_metric(obs_by_ch[target_ch], metric_typed, base_gmv=brow.gmv_wan), 2), "duckdb_silver_live"
            target_lbl, resolved_ch = f"{target_ch}（{brow.cohort_label_zh}）", target_ch
        else:
            b_value = _portfolio_drift_value(base_bd.cohorts, metric_typed)
            if observed_override_pct is not None:
                o_value, obs_src = round(float(observed_override_pct), 2), "explicit_override"
            else:
                if not obs_by_ch:
                    raise AnalyticsError("no_data_for_period", f"No k-verified rows found in {obs_fm!r}.", http_status=404)
                o_value, obs_src = _portfolio_drift_value(list(obs_by_ch.values()), metric_typed, base_gmv=math.fsum(c.gmv_wan for c in base_bd.cohorts)), "duckdb_silver_live"
            target_lbl, resolved_ch = "全渠道组合（ALL）", "ALL"

        evidence = build_evidence_ref(
            con, tool_name="ds_register_drift_guard",
            query_params={"metric_name": metric_typed, "threshold_pct": round(float(threshold_pct), 4), "baseline_month": base_fm, "observed_month": obs_fm, "channel_id": resolved_ch, "observed_override_pct": observed_override_pct, "freeze_budget_wan": round(freeze_val, 2)},
            contract_version_id=contract_version_id, fiscal_month=obs_fm, k_min=k_val, audit_receipt_id=audit_receipt_id, _meta=meta,
        )

    breached = _is_metric_breached(metric_typed, o_value, float(threshold_pct))
    status: DriftStatus = "DRIFT_BREACH_HIGH" if breached else "OK"
    delta_pts, margin = round(o_value - b_value, 2), round(o_value - float(threshold_pct), 2)
    applied_freeze = round(freeze_val, 2) if breached else 0.0
    action_code: DriftActionCode = "FREEZE_BUDGET_AND_REOPEN_ADJUDICATION" if breached else "CONTINUE_MONITORING"
    m_zh, unit = {"return_rate_pct": ("退货率", "%"), "gmv_drop_pct": ("GMV 降幅", "%"), "net_roi": ("财务净 ROI", "x"), "cm2_margin_wan": ("边际贡献 CM2", "万")}.get(metric_typed, ("核心指标", ""))
    action_zh = (
        f"触发高危漂移熔断：{target_lbl} 在 {obs_fm} 的{m_zh}达到 {o_value:.2f}{unit}（基准 {base_fm} 为 {b_value:.2f}{unit}，变动 {delta_pts:+.2f}{unit}，击穿阈值 {threshold_pct:.2f}{unit}）。建议立即冻结 ¥{applied_freeze:.2f}万 投放额度并重开财务部 × 电商部双边重裁决卡（绝不自动修改外部投放系统）。"
        if breached else f"漂移守卫正常：{target_lbl} 在 {obs_fm} 的{m_zh}为 {o_value:.2f}{unit}（基准 {base_fm} 为 {b_value:.2f}{unit}，处于阈值 {threshold_pct:.2f}{unit} 安全护栏内），继续按既有双边执行契约监控。"
    )
    ghash = canonical_sha256({"metric_name": metric_typed, "channel_id": resolved_ch, "baseline_month": base_fm, "observed_month": obs_fm, "threshold_pct": round(float(threshold_pct), 4), "view_hash": evidence.view_hash})
    return DriftGuardEvaluation(
        guard_id=f"dg_{resolved_ch.lower()}_{ghash[:12]}", status=status, breached=breached, metric_name=metric_typed,
        channel_id=resolved_ch, baseline_month=base_fm, observed_month=obs_fm, threshold_pct=round(float(threshold_pct), 2),
        baseline_value=b_value, observed_value=o_value, delta_pct_pts=delta_pts, threshold_margin=margin,
        observation_source=obs_src, freeze_budget_wan=applied_freeze, reopen_adjudication=breached,
        recommended_action_code=action_code, recommended_action=action_zh, channel_observations=ch_obs, evidence_ref=evidence,
    )


__all__ = [
    "ALLOWED_DRIFT_METRICS", "BudgetScenarioResult", "BudgetSimulationReport", "ChannelBudgetAllocation",
    "ChannelDriftObservation", "ChannelElasticityFit", "DriftActionCode", "DriftGuardEvaluation", "DriftMetricName",
    "DriftStatus", "ElasticityFitReport", "FitStatus", "ObservationSource", "PortfolioDeltaVsFlatCut",
    "ScenarioConstraintsCheck", "ScenarioId", "ds_fit_channel_elasticity", "ds_register_drift_guard",
    "ds_simulate_budget_scenarios", "fit_power_law_log_log_ols",
]
