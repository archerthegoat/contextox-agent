import { useCallback, useEffect, useRef, useState } from "react";

import {
  connectWorkspaceEvents,
  defaultApiClient,
  errorToSurfaceNotice,
  formatBuLabel,
  formatInt,
  type BuId,
  type CantirApiClient,
  type CleansingPlanRecord,
  type DataSourceRecord,
  type DeMissionRecord,
  type DeepSeekSettings,
  type DoctorReport,
  type DualBuAdjudicationRecord,
  type ExecutionMode,
  type ModelSettingsResponse,
  type ModelSettingsUpdateRequest,
  type OperatingBuId,
  type PhysicalAnomalyReport,
  type PolicyAuditReceipt,
  type RedTeamProbeKind,
  type RedTeamProbeResponse,
  type RunEventEnvelope,
  type SemanticContractVersion,
  type SseConnectionState,
  type SurfaceNotice,
  type Workspace,
} from "./api/client";
import {
  AuditAndProbeRail,
  type AuditReceiptFilter,
} from "./components/AuditAndProbeRail";
import { CantirLogo } from "./components/CantirLogo";
import {
  DecisionCanvas,
  type CanvasModuleTab,
} from "./components/DecisionCanvas";
import { SourcesRail } from "./components/SourcesRail";
import { DoctorModal, SettingsModal } from "./components/SystemDialogs";

export type MobilePane = "sources" | "canvas" | "audit";

export const ACTOR_PERSONAS: readonly {
  buId: BuId;
  label: string;
  cssVariant: "finance" | "ecommerce" | "mediator";
}[] = [
  { buId: "fin_bu", label: "Finance BU", cssVariant: "finance" },
  { buId: "ecom_bu", label: "E-commerce BU", cssVariant: "ecommerce" },
  { buId: "federation_mediator", label: "Federation Exec", cssVariant: "mediator" },
] as const;

export function mergeEventEnvelope(
  existing: RunEventEnvelope[],
  incoming: RunEventEnvelope,
  maxItems = 150,
): RunEventEnvelope[] {
  if (existing.some((ev) => ev.seq === incoming.seq && ev.event_id === incoming.event_id)) {
    return existing;
  }
  const merged = [...existing, incoming].sort((a, b) => a.seq - b.seq);
  return merged.length > maxItems ? merged.slice(merged.length - maxItems) : merged;
}

export function deriveDoctorChipState(
  report: DoctorReport | null,
  error: string | null,
): { variant: "ok" | "degraded" | "error"; label: string } {
  if (error) return { variant: "error", label: "Doctor Error" };
  if (!report) return { variant: "degraded", label: "Doctor Checking…" };
  if (!report.ok) return { variant: "error", label: "Doctor FAIL" };
  const hasWarn = report.checks.some((c) => c.status === "WARN");
  if (hasWarn) return { variant: "degraded", label: "Doctor PASS (Warn)" };
  return { variant: "ok", label: "Doctor PASS" };
}

export interface WorkbenchInitialState {
  workspaces?: Workspace[];
  activeWorkspaceId?: string | null;
  actorBu?: BuId;
  sources?: DataSourceRecord[];
  anomalyReports?: Partial<Record<OperatingBuId, PhysicalAnomalyReport>>;
  cleansingPlans?: CleansingPlanRecord[];
  missions?: DeMissionRecord[];
  contracts?: SemanticContractVersion[];
  receipts?: PolicyAuditReceipt[];
  events?: RunEventEnvelope[];
  sseStatus?: SseConnectionState;
  lastProbeResult?: RedTeamProbeResponse | null;
  doctorReport?: DoctorReport | null;
  modelSettings?: ModelSettingsResponse | null;
  deepSeekSettings?: DeepSeekSettings | null;
  activeModule?: CanvasModuleTab;
  cleansingBu?: OperatingBuId;
  surfaceNotice?: SurfaceNotice | null;
  doctorOpen?: boolean;
  settingsOpen?: boolean;
  loadingWorkspaces?: boolean;
  loadingSources?: boolean;
  skipAutoLoad?: boolean;
}

