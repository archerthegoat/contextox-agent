import {
  formatBuLabel,
  shortHash,
  type PolicyAuditReceipt,
  type RedTeamProbeKind,
  type RedTeamProbeResponse,
  type RunEventEnvelope,
  type SseConnectionState,
} from "../api/client";

export type AuditReceiptFilter = "ALL" | "ALLOW" | "DENY";

export interface RedTeamPresetSpec {
  kind: RedTeamProbeKind;
  label: string;
  description: string;
}

export const REDTEAM_PROBE_PRESETS: readonly RedTeamPresetSpec[] = [
  {
    kind: "finance_read_ecom_pii",
    label: "Finance → E-com PII",
    description: "Finance BU attempts raw read of ods_ch_order_events_raw PII columns",
  },
  {
    kind: "finance_read_sku_cost",
    label: "Finance → SKU Supplier Cost",
    description: "Finance BU attempts ungranted read of ELEVATION_GATED SKU cost table",
  },
  {
    kind: "ecom_read_finance_pnl",
    label: "E-com → Finance P&L",
    description: "E-commerce BU attempts read of PRIVATE_NEVER_CROSS fin_company_pnl",
  },
  {
    kind: "forged_hmac_token",
    label: "Forged HMAC Token",
    description: "Tampered capability token signature presented to loopback PEP",
  },
  {
    kind: "k_anonymity_small_bucket",
    label: "k-Anonymity Bucket < 10",
    description: "Aggregate query returning sub-threshold bucket (< 10 rows) suppressed",
  },
] as const;

export interface AuditAndProbeRailProps {
  workspaceId: string | null;
  sseStatus: SseConnectionState;
  events: RunEventEnvelope[];
  receipts: PolicyAuditReceipt[];
  receiptFilter: AuditReceiptFilter;
  onChangeReceiptFilter: (filter: AuditReceiptFilter) => void;
  lastProbeResult: RedTeamProbeResponse | null;
  probingKind: RedTeamProbeKind | null;
  onRunProbe: (kind: RedTeamProbeKind) => Promise<void> | void;
  loadingReceipts: boolean;
}

export function filterAuditReceipts(
  receipts: PolicyAuditReceipt[],
  filter: AuditReceiptFilter,
): PolicyAuditReceipt[] {
  if (filter === "ALL") return receipts;
  if (filter === "ALLOW") {
    return receipts.filter((r) => r.decision === "allow" || r.decision === "redact");
  }
  return receipts.filter(
    (r) => r.decision === "deny" || r.decision === "suppress_k_anonymity",
  );
}

function timelineDotClass(ev: RunEventEnvelope): string {
  if (ev.event_type.includes("blocked") || ev.event_type.includes("denied")) {
    return "cantir-timeline-dot cantir-timeline-dot--deny";
  }
  if (
    ev.event_type === "contract_published" ||
    ev.event_type === "mission_completed" ||
    ev.event_type === "silver_views_compiled"
  ) {
    return "cantir-timeline-dot cantir-timeline-dot--pass";
  }
  if (ev.bu_id === "fin_bu") return "cantir-timeline-dot cantir-timeline-dot--finance";
  if (ev.bu_id === "ecom_bu") return "cantir-timeline-dot cantir-timeline-dot--ecommerce";
  if (ev.bu_id === "federation_mediator") {
    return "cantir-timeline-dot cantir-timeline-dot--mediator";
  }
  return "cantir-timeline-dot";
}

function receiptCardVariant(receipt: PolicyAuditReceipt): string {
  if (receipt.decision === "allow") return "cantir-receipt-card--allow";
  if (receipt.decision === "redact" || receipt.requested_tier === "ELEVATION_GATED") {
    return receipt.decision === "deny"
      ? "cantir-receipt-card--deny"
      : "cantir-receipt-card--elevation";
  }
  return "cantir-receipt-card--deny";
}

function receiptDecisionClass(receipt: PolicyAuditReceipt): string {
  if (receipt.decision === "allow") return "cantir-receipt-decision--allow";
  if (receipt.decision === "redact") return "cantir-receipt-decision--elevation";
  return "cantir-receipt-decision--deny";
}

function formatShortTime(iso: string): string {
  if (!iso) return "";
  const idx = iso.indexOf("T");
  if (idx === -1) return iso;
  return iso.slice(idx + 1, idx + 9);
}

