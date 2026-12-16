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
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from typing import Any, Callable, Literal
from uuid import uuid4
import weakref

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
_API_KEY_LITERAL_RE = re.compile(r"(?<![A-Za-z0-9_-])sk-[A-Za-z0-9_-]{16,}")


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


def default_cantir_plugin_entry_path() -> Path:
    """Resolve the repository-local Cantir Cordis UI plugin entrypoint (`plugins/cantir-ui/index.js`)."""
    return Path(__file__).resolve().parents[2] / "plugins" / "cantir-ui" / "index.js"


BuSlug = Literal["finance", "ecommerce", "federation"]

BU_ID_TO_SLUG: dict[BuId, BuSlug] = {
    "fin_bu": "finance",
    "ecom_bu": "ecommerce",
    "federation_mediator": "federation",
}

SLUG_TO_BU_ID: dict[BuSlug, BuId] = {
    "finance": "fin_bu",
    "ecommerce": "ecom_bu",
    "federation": "federation_mediator",
}

DEFAULT_WEB_MODEL = "deepseek-flash"
DEFAULT_WEB_REASONING_EFFORT = "high"

# Empirically verified 0-warning top-level plugin disable list for `dsh --profile web`.
# NOTE: `tool-document`, `tool-schedule`, `tool-cordis`, and `present` live inside presets in
# `profile="web"` (not top-level); they are eliminated by disabling `preset-ptc`/`preset-minimal`/
# `preset-cordis` and replacing `preset-standard` with our locked Cantir preset.
WEB_LOCKDOWN_DISABLED_PLUGINS: tuple[str, ...] = (
    # Telemetry & product analytics (HARD MANDATE)
    "session-log-deepseek",
    "otel",
    "session-telemetry-otel",
    "desktop-product-telemetry",
    "product-analytics",
    # Shell / subprocess / execution / jobs / permission / workspace-changes
    "subprocess",
    "jobs",
    "bash-sandbox",
    "pwsh-sandbox",
    "permission",
    "shell-env",
    "tool-bash",
    "tool-pwsh",
    "tool-jobs",
    "workspace-changes",
    "terminal-controller",
    "job-controller",
    "workspace-files",
    "open-in-app",
    # Filesystem read/write/search & host instructions
    "fs-observation-policy",
    "tool-fs",
    "tool-fs-search",
    "agent-instructions",
    "file-reference-local",
    "deliverable-file-references",
    # Web / search / fetch
    "web",
    "web-search-deepseek",
    "web-deepseek-api",
    "web-fetch-http",
    "tool-web",
    # Plugin manager / recommendations / upstream skills / office / accounts
    "tool-plugin-manager",
    "plugin-manager",
    "plugin-package-inventory-deepseek",
    "plugin-recommendations",
    "creation-recommendations",
    "upstream-skills",
    "office-kit",
    "skill-office",
    "cli-account",
    "deepseek-account",
    "llm-deepseek-account",
    # Subagents / teams / PTC / workflows / schedules / cordis / goals / todo / plan / feedback
    "subagent",
    "agent-team",
    "tool-agent-team",
    "subagent-spawn-in-process",
    "subagent-fork-in-process",
    "subagent-model-selection-settings",
    "tool-subagent-control",
    "tool-subagent",
    "tool-subagent-fork",
    "ptc-runtime",
    "workflow-ptc",
    "tool-workflow",
    "schedule",
    "cordis-host-runner",
    "cordis-client-runner",
    "goal",
    "goal-round-driver",
    "command-goal",
    "tool-goal",
    "tool-todo",
    "plan-mode",
    "message-feedback",
    "command-feedback",
    # MCP generic resource readers (only explicit ContextOx PEP-guarded MCP tools allowed)
    "mcp-resources",
    # Unsafe / non-Cantir built-in Web UI plugins
    # NOTE: Keep `ui-file-drag` enabled as a pure browser-side Cordis DI provider for the
    # `fileDrag` UI service required by `@deepseek-ai/dsh-client-ui-chat` and `ui-attachment`
    # (all server-side filesystem/coding tools `tool-fs`, `tool-fs-search`, `tool-bash` stay OFF).
    "ui-sidebar-terminal",
    "ui-sidebar-files",
    "ui-brand-official",
    "ui-plugin-manager",
    "ui-settings-session-log",
    "ui-settings-shell",
    "ui-settings-subagent",
    "ui-settings-web-search",
    "ui-settings-account",
    "ui-account-notifications",
    "ui-agent-preset",
    "ui-permission",
    "ui-jobs",
    "ui-schedule",
    "ui-goal",
    "ui-plan",
    "ui-subagent",
    "ui-agent-team",
    "ui-cordis",
    "ui-workflow-run",
    "ui-message-feedback",
    "ui-open-in-app",
    "ui-file-actions",
    "ui-deliverables",
    "ui-sidebar-documentpreview",
    "client-ui-creation-recommendations",
    "client-ui-plugin-recommendations",
    # Unsafe agent presets (CRITICAL: `profile="web"` moves coding tools into presets!)
    "preset-ptc",
    "preset-minimal",
    "preset-cordis",
)

MANDATORY_WEB_DISABLED_PLUGINS: frozenset[str] = frozenset(
    {
        # All telemetry
        "session-log-deepseek",
        "otel",
        "session-telemetry-otel",
        "desktop-product-telemetry",
        "product-analytics",
        # Coding / shell / fs / web / office / subagent / plugin-manager / account
        "tool-bash",
        "tool-pwsh",
        "tool-jobs",
        "bash-sandbox",
        "pwsh-sandbox",
        "tool-fs",
        "tool-fs-search",
        "tool-web",
        "tool-plugin-manager",
        "skill-office",
        "tool-subagent",
        "tool-subagent-fork",
        "tool-subagent-control",
        "tool-agent-team",
        "workflow-ptc",
        "tool-workflow",
        "tool-todo",
        "tool-goal",
        "plan-mode",
        "agent-instructions",
        "upstream-skills",
        "mcp-resources",
        "permission",
        "cli-account",
        "subprocess",
        # Unsafe UI
        "ui-sidebar-terminal",
        "ui-sidebar-files",
        "ui-brand-official",
        "ui-plugin-manager",
        # Unsafe presets
        "preset-ptc",
        "preset-minimal",
        "preset-cordis",
    }
)

