import { useEffect, useState, type FormEvent } from "react";

import type {
  DeepSeekSettings,
  DoctorCheckItem,
  DoctorReport,
  ExecutionMode,
  ModelSettingsResponse,
  ModelSettingsUpdateRequest,
} from "../api/client";

export interface DoctorModalProps {
  open: boolean;
  report: DoctorReport | null;
  loading: boolean;
  errorMessage: string | null;
  onRefresh: () => Promise<void> | void;
  onClose: () => void;
}

export interface SettingsModalProps {
  open: boolean;
  settings: ModelSettingsResponse | null;
  deepSeekSettings: DeepSeekSettings | null;
  loading: boolean;
  saving: boolean;
  errorMessage: string | null;
  savedMessage: string | null;
  onSaveSettings: (payload: ModelSettingsUpdateRequest) => Promise<void> | void;
  onSaveKeychainKey?: (apiKey: string) => Promise<void> | void;
  onRemoveKeychainKey?: () => Promise<void> | void;
  onClose: () => void;
}

function doctorStatusToState(status: DoctorCheckItem["status"]): string {
  switch (status) {
    case "PASS":
      return "pass";
    case "WARN":
      return "partial";
    case "FAIL":
      return "failed";
    case "NOT RUN":
      return "not-run";
  }
}

export function DoctorModal({
  open,
  report,
  loading,
  errorMessage,
  onRefresh,
  onClose,
}: DoctorModalProps) {
  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const dshCheck = report?.checks.find((c) => c.check_id === "dsh_lockdown");
  const duckCheck = report?.checks.find((c) => c.check_id === "duckdb_engine");
  const sqliteCheck = report?.checks.find((c) => c.check_id === "sqlite_store");
  const mcpCheck = report?.checks.find((c) => c.check_id === "mcp_sdk");
  const lockdownVerified = dshCheck?.status === "PASS";

  return (
    <div
      className="cantir-modal-backdrop"
      role="presentation"
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 60,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        background: "rgba(4, 6, 10, 0.76)",
        padding: "16px",
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <dialog
        open
        className="cantir-dialog"
        aria-modal="true"
        aria-labelledby="cantir-doctor-title"
      >
        <div className="cantir-dialog-header">
          <div className="cantir-row">
            <h2 id="cantir-doctor-title">Cantir Runtime Doctor &amp; Lockdown Audit</h2>
            {report ? (
              <span
                className="cantir-state-badge"
                data-state={report.ok ? "pass" : "failed"}
              >
                {report.ok ? "PASS" : "FAIL"}
              </span>
            ) : null}
          </div>
          <button
            type="button"
            className="cantir-btn cantir-btn--ghost cantir-btn--sm"
            onClick={onClose}
            aria-label="Close Doctor dialog"
          >
            ✕
          </button>
        </div>

        <div className="cantir-dialog-body cantir-stack">
          {errorMessage ? (
            <div className="cantir-state-banner" data-state="failed" role="alert">
              <div className="cantir-state-banner__content">
                <span className="cantir-state-banner__title">Doctor Check Failed</span>
                <span className="cantir-state-banner__detail">{errorMessage}</span>
              </div>
            </div>
          ) : null}

          {loading && !report ? (
            <div className="cantir-state-banner" data-state="loading" role="status">
              <div className="cantir-state-banner__content">
                <span className="cantir-state-banner__title">Running Local Diagnostics…</span>
                <span className="cantir-state-banner__detail">
                  Verifying dsh Lockdown Patch, DuckDB, SQLite WAL, and loopback MCP SDK.
                </span>
              </div>
            </div>
          ) : null}

          {report ? (
            <>
              {/* Mandatory Security Lockdown Posture Strip */}
              <section className="cantir-card cantir-stack" aria-label="Lockdown Posture">
                <div className="cantir-pane-title">Declarative dsh Lockdown Posture</div>
                <div className="cantir-row-wrap">
                  <span
                    className="cantir-state-badge"
                    data-state={lockdownVerified ? "pass" : "failed"}
                  >
                    session-log-deepseek: OFF
                  </span>
                  <span
                    className="cantir-state-badge"
                    data-state={lockdownVerified ? "pass" : "failed"}
                  >
                    otel: OFF
                  </span>
                  <span
                    className="cantir-state-badge"
                    data-state={lockdownVerified ? "pass" : "failed"}
                  >
                    Zero Coding/Shell/FS Tools
                  </span>
                  <span
                    className="cantir-state-badge"
                    data-state={duckCheck?.status === "PASS" ? "pass" : "failed"}
                  >
                    DuckDB
                  </span>
                  <span
                    className="cantir-state-badge"
                    data-state={sqliteCheck?.status === "PASS" ? "pass" : "failed"}
                  >
                    SQLite WAL
                  </span>
                  <span
                    className="cantir-state-badge"
                    data-state={mcpCheck?.status === "PASS" ? "pass" : "failed"}
                  >
                    MCP SDK
                  </span>
                  <span
                    className="cantir-state-badge"
                    data-state={lockdownVerified ? "pass" : "failed"}
                  >
                    dsh Binary
                  </span>
                </div>

                <div className="cantir-kv-grid">
                  <span className="cantir-kv-key">Service</span>
                  <span className="cantir-kv-val">
                    {report.app_name} v{report.version}
                  </span>
                  <span className="cantir-kv-key">Bind Host</span>
                  <span className="cantir-kv-val">{report.bind_host} (loopback only)</span>
                  <span className="cantir-kv-key">Python Runtime</span>
                  <span className="cantir-kv-val">{report.python_version}</span>
                  <span className="cantir-kv-key">Data Directory</span>
                  <span className="cantir-kv-val">{report.data_dir}</span>
                </div>
              </section>

              {/* Detailed Check Items */}
              <section className="cantir-stack" aria-label="Doctor Checks">
                {report.checks.map((item) => (
                  <article key={item.check_id} className="cantir-card cantir-stack">
                    <div className="cantir-row">
                      <strong style={{ fontSize: "13px" }}>{item.label}</strong>
                      <span className="cantir-spacer" />
                      <span
                        className="cantir-state-badge"
                        data-state={doctorStatusToState(item.status)}
                      >
                        {item.status}
                      </span>
                    </div>
                    <p className="cantir-field-hint">{item.detail}</p>
                  </article>
                ))}
              </section>
            </>
          ) : null}
        </div>

        <div className="cantir-dialog-footer">
          <span className="cantir-field-hint">
            Loopback-only diagnostics · Zero secrets or telemetry transmitted
          </span>
          <div className="cantir-row">
            <button
              type="button"
              className="cantir-btn cantir-btn--secondary cantir-btn--sm"
              onClick={() => void onRefresh()}
              disabled={loading}
            >
              {loading ? "Checking…" : "Re-run Doctor"}
            </button>
            <button
              type="button"
              className="cantir-btn cantir-btn--sm"
              onClick={onClose}
            >
              Close
            </button>
          </div>
        </div>
      </dialog>
    </div>
  );
}

