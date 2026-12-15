import { useState } from "react";

import {
  formatBuLabel,
  formatCurrencyWan,
  formatInt,
  formatSignedCurrencyWan,
  formatWan,
  shortHash,
  type BuId,
  type CleansingPlanRecord,
  type DeMissionRecord,
  type DualBuAdjudicationRecord,
  type ExecutionMode,
  type ModelSettingsResponse,
  type OperatingBuId,
  type PhysicalAnomalyReport,
  type SemanticContractVersion,
  type SurfaceNotice,
  type Workspace,
} from "../api/client";
import { formatContractBadgeVersion } from "./SourcesRail";

export type CanvasModuleTab = "de" | "da" | "ds";

export interface DecisionCanvasProps {
  workspace: Workspace | null;
  actorBu: BuId;
  activeModule: CanvasModuleTab;
  onSelectModule: (tab: CanvasModuleTab) => void;
  cleansingBu: OperatingBuId;
  onSelectCleansingBu: (bu: OperatingBuId) => void;
  anomalyReports: Partial<Record<OperatingBuId, PhysicalAnomalyReport>>;
  cleansingPlans: CleansingPlanRecord[];
  activeMission: DeMissionRecord | null;
  contracts: SemanticContractVersion[];
  modelSettings: ModelSettingsResponse | null;
  selectedExecutionMode: ExecutionMode;
  onSelectExecutionMode: (mode: ExecutionMode) => void;
  surfaceNotice: SurfaceNotice | null;
  onDismissNotice: () => void;
  onRefreshWorkspace: () => Promise<void> | void;
  onSeedWorkspace: () => Promise<void> | void;
  onInspectCleansing: (buId: OperatingBuId) => Promise<void> | void;
  onProposeCleansing: (buId: OperatingBuId) => Promise<void> | void;
  onCompileCleansing: (plan: CleansingPlanRecord) => Promise<void> | void;
  onRunDeAlignment: (mode: ExecutionMode) => Promise<void> | void;
  onSignAdjudication: (params: {
    ticket: DualBuAdjudicationRecord;
    actorBu: OperatingBuId;
    decision: "approve" | "reject";
    note: string;
  }) => Promise<void> | void;
  busyAction: string | null;
}

export function getMissionStateAttr(status: DeMissionRecord["status"]): string {
  switch (status) {
    case "completed":
      return "pass";
    case "waiting_for_human":
      return "pending";
    case "running":
    case "created":
      return "loading";
    case "partial":
      return "partial";
    case "blocked":
      return "blocked";
    case "failed":
      return "failed";
    case "cancelled":
      return "cancelled";
  }
}

export function getLatestPlanForBu(
  plans: CleansingPlanRecord[],
  buId: OperatingBuId,
): CleansingPlanRecord | null {
  const matching = plans.filter((p) => p.bu_id === buId);
  if (matching.length === 0) return null;
  return [...matching].sort((a, b) => b.version - a.version)[0] ?? null;
}