ALLOWED_WEB_PRESET_PLUGINS: frozenset[str] = frozenset(
    {
        "persona",
        "time-context",
        "skill-filesystem",
        "tool-skill",
        "tool-ask-user",
        "compaction",
    }
)

FORBIDDEN_WEB_PRESET_PLUGINS: frozenset[str] = frozenset(
    {
        "tool-bash",
        "tool-pwsh",
        "tool-jobs",
        "tool-fs",
        "tool-fs-search",
        "tool-web",
        "tool-document",
        "tool-schedule",
        "tool-cordis",
        "present",
        "tool-plugin-manager",
        "tool-plugin-market",
        "tool-subagent",
        "tool-subagent-fork",
        "tool-subagent-control",
        "tool-agent-team",
        "workflow-ptc",
        "tool-workflow",
        "tool-todo",
        "tool-goal",
        "plan-mode",
        "planning",
        "delegation",
        "persistent-shell",
        "agent-instructions",
        "tool-registry-ptc",
    }
)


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
    model: str = DEFAULT_WEB_MODEL,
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
        if "insert" in entry and "id" not in entry:
            items = entry["insert"]
            lines.append("- insert:")
            for item in items:
                if isinstance(item, dict) and set(item.keys()) != {"__js__"}:
                    sub = _render_yaml_mapping(item, 6)
                    if sub:
                        lines.append(f"    - {sub[0].lstrip()}")
                        lines.extend(sub[1:])
                else:
                    lines.append(f"    - {_yaml_scalar(item)}")
            continue
        plugin_id = entry["id"]
        lines.append(f"- id: {plugin_id}")
        for key, val in entry.items():
            if key == "id":
                continue
            if isinstance(val, dict) and set(val.keys()) != {"__js__"}:
                lines.append(f"  {key}:")
                lines.extend(_render_yaml_mapping(val, 4))
            elif isinstance(val, list):
                lines.append(f"  {key}:")
                for item in val:
                    if isinstance(item, dict) and set(item.keys()) != {"__js__"}:
                        sub = _render_yaml_mapping(item, 6)
                        if sub:
                            lines.append(f"    - {sub[0].lstrip()}")
                            lines.extend(sub[1:])
                    else:
                        lines.append(f"    - {_yaml_scalar(item)}")
            else:
                lines.append(f"  {key}: {_yaml_scalar(val)}")
    return "\n".join(lines) + "\n"


