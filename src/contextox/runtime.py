"""DeepSeek Harness Lockdown Patch builder/auditor, 3-process DshHarnessPool, and SSE EventBroker.

Security invariants:
- `profile="sdk"` + declarative Lockdown Patch disabling ALL 68 forbidden/unneeded plugins
  including `session-log-deepseek`, `otel`, `session-telemetry-otel`, `upstream-skills`,
  `mcp-resources`, and every coding/shell/fs/web/office/subagent/schedule/workflow tool.
- Retains only required Cordis DI services (`fs-sandbox`, `sandbox`, `sandbox-policy: read-only`,
  `deepseek-auth`) while disabling `tool-fs` and `tool-fs-search`.
- `skill-filesystem` strictly enforces `includeDefaultRoots: false`, `watch: false`, and an
  explicit repo-local `customSkillDirs` (ZERO host `~/.agents/skills` leakage).
- `mcp-manager` reads `CONTEXTOX_MCP_URL` and `CONTEXTOX_MCP_TOKEN` via `!!js process.env.*`
  so ephemeral HMAC capability tokens NEVER touch YAML or disk.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
from typing import Any, Callable
from uuid import uuid4

from deepseek_harness import (
    DeepSeekHarness,
    DeepSeekHarnessConfig,
    Notification,
    RunResult,
    UserQuestionAnswer,
    UserQuestionAnswerItem,
    UserQuestionRequest,
)

from contextox.models import (
    BU_TO_MCP_SCOPE,
    BuId,
    ExecutionMode,
    ProviderKind,
    RunEventEnvelope,
)
from contextox.policy import PolicyEngine
from contextox.store import GovernanceStore

# All 68 plugins explicitly disabled in the Cantir v2 Lockdown Patch (empirically verified
# against `dsh --profile sdk` with 0 warnings and tool surface limited to ask_user_question + skill + MCP).
LOCKDOWN_DISABLED_PLUGINS: tuple[str, ...] = (
    # Telemetry & external session upload (HARD MANDATE)
    "session-log-deepseek",
    "otel",
    "session-telemetry-otel",
    # External / upstream skill & plugin management
    "tool-plugin-manager",
    "plugin-manager",
    "plugin-package-inventory-deepseek",
    "plugin-recommendations",
    "creation-recommendations",
    "upstream-skills",
    # Remote / account / typert / workspace extras
    "typert",
    "typert-loader",
    "typert-gateway",
    "remote-access",
    "deepseek-account",
    "llm-deepseek-account",
    "cli-account",
    "connection",
    "file-upload",
    "workspace-dependencies",
    # Shell / subprocess / execution / jobs / permission
    "subprocess",
    "jobs",
    "bash-sandbox",
    "pwsh-sandbox",
    "permission",
    "shell-env",
    "tool-bash",
    "tool-pwsh",
    "tool-jobs",
    # Filesystem read/write/search & host instructions
    "fs-observation-policy",
    "tool-fs",
    "tool-fs-search",
    "agent-instructions",
    "file-reference-local",
    "deliverable-file-references",
    "attachment-local",
    # Web / search / fetch
    "web",
    "web-search-deepseek",
    "web-deepseek-api",
    "web-fetch-http",
    "tool-web",
    # Office / document / presentation
    "office-kit",
    "tool-document",
    "skill-office",
    "present",
    "action-cards",
    # Subagents / teams / PTC / workflows / schedules / cordis / goals / todo / plan
    "subagent",
    "agent-team",
    "tool-agent-team",
    "subagent-spawn-in-process",
    "subagent-fork-in-process",
    "tool-subagent-control",
    "tool-subagent",
    "tool-subagent-fork",
    "ptc-runtime",
    "workflow-ptc",
    "tool-workflow",
    "tool-registry-ptc",
    "schedule",
    "tool-schedule",
    "cordis-host-runner",
    "tool-cordis",
    "goal",
    "goal-round-driver",
    "command-goal",
    "tool-goal",
    "tool-todo",
    "plan-mode",
    # MCP generic resource readers (keep only explicit ContextOx PEP-guarded MCP tools)
    "mcp-resources",
)

# Minimum non-negotiable security plugins audited by `audit_lockdown_patch`.
MANDATORY_DISABLED_SECURITY_PLUGINS: frozenset[str] = frozenset(
    {
        "session-log-deepseek",
        "otel",
        "session-telemetry-otel",
        "upstream-skills",
        "mcp-resources",
        "tool-bash",
        "tool-pwsh",
        "tool-jobs",
        "bash-sandbox",
        "pwsh-sandbox",
        "permission",
        "cli-account",
        "subprocess",
        "tool-fs",
        "tool-fs-search",
        "tool-web",
        "tool-plugin-manager",
        "tool-document",
        "skill-office",
        "tool-schedule",
        "tool-cordis",
        "tool-subagent",
        "tool-subagent-fork",
        "tool-subagent-control",
        "tool-agent-team",
        "workflow-ptc",
        "tool-workflow",
        "present",
        "tool-todo",
        "tool-goal",
        "plan-mode",
        "agent-instructions",
    }
)

_TOKEN_LITERAL_RE = re.compile(r"Bearer\s+[A-Za-z0-9_-]{12,}\.[0-9a-fA-F]{32,}")


class LockdownAuditError(Exception):
    """Raised when a Lockdown Patch fails fail-closed security validation."""

    def __init__(self, violations: list[str]) -> None:
        self.violations = violations
        super().__init__("Lockdown patch failed audit: " + "; ".join(violations))


@dataclass(frozen=True)
class LockdownAuditResult:
    """Structured result from auditing a declarative `dsh` Lockdown Patch."""

    ok: bool
    disabled_count: int
    telemetry_disabled: bool
    coding_tools_disabled: bool
    skill_isolation_enforced: bool
    mcp_env_bound: bool
    violations: list[str] = field(default_factory=list)


def default_skill_directory() -> Path:
    """Resolve the repository-local `skills/` directory containing `de-semantic-profiler`."""
    return Path(__file__).resolve().parents[2] / "skills"


def resolve_dsh_launch_args() -> tuple[str, ...]:
    """Return the bundled `deepseek-harness-runtime-bin` launch command."""
    from deepseek_harness_runtime import resolve_bundled_launch_args

    return tuple(str(arg) for arg in resolve_bundled_launch_args())


def build_lockdown_patch(
    bu_id: BuId,
    skill_dir: Path | str,
    mcp_url: str | None = None,
    *,
    provider: ProviderKind = "deepseek-official",
    model: str = "deepseek-chat",
    base_url: str | None = None,
) -> list[dict[str, Any]]:
    """Build the declarative `dsh` overlay patch list for one BU-isolated subprocess.

    Note: `mcp_url` is accepted for metadata validation (`127.0.0.1` loopback check)
    while the rendered `mcp-manager` config always binds `!!js process.env.CONTEXTOX_MCP_URL`
    and `!!js "'Bearer ' + (process.env.CONTEXTOX_MCP_TOKEN || '')"` so neither secrets nor
    ephemeral HMAC tokens ever touch YAML.
    """
    if bu_id not in BU_TO_MCP_SCOPE:
        raise ValueError(f"Unsupported bu_id for Lockdown Patch: {bu_id!r}")
    if mcp_url is not None and not (
        mcp_url.startswith("http://127.0.0.1:") or mcp_url.startswith("http://127.0.0.1/")
    ):
        raise ValueError(f"MCP Gateway URL must bind strictly to 127.0.0.1 loopback, got: {mcp_url!r}")

    resolved_skill_dir = str(Path(skill_dir).expanduser().resolve())
    entries: list[dict[str, Any]] = [
        {"id": plugin_id, "disabled": True} for plugin_id in LOCKDOWN_DISABLED_PLUGINS
    ]

    # Retain Cordis DI sandbox services in strict read-only mode (while tool-fs stays disabled).
    entries.append(
        {
            "id": "sandbox-policy",
            "config": {
                "mode": "read-only",
            },
        }
    )

    # Strict skill isolation: ZERO host ~/.agents/skills discovery.
    entries.append(
        {
            "id": "skill-filesystem",
            "config": {
                "includeDefaultRoots": False,
                "watch": False,
                "customSkillDirs": [resolved_skill_dir],
            },
        }
    )

    # Loopback MCP Gateway binding via child process env (HMAC token NEVER written to YAML).
    entries.append(
        {
            "id": "mcp-manager",
            "config": {
                "servers": {
                    "contextox": {
                        "transport": "streamable-http",
                        "url": {"__js__": "process.env.CONTEXTOX_MCP_URL"},
                        "headers": {
                            "Authorization": {
                                "__js__": "\"'Bearer ' + (process.env.CONTEXTOX_MCP_TOKEN || '')\""
                            }
                        },
                    }
                }
            },
        }
    )

    # Provider / model configuration (API keys passed strictly via child env, never YAML).
    if provider == "openai-compatible":
        pi_cfg: dict[str, Any] = {
            "provider": "openai-compatible",
            "model": model,
        }
        if base_url:
            pi_cfg["baseUrl"] = base_url
        entries.append(
            {
                "id": "llm-pi-ai",
                "config": pi_cfg,
            }
        )
        entries.append(
            {
                "id": "agent-default-model",
                "config": {
                    "provider": "openai-compatible",
                    "model": model,
                },
            }
        )
    else:
        entries.append(
            {
                "id": "agent-default-model",
                "config": {
                    "provider": "deepseek-official",
                    "model": model,
                },
            }
        )

    return entries


def _yaml_scalar(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if value is None:
        return "null"
    if isinstance(value, dict) and set(value.keys()) == {"__js__"}:
        return f"!!js {value['__js__']}"
    return json.dumps(str(value), ensure_ascii=False)


def _render_yaml_mapping(mapping: dict[str, Any], indent: int) -> list[str]:
    lines: list[str] = []
    prefix = " " * indent
    for key, val in mapping.items():
        if isinstance(val, dict) and set(val.keys()) != {"__js__"}:
            lines.append(f"{prefix}{key}:")
            lines.extend(_render_yaml_mapping(val, indent + 2))
        elif isinstance(val, list):
            lines.append(f"{prefix}{key}:")
            for item in val:
                if isinstance(item, dict) and set(item.keys()) != {"__js__"}:
                    sub = _render_yaml_mapping(item, indent + 4)
                    if sub:
                        lines.append(f"{prefix}  - {sub[0].lstrip()}")
                        lines.extend(sub[1:])
                else:
                    lines.append(f"{prefix}  - {_yaml_scalar(item)}")
        else:
            lines.append(f"{prefix}{key}: {_yaml_scalar(val)}")
    return lines


def render_lockdown_patch_yaml(patch_doc: list[dict[str, Any]]) -> str:
    """Serialize a Lockdown Patch list into deterministic `dsh` overlay YAML (stdlib only)."""
    lines: list[str] = [
        "# Cantir (ContextOx v2) Declarative dsh Lockdown Patch",
        "# Telemetry disabled, coding/shell/fs/web/subagent tools disabled, zero secrets.",
    ]
    for entry in patch_doc:
        plugin_id = entry["id"]
        lines.append(f"- id: {plugin_id}")
        for key, val in entry.items():
            if key == "id":
                continue
            if isinstance(val, dict) and set(val.keys()) != {"__js__"}:
                lines.append(f"  {key}:")
                lines.extend(_render_yaml_mapping(val, 4))
            else:
                lines.append(f"  {key}: {_yaml_scalar(val)}")
    return "\n".join(lines) + "\n"


def audit_lockdown_patch(
    patch_doc: list[dict[str, Any]],
    *,
    rendered_yaml: str | None = None,
) -> LockdownAuditResult:
    """Fail-closed static audit of a declarative `dsh` Lockdown Patch."""
    violations: list[str] = []
    by_id: dict[str, dict[str, Any]] = {}
    for entry in patch_doc:
        pid = entry.get("id")
        if isinstance(pid, str):
            by_id[pid] = entry

    disabled_ids = {pid for pid, e in by_id.items() if e.get("disabled") is True}
    missing_security = sorted(MANDATORY_DISABLED_SECURITY_PLUGINS - disabled_ids)
    if missing_security:
        violations.append(f"Mandatory forbidden plugins not disabled: {', '.join(missing_security)}")

    telemetry_disabled = {"session-log-deepseek", "otel", "session-telemetry-otel"}.issubset(disabled_ids)
    coding_tools_disabled = {
        "tool-bash",
        "tool-pwsh",
        "tool-fs",
        "tool-fs-search",
        "tool-web",
        "tool-subagent",
        "tool-agent-team",
        "workflow-ptc",
        "mcp-resources",
    }.issubset(disabled_ids)

    sandbox_entry = by_id.get("sandbox-policy", {})
    sandbox_mode = sandbox_entry.get("config", {}).get("mode")
    if sandbox_mode != "read-only":
        violations.append(f"sandbox-policy mode must be 'read-only', got {sandbox_mode!r}")

    skill_cfg = by_id.get("skill-filesystem", {}).get("config", {})
    skill_isolation_enforced = (
        skill_cfg.get("includeDefaultRoots") is False
        and skill_cfg.get("watch") is False
        and isinstance(skill_cfg.get("customSkillDirs"), list)
        and len(skill_cfg.get("customSkillDirs", [])) >= 1
    )
    if not skill_isolation_enforced:
        violations.append(
            "skill-filesystem must set includeDefaultRoots=false, watch=false, and explicit customSkillDirs"
        )

    mcp_server_cfg = (
        by_id.get("mcp-manager", {})
        .get("config", {})
        .get("servers", {})
        .get("contextox", {})
    )
    url_expr = mcp_server_cfg.get("url")
    auth_expr = mcp_server_cfg.get("headers", {}).get("Authorization")
    mcp_env_bound = (
        mcp_server_cfg.get("transport") == "streamable-http"
        and isinstance(url_expr, dict)
        and url_expr.get("__js__") == "process.env.CONTEXTOX_MCP_URL"
        and isinstance(auth_expr, dict)
        and "CONTEXTOX_MCP_TOKEN" in str(auth_expr.get("__js__", ""))
    )
    if not mcp_env_bound:
        violations.append(
            "mcp-manager must bind streamable-http URL & Bearer Authorization strictly via process.env"
        )

    yaml_text = rendered_yaml if rendered_yaml is not None else render_lockdown_patch_yaml(patch_doc)
    if _TOKEN_LITERAL_RE.search(yaml_text):
        violations.append("Literal Bearer HMAC token detected in rendered Lockdown Patch YAML")
    if "sk-" in yaml_text:
        violations.append("Potential literal API secret ('sk-') detected in rendered Lockdown Patch YAML")

    return LockdownAuditResult(
        ok=(len(violations) == 0),
        disabled_count=len(disabled_ids),
        telemetry_disabled=telemetry_disabled,
        coding_tools_disabled=coding_tools_disabled,
        skill_isolation_enforced=skill_isolation_enforced,
        mcp_env_bound=mcp_env_bound,
        violations=violations,
    )


def verify_dsh_lockdown_with_binary(skill_dir: Path | None = None) -> tuple[bool, str]:
    """Run the bundled `dsh --profile sdk --patch ... --dump-config` to empirically verify Lockdown."""
    try:
        launch_args = resolve_dsh_launch_args()
    except Exception as exc:
        return False, f"Bundled dsh binary unavailable: {exc}"

    skills = skill_dir or default_skill_directory()
    patch_doc = build_lockdown_patch(
        "fin_bu",
        skills,
        "http://127.0.0.1:8765/mcp/bu-finance",
    )
    yaml_text = render_lockdown_patch_yaml(patch_doc)
    audit = audit_lockdown_patch(patch_doc, rendered_yaml=yaml_text)
    if not audit.ok:
        return False, f"Static Lockdown audit failed: {'; '.join(audit.violations)}"

    with tempfile.TemporaryDirectory(prefix="cantir_dsh_doctor_") as td:
        patch_file = Path(td) / "lockdown.yaml"
        patch_file.write_text(yaml_text, encoding="utf-8")
        try:
            proc = subprocess.run(
                [*launch_args, "--profile", "sdk", "--patch", str(patch_file), "--dump-config"],
                capture_output=True,
                text=True,
                timeout=15.0,
                check=False,
            )
        except Exception as exc:
            return False, f"dsh --dump-config invocation failed: {exc}"
        if proc.returncode != 0:
            return False, f"dsh --dump-config exited {proc.returncode}: {proc.stderr.strip()[:240]}"
        dumped = proc.stdout
        # Verify critical telemetry plugins resolved to disabled: true in the effective dump
        for required_off in ("session-log-deepseek", "otel", "session-telemetry-otel", "mcp-resources"):
            pattern = rf"- id:\s*{re.escape(required_off)}\b.*?(?=\n- id:|\Z)"
            match = re.search(pattern, dumped, flags=re.DOTALL)
            if not match or "disabled: true" not in match.group(0):
                return False, f"Effective dsh dump did not confirm {required_off}: disabled: true"
        if "includeDefaultRoots: false" not in dumped:
            return False, "Effective dsh dump did not confirm skill-filesystem includeDefaultRoots: false"
        return True, (
            f"dsh binary verified ({Path(launch_args[0]).name}); "
            f"{audit.disabled_count} plugins disabled, session-log-deepseek & otel OFF, host skill isolation ON."
        )


# ---------------------------------------------------------------------------
# Thread-Safe Asyncio SSE EventBroker
# ---------------------------------------------------------------------------


class EventBroker:
    """Persisted + live thread-safe SSE pub/sub broker keyed by `workspace_id`."""

    def __init__(self, store: GovernanceStore) -> None:
        self.store = store
        self._lock = threading.RLock()
        self._subscribers: dict[str, list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[RunEventEnvelope]]]] = {}

    def publish(
        self,
        *,
        workspace_id: str,
        event_type: str,
        phase: str,
        title: str,
        detail: str,
        mission_id: str | None = None,
        bu_id: BuId | None = None,
        execution_mode: ExecutionMode | None = None,
        payload: dict[str, Any] | None = None,
    ) -> RunEventEnvelope:
        """Persist event to SQLite `public_run_events` and fan out to live SSE subscribers."""
        envelope = self.store.append_run_event(
            workspace_id=workspace_id,
            event_type=event_type,
            phase=phase,
            title=title,
            detail=detail,
            mission_id=mission_id,
            bu_id=bu_id,
            execution_mode=execution_mode,
            payload=payload,
        )
        with self._lock:
            subs = list(self._subscribers.get(workspace_id, ()))
        for loop, queue in subs:
            try:
                if not loop.is_closed():
                    loop.call_soon_threadsafe(self._safe_put_nowait, queue, envelope)
            except RuntimeError:
                continue
        return envelope

    @staticmethod
    def _safe_put_nowait(queue: asyncio.Queue[RunEventEnvelope], item: RunEventEnvelope) -> None:
        if queue.full():
            try:
                queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        try:
            queue.put_nowait(item)
        except asyncio.QueueFull:
            pass

    def subscribe(self, workspace_id: str, *, maxsize: int = 256) -> asyncio.Queue[RunEventEnvelope]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[RunEventEnvelope] = asyncio.Queue(maxsize=maxsize)
        with self._lock:
            self._subscribers.setdefault(workspace_id, []).append((loop, queue))
        return queue

    def unsubscribe(self, workspace_id: str, queue: asyncio.Queue[RunEventEnvelope]) -> None:
        with self._lock:
            subs = self._subscribers.get(workspace_id)
            if not subs:
                return
            self._subscribers[workspace_id] = [(lp, q) for (lp, q) in subs if q is not queue]
            if not self._subscribers[workspace_id]:
                self._subscribers.pop(workspace_id, None)


# ---------------------------------------------------------------------------
# User Question Thread Bridge & 3-Process OS-Isolated DshHarnessPool
# ---------------------------------------------------------------------------


@dataclass
class PendingUserQuestion:
    """Thread-safe bridge waiting for a human answer to a `dsh` `ask_user_question` prompt."""

    request_id: str
    workspace_id: str
    bu_id: BuId
    questions: list[dict[str, Any]]
    event: threading.Event = field(default_factory=threading.Event)
    answer: UserQuestionAnswer | None = None


@dataclass
class _ManagedHarness:
    workspace_id: str
    bu_id: BuId
    harness: DeepSeekHarness
    root_dir: Path
    lockdown_path: Path
    mcp_url: str


class DshHarnessPool:
    """Manages 3 OS-isolated `DeepSeekHarness` subprocesses per workspace.

    Subprocesses (`bu-finance`, `bu-ecommerce`, `federation-mediator`) start lazily on demand
    with isolated `dsh_home`, empty `cwd`, isolated child `HOME`, audited Lockdown Patch,
    and ephemeral HMAC-SHA256 capability token injected strictly via child `env`.
    """

    def __init__(
        self,
        *,
        store: GovernanceStore,
        policy: PolicyEngine,
        events: EventBroker,
        mcp_base_url: str = "http://127.0.0.1:8765",
        skill_dir: Path | str | None = None,
        api_key_provider: Callable[[], str | None] | None = None,
    ) -> None:
        self.store = store
        self.policy = policy
        self.events = events
        self.mcp_base_url = mcp_base_url.rstrip("/")
        self.skill_dir = Path(skill_dir).resolve() if skill_dir else default_skill_directory()
        self._api_key_provider = api_key_provider
        self._lock = threading.RLock()
        self._pool: dict[tuple[str, BuId], _ManagedHarness] = {}
        self._pending_questions: dict[str, PendingUserQuestion] = {}
        self._runtime_root = Path(tempfile.mkdtemp(prefix="cantir_dsh_pool_"))
        self._active_runs = 0

    @property
    def busy(self) -> bool:
        with self._lock:
            return self._active_runs > 0

    def change_credentials(self, operation: Callable[[], Any]) -> Any:
        """Compatibility helper for `local_settings.py`: reject key mutations while runs are active."""
        from contextox.store import WorkspaceStoreBusyError

        with self._lock:
            if self._active_runs > 0:
                raise WorkspaceStoreBusyError("Cannot modify credentials while a dsh run is active.")
            return operation()

    def answer_user_question(self, request_id: str, answers: list[dict[str, Any]]) -> bool:
        """Unblock a pending `dsh` `ask_user_question` thread bridge from HTTP/Workbench input."""
        with self._lock:
            pending = self._pending_questions.get(request_id)
            if pending is None:
                return False
            pending.answer = UserQuestionAnswer(
                answers=[
                    UserQuestionAnswerItem(
                        id=str(item["id"]),
                        selected=[str(s) for s in item.get("selected", [])],
                        custom=item.get("custom"),
                    )
                    for item in answers
                ]
            )
            pending.event.set()
            return True

    def _make_question_handler(self, workspace_id: str, bu_id: BuId) -> Callable[[UserQuestionRequest], UserQuestionAnswer]:
        def _handler(req: UserQuestionRequest) -> UserQuestionAnswer:
            pending = PendingUserQuestion(
                request_id=req.requestId,
                workspace_id=workspace_id,
                bu_id=bu_id,
                questions=list(req.questions),
            )
            with self._lock:
                self._pending_questions[req.requestId] = pending
            self.events.publish(
                workspace_id=workspace_id,
                bu_id=bu_id,
                execution_mode="dsh_live",
                event_type="dsh_user_question",
                phase="adjudication",
                title=f"{bu_id} requested human input",
                detail="Subprocess paused awaiting human question response.",
                payload={"request_id": req.requestId, "questions": req.questions},
            )
            try:
                answered = pending.event.wait(timeout=120.0)
                if answered and pending.answer is not None:
                    return pending.answer
                # Fail-closed safe fallback response if human did not answer in time
                return UserQuestionAnswer(
                    answers=[
                        UserQuestionAnswerItem(
                            id=str(q.get("id", f"q_{idx}")),
                            selected=[],
                            custom="Timed out awaiting human response; keep mission in waiting_for_human.",
                        )
                        for idx, q in enumerate(req.questions)
                    ]
                )
            finally:
                with self._lock:
                    self._pending_questions.pop(req.requestId, None)

        return _handler

    def get_or_start(
        self,
        workspace_id: str,
        bu_id: BuId,
        *,
        provider: ProviderKind | None = None,
        model: str | None = None,
        base_url: str | None = None,
    ) -> DeepSeekHarness:
        """Lazily spawn and initialize an isolated `dsh` subprocess for `(workspace_id, bu_id)`."""
        key = (workspace_id, bu_id)
        with self._lock:
            existing = self._pool.get(key)
            if existing is not None:
                return existing.harness

            settings = self.store.get_model_settings_raw()
            eff_provider: ProviderKind = provider or settings["provider"]
            eff_model: str = model or settings["model"]
            eff_base_url: str | None = base_url if base_url is not None else settings.get("base_url")

            mcp_scope = BU_TO_MCP_SCOPE[bu_id]
            mcp_url = f"{self.mcp_base_url}/mcp/{mcp_scope}"
            slot_dir = self._runtime_root / f"{workspace_id}_{mcp_scope}_{uuid4().hex[:6]}"
            dsh_home = slot_dir / "dsh_home"
            empty_cwd = slot_dir / "cwd"
            isolated_home = slot_dir / "home"
            for d in (dsh_home, empty_cwd, isolated_home):
                d.mkdir(parents=True, exist_ok=True)

            patch_doc = build_lockdown_patch(
                bu_id,
                self.skill_dir,
                mcp_url,
                provider=eff_provider,
                model=eff_model,
                base_url=eff_base_url,
            )
            yaml_text = render_lockdown_patch_yaml(patch_doc)
            audit = audit_lockdown_patch(patch_doc, rendered_yaml=yaml_text)
            if not audit.ok:
                raise LockdownAuditError(audit.violations)

            lockdown_path = slot_dir / "lockdown.yaml"
            lockdown_path.write_text(yaml_text, encoding="utf-8")

            # Ephemeral HMAC-SHA256 capability token injected strictly via child env!
            capability_token = self.policy.mint_token(
                workspace_id=workspace_id,
                bu_id=bu_id,
                actor_role=f"{bu_id}_dsh_subprocess",
            )
            child_env: dict[str, str] = {
                "HOME": str(isolated_home),
                "CONTEXTOX_MCP_URL": mcp_url,
                "CONTEXTOX_MCP_TOKEN": capability_token,
            }
            api_key = self._api_key_provider() if self._api_key_provider else None
            if api_key:
                if eff_provider == "openai-compatible":
                    child_env["OPENAI_API_KEY"] = api_key
                else:
                    child_env["DEEPSEEK_API_KEY"] = api_key
            if eff_base_url:
                if eff_provider == "openai-compatible":
                    child_env["OPENAI_BASE_URL"] = eff_base_url
                else:
                    child_env["DEEPSEEK_BASE_URL"] = eff_base_url

            cfg = DeepSeekHarnessConfig(
                provider=eff_provider,
                model=eff_model,
                cwd=str(empty_cwd),
                profile="sdk",
                patches=(str(lockdown_path),),
                dsh_home=str(dsh_home),
                env=child_env,
                base_url=eff_base_url,
                api_key=api_key,
                on_user_question=self._make_question_handler(workspace_id, bu_id),
                approval_requests=False,  # PEP lives in Python MCP Gateway, never dsh ctx.approval!
            )
            harness = DeepSeekHarness(cfg)
            harness.start()
            managed = _ManagedHarness(
                workspace_id=workspace_id,
                bu_id=bu_id,
                harness=harness,
                root_dir=slot_dir,
                lockdown_path=lockdown_path,
                mcp_url=mcp_url,
            )
            self._pool[key] = managed
            return harness

    def run_turn(
        self,
        *,
        workspace_id: str,
        bu_id: BuId,
        mission_id: str,
        prompt: str,
    ) -> RunResult:
        """Execute one live `dsh` agent turn and fan out notifications into SSE `RunEventEnvelope`."""
        harness = self.get_or_start(workspace_id, bu_id)

        def _on_notification(notif: Notification) -> None:
            event_obj = notif.payload.get("event") if isinstance(notif.payload, dict) else None
            event_kind = event_obj.get("type", notif.method) if isinstance(event_obj, dict) else notif.method
            self.events.publish(
                workspace_id=workspace_id,
                mission_id=mission_id,
                bu_id=bu_id,
                execution_mode="dsh_live",
                event_type=f"dsh_{event_kind}",
                phase="dsh_live_execution",
                title=f"[{bu_id}] {event_kind}",
                detail=f"Live dsh harness event from {BU_TO_MCP_SCOPE[bu_id]}.",
                payload={"method": notif.method, "event_type": event_kind},
            )

        with self._lock:
            self._active_runs += 1
        try:
            return harness.run(prompt, on_notification=_on_notification)
        finally:
            with self._lock:
                self._active_runs = max(0, self._active_runs - 1)

    def active_scopes(self) -> list[tuple[str, BuId]]:
        with self._lock:
            return list(self._pool.keys())

    def close(self) -> None:
        """Reap all live `dsh` subprocesses and remove ephemeral workspace directories."""
        with self._lock:
            managed_list = list(self._pool.values())
            self._pool.clear()
            for pending in self._pending_questions.values():
                pending.event.set()
            self._pending_questions.clear()
        for managed in managed_list:
            try:
                managed.harness.close()
            except Exception:
                pass
        shutil.rmtree(self._runtime_root, ignore_errors=True)