export function DecisionCanvas({
  workspace,
  actorBu,
  activeModule,
  onSelectModule,
  cleansingBu,
  onSelectCleansingBu,
  anomalyReports,
  cleansingPlans,
  activeMission,
  contracts,
  modelSettings,
  selectedExecutionMode,
  onSelectExecutionMode,
  surfaceNotice,
  onDismissNotice,
  onRefreshWorkspace,
  onSeedWorkspace,
  onInspectCleansing,
  onProposeCleansing,
  onCompileCleansing,
  onRunDeAlignment,
  onSignAdjudication,
  busyAction,
}: DecisionCanvasProps) {
  const [notesByCard, setNotesByCard] = useState<Record<string, string>>({});

  const buUnits = workspace?.business_units ?? [];
  const ecomUnit = buUnits.find((b) => b.bu_id === "ecom_bu");
  const finUnit = buUnits.find((b) => b.bu_id === "fin_bu");
  const ecomCompiled = Boolean(ecomUnit?.silver_compiled);
  const finCompiled = Boolean(finUnit?.silver_compiled);
  const bothSilverCompiled = ecomCompiled && finCompiled;
  const partialSilverCompiled = (ecomCompiled || finCompiled) && !bothSilverCompiled;

  const activeAnomalyReport = anomalyReports[cleansingBu] ?? null;
  const latestPlanForBu = getLatestPlanForBu(cleansingPlans, cleansingBu);
  const report = activeMission?.conflict_report ?? null;
  const adjudications = activeMission?.adjudications ?? [];

  const stage1Status: "done" | "active" | "blocked" = !workspace?.seeded
    ? "blocked"
    : bothSilverCompiled
      ? "done"
      : "active";

  const stage2Status: "done" | "active" | "blocked" = !bothSilverCompiled
    ? "blocked"
    : report
      ? "done"
      : "active";

  const stage3Status: "done" | "active" | "blocked" =
    activeMission?.status === "completed"
      ? "done"
      : activeMission && adjudications.length > 0
        ? "active"
        : "blocked";

  const dshLiveBlocked =
    selectedExecutionMode === "dsh_live" && !(modelSettings?.dsh_live_ready ?? false);

  function renderNotImplementedTab(milestone: "Demo v0.2" | "Demo v0.3", title: string, summary: string) {
    return (
      <section className="cantir-section" aria-label={title}>
        <div className="cantir-state-banner" data-state="not-implemented" role="status">
          <div className="cantir-state-banner__content">
            <div className="cantir-row">
              <span className="cantir-state-badge" data-state="not-implemented">
                NOT-IMPLEMENTED
              </span>
              <span className="cantir-state-banner__title">
                {milestone} · {title}
              </span>
            </div>
            <p className="cantir-state-banner__detail">{summary}</p>
            <p className="cantir-state-banner__detail">
              Cantir never fabricates unimplemented capabilities. Complete Demo v0.1 Cross-BU DE
              Semantic Alignment first; {milestone} will layer directly on the sealed{" "}
              <code className="cantir-mono">SemanticContractVersion v1.0</code>.
            </p>
          </div>
          <button
            type="button"
            className="cantir-btn cantir-btn--secondary cantir-btn--sm"
            onClick={() => onSelectModule("de")}
          >
            Return to Demo v0.1 DE Bridge
          </button>
        </div>
      </section>
    );
  }

  function renderSignOffCard(
    ticket: DualBuAdjudicationRecord,
    targetBu: OperatingBuId,
  ) {
    const existingReceipt = ticket.receipts?.find((r) => r.actor_bu === targetBu) ?? null;
    const isSignedApprove = existingReceipt?.decision === "approve";
    const isSignedReject = existingReceipt?.decision === "reject";
    const cardKey = `${ticket.ticket_id}:${targetBu}`;
    const noteValue = notesByCard[cardKey] ?? "";
    const buVariantClass =
      targetBu === "fin_bu"
        ? "cantir-signoff-card--finance"
        : "cantir-signoff-card--ecommerce";
    const stateClass = isSignedApprove
      ? "cantir-signoff-card--signed"
      : isSignedReject
        ? "cantir-signoff-card--rejected"
        : ticket.status === "superseded"
          ? "cantir-signoff-card--stale"
          : "";
    const isActorMatch = actorBu === targetBu;
    const signingThis = busyAction === `sign:${cardKey}`;

    return (
      <article
        key={cardKey}
        className={["cantir-signoff-card", buVariantClass, stateClass]
          .filter(Boolean)
          .join(" ")}
        aria-label={`${formatBuLabel(targetBu)} Sign-Off for ${ticket.contract_name}`}
      >
        <div className="cantir-signoff-header">
          <div className="cantir-signoff-bu">
            <span className="cantir-bu-badge" data-bu={targetBu}>
              {formatBuLabel(targetBu)}
            </span>
            {isActorMatch ? (
              <span className="cantir-k-badge">Active Persona</span>
            ) : null}
          </div>
          <span
            className="cantir-state-badge"
            data-state={
              isSignedApprove ? "pass" : isSignedReject ? "failed" : "pending"
            }
          >
            {isSignedApprove ? "SIGNED · APPROVE" : isSignedReject ? "REJECTED" : "PENDING"}
          </span>
        </div>

        <div className="cantir-signoff-body">
          <div className="cantir-row-wrap">
            <span className="cantir-ro-badge" title="Single-host local demo simulation, never enterprise SSO">
              {ticket.actor_mode}
            </span>
            <span className="cantir-k-badge">v{ticket.version}</span>
          </div>

          <div
            className={[
              "cantir-hash-chip",
              isSignedApprove ? "cantir-hash-chip--verified" : "",
            ]
              .filter(Boolean)
              .join(" ")}
            title={ticket.payload_sha256}
          >
            <span className="cantir-hash-chip__label">PAYLOAD SHA-256</span>
            <span className="cantir-hash-chip__digest">
              {shortHash(ticket.payload_sha256, 20)}
            </span>
          </div>

          {existingReceipt ? (
            <div className="cantir-kv-grid">
              <span className="cantir-kv-key">Receipt HMAC</span>
              <span className="cantir-kv-val" title={existingReceipt.receipt_hmac_sha256}>
                {shortHash(existingReceipt.receipt_hmac_sha256, 20)}
              </span>
              <span className="cantir-kv-key">Signed Version</span>
              <span className="cantir-kv-val">v{existingReceipt.signed_version}</span>
              <span className="cantir-kv-key">Actor Mode</span>
              <span className="cantir-kv-val">{existingReceipt.actor_mode}</span>
              {existingReceipt.note ? (
                <>
                  <span className="cantir-kv-key">Note</span>
                  <span className="cantir-kv-val">{existingReceipt.note}</span>
                </>
              ) : null}
            </div>
          ) : (
            <div className="cantir-field">
              <label
                className="cantir-field-label"
                htmlFor={`cantir-sign-note-${cardKey}`}
              >
                {formatBuLabel(targetBu)} Sign-Off Note (optional)
              </label>
              <input
                id={`cantir-sign-note-${cardKey}`}
                type="text"
                className="cantir-input"
                placeholder={`Confirm canonical definition for ${formatBuLabel(targetBu)}…`}
                value={noteValue}
                disabled={Boolean(busyAction) || ticket.status === "rejected" || ticket.status === "superseded"}
                onChange={(e) =>
                  setNotesByCard((prev) => ({ ...prev, [cardKey]: e.target.value }))
                }
              />
            </div>
          )}
        </div>

        <div className="cantir-signoff-actions">
          {existingReceipt ? (
            <span className="cantir-field-hint">
              Cryptographic receipt sealed at {existingReceipt.signed_at}
            </span>
          ) : (
            <>
              <button
                type="button"
                className="cantir-btn cantir-btn--emerald cantir-btn--sm"
                disabled={
                  Boolean(busyAction) ||
                  ticket.status === "rejected" ||
                  ticket.status === "superseded"
                }
                onClick={() =>
                  void onSignAdjudication({
                    ticket,
                    actorBu: targetBu,
                    decision: "approve",
                    note: noteValue.trim(),
                  })
                }
              >
                {signingThis
                  ? "Signing…"
                  : `Sign & Approve as ${formatBuLabel(targetBu)}`}
              </button>
              <button
                type="button"
                className="cantir-btn cantir-btn--danger cantir-btn--sm"
                disabled={
                  Boolean(busyAction) ||
                  ticket.status === "rejected" ||
                  ticket.status === "superseded"
                }
                onClick={() =>
                  void onSignAdjudication({
                    ticket,
                    actorBu: targetBu,
                    decision: "reject",
                    note: noteValue.trim() || "Rejected by BU reviewer.",
                  })
                }
              >
                Reject
              </button>
            </>
          )}
        </div>
      </article>
    );
  }

  return (
    <main className="cantir-canvas" aria-label="Cross-BU Decision Canvas">
      {/* Canvas Header with Module Tabs */}
      <div className="cantir-pane-header">
        <div className="cantir-tabs" role="tablist" aria-label="Cantir Milestones">
          <button
            type="button"
            role="tab"
            aria-selected={activeModule === "de"}
            className={["cantir-tab", activeModule === "de" ? "cantir-tab--active" : ""]
              .filter(Boolean)
              .join(" ")}
            onClick={() => onSelectModule("de")}
          >
            Demo v0.1 · DE Semantic Bridge
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeModule === "da"}
            className={["cantir-tab", activeModule === "da" ? "cantir-tab--active" : ""]
              .filter(Boolean)
              .join(" ")}
            onClick={() => onSelectModule("da")}
          >
            Demo v0.2 · DA Attribution
            <span className="cantir-state-badge" data-state="not-implemented">
              not-implemented
            </span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeModule === "ds"}
            className={["cantir-tab", activeModule === "ds" ? "cantir-tab--active" : ""]
              .filter(Boolean)
              .join(" ")}
            onClick={() => onSelectModule("ds")}
          >
            Demo v0.3 · DS What-If
            <span className="cantir-state-badge" data-state="not-implemented">
              not-implemented
            </span>
          </button>
        </div>

        <button
          type="button"
          className="cantir-btn cantir-btn--ghost cantir-btn--xs"
          onClick={() => void onRefreshWorkspace()}
          disabled={!workspace || Boolean(busyAction)}
        >
          ↻ Refresh
        </button>
      </div>

      <div className="cantir-pane-body">
        <div className="cantir-canvas-inner">
          {/* Explicit Accessible Surface Notice Banner (conflict/blocked/stale/failed/etc.) */}
          {surfaceNotice ? (
            <div
              className="cantir-state-banner"
              data-state={surfaceNotice.state}
              role={
                surfaceNotice.state === "failed" ||
                surfaceNotice.state === "conflict" ||
                surfaceNotice.state === "blocked"
                  ? "alert"
                  : "status"
              }
            >
              <div className="cantir-state-banner__content">
                <div className="cantir-row-wrap">
                  <span className="cantir-state-badge" data-state={surfaceNotice.state}>
                    {surfaceNotice.state.toUpperCase()}
                  </span>
                  <span className="cantir-state-banner__title">{surfaceNotice.title}</span>
                  {surfaceNotice.httpStatus ? (
                    <span className="cantir-http-code">HTTP {surfaceNotice.httpStatus}</span>
                  ) : null}
                  {surfaceNotice.code ? (
                    <span className="cantir-k-badge">{surfaceNotice.code}</span>
                  ) : null}
                </div>
                <span className="cantir-state-banner__detail">{surfaceNotice.detail}</span>
                {surfaceNotice.requestId ? (
                  <span className="cantir-field-hint cantir-mono">
                    request_id={surfaceNotice.requestId}
                  </span>
                ) : null}
              </div>
              <div className="cantir-row">
                {surfaceNotice.state === "stale" || surfaceNotice.state === "conflict" ? (
                  <button
                    type="button"
                    className="cantir-btn cantir-btn--secondary cantir-btn--xs"
                    onClick={() => void onRefreshWorkspace()}
                  >
                    Reload Latest
                  </button>
                ) : null}
                <button
                  type="button"
                  className="cantir-btn cantir-btn--ghost cantir-btn--xs"
                  onClick={onDismissNotice}
                  aria-label="Dismiss notice"
                >
                  Dismiss
                </button>
              </div>
            </div>
          ) : null}

          {/* Handle upcoming v0.2 / v0.3 not-implemented tabs explicitly */}
          {activeModule === "da" ? (
            renderNotImplementedTab(
              "Demo v0.2",
              "DA Diagnostic Attribution & Drift Root-Cause",
              "Cross-BU DA causal attribution (explaining the 2026-11 CH1 49.5% return-rate spike and negative-CM2 channel drag using bounded elevation grants) is scheduled for Demo v0.2.",
            )
          ) : activeModule === "ds" ? (
            renderNotImplementedTab(
              "Demo v0.3",
              "DS Constrained Budget & What-If Simulation",
              "Constrained cross-BU budget reallocation and CM2 What-If optimization under Finance EBITDA guardrails is scheduled for Demo v0.3.",
            )
          ) : (
            <>
              {/* 3-Stage Progress Bar */}
              <nav className="cantir-stage-bar" aria-label="Demo v0.1 Federated Stages">
                <div className={`cantir-stage-step cantir-stage-step--${stage1Status}`}>
                  <span className="cantir-stage-index">1</span>
                  <div className="cantir-stage-meta">
                    <div className="cantir-stage-name">1. Zone 1 Physical Cleansing</div>
                    <div className="cantir-stage-desc">
                      {bothSilverCompiled
                        ? "Both BU Silver views compiled RO"
                        : partialSilverCompiled
                          ? "1/2 BU Silver compiled (partial)"
                          : "Inspect → Propose → Compile RO"}
                    </div>
                  </div>
                </div>

                <div className={`cantir-stage-step cantir-stage-step--${stage2Status}`}>
                  <span className="cantir-stage-index">2</span>
                  <div className="cantir-stage-meta">
                    <div className="cantir-stage-name">2. Cross-BU DE Bridge</div>
                    <div className="cantir-stage-desc">
                      {report
                        ? `¥${formatWan(report.revenue_bridge.ecom_gmv_wan)}万 → ¥${formatWan(report.revenue_bridge.ecom_valid_sales_wan)}万 → ¥${formatWan(report.revenue_bridge.fin_net_recognized_revenue_wan)}万`
                        : "Silver-only conflict bridge"}
                    </div>
                  </div>
                </div>

                <div className={`cantir-stage-step cantir-stage-step--${stage3Status}`}>
                  <span className="cantir-stage-index">3</span>
                  <div className="cantir-stage-meta">
                    <div className="cantir-stage-name">3. Dual-BU Sign-Off</div>
                    <div className="cantir-stage-desc">
                      {activeMission?.status === "completed"
                        ? "Completed · SemanticContractVersion v1.0"
                        : activeMission?.status === "waiting_for_human"
                          ? "waiting_for_human · Dual-BU required"
                          : "Cryptographic 2/2 adjudication"}
                    </div>
                  </div>
                </div>
              </nav>

              {/* Workspace Empty / Unseeded Guard */}
              {!workspace ? (
                <div className="cantir-empty-state" data-state="empty">
                  <span className="cantir-state-badge" data-state="empty">
                    EMPTY
                  </span>
                  <h3>Select or Create a Federated Workspace</h3>
                  <p>
                    Create an isolated local workspace from the left rail to start Qinglan Outdoor
                    Demo v0.1 Cross-BU DE Semantic Alignment.
                  </p>
                </div>
              ) : !workspace.seeded ? (
                <div className="cantir-empty-state" data-state="empty">
                  <span className="cantir-state-badge" data-state="empty">
                    UNSEEDED WORKSPACE
                  </span>
                  <h3>Seed the 505,600-Row Dirty Enterprise Dataset</h3>
                  <p>
                    Workspace <strong>{workspace.name}</strong> has no Zone 0 tables yet. Generate
                    the deterministic 11-table Qinglan Outdoor dataset (
                    <code className="cantir-mono">finance-ecom-v2</code>) locally without leaving{" "}
                    <code className="cantir-mono">127.0.0.1</code>.
                  </p>
                  <button
                    type="button"
                    className="cantir-btn cantir-btn--primary"
                    disabled={Boolean(busyAction)}
                    onClick={() => void onSeedWorkspace()}
                  >
                    {busyAction === "seed"
                      ? "Seeding 505,600 Dirty Rows…"
                      : "Seed 505,600-Row Dirty Dataset (finance-ecom-v2)"}
                  </button>
                </div>
              ) : (
                <>
                  {/* ========================================================
                      STAGE 1: Zone 1 Physical Cleansing (BU-Scoped, Read-Only)
                     ======================================================== */}
                  <section className="cantir-section" aria-label="Stage 1: Zone 1 Physical Cleansing">
                    <div className="cantir-section-header">
                      <div>
                        <div className="cantir-section-kicker">Stage 1 · Zone 0 → Zone 1 Silver</div>
                        <h2 className="cantir-section-title">
                          Zone 1 Physical Data Cleansing &amp; Knowledge Alignment
                        </h2>
                      </div>
                      <div className="cantir-row-wrap">
                        <span className="cantir-ro-badge">Source DBs Strictly Read-Only</span>
                        {partialSilverCompiled ? (
                          <span className="cantir-state-badge" data-state="partial">
                            PARTIAL · 1/2 BU SILVER
                          </span>
                        ) : bothSilverCompiled ? (
                          <span className="cantir-state-badge" data-state="pass">
                            2/2 BU SILVER READY
                          </span>
                        ) : null}
                      </div>
                    </div>

                    <div className="cantir-card cantir-stack">
                      <div className="cantir-row-wrap">
                        <div className="cantir-tabs" role="tablist" aria-label="Cleansing BU Scope">
                          <button
                            type="button"
                            role="tab"
                            aria-selected={cleansingBu === "ecom_bu"}
                            className={[
                              "cantir-tab",
                              cleansingBu === "ecom_bu" ? "cantir-tab--active" : "",
                            ]
                              .filter(Boolean)
                              .join(" ")}
                            onClick={() => onSelectCleansingBu("ecom_bu")}
                          >
                            E-commerce BU (ecom_bu)
                            <span className="cantir-tab-count">
                              {ecomCompiled ? "✓" : "0"}
                            </span>
                          </button>
                          <button
                            type="button"
                            role="tab"
                            aria-selected={cleansingBu === "fin_bu"}
                            className={[
                              "cantir-tab",
                              cleansingBu === "fin_bu" ? "cantir-tab--active" : "",
                            ]
                              .filter(Boolean)
                              .join(" ")}
                            onClick={() => onSelectCleansingBu("fin_bu")}
                          >
                            Finance BU (fin_bu)
                            <span className="cantir-tab-count">
                              {finCompiled ? "✓" : "0"}
                            </span>
                          </button>
                        </div>

                        <span className="cantir-spacer" />

                        <div className="cantir-action-bar">
                          <button
                            type="button"
                            className="cantir-btn cantir-btn--secondary cantir-btn--sm"
                            disabled={Boolean(busyAction)}
                            onClick={() => void onInspectCleansing(cleansingBu)}
                          >
                            {busyAction === `inspect:${cleansingBu}`
                              ? "Inspecting Zone 0…"
                              : "Inspect Physical Anomalies"}
                          </button>
                          <button
                            type="button"
                            className="cantir-btn cantir-btn--sm"
                            disabled={Boolean(busyAction)}
                            onClick={() => void onProposeCleansing(cleansingBu)}
                          >
                            {busyAction === `propose:${cleansingBu}`
                              ? "Generating Plan…"
                              : "Propose Cleansing Plan"}
                          </button>
                          <button
                            type="button"
                            className="cantir-btn cantir-btn--emerald cantir-btn--sm"
                            disabled={
                              Boolean(busyAction) ||
                              !latestPlanForBu ||
                              latestPlanForBu.status === "compiled"
                            }
                            onClick={() => {
                              if (latestPlanForBu) void onCompileCleansing(latestPlanForBu);
                            }}
                          >
                            {busyAction === `compile:${cleansingBu}`
                              ? "Compiling Silver Views…"
                              : latestPlanForBu?.status === "compiled"
                                ? "Silver Views Compiled ✓"
                                : "Approve & Compile Silver Views"}
                          </button>
                        </div>
                      </div>

                      {/* Detected Physical Anomalies Grid */}
                      {activeAnomalyReport ? (
                        <div className="cantir-stack">
                          <div className="cantir-row-wrap">
                            <span className="cantir-pane-title">
                              Detected Physical Defects ({activeAnomalyReport.anomaly_count})
                            </span>
                            <span className="cantir-source-rows">
                              {formatInt(activeAnomalyReport.total_raw_rows_inspected)} raw rows
                              inspected
                            </span>
                            <div
                              className="cantir-hash-chip"
                              title={activeAnomalyReport.report_sha256}
                            >
                              <span className="cantir-hash-chip__label">REPORT SHA-256</span>
                              <span className="cantir-hash-chip__digest">
                                {shortHash(activeAnomalyReport.report_sha256)}
                              </span>
                            </div>
                          </div>

                          <div className="cantir-anomaly-grid">
                            {activeAnomalyReport.anomalies.map((anomaly) => (
                              <article key={anomaly.anomaly_id} className="cantir-anomaly-card">
                                <div className="cantir-row">
                                  <span className="cantir-anomaly-title cantir-truncate" title={anomaly.anomaly_class}>
                                    {anomaly.anomaly_class}
                                  </span>
                                  <span className="cantir-spacer" />
                                  <span
                                    className="cantir-state-badge"
                                    data-state={
                                      anomaly.severity === "critical"
                                        ? "failed"
                                        : anomaly.severity === "high"
                                          ? "blocked"
                                          : "partial"
                                    }
                                  >
                                    {anomaly.severity}
                                  </span>
                                </div>
                                <div className="cantir-anomaly-stats">
                                  <span className="cantir-anomaly-count">
                                    {formatInt(anomaly.affected_rows)} rows
                                  </span>
                                  <span className="cantir-anomaly-impact">
                                    {anomaly.affected_pct.toFixed(2)}% · ¥
                                    {formatWan(anomaly.estimated_wan_impact, 1)}万
                                  </span>
                                </div>
                                <p className="cantir-field-hint">{anomaly.description}</p>
                                <div className="cantir-row-wrap">
                                  <span className="cantir-k-badge">{anomaly.table_name}</span>
                                  {anomaly.quarantine_target ? (
                                    <span className="cantir-tier-pill" data-tier="ELEVATION_GATED">
                                      QUARANTINE
                                    </span>
                                  ) : null}
                                </div>
                              </article>
                            ))}
                          </div>
                        </div>
                      ) : (
                        <div className="cantir-state-banner" data-state="empty">
                          <div className="cantir-state-banner__content">
                            <span className="cantir-state-banner__title">
                              Ready to Inspect {formatBuLabel(cleansingBu)} Zone 0 Physical Tables
                            </span>
                            <span className="cantir-state-banner__detail">
                              Click <strong>Inspect Physical Anomalies</strong> to profile real
                              ClickHouse duplicates, fen/yuan scale errors, UTC bleed, mixed
                              currency text, and PII columns strictly read-only.
                            </span>
                          </div>
                        </div>
                      )}

                      {/* Cleansing Plan Proposal + Dry-Run Deltas + Compiled Silver Receipt */}
                      {latestPlanForBu ? (
                        <div className="cantir-card cantir-card--elevated cantir-stack">
                          <div className="cantir-row-wrap">
                            <span className="cantir-pane-title">
                              Cleansing Plan v{latestPlanForBu.version} ({latestPlanForBu.bu_id})
                            </span>
                            <span
                              className="cantir-state-badge"
                              data-state={
                                latestPlanForBu.status === "compiled"
                                  ? "pass"
                                  : latestPlanForBu.status === "superseded"
                                    ? "stale"
                                    : "pending"
                              }
                            >
                              {latestPlanForBu.status}
                            </span>
                            <span className="cantir-ro-badge">
                              {latestPlanForBu.spec.read_only_guaranteed
                                ? "Read-Only View Only ✓"
                                : "Check RO"}
                            </span>
                            <div
                              className={[
                                "cantir-hash-chip",
                                latestPlanForBu.status === "compiled"
                                  ? "cantir-hash-chip--verified"
                                  : "",
                              ]
                                .filter(Boolean)
                                .join(" ")}
                              title={latestPlanForBu.plan_sha256}
                            >
                              <span className="cantir-hash-chip__label">PLAN SHA-256</span>
                              <span className="cantir-hash-chip__digest">
                                {shortHash(latestPlanForBu.plan_sha256, 18)}
                              </span>
                            </div>
                          </div>

                          {/* Dry-Run Reconciliation Deltas */}
                          {latestPlanForBu.spec.dry_run_deltas.length > 0 ? (
                            <div className="cantir-stack">
                              {latestPlanForBu.spec.dry_run_deltas.map((delta) => (
                                <div
                                  key={`${delta.fiscal_month}-${delta.metric_name}`}
                                  className="cantir-diff-strip"
                                >
                                  <div>
                                    <div className="cantir-field-hint">
                                      Naive Zone 0 ({delta.metric_name} · {delta.fiscal_month})
                                    </div>
                                    <strong className="cantir-diff-before cantir-mono">
                                      {formatCurrencyWan(delta.naive_value_wan, 1)}万
                                    </strong>
                                  </div>
                                  <span className="cantir-diff-arrow">
                                    → Δ {delta.delta_wan > 0 ? "+" : ""}
                                    {formatWan(delta.delta_wan, 1)}万 →
                                  </span>
                                  <div>
                                    <div className="cantir-field-hint">
                                      Cleaned Zone 1 Silver
                                    </div>
                                    <strong className="cantir-diff-after cantir-mono">
                                      {formatCurrencyWan(delta.cleaned_value_wan, 1)}万
                                    </strong>
                                  </div>
                                </div>
                              ))}
                            </div>
                          ) : null}

                          <div className="cantir-kv-grid">
                            <span className="cantir-kv-key">Quarantine Preview</span>
                            <span className="cantir-kv-val">
                              {formatInt(latestPlanForBu.spec.quarantine_preview_rows)} rows (¥
                              {formatWan(latestPlanForBu.spec.quarantine_preview_wan, 1)}万 / ¥
                              {formatInt(Math.round(latestPlanForBu.spec.quarantine_preview_cny))})
                            </span>
                            <span className="cantir-kv-key">Excluded Tables</span>
                            <span className="cantir-kv-val">
                              {latestPlanForBu.spec.excluded_restricted_tables.join(", ") || "None"}
                            </span>
                            <span className="cantir-kv-key">Stripped PII/Secret Cols</span>
                            <span className="cantir-kv-val">
                              {latestPlanForBu.spec.stripped_restricted_columns.join(", ") ||
                                "None"}
                            </span>
                          </div>

                          {latestPlanForBu.compiled_result ? (
                            <div className="cantir-state-banner" data-state="pass" role="status">
                              <div className="cantir-state-banner__content">
                                <span className="cantir-state-banner__title">
                                  Compiled Read-Only Silver Schema:{" "}
                                  <code className="cantir-mono">
                                    {latestPlanForBu.compiled_result.schema_name}
                                  </code>
                                </span>
                                <span className="cantir-state-banner__detail">
                                  Created {latestPlanForBu.compiled_result.created_views.length}{" "}
                                  Silver views · Quarantined{" "}
                                  {formatInt(latestPlanForBu.compiled_result.quarantine_row_count)}{" "}
                                  rows · Verified{" "}
                                  {latestPlanForBu.compiled_result.stripped_columns_verified.length}{" "}
                                  restricted columns stripped · Zero Zone 0 mutations.
                                </span>
                              </div>
                            </div>
                          ) : null}
                        </div>
                      ) : null}
                    </div>
                  </section>

                  {/* ========================================================
                      STAGE 2: Cross-BU DE Alignment Bridge
                     ======================================================== */}
                  <section className="cantir-section" aria-label="Stage 2: Cross-BU DE Bridge">
                    <div className="cantir-section-header">
                      <div>
                        <div className="cantir-section-kicker">
                          Stage 2 · Cross-BU Semantic Alignment (Silver-Only)
                        </div>
                        <h2 className="cantir-section-title">
                          Cross-BU DE Revenue &amp; Accrued Marketing Bridge (2026-10)
                        </h2>
                      </div>

                      <div className="cantir-action-bar">
                        <label className="sr-only" htmlFor="cantir-mission-exec-mode">
                          Execution Mode
                        </label>
                        <select
                          id="cantir-mission-exec-mode"
                          className="cantir-select"
                          style={{ width: "auto" }}
                          value={selectedExecutionMode}
                          disabled={Boolean(busyAction)}
                          onChange={(e) =>
                            onSelectExecutionMode(e.target.value as ExecutionMode)
                          }
                        >
                          <option value="deterministic_local">
                            Mode: deterministic_local
                          </option>
                          <option value="dsh_live">Mode: dsh_live</option>
                        </select>

                        <button
                          type="button"
                          className="cantir-btn cantir-btn--primary"
                          disabled={
                            Boolean(busyAction) || !bothSilverCompiled || dshLiveBlocked
                          }
                          onClick={() => void onRunDeAlignment(selectedExecutionMode)}
                        >
                          {busyAction === "run_de_alignment"
                            ? "Running Cross-BU DE Alignment…"
                            : "Run Cross-BU DE Alignment"}
                        </button>
                      </div>
                    </div>

                    {!bothSilverCompiled ? (
                      <div className="cantir-state-banner" data-state="blocked" role="status">
                        <div className="cantir-state-banner__content">
                          <span className="cantir-state-banner__title">
                            Stage 2 Blocked Until Both BUs Compile Zone 1 Silver Views
                          </span>
                          <span className="cantir-state-banner__detail">
                            Cross-BU reconciliation never reads raw Zone 0 tables. Missing Silver
                            views:{" "}
                            {[
                              !ecomCompiled ? "ecom_bu" : null,
                              !finCompiled ? "fin_bu" : null,
                            ]
                              .filter(Boolean)
                              .join(", ")}
                            .
                          </span>
                        </div>
                      </div>
                    ) : null}

                    {dshLiveBlocked ? (
                      <div className="cantir-state-banner" data-state="blocked" role="alert">
                        <div className="cantir-state-banner__content">
                          <span className="cantir-state-banner__title">
                            dsh_live Blocked: Model API Key Missing
                          </span>
                          <span className="cantir-state-banner__detail">
                            Configure an API key in Model Settings to invoke the 3-process{" "}
                            <code className="cantir-mono">dsh</code> harness over loopback MCP, or
                            switch explicitly to{" "}
                            <code className="cantir-mono">deterministic_local</code>.
                          </span>
                        </div>
                      </div>
                    ) : null}

                    {activeMission ? (
                      <div className="cantir-row-wrap">
                        <span
                          className="cantir-state-badge"
                          data-state={getMissionStateAttr(activeMission.status)}
                        >
                          MISSION: {activeMission.status}
                        </span>
                        <span className="cantir-k-badge" data-execution-mode={activeMission.execution_mode}>
                          execution_mode={activeMission.execution_mode}
                        </span>
                        {report ? (
                          <div className="cantir-hash-chip" title={report.report_sha256}>
                            <span className="cantir-hash-chip__label">BRIDGE SHA-256</span>
                            <span className="cantir-hash-chip__digest">
                              {shortHash(report.report_sha256)}
                            </span>
                          </div>
                        ) : null}
                      </div>
                    ) : null}

                    {/* Explicit Mission Terminal Failure / Cancelled Banners */}
                    {activeMission?.status === "failed" ? (
                      <div className="cantir-state-banner" data-state="failed" role="alert">
                        <div className="cantir-state-banner__content">
                          <span className="cantir-state-banner__title">DE Alignment Mission Failed</span>
                          <span className="cantir-state-banner__detail">
                            {activeMission.error_message ?? "Mission terminated with an error."}
                          </span>
                        </div>
                      </div>
                    ) : null}

                    {activeMission?.status === "cancelled" ? (
                      <div className="cantir-state-banner" data-state="cancelled" role="status">
                        <div className="cantir-state-banner__content">
                          <span className="cantir-state-banner__title">Mission Cancelled</span>
                          <span className="cantir-state-banner__detail">
                            Mission {activeMission.mission_id} was cancelled before Dual-BU
                            completion.
                          </span>
                        </div>
                      </div>
                    ) : null}

                    {report ? (
                      <div className="cantir-stack">
                        {/* 3-Number Revenue Bridge + CM2 Hero Cards */}
                        <div className="cantir-bridge-grid" aria-label="3-Number Revenue Bridge">
                          <article className="cantir-metric-card cantir-metric-card--ecom">
                            <div className="cantir-metric-header">
                              <span className="cantir-metric-label">E-commerce GMV</span>
                              <span className="cantir-bu-badge" data-bu="ecom_bu">
                                E-COM
                              </span>
                            </div>
                            <div className="cantir-metric-value">
                              ¥{formatWan(report.revenue_bridge.ecom_gmv_wan)}
                              <span className="cantir-metric-unit">万</span>
                            </div>
                            <div className="cantir-metric-footer">
                              <span>Gross paid checkout (deduped)</span>
                              <span className="cantir-delta cantir-delta--neutral">Base</span>
                            </div>
                          </article>

                          <article className="cantir-metric-card cantir-metric-card--valid">
                            <div className="cantir-metric-header">
                              <span className="cantir-metric-label">E-com Valid Sales</span>
                              <span className="cantir-bu-badge" data-bu="ecom_bu">
                                7D WINDOW
                              </span>
                            </div>
                            <div className="cantir-metric-value">
                              ¥{formatWan(report.revenue_bridge.ecom_valid_sales_wan)}
                              <span className="cantir-metric-unit">万</span>
                            </div>
                            <div className="cantir-metric-footer">
                              <span>
                                Coupon -¥{formatWan(Math.abs(report.revenue_bridge.platform_coupon_wan))}
                                万 · 7d Cancel -¥
                                {formatWan(Math.abs(report.revenue_bridge.pre_ship_cancel_7d_wan))}万
                              </span>
                              <span className="cantir-delta cantir-delta--negative">
                                -¥{formatWan(Math.abs(report.revenue_bridge.gmv_to_valid_sales_gap_wan))}
                                万
                              </span>
                            </div>
                          </article>

                          <article className="cantir-metric-card cantir-metric-card--finance">
                            <div className="cantir-metric-header">
                              <span className="cantir-metric-label">
                                Finance Net Recognized Rev
                              </span>
                              <span className="cantir-bu-badge" data-bu="fin_bu">
                                FINANCE
                              </span>
                            </div>
                            <div className="cantir-metric-value">
                              {formatCurrencyWan(report.revenue_bridge.fin_net_recognized_revenue_wan)}
                              <span className="cantir-metric-unit">万</span>
                            </div>
                            <div className="cantir-metric-footer">
                              <span>
                                T+8..21 Ret -¥
                                {formatWan(
                                  Math.abs(report.revenue_bridge.post_delivery_returns_t8_t21_wan),
                                )}
                                万 · 3d Def -¥
                                {formatWan(Math.abs(report.revenue_bridge.in_transit_deferral_3d_wan))}
                                万
                              </span>
                              <span className="cantir-delta cantir-delta--negative">
                                -¥
                                {formatWan(
                                  Math.abs(report.revenue_bridge.total_gmv_to_net_rev_gap_wan),
                                )}
                                万
                              </span>
                            </div>
                          </article>

                          <article className="cantir-metric-card cantir-metric-card--cm2">
                            <div className="cantir-metric-header">
                              <span className="cantir-metric-label">Reconciled CM2</span>
                              <span className="cantir-tier-pill" data-tier="SHARED_CONTRACT">
                                NET
                              </span>
                            </div>
                            <div className="cantir-metric-value">
                              {formatSignedCurrencyWan(report.totals_cm2.cm2_wan)}
                              <span className="cantir-metric-unit">万</span>
                            </div>
                            <div className="cantir-metric-footer">
                              <span>
                                Pre-Mktg GM {formatCurrencyWan(report.totals_cm2.pre_mktg_gross_margin_wan)}
                                万
                              </span>
                              <span
                                className={`cantir-delta ${
                                  report.totals_cm2.cm2_wan >= 0
                                    ? "cantir-delta--positive"
                                    : "cantir-delta--negative"
                                }`}
                              >
                                Total CM2
                              </span>
                            </div>
                          </article>
                        </div>

                        {/* Marketing Accrual & ROI Gap Cards (¥1,000万 vs ¥1,140万; 3.20x vs 1.92x) */}
                        <div className="cantir-bridge-grid" aria-label="Marketing Accrual Bridge">
                          <article className="cantir-metric-card cantir-metric-card--ecom">
                            <div className="cantir-metric-header">
                              <span className="cantir-metric-label">
                                E-com Direct Ad Spend (Reported ROI)
                              </span>
                              <span className="cantir-bu-badge" data-bu="ecom_bu">
                                DIRECT AD
                              </span>
                            </div>
                            <div className="cantir-metric-value">
                              ¥{formatWan(report.marketing_bridge.ecom_direct_ad_spend_wan)}
                              <span className="cantir-metric-unit">万</span>
                            </div>
                            <div className="cantir-metric-footer">
                              <span>Excludes off-platform KOL/agency accruals</span>
                              <span className="cantir-metric-roas">
                                {report.marketing_bridge.ecom_reported_roi.toFixed(2)}x
                              </span>
                            </div>
                          </article>

                          <article className="cantir-metric-card cantir-metric-card--gap">
                            <div className="cantir-metric-header">
                              <span className="cantir-metric-label">
                                Finance Total Accrued Marketing (Net ROI)
                              </span>
                              <span className="cantir-bu-badge" data-bu="fin_bu">
                                ACCRUED
                              </span>
                            </div>
                            <div className="cantir-metric-value">
                              ¥{formatWan(report.marketing_bridge.fin_total_accrued_mktg_wan)}
                              <span className="cantir-metric-unit">万</span>
                            </div>
                            <div className="cantir-metric-footer">
                              <span>
                                +¥
                                {formatWan(Math.abs(report.marketing_bridge.fin_kol_agency_accruals_wan))}
                                万 KOL &amp; agency accruals
                              </span>
                              <span className="cantir-delta cantir-delta--negative">
                                {report.marketing_bridge.fin_net_roi.toFixed(2)}x (Δ{" "}
                                {report.marketing_bridge.roi_gap.toFixed(2)}x)
                              </span>
                            </div>
                          </article>
                        </div>

                        {/* 4-Channel Reconciliation & Waterfall Table */}
                        <div className="cantir-table-wrap">
                          <table className="cantir-table" aria-label="4-Channel Reconciliation Bridge">
                            <thead>
                              <tr>
                                <th>Channel</th>
                                <th className="cantir-num">GMV (万)</th>
                                <th className="cantir-num">Valid Sales (万)</th>
                                <th className="cantir-num">Net Rev (万)</th>
                                <th className="cantir-num">Ad / Accrued (万)</th>
                                <th className="cantir-num">ROI (E→F)</th>
                                <th className="cantir-num">Rank Shift</th>
                                <th className="cantir-num">CM2 (万)</th>
                                <th>Net Retention Waterfall</th>
                              </tr>
                            </thead>
                            <tbody>
                              {report.channel_reconciliation.map((row) => {
                                const netPct =
                                  row.ecom_gmv_wan > 0
                                    ? Math.min(
                                        100,
                                        Math.max(
                                          0,
                                          (row.fin_net_recognized_revenue_wan / row.ecom_gmv_wan) *
                                            100,
                                        ),
                                      )
                                    : 0;
                                const isLoss = row.cm2_wan < 0;
                                return (
                                  <tr
                                    key={row.channel_id}
                                    className={isLoss ? "cantir-row-breach" : undefined}
                                  >
                                    <td>
                                      <strong>{row.channel_id}</strong> · {row.channel_name_zh}{" "}
                                      <span className="cantir-field-hint">({row.channel_name})</span>
                                    </td>
                                    <td className="cantir-num">¥{formatWan(row.ecom_gmv_wan)}</td>
                                    <td className="cantir-num">
                                      ¥{formatWan(row.ecom_valid_sales_wan)}
                                    </td>
                                    <td className="cantir-num">
                                      ¥{formatWan(row.fin_net_recognized_revenue_wan)}
                                    </td>
                                    <td className="cantir-num">
                                      ¥{formatWan(row.ecom_direct_ad_spend_wan)} / ¥
                                      {formatWan(row.fin_total_accrued_mktg_wan)}
                                    </td>
                                    <td className="cantir-num">
                                      {row.ecom_roi.toFixed(2)}x → {row.fin_net_roi.toFixed(2)}x
                                    </td>
                                    <td className="cantir-num">
                                      #{row.ecom_rank} → #{row.fin_rank}
                                    </td>
                                    <td className="cantir-num">
                                      <span
                                        className={`cantir-delta ${
                                          isLoss
                                            ? "cantir-delta--negative"
                                            : "cantir-delta--positive"
                                        }`}
                                      >
                                        {formatSignedCurrencyWan(row.cm2_wan)}
                                      </span>
                                    </td>
                                    <td>
                                      <div
                                        className="cantir-waterfall-track"
                                        title={`Net Rev retains ${netPct.toFixed(1)}% of GMV`}
                                      >
                                        <div
                                          className="cantir-waterfall-bar cantir-waterfall-bar--deduction"
                                          style={{ left: "0%", width: "100%" }}
                                        />
                                        <div
                                          className={`cantir-waterfall-bar ${
                                            isLoss
                                              ? "cantir-waterfall-bar--loss"
                                              : "cantir-waterfall-bar--profit"
                                          }`}
                                          style={{ left: "0%", width: `${netPct.toFixed(1)}%` }}
                                        />
                                      </div>
                                    </td>
                                  </tr>
                                );
                              })}
                              <tr className="cantir-row-total">
                                <td>Total ({report.fiscal_month})</td>
                                <td className="cantir-num">
                                  ¥{formatWan(report.revenue_bridge.ecom_gmv_wan)}
                                </td>
                                <td className="cantir-num">
                                  ¥{formatWan(report.revenue_bridge.ecom_valid_sales_wan)}
                                </td>
                                <td className="cantir-num">
                                  ¥{formatWan(report.revenue_bridge.fin_net_recognized_revenue_wan)}
                                </td>
                                <td className="cantir-num">
                                  ¥{formatWan(report.marketing_bridge.ecom_direct_ad_spend_wan)} / ¥
                                  {formatWan(report.marketing_bridge.fin_total_accrued_mktg_wan)}
                                </td>
                                <td className="cantir-num">
                                  {report.marketing_bridge.ecom_reported_roi.toFixed(2)}x →{" "}
                                  {report.marketing_bridge.fin_net_roi.toFixed(2)}x
                                </td>
                                <td className="cantir-num">Inverted</td>
                                <td className="cantir-num">
                                  {formatSignedCurrencyWan(report.totals_cm2.cm2_wan)}
                                </td>
                                <td>
                                  <div className="cantir-waterfall-track">
                                    <div
                                      className="cantir-waterfall-bar cantir-waterfall-bar--net"
                                      style={{
                                        left: "0%",
                                        width: `${Math.min(
                                          100,
                                          (report.revenue_bridge.fin_net_recognized_revenue_wan /
                                            Math.max(1, report.revenue_bridge.ecom_gmv_wan)) *
                                            100,
                                        ).toFixed(1)}%`,
                                      }}
                                    />
                                  </div>
                                </td>
                              </tr>
                            </tbody>
                          </table>
                        </div>

                        {/* Live Agent Summary (only when dsh_live ran) */}
                        {activeMission?.live_agent_summary ? (
                          <article className="cantir-card cantir-card--accent cantir-stack">
                            <div className="cantir-row">
                              <span className="cantir-pane-title">
                                Locked-Down dsh_live Federation Mediator Summary
                              </span>
                              <span className="cantir-bu-badge" data-bu="federation-mediator">
                                dsh_live
                              </span>
                            </div>
                            <p style={{ fontSize: "13px", whiteSpace: "pre-wrap" }}>
                              {activeMission.live_agent_summary}
                            </p>
                          </article>
                        ) : null}

                        {/* November Drift Preview */}
                        <div className="cantir-state-banner" data-state="partial">
                          <div className="cantir-state-banner__content">
                            <span className="cantir-state-banner__title">
                              {report.november_drift_preview.fiscal_month} Early Drift Signal ·{" "}
                              {report.november_drift_preview.channel_id} Return Rate{" "}
                              {report.november_drift_preview.return_rate_pct.toFixed(1)}%
                            </span>
                            <span className="cantir-state-banner__detail">
                              GMV {formatCurrencyWan(report.november_drift_preview.ecom_gmv_wan)}万 vs
                              T+21 Returns{" "}
                              {formatCurrencyWan(Math.abs(report.november_drift_preview.total_returns_t21_wan))}
                              万 (flagged for Demo v0.2 DA causal attribution).
                            </span>
                          </div>
                        </div>

                        {/* Expandable EvidenceAnchor Hashes */}
                        <details className="cantir-disclosure">
                          <summary>
                            <span>
                              Verifiable Silver Evidence Anchors ({report.evidence_anchors.length})
                            </span>
                            <span className="cantir-mono">Click to inspect SHA-256 chain</span>
                          </summary>
                          <div className="cantir-disclosure-body cantir-stack">
                            {report.evidence_anchors.map((anchor) => (
                              <div key={anchor.anchor_id} className="cantir-card cantir-stack">
                                <div className="cantir-row-wrap">
                                  <span className="cantir-bu-badge" data-bu={anchor.bu_id}>
                                    {anchor.bu_id}
                                  </span>
                                  <strong className="cantir-mono" style={{ fontSize: "12px" }}>
                                    {anchor.metric_key} ({anchor.channel_id})
                                  </strong>
                                  <span className="cantir-spacer" />
                                  <span className="cantir-mono">
                                    {formatCurrencyWan(anchor.value_wan, 1)}万 ·{" "}
                                    {formatInt(anchor.row_count)} rows
                                  </span>
                                </div>
                                <div className="cantir-row-wrap">
                                  <div className="cantir-hash-chip" title={anchor.anchor_sha256}>
                                    <span className="cantir-hash-chip__label">ANCHOR</span>
                                    <span className="cantir-hash-chip__digest">
                                      {shortHash(anchor.anchor_sha256, 16)}
                                    </span>
                                  </div>
                                  <div
                                    className="cantir-hash-chip"
                                    title={anchor.source_file_sha256}
                                  >
                                    <span className="cantir-hash-chip__label">SOURCE</span>
                                    <span className="cantir-hash-chip__digest">
                                      {shortHash(anchor.source_file_sha256, 16)}
                                    </span>
                                  </div>
                                  <div className="cantir-hash-chip" title={anchor.plan_sha256}>
                                    <span className="cantir-hash-chip__label">PLAN</span>
                                    <span className="cantir-hash-chip__digest">
                                      {shortHash(anchor.plan_sha256, 16)}
                                    </span>
                                  </div>
                                </div>
                              </div>
                            ))}
                          </div>
                        </details>
                      </div>
                    ) : bothSilverCompiled ? (
                      <div className="cantir-empty-state" data-state="empty">
                        <span className="cantir-state-badge" data-state="empty">
                          NOT RUN
                        </span>
                        <h3>Silver Views Compiled — Ready for Cross-BU DE Reconciliation</h3>
                        <p>
                          Run Cross-BU DE Alignment to reconcile Finance BU &amp; E-commerce BU
                          metrics strictly from read-only Silver summaries.
                        </p>
                      </div>
                    ) : null}
                  </section>

                  {/* ========================================================
                      STAGE 3: Dual-BU Cryptographic Adjudication
                     ======================================================== */}
                  <section
                    className="cantir-section"
                    aria-label="Stage 3: Dual-BU Cryptographic Adjudication"
                  >
                    <div className="cantir-section-header">
                      <div>
                        <div className="cantir-section-kicker">
                          Stage 3 · Atomic Dual-BU Cryptographic Sign-Off
                        </div>
                        <h2 className="cantir-section-title">
                          Dual-BU Adjudication &amp; SemanticContractVersion Sealing
                        </h2>
                      </div>
                      <span className="cantir-ro-badge">local-simulated-bu-actor</span>
                    </div>

                    {adjudications.length === 0 ? (
                      <div className="cantir-state-banner" data-state="empty">
                        <div className="cantir-state-banner__content">
                          <span className="cantir-state-banner__title">
                            No Dual-BU Adjudication Tickets Yet
                          </span>
                          <span className="cantir-state-banner__detail">
                            Complete Stage 2 Cross-BU DE Alignment to generate hash-bound Dual-BU
                            adjudication cards. Single-BU reply never completes a Mission.
                          </span>
                        </div>
                      </div>
                    ) : (
                      <div className="cantir-stack">
                        {/* Mission-level completion / waiting_for_human status banner */}
                        {activeMission?.status === "completed" ? (
                          <div className="cantir-contract-seal" role="status">
                            <div className="cantir-stack" style={{ gap: "4px" }}>
                              <div className="cantir-row-wrap">
                                <span className="cantir-state-badge" data-state="pass">
                                  COMPLETED
                                </span>
                                <span className="cantir-tier-pill" data-tier="SHARED_CONTRACT">
                                  SemanticContractVersion{" "}
                                  {formatContractBadgeVersion(
                                    contracts[0]?.version ?? adjudications[0]?.target_version ?? "1.0.0",
                                  )}
                                </span>
                              </div>
                              <strong>
                                Dual-BU Cryptographic Approval Verified — Mission Completed &amp;
                                Contract Sealed
                              </strong>
                              <span className="cantir-field-hint">
                                Both Finance BU and E-commerce BU signed matching{" "}
                                <code className="cantir-mono">(version, payload_sha256)</code>{" "}
                                receipts.
                              </span>
                            </div>
                            {contracts[0] ? (
                              <div
                                className="cantir-hash-chip cantir-hash-chip--verified"
                                title={contracts[0].payload_sha256}
                              >
                                <span className="cantir-hash-chip__label">SEALED SHA-256</span>
                                <span className="cantir-hash-chip__digest">
                                  {shortHash(contracts[0].payload_sha256, 18)}
                                </span>
                              </div>
                            ) : null}
                          </div>
                        ) : activeMission?.status === "waiting_for_human" ? (
                          <div className="cantir-state-banner" data-state="partial" role="status">
                            <div className="cantir-state-banner__content">
                              <div className="cantir-row-wrap">
                                <span className="cantir-state-badge" data-state="waiting_for_human">
                                  waiting_for_human
                                </span>
                                <span className="cantir-state-banner__title">
                                  Awaiting Both Finance BU &amp; E-commerce BU Signatures
                                </span>
                              </div>
                              <span className="cantir-state-banner__detail">
                                Single-side approval (1/2) NEVER completes a Cross-BU Mission. Both
                                BUs must sign the exact same version and payload SHA-256 to publish{" "}
                                <code className="cantir-mono">SemanticContractVersion v1.0</code>.
                              </span>
                            </div>
                          </div>
                        ) : null}

                        {/* Individual Adjudication Tickets */}
                        {adjudications.map((ticket) => {
                          const signedCount = ticket.signed_bus?.length ?? 0;
                          const matchedContract = contracts.find(
                            (c) => c.ticket_id === ticket.ticket_id,
                          );

                          return (
                            <article
                              key={ticket.ticket_id}
                              className="cantir-card cantir-card--accent cantir-stack"
                            >
                              <div className="cantir-row-wrap">
                                <div>
                                  <strong style={{ fontSize: "14px" }}>
                                    {ticket.contract_name}
                                  </strong>
                                  <div className="cantir-field-hint">
                                    Target{" "}
                                    <code className="cantir-mono">
                                      SemanticContractVersion{" "}
                                      {formatContractBadgeVersion(ticket.target_version)}
                                    </code>{" "}
                                    · {ticket.fiscal_month} · {signedCount}/2 BUs signed
                                  </div>
                                </div>
                                <span className="cantir-spacer" />
                                <span
                                  className="cantir-state-badge"
                                  data-state={
                                    ticket.status === "approved"
                                      ? "pass"
                                      : ticket.status === "partially_signed"
                                        ? "partial"
                                        : ticket.status === "rejected"
                                          ? "failed"
                                          : ticket.status === "superseded"
                                            ? "stale"
                                            : "pending"
                                  }
                                >
                                  {ticket.status} ({signedCount}/2)
                                </span>
                              </div>

                              <pre className="cantir-code-block">
                                {ticket.proposed_canonical_formula}
                              </pre>

                              {ticket.status === "partially_signed" &&
                              ticket.pending_bus &&
                              ticket.pending_bus.length > 0 ? (
                                <div className="cantir-state-banner" data-state="partial" role="status">
                                  <div className="cantir-state-banner__content">
                                    <span className="cantir-state-banner__title">
                                      1/2 Approved — Still waiting_for_human (Pending{" "}
                                      {ticket.pending_bus.map(formatBuLabel).join(", ")})
                                    </span>
                                    <span className="cantir-state-banner__detail">
                                      Contract remains unsealed until counterparty BU signs version
                                      v{ticket.version} ({shortHash(ticket.payload_sha256, 14)}).
                                    </span>
                                  </div>
                                </div>
                              ) : null}

                              {matchedContract ? (
                                <div className="cantir-contract-seal">
                                  <div className="cantir-row-wrap">
                                    <span className="cantir-state-badge" data-state="pass">
                                      SEALED
                                    </span>
                                    <strong>
                                      SemanticContractVersion{" "}
                                      {formatContractBadgeVersion(matchedContract.version)}
                                    </strong>
                                    <span className="cantir-field-hint">
                                      ({matchedContract.version})
                                    </span>
                                  </div>
                                  <div
                                    className="cantir-hash-chip cantir-hash-chip--verified"
                                    title={matchedContract.payload_sha256}
                                  >
                                    <span className="cantir-hash-chip__label">CONTRACT SHA-256</span>
                                    <span className="cantir-hash-chip__digest">
                                      {shortHash(matchedContract.payload_sha256, 18)}
                                    </span>
                                  </div>
                                </div>
                              ) : null}

                              <div className="cantir-signoff-grid">
                                {renderSignOffCard(ticket, "fin_bu")}
                                {renderSignOffCard(ticket, "ecom_bu")}
                              </div>
                            </article>
                          );
                        })}
                      </div>
                    )}
                  </section>
                </>
              )}
            </>
          )}
        </div>
      </div>
    </main>
  );
}

export default DecisionCanvas;