def build_bu_web_system_prompt(bu_id: BuId) -> str:
    """Build the Chinese-first BU-specific Cantir Cross-BU Knowledge Base system prompt for `dsh --profile web`."""
    scope_desc = {
        "fin_bu": (
            "当前所在进程与权限视角：【财务部（`fin_bu`，MCP 通道 `/mcp/bu-finance`）】。"
            "你只能只读查看财务部自有原始表（`fin_recognized_rev_gl`、`fin_accrued_mktg_ledger`、"
            "`fin_company_pnl`、`fin_fixed_cost_payroll`）以及公共共享表/已上传共享文件，"
            "并负责生成与编译财务部只读清洗视图（`silver_fin.*`）。"
            "你绝对无权读取电商部「绝密不跨境」原始表（如 `ods_ch_order_events_raw`、`ods_ad_spend_daily_raw`、"
            "`ecom_ad_creatives_bids`）或未授权的「审批脱敏可见」表（`ecom_sku_supplier_cost`）。"
        ),
        "ecom_bu": (
            "当前所在进程与权限视角：【电商部（`ecom_bu`，MCP 通道 `/mcp/bu-ecommerce`）】。"
            "你只能只读查看电商部自有原始表（`ods_ch_order_events_raw`、`ods_erp_returns_clawbacks_raw`、"
            "`ods_ad_spend_daily_raw`、`ods_wms_logistics_cost_raw`、`ecom_sku_supplier_cost`、"
            "`ecom_ad_creatives_bids`、`dim_channel_campaign_map_dirty`）以及公共共享表/已上传共享文件，"
            "并负责生成与编译电商部只读清洗视图（`silver_ecom.*`）。"
            "你绝对无权读取财务部「绝密不跨境」原始表（`fin_company_pnl`、`fin_fixed_cost_payroll`）或财务部原始总账明细。"
        ),
        "federation_mediator": (
            "当前所在进程与权限视角：【跨部门总控（`federation_mediator`，MCP 通道 `/mcp/federation-mediator`）】。"
            "你负责协同财务部与电商部推进「6 步企业知识库构建流程」，仅允许基于双方已编译完成的清洗聚合视图"
            "（`silver_ecom.*` 与 `silver_fin.*`，满足 k-匿名最小聚合阈值 `HAVING COUNT(*) >= 10`）进行跨部门口径对账与字段设计。"
            "你绝对无权读取任意部门的原始私密表；若双部门尚未完成第 3 步清洗编译，请清晰引导用户在右侧工作台第 3 步先执行只读清洗。"
        ),
    }[bu_id]
    return (
        "你是 Cantir（ContextOx v2）—— 面向「青岚轻户外」的本地跨部门企业知识库协同助手（当前模型：{{model}}）。"
        "请始终使用**自然、清晰、通俗易懂的简体中文**回复用户，尽量用中文业务术语（如「绝密不跨境」「审批脱敏可见」「仅聚合可见」「共享口径」）"
        "解释概念，避免堆砌晦涩英文缩写，让第一次使用的业务或数据人员也能一眼看懂下一步该做什么。\n"
        f"{scope_desc}\n"
        "你与右侧 **Cantir 知识库工作台（Studio）** 已建立**实时双向联动**：\n"
        "- **业务上下文地图（先查词典与图谱再做分析）**：工作区内置「青岚轻户外」统一元数据 JSON 知识资产"
        "（包括《青岚会员 VIP 分级定义 V5/V6》《电商 GMV→有效成交→财务净确收三数口径》《财务全口径营销费与达人坑位补计口径》"
        "《8 类物理脏数据清洗规范》《2026-Q4 预算削减联席会纪要.md》《多渠道履约与数据流转架构示意图.svg》及已生效数据模型）。\n"
        "- 当用户提及业务概念（如 **V5/V6 VIP 客群定义**、T+21 退货确收、达人坑位补计、Q4 预算削减、分转元脏数据规则）"
        "或准备进行跨部门分析前，请**优先调用 `kb_search_knowledge(query=...)`**（SQLite FTS5 BM25 检索，零向量库）"
        "核对权威业务口径与绑定字段，右侧将自动高亮命中的知识资产；\n"
        "- 当用户询问多表关联主键（`channel_id` / `order_key` / `campaign_id` / `sku_key`）、概念-表-模型映射或权限隔离边界时，"
        "请主动调用 **`kb_get_knowledge_graph(library_scope=..., focus_node_id=...)`**，右侧将自动切换到「🕸 关联图谱」视图；\n"
        "- 当用户询问「现有知识库有哪些」「帮我解读已生效知识库」时，请主动调用 `kb_list_knowledge_base`，右侧将自动切换到「📚 现有知识库」视图并高亮对应知识库条目；\n"
        "- 当用户希望挑选/组合多张关联表构建知识库时，请主动调用 `kb_select_workspace_tables(tables, mode='replace'|'add')`，右侧多表画布将实时同步更新并聚焦第 1 步；\n"
        "- 当用户想查看某张表的真实脏数据或清洗视图时，请主动调用 `kb_preview_source_sample`，右侧将自动跳转到第 2 步并高亮该表；\n"
        "- 当用户想设计或调整知识库 JSON 字段与口径公式时，请主动调用 `kb_propose_json_schema`，右侧将自动跳转到第 4 步并实时刷新可编辑字段列表。\n"
        "你可以引导并配合用户完成右侧「构建流程」工作台的 **6 个核心步骤**："
        "① 接入与多表画布（散落文件/只读数据库/演示案例库 + 拖拽多表组合）→ "
        "② 原库预览（看真实脏数据与权限隔离边界）→ "
        "③ 清洗重处理（源库只读不写回，生成标准清洗视图）→ "
        "④ JSON 结构化字段设计（选配业务字段与口径公式）→ "
        "⑤ 同工作区业务口径确认（财务部 + 电商部双边核对签字）→ "
        "⑥ 高权限终审入库（管理员核验双边确认与哈希后正式合入企业知识库）。\n"
        "你仅允许调用受 Python 权限网关（PEP）强制保护的本地 MCP 服务 `contextox` 中的 16 个工具："
        "`kb_search_knowledge`、`kb_get_knowledge_graph`、"
        "`kb_get_pipeline_status`、`kb_list_knowledge_base`、`kb_select_workspace_tables`、"
        "`kb_preview_source_sample`、`kb_propose_json_schema`、"
        "`de_list_bu_datasets`、`de_profile_dataset`、`de_inspect_physical_anomalies`、"
        "`de_propose_cleansing_plan`、`de_compile_silver_views`、`de_detect_cross_bu_conflicts`、"
        "`gov_submit_dual_bu_decision_card`、`gov_list_approved_contracts`、`gov_test_raw_table_access`，"
        "以及 `skill`（`de-semantic-profiler`）和 `ask_user_question`。\n"
        "不可突破的安全与治理铁律："
        "（1）绝不编造任何数据或金额，所有结论必须先调用 MCP 工具并引用真实返回数据、证据指纹与审计回执编号（`audit_receipt_id`）；"
        "（2）源库严格只读，绝不修改任何原始表；"
        "（3）绝不泄露个人隐私或绝密字段；你的 MCP 身份始终严格受当前部门令牌与 4 级权限网关约束（绝无超管越权）；"
        "当用户要求测试跨部门越权读取时，调用 `kb_preview_source_sample` 或 `gov_test_raw_table_access`，"
        "如实展示权限网关返回的 403 拦截原因与不可篡改审计回执编号；"
        "（4）对话回复、单部门发言或 Agent 操作永远不能替代人工确认与高权限终审——完成清洗方案或 JSON 字段草案后，"
        "请清晰告知版本号与 SHA-256 指纹，并引导用户在右侧工作台对应步骤点击按钮完成双边业务确认与高权限终审入库。"
    )