export function SettingsModal({
  open,
  settings,
  deepSeekSettings,
  loading,
  saving,
  errorMessage,
  savedMessage,
  onSaveSettings,
  onSaveKeychainKey,
  onRemoveKeychainKey,
  onClose,
}: SettingsModalProps) {
  const [provider, setProvider] = useState<"deepseek-official" | "openai-compatible">(
    settings?.provider ?? "deepseek-official",
  );
  const [model, setModel] = useState(settings?.model ?? "deepseek-chat");
  const [baseUrl, setBaseUrl] = useState(settings?.base_url ?? "");
  const [executionMode, setExecutionMode] = useState<ExecutionMode>(
    settings?.default_execution_mode ?? "deterministic_local",
  );
  const [newKeyInput, setNewKeyInput] = useState("");
  const [keyBusy, setKeyBusy] = useState(false);

  useEffect(() => {
    if (settings) {
      setProvider(settings.provider);
      setModel(settings.model);
      setBaseUrl(settings.base_url ?? "");
      setExecutionMode(settings.default_execution_mode);
    }
  }, [settings]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const keyConfigured = settings?.api_key_configured ?? false;
  const keyStatusLabel = keyConfigured ? "configured" : "missing";
  const keySourceLabel = settings?.api_key_source ?? "missing";

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await onSaveSettings({
      provider,
      model: model.trim() || "deepseek-chat",
      base_url: baseUrl.trim() ? baseUrl.trim() : null,
      default_execution_mode: executionMode,
    });
  }

  async function handleSaveKey() {
    if (!onSaveKeychainKey || !newKeyInput.trim()) return;
    setKeyBusy(true);
    try {
      const value = newKeyInput.trim();
      setNewKeyInput("");
      await onSaveKeychainKey(value);
    } finally {
      setKeyBusy(false);
    }
  }

  async function handleRemoveKey() {
    if (!onRemoveKeychainKey) return;
    setKeyBusy(true);
    try {
      await onRemoveKeychainKey();
    } finally {
      setKeyBusy(false);
    }
  }

  return (
    <div
      className="cantir-modal-backdrop"
      role="presentation"
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 60,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        background: "rgba(4, 6, 10, 0.76)",
        padding: "16px",
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <dialog
        open
        className="cantir-dialog"
        aria-modal="true"
        aria-labelledby="cantir-settings-title"
      >
        <div className="cantir-dialog-header">
          <div className="cantir-row">
            <h2 id="cantir-settings-title">Model &amp; Harness Settings</h2>
            <span
              className="cantir-state-badge"
              data-state={keyConfigured ? "pass" : "partial"}
              data-key-status={keyStatusLabel}
            >
              API Key: {keyStatusLabel}
            </span>
          </div>
          <button
            type="button"
            className="cantir-btn cantir-btn--ghost cantir-btn--sm"
            onClick={onClose}
            aria-label="Close Model Settings dialog"
          >
            ✕
          </button>
        </div>

        <div className="cantir-dialog-body cantir-stack">
          {errorMessage ? (
            <div className="cantir-state-banner" data-state="failed" role="alert">
              <div className="cantir-state-banner__content">
                <span className="cantir-state-banner__title">Settings Error</span>
                <span className="cantir-state-banner__detail">{errorMessage}</span>
              </div>
            </div>
          ) : null}

          {savedMessage ? (
            <div className="cantir-state-banner" data-state="pass" role="status">
              <div className="cantir-state-banner__content">
                <span className="cantir-state-banner__title">Settings Saved</span>
                <span className="cantir-state-banner__detail">{savedMessage}</span>
              </div>
            </div>
          ) : null}

          {loading && !settings ? (
            <div className="cantir-state-banner" data-state="loading" role="status">
              <div className="cantir-state-banner__content">
                <span className="cantir-state-banner__title">Loading Model Settings…</span>
                <span className="cantir-state-banner__detail">
                  Reading non-secret runtime configuration from 127.0.0.1.
                </span>
              </div>
            </div>
          ) : (
            <>
              {/* Non-Secret Credential Boundary Snapshot */}
              <section className="cantir-card cantir-stack" aria-label="Credential Boundary">
                <div className="cantir-row">
                  <span className="cantir-pane-title">Credential &amp; Security Boundary</span>
                  <span className="cantir-spacer" />
                  <span className="cantir-ro-badge">No Raw Secrets Exposed</span>
                </div>
                <div className="cantir-kv-grid">
                  <span className="cantir-kv-key">Credential State</span>
                  <span className="cantir-kv-val">{keyStatusLabel}</span>
                  <span className="cantir-kv-key">Credential Source</span>
                  <span className="cantir-kv-val">{keySourceLabel}</span>
                  <span className="cantir-kv-key">dsh Live Mode</span>
                  <span className="cantir-kv-val">
                    {settings?.dsh_live_ready ? "ready" : "blocked (missing API key)"}
                  </span>
                  <span className="cantir-kv-key">Lockdown Verified</span>
                  <span className="cantir-kv-val">
                    {settings?.lockdown_verified ? "true (68 plugins disabled)" : "false"}
                  </span>
                  <span className="cantir-kv-key">Upstream Telemetry</span>
                  <span className="cantir-kv-val">
                    {settings?.telemetry_disabled
                      ? "disabled (session-log-deepseek & otel OFF)"
                      : "check required"}
                  </span>
                </div>
              </section>

              {/* Non-Secret Provider & Execution Mode Form */}
              <form id="cantir-settings-form" className="cantir-stack" onSubmit={handleSubmit}>
                <div className="cantir-field">
                  <label className="cantir-field-label" htmlFor="cantir-provider-select">
                    Model Provider
                  </label>
                  <select
                    id="cantir-provider-select"
                    className="cantir-select"
                    value={provider}
                    disabled={saving}
                    onChange={(e) =>
                      setProvider(e.target.value as "deepseek-official" | "openai-compatible")
                    }
                  >
                    <option value="deepseek-official">DeepSeek Official (deepseek-chat)</option>
                    <option value="openai-compatible">OpenAI-Compatible Endpoint</option>
                  </select>
                </div>

                <div className="cantir-field">
                  <label className="cantir-field-label" htmlFor="cantir-model-input">
                    Model ID
                  </label>
                  <input
                    id="cantir-model-input"
                    className="cantir-input"
                    type="text"
                    value={model}
                    disabled={saving}
                    onChange={(e) => setModel(e.target.value)}
                    placeholder="deepseek-chat"
                  />
                </div>

                {provider === "openai-compatible" ? (
                  <div className="cantir-field">
                    <label className="cantir-field-label" htmlFor="cantir-baseurl-input">
                      OpenAI-Compatible Base URL
                    </label>
                    <input
                      id="cantir-baseurl-input"
                      className="cantir-input"
                      type="url"
                      value={baseUrl}
                      disabled={saving}
                      onChange={(e) => setBaseUrl(e.target.value)}
                      placeholder="https://api.example.com/v1"
                    />
                  </div>
                ) : null}

                <div className="cantir-field">
                  <label className="cantir-field-label" htmlFor="cantir-execmode-select">
                    Default Mission Execution Mode
                  </label>
                  <select
                    id="cantir-execmode-select"
                    className="cantir-select"
                    value={executionMode}
                    disabled={saving}
                    onChange={(e) => setExecutionMode(e.target.value as ExecutionMode)}
                  >
                    <option value="deterministic_local">
                      deterministic_local (Offline Silver Bridge — zero cloud call)
                    </option>
                    <option value="dsh_live">
                      dsh_live (3-Process DeepSeek Harness over Loopback MCP)
                    </option>
                  </select>
                  <span className="cantir-field-hint">
                    Deterministic local reconciliation and live model runs are always labeled
                    separately.
                  </span>
                </div>
              </form>

              {/* Bounded macOS Keychain Boundary */}
              {deepSeekSettings && onSaveKeychainKey ? (
                <section className="cantir-card cantir-stack" aria-label="Local Keychain Storage">
                  <div className="cantir-pane-title">Local macOS Keychain API Key</div>
                  <p className="cantir-field-hint">
                    Write-only credential input stored directly in macOS Keychain. Keys are never
                    displayed, logged, or returned by the API.
                  </p>
                  <div className="cantir-row">
                    <input
                      type="password"
                      className="cantir-input"
                      aria-label="Enter DeepSeek API key for macOS Keychain"
                      placeholder="sk-… (write-only, never echoed)"
                      autoComplete="off"
                      value={newKeyInput}
                      disabled={keyBusy || deepSeekSettings.busy}
                      onChange={(e) => setNewKeyInput(e.target.value)}
                    />
                    <button
                      type="button"
                      className="cantir-btn cantir-btn--secondary cantir-btn--sm"
                      disabled={keyBusy || !newKeyInput.trim() || deepSeekSettings.busy}
                      onClick={() => void handleSaveKey()}
                    >
                      Save Key
                    </button>
                    {deepSeekSettings.source === "keychain" && onRemoveKeychainKey ? (
                      <button
                        type="button"
                        className="cantir-btn cantir-btn--danger cantir-btn--sm"
                        disabled={keyBusy || deepSeekSettings.busy}
                        onClick={() => void handleRemoveKey()}
                      >
                        Remove
                      </button>
                    ) : null}
                  </div>
                </section>
              ) : null}
            </>
          )}
        </div>

        <div className="cantir-dialog-footer">
          <span className="cantir-field-hint">
            Secrets stay strictly in OS Keychain / env — never persisted in SQLite or prompts.
          </span>
          <div className="cantir-row">
            <button
              type="button"
              className="cantir-btn cantir-btn--sm"
              onClick={onClose}
            >
              Close
            </button>
            <button
              type="submit"
              form="cantir-settings-form"
              className="cantir-btn cantir-btn--primary cantir-btn--sm"
              disabled={saving || loading}
            >
              {saving ? "Saving…" : "Save Settings"}
            </button>
          </div>
        </div>
      </dialog>
    </div>
  );
}
