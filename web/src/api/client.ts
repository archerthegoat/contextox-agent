import createClient, { type Client } from "openapi-fetch";

import type { components, paths } from "../generated/api";

// ---------------------------------------------------------------------------
// Re-exported OpenAPI Schema Types (Single Source of Truth: generated/api.ts)
// ---------------------------------------------------------------------------

export type Schemas = components["schemas"];

export type Workspace = Schemas["Workspace"];
export type WorkspaceCreateRequest = Schemas["WorkspaceCreateRequest"];
export type WorkspaceListResponse = Schemas["WorkspaceListResponse"];
export type BusinessUnitRecord = Schemas["BusinessUnitRecord"];
export type DataSourceRecord = Schemas["DataSourceRecord"];
export type SourceListResponse = Schemas["SourceListResponse"];
export type SeedManifest = Schemas["SeedManifest"];
export type SeedWorkspaceRequest = Schemas["SeedWorkspaceRequest"];
export type SeedWorkspaceResponse = Schemas["SeedWorkspaceResponse"];

export type PhysicalAnomaly = Schemas["PhysicalAnomaly"];
export type PhysicalAnomalyReport = Schemas["PhysicalAnomalyReport"];
export type CleansingInspectRequest = Schemas["CleansingInspectRequest"];
export type CleansingInspectResponse = Schemas["CleansingInspectResponse"];
export type CleansingPlanRecord = Schemas["CleansingPlanRecord"];
export type CleansingPlanListResponse = Schemas["CleansingPlanListResponse"];
export type CleansingProposeRequest = Schemas["CleansingProposeRequest"];
export type CleansingCompileRequest = Schemas["CleansingCompileRequest"];
export type CleansingCompileResponse = Schemas["CleansingCompileResponse"];
export type CompiledSilverResult = Schemas["CompiledSilverResult"];
export type DryRunDelta = Schemas["DryRunDelta"];

export type DeMissionRecord = Schemas["DeMissionRecord"];
export type DeMissionRunRequest = Schemas["DeMissionRunRequest"];
export type MissionListResponse = Schemas["MissionListResponse"];
export type CrossBuDeConflictReport = Schemas["CrossBuDeConflictReport"];
export type RevenueBridgeSummary = Schemas["RevenueBridgeSummary"];
export type MarketingBridgeSummary = Schemas["MarketingBridgeSummary"];
export type ChannelReconciliationRow = Schemas["ChannelReconciliationRow"];
export type SemanticConflictItem = Schemas["SemanticConflictItem"];
export type EvidenceAnchorRef = Schemas["EvidenceAnchorRef"];
export type DualBuAdjudicationRecord = Schemas["DualBuAdjudicationRecord"];
export type ApprovalReceiptRecord = Schemas["ApprovalReceiptRecord"];
export type AdjudicationSignRequest = Schemas["AdjudicationSignRequest"];
export type AdjudicationSignResponse = Schemas["AdjudicationSignResponse"];
export type SemanticContractVersion = Schemas["SemanticContractVersion"];
export type ContractListResponse = Schemas["ContractListResponse"];

export type PolicyAuditReceipt = Schemas["PolicyAuditReceipt"];
export type AuditReceiptListResponse = Schemas["AuditReceiptListResponse"];
export type RedTeamProbeRequest = Schemas["RedTeamProbeRequest"];
export type RedTeamProbeResponse = Schemas["RedTeamProbeResponse"];

export type HealthResponse = Schemas["HealthResponse"];
export type DoctorReport = Schemas["DoctorReport"];
export type DoctorCheckItem = Schemas["DoctorCheckItem"];
export type ModelSettingsResponse = Schemas["ModelSettingsResponse"];
export type ModelSettingsUpdateRequest = Schemas["ModelSettingsUpdateRequest"];
export type DeepSeekSettings = Schemas["DeepSeekSettings"];
export type ErrorResponse = Schemas["ErrorResponse"];
export type WorkspaceError = Schemas["WorkspaceError"];