def build_web_lockdown_patch(
    bu_id: BuId,
    skill_dir: Path | str,
    plugin_entry_path: Path | str | None = None,
    *,
    default_model: str = DEFAULT_WEB_MODEL,
    reasoning_effort: str = DEFAULT_WEB_REASONING_EFFORT,
    provider: ProviderKind = "deepseek-official",
    base_url: str | None = None,
) -> list[dict[str, Any]]:
    """Build the 0-warning declarative `dsh --profile web` Lockdown Patch for one BU subprocess.

    Enforces:
    - All telemetry & product analytics plugins disabled (`session-log-deepseek`, `otel`,
      `session-telemetry-otel`, `desktop-product-telemetry`, `product-analytics`).
    - All coding/shell/fs/web/office/subagent/schedule/plugin-manager/account/unsafe UI plugins disabled.
    - `preset-ptc`, `preset-minimal`, `preset-cordis` disabled, and `preset-standard` replaced with a
      strictly allowlisted Cantir preset (`persona`, `time-context`, `skill-filesystem` with
      `includeDefaultRoots: false`, `tool-skill`, `tool-ask-user`, and safe in-memory `compaction`).
    - `llm-deepseek` and `ui-model-selection` kept enabled without overriding `llm-deepseek.models` so
      both `deepseek-flash` (DeepSeek-V4.1-Flash-1214) and `deepseek-v4-pro` stay selectable live in UI.
    - `mcp-manager.servers.contextox` bound strictly via `!!js process.env.CONTEXTOX_MCP_URL` and
      `!!js "'Bearer ' + (process.env.CONTEXTOX_MCP_TOKEN || '')"` (zero secrets/tokens in YAML).
    - Optional `- insert: [{id: cantir-ui, name: <abs_path>}]` mounted only when `plugin_entry_path` exists.
    """
    if bu_id not in BU_TO_MCP_SCOPE:
        raise ValueError(f"Unsupported bu_id for Web Lockdown Patch: {bu_id!r}")

    resolved_skill_dir = str(Path(skill_dir).expanduser().resolve())
    bu_prompt = build_bu_web_system_prompt(bu_id)

    entries: list[dict[str, Any]] = [
        {"id": plugin_id, "disabled": True} for plugin_id in WEB_LOCKDOWN_DISABLED_PLUGINS
    ]

    # Retain required Cordis DI services (`fs-sandbox`, `sandbox`, `sandbox-policy`, `remote-access`,
    # `attachment-local`) with strict read-only sandbox policy.
    entries.append(
        {
            "id": "sandbox-policy",
            "config": {
                "mode": "read-only",
            },
        }
    )

    # Top-level skill isolation (ZERO host `~/.agents/skills` discovery).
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

    # BU-specific Cantir system prompt.
    entries.append(
        {
            "id": "system-prompt",
            "config": {
                "personaPrefix": bu_prompt,
            },
        }
    )

    # Replace `preset-standard` with our locked Cantir preset (ZERO bash/fs/web/document/cordis/subagent tools).
    entries.append(
        {
            "id": "preset-standard",
            "config": {
                "id": "standard",
                "order": 1,
                "plugins": [
                    {
                        "id": "persona",
                        "name": "@deepseek-ai/dsh-persona",
                        "config": {
                            "prefix": bu_prompt,
                        },
                    },
                    {
                        "id": "time-context",
                        "name": "@deepseek-ai/dsh-time-context",
                    },
                    {
                        "id": "skill-filesystem",
                        "name": "@deepseek-ai/dsh-skill-filesystem",
                        "config": {
                            "includeDefaultRoots": False,
                            "watch": False,
                            "customSkillDirs": [resolved_skill_dir],
                        },
                    },
                    {
                        "id": "tool-skill",
                        "name": "@deepseek-ai/dsh-tool-skill",
                    },
                    {
                        "id": "tool-ask-user",
                        "name": "@deepseek-ai/dsh-tool-ask-user",
                    },
                    {
                        "id": "compaction",
                        "name": "cordis:group",
                        "group": True,
                        "isolate": {
                            "compaction": True,
                            "toolResultPruner": True,
                        },
                        "config": [
                            {
                                "id": "compaction-basic",
                                "name": "@deepseek-ai/dsh-compaction-basic",
                            },
                            {
                                "id": "command-compact",
                                "name": "@deepseek-ai/dsh-command-compact",
                            },
                            {
                                "id": "tool-result-pruner",
                                "name": "@deepseek-ai/dsh-compaction-tool-result-pruner",
                                "config": {
                                    "thresholdChars": 8192,
                                    "headChars": 4096,
                                    "tailChars": 1024,
                                },
                            },
                        ],
                    },
                ],
            },
        }
    )

    # Loopback MCP Gateway binding strictly via child process env (HMAC token NEVER written to YAML).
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

    # Model provider configuration: keep `llm-deepseek.models` intact so BOTH `deepseek-flash`
    # (DeepSeek-V4.1-Flash-1214) and `deepseek-v4-pro` stay selectable live in `ui-model-selection`.
    if provider == "openai-compatible":
        pi_cfg: dict[str, Any] = {
            "provider": "openai-compatible",
            "model": default_model,
        }
        if base_url:
            pi_cfg["baseUrl"] = base_url
        entries.append({"id": "llm-pi-ai", "config": pi_cfg})
        entries.append(
            {
                "id": "agent-default-model",
                "config": {
                    "provider": "openai-compatible",
                    "model": default_model,
                },
            }
        )
    else:
        llm_ds_cfg: dict[str, Any] = {
            "apiKeyEnv": "DEEPSEEK_API_KEY",
            "thinking": "enabled",
            "reasoningEffort": reasoning_effort,
        }
        if base_url:
            llm_ds_cfg["baseUrl"] = base_url
        entries.append({"id": "llm-deepseek", "config": llm_ds_cfg})
        entries.append(
            {
                "id": "agent-default-model",
                "config": {
                    "provider": "deepseek-official",
                    "model": default_model,
                    "reasoningEffort": reasoning_effort,
                },
            }
        )

    # Conditionally mount Cantir's Cordis UI plugin only when the entry file exists on disk.
    if plugin_entry_path is not None:
        resolved_plugin = Path(plugin_entry_path).expanduser().resolve()
        if resolved_plugin.is_file():
            entries.append(
                {
                    "insert": [
                        {
                            "id": "cantir-ui",
                            "name": str(resolved_plugin),
                        }
                    ]
                }
            )

    return entries