export interface AppProps {
  apiClient?: CantirApiClient;
  initialState?: WorkbenchInitialState;
}

export function App({ apiClient = defaultApiClient, initialState }: AppProps = {}) {
  const [workspaces, setWorkspaces] = useState<Workspace[]>(initialState?.workspaces ?? []);
  const [activeWorkspaceId, setActiveWorkspaceId] = useState<string | null>(
    initialState?.activeWorkspaceId ?? initialState?.workspaces?.[0]?.workspace_id ?? null,
  );
  const [actorBu, setActorBu] = useState<BuId>(initialState?.actorBu ?? "fin_bu");
  const [sources, setSources] = useState<DataSourceRecord[]>(initialState?.sources ?? []);
  const [selectedSourceId, setSelectedSourceId] = useState<string | null>(null);
  const [anomalyReports, setAnomalyReports] = useState<
    Partial<Record<OperatingBuId, PhysicalAnomalyReport>>
  >(initialState?.anomalyReports ?? {});
  const [cleansingPlans, setCleansingPlans] = useState<CleansingPlanRecord[]>(
    initialState?.cleansingPlans ?? [],
  );
  const [missions, setMissions] = useState<DeMissionRecord[]>(initialState?.missions ?? []);
  const [contracts, setContracts] = useState<SemanticContractVersion[]>(
    initialState?.contracts ?? [],
  );
  const [receipts, setReceipts] = useState<PolicyAuditReceipt[]>(initialState?.receipts ?? []);
  const [receiptFilter, setReceiptFilter] = useState<AuditReceiptFilter>("ALL");
  const [events, setEvents] = useState<RunEventEnvelope[]>(initialState?.events ?? []);
  const [sseStatus, setSseStatus] = useState<SseConnectionState>(
    initialState?.sseStatus ?? "disconnected",
  );
  const [lastProbeResult, setLastProbeResult] = useState<RedTeamProbeResponse | null>(
    initialState?.lastProbeResult ?? null,
  );
  const [probingKind, setProbingKind] = useState<RedTeamProbeKind | null>(null);

  const [doctorReport, setDoctorReport] = useState<DoctorReport | null>(
    initialState?.doctorReport ?? null,
  );
  const [doctorLoading, setDoctorLoading] = useState(false);
  const [doctorError, setDoctorError] = useState<string | null>(null);
  const [doctorOpen, setDoctorOpen] = useState(initialState?.doctorOpen ?? false);

  const [modelSettings, setModelSettings] = useState<ModelSettingsResponse | null>(
    initialState?.modelSettings ?? null,
  );
  const [deepSeekSettings, setDeepSeekSettings] = useState<DeepSeekSettings | null>(
    initialState?.deepSeekSettings ?? null,
  );
  const [settingsLoading, setSettingsLoading] = useState(false);
  const [settingsSaving, setSettingsSaving] = useState(false);
  const [settingsError, setSettingsError] = useState<string | null>(null);
  const [settingsSavedMessage, setSettingsSavedMessage] = useState<string | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(initialState?.settingsOpen ?? false);

  const [activeModule, setActiveModule] = useState<CanvasModuleTab>(
    initialState?.activeModule ?? "de",
  );
  const [cleansingBu, setCleansingBu] = useState<OperatingBuId>(
    initialState?.cleansingBu ?? "ecom_bu",
  );
  const [selectedExecutionMode, setSelectedExecutionMode] =
    useState<ExecutionMode>("deterministic_local");
  const [surfaceNotice, setSurfaceNotice] = useState<SurfaceNotice | null>(
    initialState?.surfaceNotice ?? null,
  );

  const [loadingWorkspaces, setLoadingWorkspaces] = useState(
    initialState?.loadingWorkspaces ?? !initialState?.skipAutoLoad,
  );
  const [loadingSources, setLoadingSources] = useState(initialState?.loadingSources ?? false);
  const [loadingReceipts, setLoadingReceipts] = useState(false);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [wsMenuOpen, setWsMenuOpen] = useState(false);
  const [activeMobilePane, setActiveMobilePane] = useState<MobilePane>("canvas");

  const activeWorkspace =
    workspaces.find((ws) => ws.workspace_id === activeWorkspaceId) ?? null;
  const activeMission = missions.length > 0 ? missions[0] : null;
  const actorBuRef = useRef<BuId>(actorBu);
  actorBuRef.current = actorBu;

  const loadDoctor = useCallback(async () => {
    setDoctorLoading(true);
    setDoctorError(null);
    try {
      const report = await apiClient.getDoctor();
      setDoctorReport(report);
    } catch (err) {
      setDoctorError(errorToSurfaceNotice(err).detail);
    } finally {
      setDoctorLoading(false);
    }
  }, [apiClient]);

  const loadSettings = useCallback(async () => {
    setSettingsLoading(true);
    setSettingsError(null);
    try {
      const cfg = await apiClient.getModelSettings();
      setModelSettings(cfg);
      setSelectedExecutionMode(cfg.default_execution_mode);
      try {
        const ds = await apiClient.getDeepSeekSettings();
        setDeepSeekSettings(ds);
      } catch {
        // Optional macOS Keychain boundary may be unavailable on non-macOS hosts
        setDeepSeekSettings(null);
      }
    } catch (err) {
      setSettingsError(errorToSurfaceNotice(err).detail);
    } finally {
      setSettingsLoading(false);
    }
  }, [apiClient]);

  const loadSourcesForBu = useCallback(
    async (wsId: string, bu: BuId) => {
      setLoadingSources(true);
      try {
        const res = await apiClient.listSources(wsId, bu);
        setSources(res.sources);
      } catch (err) {
        setSurfaceNotice(errorToSurfaceNotice(err, "Failed to Load BU Sources"));
      } finally {
        setLoadingSources(false);
      }
    },
    [apiClient],
  );

  const loadReceipts = useCallback(
    async (wsId: string) => {
      setLoadingReceipts(true);
      try {
        const res = await apiClient.listAuditReceipts(wsId);
        setReceipts(res.receipts);
      } catch (err) {
        setSurfaceNotice(errorToSurfaceNotice(err, "Failed to Load PEP Audit Receipts"));
      } finally {
        setLoadingReceipts(false);
      }
    },
    [apiClient],
  );

  const loadWorkspaceBundle = useCallback(
    async (wsId: string, bu: BuId) => {
      setLoadingSources(true);
      setLoadingReceipts(true);
      try {
        const [ws, srcRes, plansRes, missionsRes, contractsRes, receiptsRes] = await Promise.all([
          apiClient.getWorkspace(wsId),
          apiClient.listSources(wsId, bu),
          apiClient.listCleansingPlans(wsId),
          apiClient.listMissions(wsId),
          apiClient.listContracts(wsId),
          apiClient.listAuditReceipts(wsId),
        ]);
        setWorkspaces((prev) =>
          prev.some((item) => item.workspace_id === ws.workspace_id)
            ? prev.map((item) => (item.workspace_id === ws.workspace_id ? ws : item))
            : [ws, ...prev],
        );
        setSources(srcRes.sources);
        setCleansingPlans(plansRes.plans);
        setMissions(missionsRes.missions);
        setContracts(contractsRes.contracts);
        setReceipts(receiptsRes.receipts);
      } catch (err) {
        setSurfaceNotice(errorToSurfaceNotice(err, "Failed to Hydrate Workspace"));
      } finally {
        setLoadingSources(false);
        setLoadingReceipts(false);
      }
    },
    [apiClient],
  );

  // Initial system & workspace hydration
  useEffect(() => {
    if (initialState?.skipAutoLoad) return;
    let cancelled = false;

    async function hydrate() {
      setLoadingWorkspaces(true);
      try {
        const [wsList] = await Promise.all([
          apiClient.listWorkspaces(),
          loadDoctor(),
          loadSettings(),
        ]);
        if (cancelled) return;
        setWorkspaces(wsList.workspaces);
        const firstId = wsList.workspaces[0]?.workspace_id ?? null;
        setActiveWorkspaceId((prev) =>
          prev && wsList.workspaces.some((w) => w.workspace_id === prev) ? prev : firstId,
        );
      } catch (err) {
        if (!cancelled) {
          setSurfaceNotice(errorToSurfaceNotice(err, "Unable to Connect to Local Cantir API"));
        }
      } finally {
        if (!cancelled) setLoadingWorkspaces(false);
      }
    }

    void hydrate();
    return () => {
      cancelled = true;
    };
  }, [apiClient, initialState?.skipAutoLoad, loadDoctor, loadSettings]);

  // Hydrate selected workspace + connect live SSE stream
  useEffect(() => {
    if (initialState?.skipAutoLoad) return;
    if (!activeWorkspaceId) {
      setSources([]);
      setCleansingPlans([]);
      setMissions([]);
      setContracts([]);
      setReceipts([]);
      setEvents([]);
      setAnomalyReports({});
      setLastProbeResult(null);
      setSseStatus("disconnected");
      return;
    }

    setEvents([]);
    setAnomalyReports({});
    setLastProbeResult(null);
    setSelectedSourceId(null);

    void loadWorkspaceBundle(activeWorkspaceId, actorBuRef.current);

    const stream = connectWorkspaceEvents({
      wsId: activeWorkspaceId,
      baseUrl: apiClient.baseUrl,
      onStatusChange: (status) => setSseStatus(status),
      onEvent: (envelope) => {
        setEvents((prev) => mergeEventEnvelope(prev, envelope));
      },
    });

    return () => {
      stream.close();
    };
  }, [activeWorkspaceId, apiClient.baseUrl, initialState?.skipAutoLoad, loadWorkspaceBundle]);

  // Dynamic BU Persona Switching (refreshes per-BU access badges immediately)
  const handleSwitchActorBu = useCallback(
    (nextBu: BuId) => {
      setActorBu(nextBu);
      if (nextBu === "fin_bu" || nextBu === "ecom_bu") {
        setCleansingBu(nextBu);
      }
      if (activeWorkspaceId && !initialState?.skipAutoLoad) {
        void loadSourcesForBu(activeWorkspaceId, nextBu);
      }
    },
    [activeWorkspaceId, initialState?.skipAutoLoad, loadSourcesForBu],
  );

  const handleCreateWorkspace = useCallback(
    async (payload: { name: string; enterprise_name: string; description: string }) => {
      setBusyAction("create_workspace");
      setSurfaceNotice(null);
      try {
        const ws = await apiClient.createWorkspace(payload);
        setWorkspaces((prev) => [ws, ...prev]);
        setActiveWorkspaceId(ws.workspace_id);
        setWsMenuOpen(false);
      } catch (err) {
        setSurfaceNotice(errorToSurfaceNotice(err, "Workspace Creation Failed"));
      } finally {
        setBusyAction(null);
      }
    },
    [apiClient],
  );

  const handleSeedWorkspace = useCallback(async () => {
    if (!activeWorkspaceId) return;
    setBusyAction("seed");
    setSurfaceNotice(null);
    try {
      const res = await apiClient.seedWorkspace(activeWorkspaceId, { force: false, seed: 42 });
      setWorkspaces((prev) =>
        prev.map((w) => (w.workspace_id === res.workspace.workspace_id ? res.workspace : w)),
      );
      await loadWorkspaceBundle(activeWorkspaceId, actorBuRef.current);
    } catch (err) {
      setSurfaceNotice(errorToSurfaceNotice(err, "Dataset Seeding Failed"));
    } finally {
      setBusyAction(null);
    }
  }, [activeWorkspaceId, apiClient, loadWorkspaceBundle]);

  const handleInspectCleansing = useCallback(
    async (buId: OperatingBuId) => {
      if (!activeWorkspaceId) return;
      setBusyAction(`inspect:${buId}`);
      setSurfaceNotice(null);
      try {
        const res = await apiClient.inspectCleansing(activeWorkspaceId, buId);
        setAnomalyReports((prev) => ({ ...prev, [buId]: res.report }));
      } catch (err) {
        setSurfaceNotice(errorToSurfaceNotice(err, `Zone 0 Inspection Failed (${buId})`));
      } finally {
        setBusyAction(null);
      }
    },
    [activeWorkspaceId, apiClient],
  );

  const handleProposeCleansing = useCallback(
    async (buId: OperatingBuId) => {
      if (!activeWorkspaceId) return;
      setBusyAction(`propose:${buId}`);
      setSurfaceNotice(null);
      try {
        const plan = await apiClient.proposeCleansing(activeWorkspaceId, {
          bu_id: buId,
          anomaly_ids: null,
        });
        setCleansingPlans((prev) => [
          plan,
          ...prev.filter((p) => p.plan_id !== plan.plan_id),
        ]);
      } catch (err) {
        setSurfaceNotice(errorToSurfaceNotice(err, `Cleansing Plan Proposal Failed (${buId})`));
      } finally {
        setBusyAction(null);
      }
    },
    [activeWorkspaceId, apiClient],
  );

  const handleCompileCleansing = useCallback(
    async (plan: CleansingPlanRecord) => {
      if (!activeWorkspaceId) return;
      setBusyAction(`compile:${plan.bu_id}`);
      setSurfaceNotice(null);
      try {
        await apiClient.compileCleansing(activeWorkspaceId, plan.plan_id, {
          bu_id: plan.bu_id,
          plan_sha256: plan.plan_sha256,
          approved_by: `${formatBuLabel(actorBuRef.current)} (local-simulated-bu-actor)`,
          expected_version: plan.version,
        });
        await loadWorkspaceBundle(activeWorkspaceId, actorBuRef.current);
      } catch (err) {
        setSurfaceNotice(errorToSurfaceNotice(err, `Silver Compilation Failed (${plan.bu_id})`));
      } finally {
        setBusyAction(null);
      }
    },
    [activeWorkspaceId, apiClient, loadWorkspaceBundle],
  );

  const handleRunDeAlignment = useCallback(
    async (mode: ExecutionMode) => {
      if (!activeWorkspaceId) return;
      setBusyAction("run_de_alignment");
      setSurfaceNotice(null);
      try {
        const mission = await apiClient.runDeAlignmentMission(activeWorkspaceId, {
          execution_mode: mode,
          fiscal_month: "2026-10",
          drift_month: "2026-11",
        });
        setMissions((prev) => [mission, ...prev.filter((m) => m.mission_id !== mission.mission_id)]);
        await loadReceipts(activeWorkspaceId);
      } catch (err) {
        setSurfaceNotice(errorToSurfaceNotice(err, "Cross-BU DE Alignment Blocked or Failed"));
      } finally {
        setBusyAction(null);
      }
    },
    [activeWorkspaceId, apiClient, loadReceipts],
  );

  const handleSignAdjudication = useCallback(
    async ({
      ticket,
      actorBu: signerBu,
      decision,
      note,
    }: {
      ticket: DualBuAdjudicationRecord;
      actorBu: OperatingBuId;
      decision: "approve" | "reject";
      note: string;
    }) => {
      if (!activeWorkspaceId) return;
      const cardKey = `${ticket.ticket_id}:${signerBu}`;
      setBusyAction(`sign:${cardKey}`);
      setSurfaceNotice(null);
      try {
        const res = await apiClient.signAdjudication(activeWorkspaceId, ticket.ticket_id, {
          actor_bu: signerBu,
          decision,
          version: ticket.version,
          payload_sha256: ticket.payload_sha256,
          note,
        });

        setMissions((prev) =>
          prev.map((m) => {
            if (m.mission_id !== res.adjudication.mission_id) return m;
            return {
              ...m,
              status: res.mission_status,
              adjudications: (m.adjudications ?? []).map((a) =>
                a.ticket_id === res.adjudication.ticket_id ? res.adjudication : a,
              ),
              published_contract_ids: res.published_contract
                ? Array.from(
                    new Set([...(m.published_contract_ids ?? []), res.published_contract.contract_id]),
                  )
                : m.published_contract_ids,
            };
          }),
        );

        if (res.published_contract) {
          const published = res.published_contract;
          setContracts((prev) => [
            published,
            ...prev.filter((c) => c.contract_id !== published.contract_id),
          ]);
        }

        await loadWorkspaceBundle(activeWorkspaceId, actorBuRef.current);
      } catch (err) {
        setSurfaceNotice(
          errorToSurfaceNotice(err, `Dual-BU Sign-Off Conflict or Rejection (${signerBu})`),
        );
      } finally {
        setBusyAction(null);
      }
    },
    [activeWorkspaceId, apiClient, loadWorkspaceBundle],
  );

  const handleRunRedTeamProbe = useCallback(
    async (kind: RedTeamProbeKind) => {
      if (!activeWorkspaceId) return;
      setProbingKind(kind);
      setSurfaceNotice(null);
      try {
        const result = await apiClient.runRedTeamProbe(activeWorkspaceId, kind);
        setLastProbeResult(result);
        await loadReceipts(activeWorkspaceId);
      } catch (err) {
        setSurfaceNotice(errorToSurfaceNotice(err, `Red-Team Probe Failed (${kind})`));
      } finally {
        setProbingKind(null);
      }
    },
    [activeWorkspaceId, apiClient, loadReceipts],
  );

  const handleSaveSettings = useCallback(
    async (payload: ModelSettingsUpdateRequest) => {
      setSettingsSaving(true);
      setSettingsError(null);
      setSettingsSavedMessage(null);
      try {
        const updated = await apiClient.updateModelSettings(payload);
        setModelSettings(updated);
        setSelectedExecutionMode(updated.default_execution_mode);
        setSettingsSavedMessage(
          `Updated provider=${updated.provider}, model=${updated.model}, mode=${updated.default_execution_mode}.`,
        );
      } catch (err) {
        setSettingsError(errorToSurfaceNotice(err).detail);
      } finally {
        setSettingsSaving(false);
      }
    },
    [apiClient],
  );

  const handleSaveKeychainKey = useCallback(
    async (apiKey: string) => {
      if (!deepSeekSettings) return;
      setSettingsError(null);
      setSettingsSavedMessage(null);
      try {
        const updatedDs = await apiClient.saveDeepSeekKey(deepSeekSettings.session_token, apiKey);
        setDeepSeekSettings(updatedDs);
        await loadSettings();
        setSettingsSavedMessage("API key stored in local macOS Keychain (never echoed).");
      } catch (err) {
        setSettingsError(errorToSurfaceNotice(err).detail);
      }
    },
    [apiClient, deepSeekSettings, loadSettings],
  );

  const handleRemoveKeychainKey = useCallback(async () => {
    if (!deepSeekSettings) return;
    setSettingsError(null);
    setSettingsSavedMessage(null);
    try {
      const updatedDs = await apiClient.removeDeepSeekKey(deepSeekSettings.session_token);
      setDeepSeekSettings(updatedDs);
      await loadSettings();
      setSettingsSavedMessage("Removed API key from local macOS Keychain.");
    } catch (err) {
      setSettingsError(errorToSurfaceNotice(err).detail);
    }
  }, [apiClient, deepSeekSettings, loadSettings]);

  const doctorChip = deriveDoctorChipState(doctorReport, doctorError);

  return (
    <>
    <div className="cantir-shell">
      {/* ====================================================================
          TOP NAVIGATION BAR
         ==================================================================== */}
      <header className="cantir-topbar">
        <div className="cantir-topbar-brand">
          <CantirLogo variant="lockup" size={24} theme="dark" />
          <span className="cantir-topbar-sep" aria-hidden="true" />
          <div className="cantir-workspace-switcher">
            <button
              type="button"
              className="cantir-workspace-trigger"
              aria-expanded={wsMenuOpen}
              aria-haspopup="listbox"
              onClick={() => setWsMenuOpen((prev) => !prev)}
            >
              <span className="cantir-workspace-dot" aria-hidden="true" />
              <span className="cantir-truncate">
                {activeWorkspace ? activeWorkspace.name : "No Workspace"}
              </span>
              <span aria-hidden="true">▾</span>
            </button>

            {wsMenuOpen ? (
              <div className="cantir-workspace-menu cantir-stack" role="listbox" aria-label="Switch Workspace">
                <div className="cantir-row">
                  <span className="cantir-pane-title">Local Workspaces (127.0.0.1)</span>
                  <span className="cantir-spacer" />
                  <button
                    type="button"
                    className="cantir-btn cantir-btn--ghost cantir-btn--xs"
                    onClick={() => setWsMenuOpen(false)}
                  >
                    ✕
                  </button>
                </div>
                {workspaces.length === 0 ? (
                  <div className="cantir-field-hint">
                    No workspaces yet. Create one in the left rail.
                  </div>
                ) : (
                  workspaces.map((ws) => (
                    <button
                      key={ws.workspace_id}
                      type="button"
                      role="option"
                      aria-selected={ws.workspace_id === activeWorkspaceId}
                      className={[
                        "cantir-workspace-item",
                        ws.workspace_id === activeWorkspaceId
                          ? "cantir-workspace-item--active"
                          : "",
                      ]
                        .filter(Boolean)
                        .join(" ")}
                      onClick={() => {
                        setActiveWorkspaceId(ws.workspace_id);
                        setWsMenuOpen(false);
                      }}
                    >
                      <div className="cantir-truncate">
                        <strong>{ws.name}</strong>
                        <div className="cantir-field-hint cantir-truncate">
                          {ws.enterprise_name}
                        </div>
                      </div>
                      <span className="cantir-source-rows">
                        {ws.seeded ? `${formatInt(ws.total_rows)} rows` : "empty"}
                      </span>
                    </button>
                  ))
                )}
              </div>
            ) : null}
          </div>
        </div>

        {/* BU Persona Switcher (`local-simulated-bu-actor`) */}
        <div className="cantir-topbar-context">
          <div
            className="cantir-actor-switcher"
            role="group"
            aria-label="BU Persona Switcher (local-simulated-bu-actor)"
          >
            <span
              className="cantir-actor-label"
              title="Single-host local demo BU-role simulation, never enterprise SSO"
            >
              local-simulated-bu-actor
            </span>
            {ACTOR_PERSONAS.map((persona) => {
              const isActive = actorBu === persona.buId;
              return (
                <button
                  key={persona.buId}
                  type="button"
                  aria-pressed={isActive}
                  className={[
                    "cantir-actor-btn",
                    `cantir-actor-btn--${persona.cssVariant}`,
                    isActive ? "cantir-actor-btn--active" : "",
                  ]
                    .filter(Boolean)
                    .join(" ")}
                  onClick={() => handleSwitchActorBu(persona.buId)}
                >
                  {persona.label}
                </button>
              );
            })}
          </div>
        </div>

        {/* Doctor & Settings Actions */}
        <div className="cantir-topbar-actions">
          <button
            type="button"
            className={`cantir-health-chip cantir-health-chip--${doctorChip.variant}`}
            onClick={() => {
              setDoctorOpen(true);
              if (!initialState?.skipAutoLoad) void loadDoctor();
            }}
          >
            <span aria-hidden="true">●</span>
            <span>{doctorChip.label}</span>
          </button>

          <button
            type="button"
            className="cantir-btn cantir-btn--sm"
            onClick={() => {
              setSettingsSavedMessage(null);
              setSettingsOpen(true);
              if (!initialState?.skipAutoLoad) void loadSettings();
            }}
          >
            Model Settings
          </button>
        </div>
      </header>

      {/* Mobile / Narrow-Viewport Pane Toggle (<900px) */}
      <nav className="cantir-mobile-nav" aria-label="Mobile Workbench Panes">
        {(
          [
            { id: "sources", label: `Sources (${sources.length})` },
            { id: "canvas", label: "Decision Canvas" },
            { id: "audit", label: `PEP & Audit (${receipts.length})` },
          ] as const
        ).map((pane) => (
          <button
            key={pane.id}
            type="button"
            className={[
              "cantir-tab",
              activeMobilePane === pane.id ? "cantir-tab--active" : "",
            ]
              .filter(Boolean)
              .join(" ")}
            onClick={() => setActiveMobilePane(pane.id)}
          >
            {pane.label}
          </button>
        ))}
      </nav>

      {/* ====================================================================
          3-COLUMN EXECUTIVE WORKBENCH GRID
         ==================================================================== */}
      <div className="cantir-workbench" data-active-pane={activeMobilePane}>
        <SourcesRail
          workspaces={workspaces}
          activeWorkspace={activeWorkspace}
          actorBu={actorBu}
          sources={sources}
          contracts={contracts}
          selectedSourceId={selectedSourceId}
          loadingWorkspaces={loadingWorkspaces}
          loadingSources={loadingSources}
          seeding={busyAction === "seed"}
          creatingWorkspace={busyAction === "create_workspace"}
          onSelectWorkspace={(id) => setActiveWorkspaceId(id)}
          onCreateWorkspace={handleCreateWorkspace}
          onSeedWorkspace={handleSeedWorkspace}
          onSelectSource={setSelectedSourceId}
        />

        <DecisionCanvas
          workspace={activeWorkspace}
          actorBu={actorBu}
          activeModule={activeModule}
          onSelectModule={setActiveModule}
          cleansingBu={cleansingBu}
          onSelectCleansingBu={setCleansingBu}
          anomalyReports={anomalyReports}
          cleansingPlans={cleansingPlans}
          activeMission={activeMission}
          contracts={contracts}
          modelSettings={modelSettings}
          selectedExecutionMode={selectedExecutionMode}
          onSelectExecutionMode={setSelectedExecutionMode}
          surfaceNotice={surfaceNotice}
          onDismissNotice={() => setSurfaceNotice(null)}
          onRefreshWorkspace={() => {
            if (activeWorkspaceId) {
              return loadWorkspaceBundle(activeWorkspaceId, actorBuRef.current);
            }
          }}
          onSeedWorkspace={handleSeedWorkspace}
          onInspectCleansing={handleInspectCleansing}
          onProposeCleansing={handleProposeCleansing}
          onCompileCleansing={handleCompileCleansing}
          onRunDeAlignment={handleRunDeAlignment}
          onSignAdjudication={handleSignAdjudication}
          busyAction={busyAction}
        />

        <AuditAndProbeRail
          workspaceId={activeWorkspaceId}
          sseStatus={sseStatus}
          events={events}
          receipts={receipts}
          receiptFilter={receiptFilter}
          onChangeReceiptFilter={setReceiptFilter}
          lastProbeResult={lastProbeResult}
          probingKind={probingKind}
          onRunProbe={handleRunRedTeamProbe}
          loadingReceipts={loadingReceipts}
        />
      </div>
    </div>

      {/* System Modals */}
      <DoctorModal
        open={doctorOpen}
        report={doctorReport}
        loading={doctorLoading}
        errorMessage={doctorError}
        onRefresh={loadDoctor}
        onClose={() => setDoctorOpen(false)}
      />

      <SettingsModal
        open={settingsOpen}
        settings={modelSettings}
        deepSeekSettings={deepSeekSettings}
        loading={settingsLoading}
        saving={settingsSaving}
        errorMessage={settingsError}
        savedMessage={settingsSavedMessage}
        onSaveSettings={handleSaveSettings}
        onSaveKeychainKey={handleSaveKeychainKey}
        onRemoveKeychainKey={handleRemoveKeychainKey}
        onClose={() => setSettingsOpen(false)}
      />
    </>
  );
}

export default App;