export type BuId = BusinessUnitRecord["bu_id"];
export type OperatingBuId = "fin_bu" | "ecom_bu";
export type AccessTier = DataSourceRecord["access_tier"];
export type AccessStatus = DataSourceRecord["access_status"];
export type ExecutionMode = DeMissionRecord["execution_mode"];
export type MissionStatus = DeMissionRecord["status"];
export type RedTeamProbeKind = RedTeamProbeRequest["probe_kind"];

// ---------------------------------------------------------------------------
// Explicit Accessible Surface States (AGENTS.md mandatory contract)
// ---------------------------------------------------------------------------

export type UiSurfaceState =
  | "loading"
  | "empty"
  | "partial"
  | "blocked"
  | "failed"
  | "cancelled"
  | "stale"
  | "conflict"
  | "not-implemented";

export interface SurfaceNotice {
  state: UiSurfaceState;
  title: string;
  detail: string;
  code?: string;
  httpStatus?: number;
  requestId?: string;
}

// ---------------------------------------------------------------------------
// SSE Event Envelope (matches backend `RunEventEnvelope` in models.py)
// ---------------------------------------------------------------------------

export type SseConnectionState = "connected" | "reconnecting" | "disconnected";

export interface RunEventEnvelope {
  event_id: string;
  seq: number;
  workspace_id: string;
  mission_id?: string | null;
  bu_id?: BuId | null;
  execution_mode?: ExecutionMode | null;
  event_type: string;
  phase: string;
  title: string;
  detail: string;
  payload?: Record<string, unknown>;
  created_at: string;
}

export const KNOWN_SSE_EVENT_TYPES = [
  "workspace_created",
  "dataset_seeded",
  "cleansing_inspected",
  "cleansing_plan_proposed",
  "silver_views_compiled",
  "mission_started",
  "de_bridge_reconciled",
  "mission_waiting_for_human",
  "adjudication_signed",
  "contract_published",
  "mission_completed",
  "redteam_probe_blocked",
  "redteam_probe_allowed",
  "policy_audit",
] as const;

// ---------------------------------------------------------------------------
// Structured Fail-Closed API Error Extractor
// ---------------------------------------------------------------------------

export class ApiRequestError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId: string | null;
  readonly detail: Record<string, unknown> | null;
  readonly surfaceState: Extract<
    UiSurfaceState,
    "conflict" | "blocked" | "stale" | "failed" | "not-implemented"
  >;

  constructor(params: {
    status: number;
    code: string;
    message: string;
    requestId?: string | null;
    detail?: Record<string, unknown> | null;
  }) {
    super(params.message);
    this.name = "ApiRequestError";
    this.status = params.status;
    this.code = params.code;
    this.requestId = params.requestId ?? null;
    this.detail = params.detail ?? null;
    this.surfaceState = classifyApiErrorState(params.status, params.code);
  }
}

