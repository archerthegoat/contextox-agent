import { useState, type FormEvent } from "react";

import {
  formatBuLabel,
  formatInt,
  inferSourceEngine,
  shortHash,
  type AccessStatus,
  type AccessTier,
  type BuId,
  type DataSourceRecord,
  type SemanticContractVersion,
  type Workspace,
} from "../api/client";

export interface SourcesRailProps {
  workspaces: Workspace[];
  activeWorkspace: Workspace | null;
  actorBu: BuId;
  sources: DataSourceRecord[];
  contracts: SemanticContractVersion[];
  selectedSourceId: string | null;
  loadingWorkspaces: boolean;
  loadingSources: boolean;
  seeding: boolean;
  creatingWorkspace: boolean;
  onSelectWorkspace: (wsId: string) => void;
  onCreateWorkspace: (payload: {
    name: string;
    enterprise_name: string;
    description: string;
  }) => Promise<void> | void;
  onSeedWorkspace: () => Promise<void> | void;
  onSelectSource: (sourceId: string | null) => void;
}

const ACCESS_STATUS_META: Record<
  AccessStatus,
  { label: string; stateAttr: "pass" | "partial" | "loading" | "failed" }
> = {
  ALLOWED_RAW: { label: "ALLOWED_RAW", stateAttr: "pass" },
  GATED: { label: "GATED", stateAttr: "partial" },
  AGGREGATE_ONLY: { label: "AGGREGATE_ONLY", stateAttr: "loading" },
  DENIED: { label: "DENIED", stateAttr: "failed" },
};

const TIER_SHORT_LABELS: Record<AccessTier, string> = {
  PRIVATE_NEVER_CROSS: "PRIVATE_NEVER_CROSS",
  ELEVATION_GATED: "ELEVATION_GATED",
  BOUNDARY_AGGREGATE: "BOUNDARY_AGGREGATE",
  SHARED_CONTRACT: "SHARED_CONTRACT",
};

export function formatContractBadgeVersion(version: string): string {
  const clean = version.trim().replace(/^v/i, "");
  if (clean === "1.0.0") return "v1.0";
  return clean.startsWith("v") ? clean : `v${clean}`;
}