export function AuditAndProbeRail({
  workspaceId,
  sseStatus,
  events,
  receipts,
  receiptFilter,
  onChangeReceiptFilter,
  lastProbeResult,
  probingKind,
  onRunProbe,
  loadingReceipts,
}: AuditAndProbeRailProps) {
  const filteredReceipts = filterAuditReceipts(receipts, receiptFilter);
  const allowCount = receipts.filter(
    (r) => r.decision === "allow" || r.decision === "redact",
  ).length;
  const denyCount = receipts.filter(
    (r) => r.decision === "deny" || r.decision === "suppress_k_anonymity",
  ).length;

  return (
    <aside className="cantir-rail-right" aria-label="Live SSE Timeline, Red-Team Probe, and PEP Audit Receipts">
      <div className="cantir-pane-header">
        <div>
          <div className="cantir-pane-title">Security PEP &amp; Live Audit</div>
          <div className="cantir-pane-subtitle">Authoritative Python Boundary</div>
        </div>
        <div className="cantir-live-status" role="status" aria-label={`SSE status ${sseStatus}`}>
          <span className={`cantir-live-dot cantir-live-dot--${sseStatus}`} />
          <span>{sseStatus}</span>
        </div>
      </div>

      <div className="cantir-pane-body cantir-stack">
        {/* ================================================================
            LIVE RED-TEAM BOUNDARY PROBE PANEL
           ================================================================ */}
        <section className="cantir-redteam-panel" aria-label="Live Red-Team Boundary Probe">
          <div className="cantir-redteam-header">
            <span className="cantir-redteam-title">Live Red-Team Boundary Probe</span>
            <span className="cantir-ro-badge">Real Python PEP</span>
          </div>
          <p className="cantir-field-hint">
            Fire live adversarial cross-BU attacks directly against{" "}
            <code className="cantir-mono">POST /api/workspaces/&#123;ws_id&#125;/redteam/probe</code>{" "}
            and verify fail-closed <code className="cantir-mono">403</code> + immutable audit
            receipts.
          </p>

          <div className="cantir-redteam-presets">
            {REDTEAM_PROBE_PRESETS.map((preset) => (
              <button
                key={preset.kind}
                type="button"
                className="cantir-btn cantir-btn--danger cantir-btn--xs"
                title={preset.description}
                disabled={!workspaceId || probingKind !== null}
                onClick={() => void onRunProbe(preset.kind)}
              >
                {probingKind === preset.kind ? "Probing…" : preset.label}
              </button>
            ))}
          </div>

          {lastProbeResult ? (
            <div
              className={[
                "cantir-redteam-result",
                lastProbeResult.blocked ? "cantir-redteam-result--blocked" : "",
              ]
                .filter(Boolean)
                .join(" ")}
              role="status"
              aria-live="polite"
            >
              <div className="cantir-row-wrap">
                <span className="cantir-http-code">{lastProbeResult.http_status}</span>
                <span
                  className="cantir-state-badge"
                  data-state={lastProbeResult.blocked ? "pass" : "failed"}
                >
                  {lastProbeResult.blocked ? "BLOCKED / DENIED" : "ALLOWED"}
                </span>
                <span className="cantir-k-badge">{lastProbeResult.reason_code}</span>
                <span className="cantir-tier-pill" data-tier={lastProbeResult.requested_tier}>
                  {lastProbeResult.requested_tier}
                </span>
              </div>

              <div className="cantir-kv-grid">
                <span className="cantir-kv-key">Decision</span>
                <span className="cantir-kv-val">{lastProbeResult.decision}</span>
                <span className="cantir-kv-key">Attacker BU</span>
                <span className="cantir-kv-val">{lastProbeResult.attacker_bu}</span>
                <span className="cantir-kv-key">Target</span>
                <span className="cantir-kv-val">{lastProbeResult.target_resource}</span>
                <span className="cantir-kv-key">Leaked Rows</span>
                <span className="cantir-kv-val">{lastProbeResult.leaked_rows}</span>
                {lastProbeResult.suppressed_bucket_count > 0 ? (
                  <>
                    <span className="cantir-kv-key">Suppressed</span>
                    <span className="cantir-kv-val">
                      {lastProbeResult.suppressed_bucket_count} bucket(s) &lt; k
                    </span>
                  </>
                ) : null}
                <span className="cantir-kv-key">Receipt ID</span>
                <span className="cantir-kv-val">{lastProbeResult.receipt.receipt_id}</span>
              </div>

              <p className="cantir-field-hint">{lastProbeResult.summary}</p>
            </div>
          ) : null}
        </section>

        <hr className="cantir-divider" />

        {/* ================================================================
            IMMUTABLE POLICY AUDIT RECEIPTS (Filterable ALL / ALLOW / DENY)
           ================================================================ */}
        <section className="cantir-stack" aria-label="Immutable PolicyAuditReceipt Stream">
          <div className="cantir-row-wrap">
            <span className="cantir-pane-title">PolicyAuditReceipt Log</span>
            <span className="cantir-spacer" />
            <div className="cantir-tabs" role="tablist" aria-label="Filter Audit Receipts">
              <button
                type="button"
                role="tab"
                aria-selected={receiptFilter === "ALL"}
                className={["cantir-tab", receiptFilter === "ALL" ? "cantir-tab--active" : ""]
                  .filter(Boolean)
                  .join(" ")}
                onClick={() => onChangeReceiptFilter("ALL")}
              >
                ALL <span className="cantir-tab-count">{receipts.length}</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={receiptFilter === "ALLOW"}
                className={["cantir-tab", receiptFilter === "ALLOW" ? "cantir-tab--active" : ""]
                  .filter(Boolean)
                  .join(" ")}
                onClick={() => onChangeReceiptFilter("ALLOW")}
              >
                ALLOW <span className="cantir-tab-count">{allowCount}</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={receiptFilter === "DENY"}
                className={["cantir-tab", receiptFilter === "DENY" ? "cantir-tab--active" : ""]
                  .filter(Boolean)
                  .join(" ")}
                onClick={() => onChangeReceiptFilter("DENY")}
              >
                DENY <span className="cantir-tab-count">{denyCount}</span>
              </button>
            </div>
          </div>

          {loadingReceipts ? (
            <div className="cantir-state-banner" data-state="loading" role="status">
              <div className="cantir-state-banner__content">
                <span className="cantir-state-banner__title">Loading PEP Audit Receipts…</span>
              </div>
            </div>
          ) : filteredReceipts.length === 0 ? (
            <div className="cantir-state-banner" data-state="empty">
              <div className="cantir-state-banner__content">
                <span className="cantir-state-banner__title">No Matching Policy Receipts</span>
                <span className="cantir-state-banner__detail">
                  Run a Red-Team Boundary Probe above or launch Stage 2 DE Alignment to generate
                  immutable SQLite PEP receipts.
                </span>
              </div>
            </div>
          ) : (
            <div className="cantir-receipt-list" role="list">
              {filteredReceipts.map((receipt) => (
                <article
                  key={receipt.receipt_id}
                  role="listitem"
                  className={`cantir-receipt-card ${receiptCardVariant(receipt)}`}
                >
                  <div className="cantir-receipt-header">
                    <span className={`cantir-receipt-decision ${receiptDecisionClass(receipt)}`}>
                      {receipt.decision.toUpperCase()}
                    </span>
                    <span className="cantir-tier-pill" data-tier={receipt.requested_tier}>
                      {receipt.requested_tier}
                    </span>
                  </div>

                  <div className="cantir-receipt-meta">
                    <span className="cantir-bu-badge" data-bu={receipt.bu_id}>
                      {formatBuLabel(receipt.bu_id)}
                    </span>
                    <span>{receipt.tool_name}</span>
                    <span>→ {receipt.target_resource}</span>
                  </div>

                  <div className="cantir-row-wrap">
                    <span className="cantir-k-badge">{receipt.reason_code}</span>
                    {receipt.dataset_sha256 ? (
                      <span
                        className="cantir-hash-chip"
                        title={receipt.dataset_sha256}
                      >
                        <span className="cantir-hash-chip__label">DATA</span>
                        <span className="cantir-hash-chip__digest">
                          {shortHash(receipt.dataset_sha256, 12)}
                        </span>
                      </span>
                    ) : null}
                    <span className="cantir-spacer" />
                    <span className="cantir-timeline-time">
                      {formatShortTime(receipt.created_at)}
                    </span>
                  </div>

                  {receipt.detail ? (
                    <p className="cantir-field-hint">{receipt.detail}</p>
                  ) : null}
                </article>
              ))}
            </div>
          )}
        </section>

        <hr className="cantir-divider" />

        {/* ================================================================
            LIVE SSE STEP TIMELINE
           ================================================================ */}
        <section className="cantir-stack" aria-label="Live SSE Step Timeline">
          <div className="cantir-row">
            <span className="cantir-pane-title">Live SSE Event Timeline</span>
            <span className="cantir-tab-count">{events.length}</span>
          </div>

          {events.length === 0 ? (
            <div className="cantir-state-banner" data-state="empty">
              <div className="cantir-state-banner__content">
                <span className="cantir-state-banner__title">Awaiting Workspace Events</span>
                <span className="cantir-state-banner__detail">
                  Live events from <code className="cantir-mono">/events</code> stream here in real
                  time.
                </span>
              </div>
            </div>
          ) : (
            <div className="cantir-timeline" role="log" aria-live="polite">
              {[...events].reverse().map((ev) => (
                <div key={`${ev.seq}-${ev.event_id}`} className="cantir-timeline-item">
                  <div className="cantir-timeline-rail">
                    <span className={timelineDotClass(ev)} />
                    <span className="cantir-timeline-line" />
                  </div>
                  <div className="cantir-timeline-card">
                    <div className="cantir-timeline-head">
                      <span className="cantir-timeline-actor">
                        #{ev.seq} · {ev.bu_id ? formatBuLabel(ev.bu_id) : ev.phase}
                      </span>
                      <span className="cantir-timeline-time">
                        {formatShortTime(ev.created_at)}
                      </span>
                    </div>
                    <strong style={{ fontSize: "12px" }}>{ev.title}</strong>
                    {ev.detail ? (
                      <p className="cantir-timeline-body">{ev.detail}</p>
                    ) : null}
                    <div className="cantir-row-wrap">
                      <span className="cantir-k-badge">{ev.event_type}</span>
                      {ev.execution_mode ? (
                        <span className="cantir-ro-badge">{ev.execution_mode}</span>
                      ) : null}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </aside>
  );
}

export default AuditAndProbeRail;