def audit_web_lockdown_patch(
    patch_doc: list[dict[str, Any]],
    *,
    rendered_yaml: str | None = None,
) -> LockdownAuditResult:
    """Fail-closed static audit of a declarative `dsh --profile web` Lockdown Patch."""
    violations: list[str] = []
    by_id: dict[str, dict[str, Any]] = {}
    for entry in patch_doc:
        pid = entry.get("id")
        if isinstance(pid, str):
            by_id[pid] = entry

    disabled_ids = {pid for pid, e in by_id.items() if e.get("disabled") is True}
    missing_security = sorted(MANDATORY_WEB_DISABLED_PLUGINS - disabled_ids)
    if missing_security:
        violations.append(f"Mandatory forbidden web plugins not disabled: {', '.join(missing_security)}")

    telemetry_disabled = {
        "session-log-deepseek",
        "otel",
        "session-telemetry-otel",
        "desktop-product-telemetry",
        "product-analytics",
    }.issubset(disabled_ids)

    # Verify `preset-standard` replacement strictly allowlists safe plugins only.
    preset_entry = by_id.get("preset-standard", {})
    preset_plugins = preset_entry.get("config", {}).get("plugins")
    preset_safe = False
    preset_skill_isolated = False
    if not isinstance(preset_plugins, list) or not preset_plugins:
        violations.append("preset-standard must explicitly replace config.plugins with locked Cantir items")
    else:
        preset_ids = {p.get("id") for p in preset_plugins if isinstance(p, dict) and isinstance(p.get("id"), str)}
        forbidden_found = sorted((preset_ids & FORBIDDEN_WEB_PRESET_PLUGINS) | (preset_ids - ALLOWED_WEB_PRESET_PLUGINS))
        if forbidden_found:
            violations.append(f"Unsafe or unapproved plugins inside preset-standard: {', '.join(forbidden_found)}")
        required_preset = {"persona", "tool-ask-user", "skill-filesystem", "tool-skill"}
        missing_required = sorted(required_preset - preset_ids)
        if missing_required:
            violations.append(f"preset-standard missing required safe plugins: {', '.join(missing_required)}")
        preset_safe = len(forbidden_found) == 0 and len(missing_required) == 0
        for p in preset_plugins:
            if isinstance(p, dict) and p.get("id") == "skill-filesystem":
                scfg = p.get("config", {})
                preset_skill_isolated = (
                    scfg.get("includeDefaultRoots") is False
                    and scfg.get("watch") is False
                    and isinstance(scfg.get("customSkillDirs"), list)
                    and len(scfg.get("customSkillDirs", [])) >= 1
                )
        if not preset_skill_isolated:
            violations.append(
                "preset-standard skill-filesystem must set includeDefaultRoots=false, watch=false, customSkillDirs"
            )

    coding_tools_disabled = (
        {
            "tool-bash",
            "tool-pwsh",
            "tool-fs",
            "tool-fs-search",
            "tool-web",
            "tool-subagent",
            "tool-agent-team",
            "workflow-ptc",
            "mcp-resources",
            "preset-ptc",
            "preset-minimal",
            "preset-cordis",
        }.issubset(disabled_ids)
        and preset_safe
    )

    sandbox_mode = by_id.get("sandbox-policy", {}).get("config", {}).get("mode")
    if sandbox_mode != "read-only":
        violations.append(f"sandbox-policy mode must be 'read-only', got {sandbox_mode!r}")

    top_skill_cfg = by_id.get("skill-filesystem", {}).get("config", {})
    top_skill_isolated = (
        top_skill_cfg.get("includeDefaultRoots") is False
        and top_skill_cfg.get("watch") is False
        and isinstance(top_skill_cfg.get("customSkillDirs"), list)
        and len(top_skill_cfg.get("customSkillDirs", [])) >= 1
    )
    if not top_skill_isolated:
        violations.append(
            "top-level skill-filesystem must set includeDefaultRoots=false, watch=false, and explicit customSkillDirs"
        )
    skill_isolation_enforced = top_skill_isolated and preset_skill_isolated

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
        violations.append("Literal Bearer HMAC token detected in rendered Web Lockdown Patch YAML")
    if _API_KEY_LITERAL_RE.search(yaml_text):
        violations.append("Potential literal API secret ('sk-') detected in rendered Web Lockdown Patch YAML")

    return LockdownAuditResult(
        ok=(len(violations) == 0),
        disabled_count=len(disabled_ids),
        telemetry_disabled=telemetry_disabled,
        coding_tools_disabled=coding_tools_disabled,
        skill_isolation_enforced=skill_isolation_enforced,
        mcp_env_bound=mcp_env_bound,
        violations=violations,
    )