export function classifyApiErrorState(
  status: number,
  code: string,
): Extract<UiSurfaceState, "conflict" | "blocked" | "stale" | "failed" | "not-implemented"> {
  const normalized = code.toLowerCase();
  if (status === 501 || normalized.includes("not_implemented")) {
    return "not-implemented";
  }
  if (
    normalized.includes("stale") ||
    normalized.includes("hash_mismatch") ||
    normalized.includes("version_mismatch") ||
    normalized.includes("superseded")
  ) {
    return "stale";
  }
  if (
    status === 403 ||
    normalized.includes("denied") ||
    normalized.includes("forbidden") ||
    normalized.includes("token") ||
    normalized.includes("silver_views_not_compiled") ||
    normalized.includes("workspace_not_seeded") ||
    normalized.includes("live_model_not_configured")
  ) {
    return "blocked";
  }
  if (status === 409 || normalized.includes("conflict")) {
    return "conflict";
  }
  return "failed";
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/**
 * Extracts a deterministic structured `ApiRequestError` from any `openapi-fetch`
 * error payload, FastAPI `ErrorResponse`, `WorkspaceError`, `HTTPValidationError`,
 * or network exception — preserving HTTP status, backend `code`, and `message`.
 */
export function extractApiError(
  error: unknown,
  response?: Response | { status?: number; statusText?: string } | null,
  fallbackMessage = "Request failed.",
): ApiRequestError {
  if (error instanceof ApiRequestError) {
    return error;
  }

  const status = typeof response?.status === "number" ? response.status : 0;

  if (isRecord(error)) {
    // Canonical ErrorResponse / WorkspaceError envelope
    if (typeof error.code === "string" && typeof error.message === "string") {
      return new ApiRequestError({
        status: status || 500,
        code: error.code,
        message: error.message,
        requestId: typeof error.request_id === "string" ? error.request_id : null,
        detail: isRecord(error.detail) ? error.detail : null,
      });
    }

    // FastAPI HTTPValidationError envelope
    if (Array.isArray(error.detail) && error.detail.length > 0) {
      const parts = error.detail
        .map((item) => {
          if (!isRecord(item)) return String(item);
          const loc = Array.isArray(item.loc) ? item.loc.join(".") : "";
          const msg = typeof item.msg === "string" ? item.msg : "Invalid value";
          return loc ? `${loc}: ${msg}` : msg;
        })
        .join("; ");
      return new ApiRequestError({
        status: status || 422,
        code: "validation_error",
        message: parts || fallbackMessage,
      });
    }

    if (typeof error.detail === "string") {
      return new ApiRequestError({
        status: status || 500,
        code: `http_${status || 500}`,
        message: error.detail,
      });
    }

    if (typeof error.message === "string") {
      return new ApiRequestError({
        status: status || 500,
        code: typeof error.code === "string" ? error.code : `http_${status || 500}`,
        message: error.message,
      });
    }
  }

  if (error instanceof Error) {
    return new ApiRequestError({
      status,
      code: status > 0 ? `http_${status}` : "network_error",
      message: error.message || fallbackMessage,
    });
  }

  return new ApiRequestError({
    status,
    code: status > 0 ? `http_${status}` : "unknown_error",
    message:
      typeof response?.statusText === "string" && response.statusText
        ? `${fallbackMessage} (${response.statusText})`
        : fallbackMessage,
  });
}

export function errorToSurfaceNotice(err: unknown, contextTitle?: string): SurfaceNotice {
  const apiErr = extractApiError(err);
  const defaultTitles: Record<ApiRequestError["surfaceState"], string> = {
    blocked: "Action Blocked by Policy or Precondition",
    conflict: "State Conflict Detected",
    stale: "Stale Version or Hash Mismatch",
    failed: "Request Failed",
    "not-implemented": "Feature Not Implemented in Demo v0.1",
  };
  return {
    state: apiErr.surfaceState,
    title: contextTitle ?? defaultTitles[apiErr.surfaceState],
    detail: apiErr.message,
    code: apiErr.code,
    httpStatus: apiErr.status || undefined,
    requestId: apiErr.requestId ?? undefined,
  };
}

// ---------------------------------------------------------------------------
// Typed `openapi-fetch` Client Factory & Endpoint Wrappers
// ---------------------------------------------------------------------------

export interface CantirClientOptions {
  baseUrl?: string;
  fetch?: typeof globalThis.fetch;
}

export function createRawOpenApiClient(options: CantirClientOptions = {}): Client<paths> {
  return createClient<paths>({
    baseUrl: options.baseUrl ?? "",
    fetch: options.fetch,
  });
}

function unwrapResponse<T>(
  result: { data?: T; error?: unknown; response: Response },
  fallbackMessage: string,
): T {
  if (result.error !== undefined || result.data === undefined) {
    throw extractApiError(result.error, result.response, fallbackMessage);
  }
  return result.data;
}

export interface CantirApiClient {
  readonly raw: Client<paths>;
  readonly baseUrl: string;
  getHealth(): Promise<HealthResponse>;
  getDoctor(): Promise<DoctorReport>;
  getModelSettings(): Promise<ModelSettingsResponse>;
  updateModelSettings(body: ModelSettingsUpdateRequest): Promise<ModelSettingsResponse>;
  getDeepSeekSettings(): Promise<DeepSeekSettings>;
  saveDeepSeekKey(sessionToken: string, apiKey: string): Promise<DeepSeekSettings>;
  removeDeepSeekKey(sessionToken: string): Promise<DeepSeekSettings>;
  listWorkspaces(): Promise<WorkspaceListResponse>;
  createWorkspace(body: WorkspaceCreateRequest): Promise<Workspace>;
  getWorkspace(wsId: string): Promise<Workspace>;
  seedWorkspace(wsId: string, body?: SeedWorkspaceRequest): Promise<SeedWorkspaceResponse>;
  listSources(wsId: string, actorBu: BuId): Promise<SourceListResponse>;
  inspectCleansing(wsId: string, buId: OperatingBuId): Promise<CleansingInspectResponse>;
  proposeCleansing(
    wsId: string,
    body: CleansingProposeRequest,
  ): Promise<CleansingPlanRecord>;
  listCleansingPlans(wsId: string): Promise<CleansingPlanListResponse>;
  compileCleansing(
    wsId: string,
    planId: string,
    body: CleansingCompileRequest,
  ): Promise<CleansingCompileResponse>;
  runDeAlignmentMission(
    wsId: string,
    body?: Partial<DeMissionRunRequest>,
  ): Promise<DeMissionRecord>;
  listMissions(wsId: string): Promise<MissionListResponse>;
  getMission(wsId: string, missionId: string): Promise<DeMissionRecord>;
  signAdjudication(
    wsId: string,
    ticketId: string,
    body: AdjudicationSignRequest,
  ): Promise<AdjudicationSignResponse>;
  listContracts(wsId: string): Promise<ContractListResponse>;
  listAuditReceipts(wsId: string, limit?: number): Promise<AuditReceiptListResponse>;
  runRedTeamProbe(wsId: string, probeKind: RedTeamProbeKind): Promise<RedTeamProbeResponse>;
}

const DEFAULT_MISSION_OBJECTIVE =
  "Reconcile Qinglan Outdoor 2026-10 Cross-BU Revenue Bridge (GMV vs Valid Sales vs Net Revenue) and Accrued Marketing ROI across E-commerce BU and Finance BU without exposing PRIVATE_NEVER_CROSS rows.";

export function createCantirClient(options: CantirClientOptions = {}): CantirApiClient {
  const baseUrl = options.baseUrl ?? "";
  const raw = createRawOpenApiClient(options);

  return {
    raw,
    baseUrl,

    async getHealth() {
      const res = await raw.GET("/api/health");
      return unwrapResponse(res, "Failed to read service health.");
    },

    async getDoctor() {
      const res = await raw.GET("/api/doctor");
      return unwrapResponse(res, "Failed to run local doctor diagnostics.");
    },

    async getModelSettings() {
      const res = await raw.GET("/api/settings");
      return unwrapResponse(res, "Failed to load model settings.");
    },

    async updateModelSettings(body) {
      const res = await raw.PUT("/api/settings", { body });
      return unwrapResponse(res, "Failed to update model settings.");
    },

    async getDeepSeekSettings() {
      const res = await raw.GET("/api/local-settings/deepseek");
      return unwrapResponse(res, "Failed to inspect local DeepSeek Keychain status.");
    },

    async saveDeepSeekKey(sessionToken, apiKey) {
      const res = await raw.PUT("/api/local-settings/deepseek", {
        params: { header: { "X-ContextOx-Session": sessionToken } },
        body: { api_key: apiKey },
      });
      return unwrapResponse(res, "Failed to save API key to local macOS Keychain.");
    },

    async removeDeepSeekKey(sessionToken) {
      const res = await raw.DELETE("/api/local-settings/deepseek", {
        params: { header: { "X-ContextOx-Session": sessionToken } },
      });
      return unwrapResponse(res, "Failed to remove API key from local macOS Keychain.");
    },

    async listWorkspaces() {
      const res = await raw.GET("/api/workspaces");
      return unwrapResponse(res, "Failed to list workspaces.");
    },

    async createWorkspace(body) {
      const res = await raw.POST("/api/workspaces", { body });
      return unwrapResponse(res, "Failed to create workspace.");
    },

    async getWorkspace(wsId) {
      const res = await raw.GET("/api/workspaces/{ws_id}", {
        params: { path: { ws_id: wsId } },
      });
      return unwrapResponse(res, "Failed to load workspace.");
    },

    async seedWorkspace(wsId, body = { force: false, seed: 42 }) {
      const res = await raw.POST("/api/workspaces/{ws_id}/seed", {
        params: { path: { ws_id: wsId } },
        body,
      });
      return unwrapResponse(res, "Failed to seed Qinglan Outdoor 505,600-row dataset.");
    },

    async listSources(wsId, actorBu) {
      const res = await raw.GET("/api/workspaces/{ws_id}/sources", {
        params: {
          path: { ws_id: wsId },
          query: { actor_bu: actorBu },
        },
      });
      return unwrapResponse(res, "Failed to load BU-scoped data sources.");
    },

    async inspectCleansing(wsId, buId) {
      const res = await raw.POST("/api/workspaces/{ws_id}/cleansing/inspect", {
        params: { path: { ws_id: wsId } },
        body: { bu_id: buId },
      });
      return unwrapResponse(res, "Failed to inspect Zone 0 physical anomalies.");
    },

    async proposeCleansing(wsId, body) {
      const res = await raw.POST("/api/workspaces/{ws_id}/cleansing/propose", {
        params: { path: { ws_id: wsId } },
        body,
      });
      return unwrapResponse(res, "Failed to propose Zone 1 cleansing plan.");
    },

    async listCleansingPlans(wsId) {
      const res = await raw.GET("/api/workspaces/{ws_id}/cleansing/plans", {
        params: { path: { ws_id: wsId } },
      });
      return unwrapResponse(res, "Failed to list cleansing plans.");
    },

    async compileCleansing(wsId, planId, body) {
      const res = await raw.POST("/api/workspaces/{ws_id}/cleansing/{plan_id}/compile", {
        params: { path: { ws_id: wsId, plan_id: planId } },
        body,
      });
      return unwrapResponse(res, "Failed to compile read-only Zone 1 Silver views.");
    },

    async runDeAlignmentMission(wsId, body = {}) {
      const payload: DeMissionRunRequest = {
        objective: body.objective ?? DEFAULT_MISSION_OBJECTIVE,
        execution_mode: body.execution_mode ?? "deterministic_local",
        fiscal_month: body.fiscal_month ?? "2026-10",
        drift_month: body.drift_month ?? "2026-11",
      };
      const res = await raw.POST("/api/workspaces/{ws_id}/missions/de-alignment", {
        params: { path: { ws_id: wsId } },
        body: payload,
      });
      return unwrapResponse(res, "Failed to run Cross-BU DE Alignment mission.");
    },

    async listMissions(wsId) {
      const res = await raw.GET("/api/workspaces/{ws_id}/missions", {
        params: { path: { ws_id: wsId } },
      });
      return unwrapResponse(res, "Failed to load missions.");
    },

    async getMission(wsId, missionId) {
      const res = await raw.GET("/api/workspaces/{ws_id}/missions/{mission_id}", {
        params: { path: { ws_id: wsId, mission_id: missionId } },
      });
      return unwrapResponse(res, "Failed to load mission details.");
    },

    async signAdjudication(wsId, ticketId, body) {
      const res = await raw.POST("/api/workspaces/{ws_id}/adjudications/{ticket_id}/sign", {
        params: { path: { ws_id: wsId, ticket_id: ticketId } },
        body,
      });
      return unwrapResponse(res, "Failed to record BU adjudication signature.");
    },

    async listContracts(wsId) {
      const res = await raw.GET("/api/workspaces/{ws_id}/contracts", {
        params: { path: { ws_id: wsId } },
      });
      return unwrapResponse(res, "Failed to list published Semantic Contracts.");
    },

    async listAuditReceipts(wsId, limit = 200) {
      const res = await raw.GET("/api/workspaces/{ws_id}/audit-receipts", {
        params: {
          path: { ws_id: wsId },
          query: { limit },
        },
      });
      return unwrapResponse(res, "Failed to load immutable PEP audit receipts.");
    },

    async runRedTeamProbe(wsId, probeKind) {
      const res = await raw.POST("/api/workspaces/{ws_id}/redteam/probe", {
        params: { path: { ws_id: wsId } },
        body: { probe_kind: probeKind },
      });
      return unwrapResponse(res, "Failed to execute live Red-Team boundary probe.");
    },
  };
}

export const defaultApiClient: CantirApiClient = createCantirClient();

// ---------------------------------------------------------------------------
// SSE EventSource Helper (`/api/workspaces/{ws_id}/events`)
// ---------------------------------------------------------------------------

export interface WorkspaceEventStreamOptions {
  wsId: string;
  baseUrl?: string;
  afterSeq?: number;
  onEvent: (envelope: RunEventEnvelope) => void;
  onStatusChange?: (status: SseConnectionState) => void;
  eventSourceFactory?: (url: string) => EventSource;
}

export interface WorkspaceEventStreamHandle {
  readonly url: string;
  close(): void;
}

export function buildWorkspaceEventsUrl(
  wsId: string,
  afterSeq = 0,
  baseUrl = "",
): string {
  const prefix = baseUrl.endsWith("/") ? baseUrl.slice(0, -1) : baseUrl;
  const query = afterSeq > 0 ? `?after_seq=${encodeURIComponent(String(afterSeq))}` : "";
  return `${prefix}/api/workspaces/${encodeURIComponent(wsId)}/events${query}`;
}

export function parseRunEventEnvelope(rawData: string): RunEventEnvelope | null {
  try {
    const parsed: unknown = JSON.parse(rawData);
    if (!isRecord(parsed)) return null;
    if (
      typeof parsed.event_id !== "string" ||
      typeof parsed.seq !== "number" ||
      typeof parsed.workspace_id !== "string" ||
      typeof parsed.event_type !== "string" ||
      typeof parsed.title !== "string"
    ) {
      return null;
    }
    return {
      event_id: parsed.event_id,
      seq: parsed.seq,
      workspace_id: parsed.workspace_id,
      mission_id: typeof parsed.mission_id === "string" ? parsed.mission_id : null,
      bu_id:
        parsed.bu_id === "fin_bu" ||
        parsed.bu_id === "ecom_bu" ||
        parsed.bu_id === "federation_mediator"
          ? parsed.bu_id
          : null,
      execution_mode:
        parsed.execution_mode === "deterministic_local" || parsed.execution_mode === "dsh_live"
          ? parsed.execution_mode
          : null,
      event_type: parsed.event_type,
      phase: typeof parsed.phase === "string" ? parsed.phase : "runtime",
      title: parsed.title,
      detail: typeof parsed.detail === "string" ? parsed.detail : "",
      payload: isRecord(parsed.payload) ? parsed.payload : undefined,
      created_at:
        typeof parsed.created_at === "string" ? parsed.created_at : new Date().toISOString(),
    };
  } catch {
    return null;
  }
}

export function connectWorkspaceEvents(
  options: WorkspaceEventStreamOptions,
): WorkspaceEventStreamHandle {
  const url = buildWorkspaceEventsUrl(options.wsId, options.afterSeq ?? 0, options.baseUrl ?? "");
  const EventSourceCtor = options.eventSourceFactory
    ? options.eventSourceFactory
    : typeof globalThis.EventSource === "function"
      ? (targetUrl: string) => new globalThis.EventSource(targetUrl)
      : null;

  if (!EventSourceCtor) {
    options.onStatusChange?.("disconnected");
    return {
      url,
      close() {
        /* no-op in non-browser environments */
      },
    };
  }

  options.onStatusChange?.("reconnecting");
  const source = EventSourceCtor(url);
  let closed = false;
  let lastSeenSeq = options.afterSeq ?? 0;

  const handleMessage = (ev: Event) => {
    const msg = ev as MessageEvent<string>;
    if (typeof msg.data !== "string") return;
    const envelope = parseRunEventEnvelope(msg.data);
    if (!envelope) return;
    if (envelope.seq <= lastSeenSeq) return;
    lastSeenSeq = envelope.seq;
    options.onEvent(envelope);
  };

  source.onopen = () => {
    if (!closed) {
      options.onStatusChange?.("connected");
    }
  };

  source.onerror = () => {
    if (closed) return;
    // EventSource readyState: 0 CONNECTING (reconnecting), 2 CLOSED (disconnected)
    if (source.readyState === 2) {
      options.onStatusChange?.("disconnected");
    } else {
      options.onStatusChange?.("reconnecting");
    }
  };

  source.onmessage = handleMessage;
  for (const eventType of KNOWN_SSE_EVENT_TYPES) {
    source.addEventListener(eventType, handleMessage);
  }

  return {
    url,
    close() {
      if (closed) return;
      closed = true;
      source.onopen = null;
      source.onerror = null;
      source.onmessage = null;
      for (const eventType of KNOWN_SSE_EVENT_TYPES) {
        source.removeEventListener(eventType, handleMessage);
      }
      source.close();
      options.onStatusChange?.("disconnected");
    },
  };
}

// ---------------------------------------------------------------------------
// Shared Formatting & Lineage Utilities
// ---------------------------------------------------------------------------

export function shortHash(sha: string | null | undefined, len = 12): string {
  if (!sha) return "—";
  return sha.length > len ? `${sha.slice(0, len)}…` : sha;
}

export function formatWan(val: number, decimals = 0): string {
  return val.toLocaleString("en-US", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

export function formatCurrencyWan(val: number, decimals = 0): string {
  const absFormatted = formatWan(Math.abs(val), decimals);
  return val < 0 ? `-¥${absFormatted}` : `¥${absFormatted}`;
}

export function formatSignedCurrencyWan(val: number, decimals = 0): string {
  const absFormatted = formatWan(Math.abs(val), decimals);
  if (val < 0) return `-¥${absFormatted}`;
  if (val > 0) return `+¥${absFormatted}`;
  return `¥${absFormatted}`;
}

export function formatInt(val: number): string {
  return val.toLocaleString("en-US");
}

export function formatBuLabel(bu: BuId): string {
  switch (bu) {
    case "fin_bu":
      return "Finance BU";
    case "ecom_bu":
      return "E-commerce BU";
    case "federation_mediator":
      return "Federation Exec";
  }
}

export function inferSourceEngine(tableName: string, format: "parquet" | "csv"): "ClickHouse" | "Postgres" | "Excel" {
  if (tableName.startsWith("ods_ch_")) {
    return "ClickHouse";
  }
  if (format === "csv" || tableName.startsWith("fin_") || tableName.startsWith("dim_")) {
    return "Excel";
  }
  return "Postgres";
}