export function SourcesRail({
  workspaces,
  activeWorkspace,
  actorBu,
  sources,
  contracts,
  selectedSourceId,
  loadingWorkspaces,
  loadingSources,
  seeding,
  creatingWorkspace,
  onSelectWorkspace,
  onCreateWorkspace,
  onSeedWorkspace,
  onSelectSource,
}: SourcesRailProps) {
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [wsName, setWsName] = useState("");
  const [enterpriseName, setEnterpriseName] = useState("Qinglan Outdoor (青岚轻户外)");
  const [description, setDescription] = useState("");
  const [validationError, setValidationError] = useState<string | null>(null);

  const finSources = sources.filter((s) => s.bu_id === "fin_bu");
  const ecomSources = sources.filter((s) => s.bu_id === "ecom_bu");
  const selectedSource = sources.find((s) => s.source_id === selectedSourceId) ?? null;

  async function handleCreateSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = wsName.trim();
    if (trimmed.length < 2) {
      setValidationError("Workspace name must be at least 2 characters.");
      return;
    }
    setValidationError(null);
    await onCreateWorkspace({
      name: trimmed,
      enterprise_name: enterpriseName.trim() || "Qinglan Outdoor (青岚轻户外)",
      description: description.trim(),
    });
    setWsName("");
    setDescription("");
    setShowCreateForm(false);
  }

  function renderSourceGroup(buId: "fin_bu" | "ecom_bu", title: string, items: DataSourceRecord[]) {
    const buRecord = activeWorkspace?.business_units?.find((b) => b.bu_id === buId);
    const totalRows = items.reduce((sum, s) => sum + s.row_count, 0);

    return (
      <section className="cantir-bu-group" aria-label={`${title} Zone 0 Sources`}>
        <div className="cantir-bu-group-header">
          <div className="cantir-row">
            <span className="cantir-bu-badge" data-bu={buId}>
              {title}
            </span>
            {buRecord?.silver_compiled ? (
              <span className="cantir-ro-badge" title="Zone 1 Silver Views Compiled Read-Only">
                Silver RO
              </span>
            ) : null}
          </div>
          <span className="cantir-source-rows">
            {items.length} tbl · {formatInt(totalRows)} rows
          </span>
        </div>

        <div className="cantir-source-list" role="list">
          {items.map((src) => {
            const engine = inferSourceEngine(src.table_name, src.format);
            const statusMeta = ACCESS_STATUS_META[src.access_status];
            const isLocked =
              src.access_status === "DENIED" || src.access_tier === "PRIVATE_NEVER_CROSS";
            const isSelected = src.source_id === selectedSourceId;

            return (
              <button
                key={src.source_id}
                type="button"
                role="listitem"
                aria-pressed={isSelected}
                className={[
                  "cantir-source-item",
                  isSelected ? "cantir-source-item--selected" : "",
                  isLocked ? "cantir-source-item--locked" : "",
                ]
                  .filter(Boolean)
                  .join(" ")}
                onClick={() => onSelectSource(isSelected ? null : src.source_id)}
              >
                <div className="cantir-source-head">
                  <span className="cantir-source-name" title={src.table_name}>
                    {src.table_name}
                  </span>
                  <span className="cantir-source-rows">{formatInt(src.row_count)}</span>
                </div>

                <div className="cantir-source-meta">
                  <span className="cantir-ro-badge" title={`Read-only ${engine} adapter (${src.format})`}>
                    {engine}
                  </span>
                  <span
                    className="cantir-tier-pill"
                    data-tier={src.access_tier}
                    title={`Zone 0 tier: ${src.access_tier}`}
                  >
                    {TIER_SHORT_LABELS[src.access_tier]}
                  </span>
                </div>

                <div className="cantir-source-meta">
                  <span
                    className="cantir-state-badge"
                    data-state={statusMeta.stateAttr}
                    data-access-status={src.access_status}
                    title={src.access_reason}
                  >
                    {statusMeta.label}
                  </span>
                  <span className="cantir-k-badge" title="Source read-only & k-anonymity floor">
                    {src.silver_compiled ? "Silver ✓" : "Zone 0 RO"}
                  </span>
                </div>
              </button>
            );
          })}
        </div>
      </section>
    );
  }

  return (
    <aside className="cantir-rail-left" aria-label="Workspaces, Zone 0 Sources, and Semantic Contracts">
      <div className="cantir-pane-header">
        <div>
          <div className="cantir-pane-title">BU Sources &amp; Tier Locks</div>
          <div className="cantir-pane-subtitle">
            Viewing as <strong>{formatBuLabel(actorBu)}</strong>
          </div>
        </div>
        <button
          type="button"
          className="cantir-btn cantir-btn--xs cantir-btn--secondary"
          onClick={() => setShowCreateForm((prev) => !prev)}
          aria-expanded={showCreateForm}
        >
          {showCreateForm ? "Cancel" : "+ Workspace"}
        </button>
      </div>

      <div className="cantir-pane-body cantir-stack">
        {/* Workspace selector & inline create form */}
        <section className="cantir-stack" aria-label="Workspace Selector">
          <div className="cantir-field">
            <label className="cantir-field-label" htmlFor="cantir-rail-ws-select">
              Active Workspace
            </label>
            <select
              id="cantir-rail-ws-select"
              className="cantir-select"
              value={activeWorkspace?.workspace_id ?? ""}
              disabled={loadingWorkspaces || workspaces.length === 0}
              onChange={(e) => {
                if (e.target.value) onSelectWorkspace(e.target.value);
              }}
            >
              {workspaces.length === 0 ? (
                <option value="">No workspaces yet</option>
              ) : (
                workspaces.map((ws) => (
                  <option key={ws.workspace_id} value={ws.workspace_id}>
                    {ws.name} ({ws.seeded ? `${formatInt(ws.total_rows)} rows` : "unseeded"})
                  </option>
                ))
              )}
            </select>
          </div>

          {showCreateForm ? (
            <form className="cantir-card cantir-stack" onSubmit={handleCreateSubmit}>
              <div className="cantir-field">
                <label className="cantir-field-label" htmlFor="cantir-ws-name">
                  Workspace Name
                </label>
                <input
                  id="cantir-ws-name"
                  className="cantir-input"
                  type="text"
                  placeholder="e.g. Qinglan Oct-2026 Governance"
                  value={wsName}
                  onChange={(e) => setWsName(e.target.value)}
                  disabled={creatingWorkspace}
                  required
                />
              </div>
              <div className="cantir-field">
                <label className="cantir-field-label" htmlFor="cantir-ws-enterprise">
                  Enterprise
                </label>
                <input
                  id="cantir-ws-enterprise"
                  className="cantir-input"
                  type="text"
                  value={enterpriseName}
                  onChange={(e) => setEnterpriseName(e.target.value)}
                  disabled={creatingWorkspace}
                />
              </div>
              <div className="cantir-field">
                <label className="cantir-field-label" htmlFor="cantir-ws-desc">
                  Notes (optional)
                </label>
                <input
                  id="cantir-ws-desc"
                  className="cantir-input"
                  type="text"
                  placeholder="Demo v0.1 Cross-BU DE alignment"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  disabled={creatingWorkspace}
                />
              </div>
              {validationError ? (
                <p className="cantir-field-error" role="alert">
                  {validationError}
                </p>
              ) : null}
              <button
                type="submit"
                className="cantir-btn cantir-btn--primary cantir-btn--sm cantir-btn--block"
                disabled={creatingWorkspace}
              >
                {creatingWorkspace ? "Creating Workspace..." : "Create Isolated Workspace"}
              </button>
            </form>
          ) : null}
        </section>

        <hr className="cantir-divider" />

        {/* Empty / Loading / Seeded Sources View */}
        {loadingWorkspaces || loadingSources ? (
          <div className="cantir-stack" aria-busy="true">
            <div className="cantir-state-banner" data-state="loading" role="status">
              <div className="cantir-state-banner__content">
                <span className="cantir-state-banner__title">Loading BU-scoped sources</span>
                <span className="cantir-state-banner__detail">
                  Evaluating 4-tier PEP visibility for {formatBuLabel(actorBu)}…
                </span>
              </div>
            </div>
            <div className="cantir-skeleton cantir-skeleton-card" />
            <div className="cantir-skeleton cantir-skeleton-card" />
          </div>
        ) : !activeWorkspace ? (
          <div className="cantir-empty-state" data-state="empty">
            <span className="cantir-state-badge" data-state="empty">
              EMPTY
            </span>
            <h3>No Workspace Selected</h3>
            <p>
              Create a local isolated workspace to mount Finance BU &amp; E-commerce BU read-only
              sources.
            </p>
            <button
              type="button"
              className="cantir-btn cantir-btn--primary cantir-btn--sm"
              onClick={() => setShowCreateForm(true)}
            >
              Create First Workspace
            </button>
          </div>
        ) : sources.length === 0 ? (
          <div className="cantir-empty-state" data-state="empty">
            <span className="cantir-state-badge" data-state="empty">
              UNSEEDED
            </span>
            <h3>Zero Zone 0 Sources Mounted</h3>
            <p>
              Initialize the deterministic Qinglan Outdoor 11-table enterprise dirty dataset
              (ClickHouse, Postgres &amp; Excel ledgers, 13 months, 505,600 rows) into gitignored
              local storage.
            </p>
            <button
              type="button"
              className="cantir-btn cantir-btn--primary cantir-btn--sm cantir-btn--block"
              onClick={() => void onSeedWorkspace()}
              disabled={seeding}
            >
              {seeding
                ? "Seeding 505,600 Dirty Rows…"
                : "Seed 505,600-Row Dirty Dataset (finance-ecom-v2)"}
            </button>
          </div>
        ) : (
          <>
            <div className="cantir-row-wrap">
              <span className="cantir-k-badge">k-anonymity ≥ 10</span>
              <span className="cantir-ro-badge">Source DBs Read-Only</span>
              <span className="cantir-source-rows">
                {sources.length} tables · {formatInt(activeWorkspace.total_rows)} rows
              </span>
            </div>

            {renderSourceGroup("fin_bu", "Finance BU", finSources)}
            {renderSourceGroup("ecom_bu", "E-commerce BU", ecomSources)}

            {/* Selected source progressive disclosure inspector */}
            {selectedSource ? (
              <details className="cantir-disclosure" open>
                <summary>
                  <span>Source Inspector · {selectedSource.table_name}</span>
                  <span className="cantir-source-rows">{selectedSource.format.toUpperCase()}</span>
                </summary>
                <div className="cantir-disclosure-body cantir-stack">
                  <p className="cantir-field-hint">{selectedSource.description}</p>
                  <div className="cantir-kv-grid">
                    <span className="cantir-kv-key">Owner BU</span>
                    <span className="cantir-kv-val">{selectedSource.bu_id}</span>
                    <span className="cantir-kv-key">PEP Verdict</span>
                    <span className="cantir-kv-val">
                      {selectedSource.access_status} ({selectedSource.access_reason})
                    </span>
                    <span className="cantir-kv-key">Post-Silver Tier</span>
                    <span className="cantir-kv-val">{selectedSource.post_silver_tier}</span>
                    <span className="cantir-kv-key">File SHA-256</span>
                    <span className="cantir-kv-val" title={selectedSource.sha256}>
                      {shortHash(selectedSource.sha256, 18)}
                    </span>
                    <span className="cantir-kv-key">Restricted Cols</span>
                    <span className="cantir-kv-val">
                      {selectedSource.pii_columns && selectedSource.pii_columns.length > 0
                        ? selectedSource.pii_columns.join(", ")
                        : "None"}
                    </span>
                  </div>
                </div>
              </details>
            ) : null}
          </>
        )}

        <hr className="cantir-divider" />

        {/* Approved Cross-BU Semantic Contracts */}
        <section className="cantir-stack" aria-label="Published Semantic Contracts">
          <div className="cantir-row">
            <span className="cantir-pane-title">Semantic Contracts</span>
            <span className="cantir-tab-count">{contracts.length}</span>
          </div>

          {contracts.length === 0 ? (
            <div className="cantir-state-banner" data-state="empty">
              <div className="cantir-state-banner__content">
                <span className="cantir-state-banner__title">No Sealed Contracts Yet</span>
                <span className="cantir-state-banner__detail">
                  Requires Dual-BU cryptographic sign-off from both Finance BU and E-commerce BU.
                </span>
              </div>
            </div>
          ) : (
            <div className="cantir-stack">
              {contracts.map((contract) => (
                <article
                  key={contract.contract_id}
                  className="cantir-card cantir-stack"
                  aria-label={`Semantic Contract ${contract.contract_name}`}
                >
                  <div className="cantir-row">
                    <strong className="cantir-truncate" style={{ fontSize: "12.5px" }}>
                      {contract.contract_name}
                    </strong>
                    <span className="cantir-spacer" />
                    <span className="cantir-tier-pill" data-tier="SHARED_CONTRACT">
                      {formatContractBadgeVersion(contract.version)}
                    </span>
                  </div>
                  <div className="cantir-hash-chip cantir-hash-chip--verified" title={contract.payload_sha256}>
                    <span className="cantir-hash-chip__label">SHA-256</span>
                    <span className="cantir-hash-chip__digest">
                      {shortHash(contract.payload_sha256, 16)}
                    </span>
                  </div>
                  <div className="cantir-row-wrap">
                    <span className="cantir-state-badge" data-state="pass">
                      {contract.approval_receipts.length}/2 SIGNED
                    </span>
                    <span className="cantir-source-rows">{contract.fiscal_month}</span>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* 4-Tier Legend Footer */}
      <div className="cantir-pane-footer">
        <div className="cantir-tier-legend" aria-label="Access Tier Legend">
          <span className="cantir-tier-pill" data-tier="PRIVATE_NEVER_CROSS">
            PRIVATE
          </span>
          <span className="cantir-tier-pill" data-tier="ELEVATION_GATED">
            ELEVATION
          </span>
          <span className="cantir-tier-pill" data-tier="BOUNDARY_AGGREGATE">
            AGGREGATE
          </span>
          <span className="cantir-tier-pill" data-tier="SHARED_CONTRACT">
            CONTRACT
          </span>
        </div>
      </div>
    </aside>
  );
}

export default SourcesRail;