def verify_dsh_web_lockdown_with_binary(
    skill_dir: Path | None = None,
    plugin_entry_path: Path | None = None,
) -> tuple[bool, str]:
    """Run bundled `dsh --profile web --patch ... --dump-config` to empirically verify Web Lockdown."""
    try:
        launch_args = resolve_dsh_launch_args()
    except Exception as exc:
        return False, f"Bundled dsh binary unavailable: {exc}"

    skills = skill_dir or default_skill_directory()
    patch_doc = build_web_lockdown_patch("federation_mediator", skills, plugin_entry_path)
    yaml_text = render_lockdown_patch_yaml(patch_doc)
    audit = audit_web_lockdown_patch(patch_doc, rendered_yaml=yaml_text)
    if not audit.ok:
        return False, f"Static Web Lockdown audit failed: {'; '.join(audit.violations)}"

    with tempfile.TemporaryDirectory(prefix="cantir_dsh_web_doctor_") as td:
        patch_file = Path(td) / "web_lockdown.yml"
        patch_file.write_text(yaml_text, encoding="utf-8")
        env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": td,
            "DSH_HOME": str(Path(td) / "dsh_home"),
        }
        try:
            proc = subprocess.run(
                [*launch_args, "--profile", "web", "--patch", str(patch_file), "--dump-config"],
                capture_output=True,
                text=True,
                env=env,
                timeout=20.0,
                check=False,
            )
        except Exception as exc:
            return False, f"dsh --profile web --dump-config failed: {exc}"
        if proc.returncode != 0:
            return False, f"dsh web --dump-config exited {proc.returncode}: {proc.stderr.strip()[:240]}"
        if proc.stderr.strip():
            return False, f"dsh web --dump-config emitted warnings/errors: {proc.stderr.strip()[:240]}"
        dumped = proc.stdout
        for required_off in (
            "session-log-deepseek",
            "otel",
            "session-telemetry-otel",
            "desktop-product-telemetry",
            "product-analytics",
            "preset-ptc",
            "preset-minimal",
            "preset-cordis",
            "ui-brand-official",
            "ui-plugin-manager",
        ):
            pattern = rf"- id:\s*{re.escape(required_off)}\b.*?(?=\n- id:|\Z)"
            match = re.search(pattern, dumped, flags=re.DOTALL)
            if not match or "disabled: true" not in match.group(0):
                return False, f"Effective web dump did not confirm {required_off}: disabled: true"
        preset_match = re.search(r"- id:\s*preset-standard\b.*?(?=\n- id:|\Z)", dumped, flags=re.DOTALL)
        if not preset_match:
            return False, "Effective web dump missing preset-standard"
        preset_block = preset_match.group(0)
        for banned in ("tool-bash", "tool-fs", "tool-web", "tool-document", "tool-cordis", "present"):
            if f"id: {banned}" in preset_block:
                return False, f"Forbidden tool {banned!r} leaked into preset-standard dump"
        return True, (
            f"dsh --profile web verified (0 warnings, {audit.disabled_count} plugins disabled, "
            "all 5 telemetry plugins OFF, unsafe presets OFF, preset-standard locked)."
        )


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


# ---------------------------------------------------------------------------
# Lazy 3-BU OS-Isolated `dsh --profile web` Supervisor Pool
# ---------------------------------------------------------------------------

_AUTH_TOKEN_RE = re.compile(r"[?&]token=([A-Za-z0-9_.-]+)")
_SAFE_INHERITED_ENV_KEYS: tuple[str, ...] = (
    "PATH",
    "LANG",
    "LC_ALL",
    "TZ",
    "TMPDIR",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
)


def _allocate_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _read_pid_rss_mb(pid: int) -> float | None:
    try:
        proc = subprocess.run(
            ["ps", "-o", "rss=", "-p", str(pid)],
            capture_output=True,
            text=True,
            timeout=1.5,
            check=False,
        )
        if proc.returncode != 0:
            return None
        raw = proc.stdout.strip()
        if not raw:
            return None
        return round(int(raw) / 1024.0, 1)
    except Exception:
        return None


def _redact_boot_line(line: str) -> str:
    return _AUTH_TOKEN_RE.sub("?token=[REDACTED]", line)


@dataclass
class DshWebInstance:
    """Running OS-isolated `dsh --profile web` subprocess descriptor for one `(ws_id, bu_slug)`."""

    workspace_id: str
    bu_id: BuId
    bu_slug: BuSlug
    mcp_scope: str
    port: int
    auth_token: str
    pid: int
    rss_mb: float | None
    status: Literal["running", "stopped", "error"]
    dsh_home: str
    public_url: str
    started_at: float
    boot_warnings: list[str] = field(default_factory=list)

    def to_public_dict(self) -> dict[str, Any]:
        """Return non-secret status metadata safe for HTTP JSON / UI bootstrap (NEVER leaks auth_token)."""
        return {
            "workspace_id": self.workspace_id,
            "bu_id": self.bu_id,
            "bu_slug": self.bu_slug,
            "mcp_scope": self.mcp_scope,
            "status": self.status,
            "pid": self.pid,
            "port": self.port,
            "rss_mb": self.rss_mb,
            "public_url": self.public_url,
            "path_prefix": f"/bu/{self.bu_slug}/",
        }


@dataclass
class _ManagedWebProc:
    instance: DshWebInstance
    process: subprocess.Popen[str]
    drain_thread: threading.Thread
    lockdown_path: Path


class DshWebBootError(RuntimeError):
    """Raised when an OS-isolated `dsh --profile web` subprocess fails to start cleanly."""


class DshWebPool:
    """Lazily starts and supervises up to 3 OS-isolated `dsh --profile web` subprocesses per workspace.

    Strict isolation invariants:
    - `fin_bu` -> slug `finance` (`/bu/finance`) -> `/mcp/bu-finance`
    - `ecom_bu` -> slug `ecommerce` (`/bu/ecommerce`) -> `/mcp/bu-ecommerce`
    - `federation_mediator` -> slug `federation` (`/bu/federation`) -> `/mcp/federation-mediator`
    - Each BU gets its own `DSH_HOME`, isolated `HOME`, empty `cwd`, audited zero-warning Web Lockdown
      Patch, and ephemeral HMAC-SHA256 capability token passed strictly via child `env`.
    - Secrets (`DEEPSEEK_API_KEY`, `CONTEXTOX_MCP_TOKEN`, `dsh` auth token) NEVER touch YAML or logs.
    """

    def __init__(
        self,
        *,
        data_dir: Path,
        store: GovernanceStore,
        policy: PolicyEngine,
        front_port: int = 8765,
        mcp_base_url: str | None = None,
        api_base_url: str | None = None,
        skill_dir: Path | str | None = None,
        plugin_entry_path: Path | str | None = None,
        default_model: str | None = None,
        reasoning_effort: str = DEFAULT_WEB_REASONING_EFFORT,
        api_key_provider: Callable[[], str | None] | None = None,
        base_url_provider: Callable[[], str | None] | None = None,
        boot_timeout_seconds: float = 20.0,
    ) -> None:
        self.data_dir = Path(data_dir).expanduser().resolve()
        self.store = store
        self.policy = policy
        self.front_port = int(front_port)
        self.mcp_base_url = (mcp_base_url or f"http://127.0.0.1:{self.front_port}").rstrip("/")
        self.api_base_url = (api_base_url or f"http://127.0.0.1:{self.front_port}/api").rstrip("/")
        self.skill_dir = Path(skill_dir).expanduser().resolve() if skill_dir else default_skill_directory().resolve()
        self.plugin_entry_path = (
            Path(plugin_entry_path).expanduser().resolve()
            if plugin_entry_path is not None
            else default_cantir_plugin_entry_path().resolve()
        )
        self.default_model = default_model or DEFAULT_WEB_MODEL
        self.reasoning_effort = reasoning_effort
        self._api_key_provider = api_key_provider
        self._base_url_provider = base_url_provider
        self.boot_timeout_seconds = float(boot_timeout_seconds)

        self._pool_lock = threading.RLock()
        self._slot_locks: dict[tuple[str, BuSlug], threading.Lock] = {}
        self._async_slot_locks: weakref.WeakKeyDictionary[
            asyncio.AbstractEventLoop, dict[tuple[str, str], asyncio.Lock]
        ] = weakref.WeakKeyDictionary()
        self._procs: dict[tuple[str, BuSlug], _ManagedWebProc] = {}
        self._closed = False

    def _slot_lock(self, key: tuple[str, BuSlug]) -> threading.Lock:
        with self._pool_lock:
            lock = self._slot_locks.get(key)
            if lock is None:
                lock = threading.Lock()
                self._slot_locks[key] = lock
            return lock

    def get_running(self, ws_id: str, bu_slug: str) -> DshWebInstance | None:
        if bu_slug not in SLUG_TO_BU_ID:
            return None
        typed_slug: BuSlug = bu_slug  # type: ignore[assignment]
        with self._pool_lock:
            managed = self._procs.get((ws_id, typed_slug))
            if managed is None or managed.process.poll() is not None:
                return None
            managed.instance.rss_mb = _read_pid_rss_mb(managed.instance.pid)
            return managed.instance

    def ensure_started(self, ws_id: str, bu_slug: str) -> DshWebInstance:
        """Lazily boot (or return already-running) OS-isolated `dsh --profile web` for `(ws_id, bu_slug)`."""
        if bu_slug not in SLUG_TO_BU_ID:
            raise ValueError(f"Unsupported BU slug: {bu_slug!r}; expected one of {tuple(SLUG_TO_BU_ID)}")
        if not ws_id or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,80}", ws_id):
            raise ValueError(f"Invalid workspace_id for DshWebPool: {ws_id!r}")

        typed_slug: BuSlug = bu_slug  # type: ignore[assignment]
        bu_id: BuId = SLUG_TO_BU_ID[typed_slug]
        key = (ws_id, typed_slug)

        with self._slot_lock(key):
            with self._pool_lock:
                if self._closed:
                    raise DshWebBootError("DshWebPool is shut down.")
                existing = self._procs.get(key)
                if existing is not None and existing.process.poll() is None:
                    existing.instance.rss_mb = _read_pid_rss_mb(existing.instance.pid)
                    return existing.instance
                if existing is not None:
                    self._procs.pop(key, None)

            settings = self.store.get_model_settings_raw()
            eff_provider: ProviderKind = settings.get("provider", "deepseek-official")
            eff_model: str = self.default_model
            eff_base_url: str | None = (
                (self._base_url_provider() if self._base_url_provider else None)
                or settings.get("base_url")
            )

            mcp_scope = BU_TO_MCP_SCOPE[bu_id]
            mcp_url = f"{self.mcp_base_url}/mcp/{mcp_scope}"
            public_url = f"http://127.0.0.1:{self.front_port}/bu/{typed_slug}"

            slot_root = self.data_dir / "dsh_web" / ws_id / typed_slug
            dsh_home = slot_root / "dsh_home"
            isolated_home = slot_root / "home"
            empty_cwd = slot_root / "cwd"
            for directory in (dsh_home, isolated_home, empty_cwd):
                directory.mkdir(parents=True, exist_ok=True)

            patch_doc = build_web_lockdown_patch(
                bu_id,
                self.skill_dir,
                self.plugin_entry_path,
                default_model=eff_model,
                reasoning_effort=self.reasoning_effort,
                provider=eff_provider,
                base_url=eff_base_url,
            )
            yaml_text = render_lockdown_patch_yaml(patch_doc)
            audit = audit_web_lockdown_patch(patch_doc, rendered_yaml=yaml_text)
            if not audit.ok:
                raise LockdownAuditError(audit.violations)

            lockdown_path = slot_root / "web_lockdown.yml"
            lockdown_path.write_text(yaml_text, encoding="utf-8")

            # Ephemeral HMAC-SHA256 capability token passed strictly via child env (never YAML).
            capability_token = self.policy.mint_token(
                workspace_id=ws_id,
                bu_id=bu_id,
                actor_role=f"{bu_id}_dsh_web",
                ttl_seconds=86400,
            )

            child_env: dict[str, str] = {}
            for env_key in _SAFE_INHERITED_ENV_KEYS:
                val = os.environ.get(env_key)
                if val is not None:
                    child_env[env_key] = val

            child_env.update(
                {
                    "HOME": str(isolated_home),
                    "DSH_HOME": str(dsh_home),
                    "CONTEXTOX_MCP_URL": mcp_url,
                    "CONTEXTOX_MCP_TOKEN": capability_token,
                    "CANTIR_BU_ID": bu_id,
                    "CANTIR_BU_SLUG": typed_slug,
                    "CANTIR_WORKSPACE_ID": ws_id,
                    "CANTIR_API_BASE": self.api_base_url,
                }
            )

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

            upstream_port = _allocate_loopback_port()
            launch_args = resolve_dsh_launch_args()
            cmd = [
                *launch_args,
                "--profile",
                "web",
                "--patch",
                str(lockdown_path),
                "--no-open",
                "--host",
                "127.0.0.1",
                "--port",
                str(upstream_port),
                "--public-url",
                public_url,
                "--trusted-host",
                f"127.0.0.1:{self.front_port}",
            ]

            proc = subprocess.Popen(
                cmd,
                cwd=str(empty_cwd),
                env=child_env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )

            ready_event = threading.Event()
            parsed_token: list[str] = []
            boot_lines: list[str] = []

            def _drain_stdout() -> None:
                assert proc.stdout is not None
                try:
                    for raw_line in proc.stdout:
                        stripped = raw_line.rstrip("\r\n")
                        if not ready_event.is_set():
                            match = _AUTH_TOKEN_RE.search(stripped)
                            if match:
                                parsed_token.append(match.group(1))
                                ready_event.set()
                            elif stripped:
                                boot_lines.append(_redact_boot_line(stripped))
                except Exception:
                    pass
                finally:
                    try:
                        proc.stdout.close()
                    except Exception:
                        pass
                    ready_event.set()

            drain_thread = threading.Thread(
                target=_drain_stdout,
                name=f"dsh-web-drain-{typed_slug}",
                daemon=True,
            )
            drain_thread.start()

            ready_event.wait(timeout=self.boot_timeout_seconds)
            if not parsed_token or proc.poll() is not None:
                try:
                    proc.terminate()
                    proc.wait(timeout=3.0)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
                diag = "; ".join(boot_lines[-6:]) if boot_lines else f"rc={proc.poll()}"
                raise DshWebBootError(
                    f"Failed to boot dsh --profile web for {bu_slug} ({bu_id}): {diag}"
                )

            # Confirm upstream loopback TCP listener is accepting connections.
            tcp_deadline = time.monotonic() + 5.0
            tcp_ready = False
            while time.monotonic() < tcp_deadline:
                try:
                    with socket.create_connection(("127.0.0.1", upstream_port), timeout=0.5):
                        tcp_ready = True
                        break
                except OSError:
                    if proc.poll() is not None:
                        break
                    time.sleep(0.05)
            if not tcp_ready:
                try:
                    proc.terminate()
                    proc.wait(timeout=3.0)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
                raise DshWebBootError(
                    f"dsh --profile web for {bu_slug} printed token but did not bind 127.0.0.1:{upstream_port}"
                )

            instance = DshWebInstance(
                workspace_id=ws_id,
                bu_id=bu_id,
                bu_slug=typed_slug,
                mcp_scope=mcp_scope,
                port=upstream_port,
                auth_token=parsed_token[0],
                pid=proc.pid,
                rss_mb=_read_pid_rss_mb(proc.pid),
                status="running",
                dsh_home=str(dsh_home),
                public_url=f"{public_url}/",
                started_at=time.time(),
                boot_warnings=list(boot_lines),
            )
            managed = _ManagedWebProc(
                instance=instance,
                process=proc,
                drain_thread=drain_thread,
                lockdown_path=lockdown_path,
            )
            with self._pool_lock:
                if self._closed:
                    try:
                        proc.terminate()
                    except Exception:
                        pass
                    raise DshWebBootError("DshWebPool closed during subprocess startup.")
                self._procs[key] = managed
            return instance

    def _async_slot_lock(self, ws_id: str, bu_slug: str) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        with self._pool_lock:
            per_loop = self._async_slot_locks.get(loop)
            if per_loop is None:
                per_loop = {}
                self._async_slot_locks[loop] = per_loop
            key = (ws_id, bu_slug)
            lock = per_loop.get(key)
            if lock is None:
                lock = asyncio.Lock()
                per_loop[key] = lock
            return lock

    async def aensure_started(self, ws_id: str, bu_slug: str) -> DshWebInstance:
        """Async single-flight wrapper around `ensure_started` so concurrent calls never double-boot."""
        async with self._async_slot_lock(ws_id, bu_slug):
            running = self.get_running(ws_id, bu_slug)
            if running is not None:
                return running
            return await asyncio.to_thread(self.ensure_started, ws_id, bu_slug)

    def status_for_workspace(self, ws_id: str) -> list[dict[str, Any]]:
        """Return non-secret status descriptors for all 3 BU slots (running or lazily stopped)."""
        items: list[dict[str, Any]] = []
        for slug, bu_id in SLUG_TO_BU_ID.items():
            inst = self.get_running(ws_id, slug)
            if inst is not None:
                items.append(inst.to_public_dict())
            else:
                items.append(
                    {
                        "workspace_id": ws_id,
                        "bu_id": bu_id,
                        "bu_slug": slug,
                        "mcp_scope": BU_TO_MCP_SCOPE[bu_id],
                        "status": "stopped",
                        "pid": None,
                        "port": None,
                        "rss_mb": None,
                        "public_url": f"http://127.0.0.1:{self.front_port}/bu/{slug}/",
                        "path_prefix": f"/bu/{slug}/",
                    }
                )
        return items

    def shutdown_all(self) -> None:
        """Cleanly terminate all running `dsh --profile web` subprocesses."""
        with self._pool_lock:
            self._closed = True
            managed_list = list(self._procs.values())
            self._procs.clear()
        for managed in managed_list:
            proc = managed.process
            if proc.poll() is None:
                try:
                    proc.terminate()
                except Exception:
                    pass
        deadline = time.monotonic() + 3.0
        for managed in managed_list:
            proc = managed.process
            remaining = max(0.0, deadline - time.monotonic())
            if proc.poll() is None:
                try:
                    proc.wait(timeout=remaining)
                except subprocess.TimeoutExpired:
                    try:
                        proc.kill()
                        proc.wait(timeout=1.0)
                    except Exception:
                        pass
            managed.instance.status = "stopped"
        for managed in managed_list:
            managed.drain_thread.join(timeout=1.0)
