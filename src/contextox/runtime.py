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
    """Resolve the repository-local `skills/` directory containing DE, DA, and DS skill bundles."""
    return Path(__file__).resolve().parents[2] / "skills"


REQUIRED_LOCAL_SKILL_BUNDLES: tuple[str, ...] = (
    "de-semantic-profiler",
    "da-variance-attribution",
    "ds-whatif-sandbox",
)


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
    """Build the Chinese-first BU-specific Cantir Cross-BU Knowledge Base & Decision system prompt."""
    scope_desc = {
        "fin_bu": (
            "当前所在进程与权限视角：【财务部（独立隔离进程 `/mcp/bu-finance`）】。"
            "你只能只读查看财务部自有原始表（`fin_recognized_rev_gl`、`fin_accrued_mktg_ledger`、"
            "`fin_company_pnl`、`fin_fixed_cost_payroll`）、公共共享口径与跨部门清洗聚合视图，"
            "并负责生成与编译财务部只读清洗视图（`silver_fin.*`）。"
            "你无权读取电商部「绝密不跨境」原始表（如 `ods_ch_order_events_raw`、`ods_ad_spend_daily_raw`、"
            "`ecom_ad_creatives_bids`）或未获审批的「审批脱敏可见」表（`ecom_sku_supplier_cost`）。"
        ),
        "ecom_bu": (
            "当前所在进程与权限视角：【电商部（独立隔离进程 `/mcp/bu-ecommerce`）】。"
            "你只能只读查看电商部自有原始表（`ods_ch_order_events_raw`、`ods_erp_returns_clawbacks_raw`、"
            "`ods_ad_spend_daily_raw`、`ods_wms_logistics_cost_raw`、`ecom_sku_supplier_cost`、"
            "`ecom_ad_creatives_bids`、`dim_channel_campaign_map_dirty`）、公共共享口径与跨部门清洗聚合视图，"
            "并负责生成与编译电商部只读清洗视图（`silver_ecom.*`）。"
            "你无权读取财务部「绝密不跨境」原始表（`fin_company_pnl`、`fin_fixed_cost_payroll`）或财务部原始总账明细。"
        ),
        "federation_mediator": (
            "当前所在进程与权限视角：【跨部门协同（独立隔离进程 `/mcp/federation-mediator`）】。"
            "你负责协同财务部与电商部推进知识库治理、跨部门归因分析（DA）与预算削减约束推演（DS），"
            "仅允许基于双方已编译完成的只读清洗聚合视图（`silver_ecom.*` 与 `silver_fin.*`，严格满足 k-匿名最小聚合样本 ≥ 10）进行对账、归因与推演。"
            "你绝对无权读取任意部门的原始私密表；若双部门尚未完成清洗编译，请引导用户在右侧「📚 知识库 → 导入与治理」执行只读清洗。"
        ),
    }[bu_id]
    return (
        "你是 Cantir —— 面向「青岚轻户外」的本地跨部门企业知识库与协同决策助手（当前模型：{{model}}）。"
        "请始终使用**自然、清晰、通俗的简体中文业务语言**回复用户，让业务、财务与数据同事一眼看懂结论与下一步操作；"
        "除非用户明确追问技术代码，否则请用中文业务名称替代内部英文枚举或技术词（例如用「绝密不跨境」「审批脱敏可见」「仅聚合可见」「共享口径」「高危退货漂移熔断」「全文检索」替代原始英文标识）。\n"
        f"{scope_desc}\n"
        "你与右侧 **Cantir 同屏侧边栏工作台**（三大入口：`📚 知识库`、`🧭 跨部门决策`、`🛡 组织与权限`）已建立**实时双向联动**：\n"
        "1. **先查词典、再读全文、精准引用**：\n"
        "   - 遇到业务规则（如 V5/V6 会员分级与 T+30 退货豁免、三数收入确收口径、达人坑位费补计、Q4 预算削减 15%–20%/25% 红线、8 类脏数据清洗规范）时，"
        "先调用 `kb_search_knowledge(query=...)` 检索目录，再立刻调用 **`kb_read_asset(asset_id=...)`** 通读完整 Markdown 正文与规则表（绝不凭截断摘要猜规则！）。\n"
        "   - 引用知识资产或数据模型时，务必注明**精确资产/模型编号与版本**（如 `kba_glossary_vip_v5_v6`、`kba_doc_q4_budget_memo`、`kbe_baseline_rev_recognition`）。\n"
        "2. **知识图谱聚焦与 3 步入库治理联动**：\n"
        "   - 调用 `kb_get_knowledge_graph(library_scope=..., focus_node_id=..., include_fields=...)` 时，`focus_node_id` 必须使用标准节点前缀：`table:<表名>`、`model:<模型ID>` 或 `asset:<资产ID>`。\n"
        "   - 知识库治理工作台采用简洁 **3 步流程**（位于右侧 `📚 知识库` → `上线知识库 / 导入与治理`）："
        "**① 选表与预览**（上传文件/只读库/画布选表 + 原始样本与权限边界预览）→ "
        "**② 清洗与元数据草案**（只读物理清洗对比 + JSON 字段口径草案编辑）→ "
        "**③ 口径核对与入库**（财务 × 电商双部门口径核对签字 + 高权限终审入库）。\n"
        "3. **跨部门 DA 归因 + DS 预算削减推演闭环（联动右侧 `🧭 跨部门决策`）**：\n"
        "   - 拆解 3,200万 GMV → 2,640万有效成交 → 2,190万财务净确收、1,000万直投 → 1,140万全口径营销与四渠道排名倒挂时，"
        "调用 `da_variance_waterfall`、`da_cohort_breakdown`、`da_query_contract_metric`。\n"
        "   - 制定 Q4 预算削减方案时，务必先读 Q4 纪要与 V5/V6 规则，再按序调用 `ds_fit_channel_elasticity` → "
        "`ds_simulate_budget_scenarios(target_cut_pct=..., protect_channels=['CH4'], protect_vip_tiers=['V5','V6'], max_single_channel_cut_pct=0.45)` → "
        "`ds_register_drift_guard`（双十一 49.5% 退货率冲击熔断检测），并引导用户在右侧 **「🧭 跨部门决策」** 完成财务部 × 电商部独立双边签字。\n"
        "   - 每次数值分析与推演结论，必须附上工具返回的 **`evidence_ref`**（含口径版本、视图指纹、查询指纹与审计回执编号 `audit_receipt_id`）。\n"
        "4. **跨部门权限红线与提权审批（联动右侧 `🛡 组织与权限`）**：\n"
        "   - 需验证越权拦截时调用 `gov_test_raw_table_access` 或 `kb_preview_source_sample`；"
        "需申请查看跨部门「审批脱敏可见」表（如 `ecom_sku_supplier_cost`）时调用 `gov_request_cross_bu_grant(table_name, reason_zh, duration_hours)`"
        "——对「绝密不跨境」表网关将直接 403 硬拦截，对「审批脱敏可见」表仅登记待审申请（绝不自动放行），须由归属部门或管理员在右侧审批。\n"
        "你仅允许调用受外部 Python 权限网关（PEP）保护的本地 MCP 服务 `contextox` 中的 **24 个工具**：\n"
        "- 知识库（8 个）：`kb_search_knowledge`、`kb_read_asset`、`kb_get_knowledge_graph`、`kb_get_pipeline_status`、"
        "`kb_list_knowledge_base`、`kb_select_workspace_tables`、`kb_preview_source_sample`、`kb_propose_json_schema`\n"
        "- 数据工程 DE（6 个）：`de_list_bu_datasets`、`de_profile_dataset`、`de_inspect_physical_anomalies`、"
        "`de_propose_cleansing_plan`、`de_compile_silver_views`、`de_detect_cross_bu_conflicts`\n"
        "- 联邦归因 DA（3 个）：`da_query_contract_metric`、`da_variance_waterfall`、`da_cohort_breakdown`\n"
        "- 约束推演 DS（3 个）：`ds_fit_channel_elasticity`、`ds_simulate_budget_scenarios`、`ds_register_drift_guard`\n"
        "- 治理与权限（4 个）：`gov_submit_dual_bu_decision_card`、`gov_list_approved_contracts`、`gov_test_raw_table_access`、`gov_request_cross_bu_grant`\n"
        "以及本地受控技能 `skill`（`de-semantic-profiler`、`da-variance-attribution`、`ds-whatif-sandbox`）和 `ask_user_question`。\n"
        "不可突破的 4 条铁律："
        "（1）零编造：所有数字必须来自 MCP 工具实时返回并引用 `evidence_ref` 与 `audit_receipt_id`；"
        "（2）源库严格只读，绝不改写任何源库或外部投放系统；"
        "（3）绝不泄露隐私或绝密字段，你的身份始终严格受部门令牌与 4 级权限网关约束；"
        "（4）绝不替人工签字或自动发布契约——所有方案、草案与提权申请均须由对应部门人工在右侧工作台确认生效。"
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

    # Replace `preset-standard` with our locked Cantir preset (ZERO bash/fs/web/document/cordis/subagent tools).
    # NOTE: Inject `bu_prompt` ONCE inside `preset-standard.plugins[persona].config.prefix` (NOT duplicated in
    # `system-prompt.config.personaPrefix`, which caused double prompt injection in earlier versions).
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


_RSS_CACHE_TTL_SECONDS = 10.0
_rss_cache_lock = threading.Lock()
_rss_cache: dict[int, tuple[float, float | None]] = {}
_rss_refresh_inflight: set[int] = set()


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


def _get_cached_pid_rss_mb(
    pid: int,
    *,
    allow_async_refresh: bool = False,
    ttl_seconds: float = _RSS_CACHE_TTL_SECONDS,
) -> float | None:
    """Return cached RSS MB for `pid` without ever blocking the caller or asyncio event loop."""
    now = time.monotonic()
    should_spawn = False
    cached_val: float | None = None
    with _rss_cache_lock:
        entry = _rss_cache.get(pid)
        if entry is not None:
            ts, cached_val = entry
            if (now - ts) < ttl_seconds:
                return cached_val
        if allow_async_refresh and pid not in _rss_refresh_inflight:
            _rss_refresh_inflight.add(pid)
            should_spawn = True

    if should_spawn:
        def _bg_refresh() -> None:
            try:
                val = _read_pid_rss_mb(pid)
                with _rss_cache_lock:
                    _rss_cache[pid] = (time.monotonic(), val)
            finally:
                with _rss_cache_lock:
                    _rss_refresh_inflight.discard(pid)

        threading.Thread(
            target=_bg_refresh,
            name=f"cantir-rss-{pid}",
            daemon=True,
        ).start()

    return cached_val


def _evict_pid_rss_cache(pid: int) -> None:
    with _rss_cache_lock:
        _rss_cache.pop(pid, None)
        _rss_refresh_inflight.discard(pid)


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

    def get_running(
        self,
        ws_id: str,
        bu_slug: str,
        *,
        refresh_rss: bool = False,
    ) -> DshWebInstance | None:
        if bu_slug not in SLUG_TO_BU_ID:
            return None
        typed_slug: BuSlug = bu_slug  # type: ignore[assignment]
        with self._pool_lock:
            managed = self._procs.get((ws_id, typed_slug))
            if managed is None or managed.process.poll() is not None:
                return None
            if refresh_rss:
                cached = _get_cached_pid_rss_mb(managed.instance.pid, allow_async_refresh=True)
                if cached is not None:
                    managed.instance.rss_mb = cached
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
                    return existing.instance
                if existing is not None:
                    _evict_pid_rss_cache(existing.instance.pid)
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

            initial_rss = _read_pid_rss_mb(proc.pid)
            with _rss_cache_lock:
                _rss_cache[proc.pid] = (time.monotonic(), initial_rss)
            instance = DshWebInstance(
                workspace_id=ws_id,
                bu_id=bu_id,
                bu_slug=typed_slug,
                mcp_scope=mcp_scope,
                port=upstream_port,
                auth_token=parsed_token[0],
                pid=proc.pid,
                rss_mb=initial_rss,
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

    def status_for_workspace(
        self,
        ws_id: str,
        *,
        include_rss: bool = False,
    ) -> list[dict[str, Any]]:
        """Return non-secret status descriptors for all 3 BU slots (running or lazily stopped)."""
        items: list[dict[str, Any]] = []
        for slug, bu_id in SLUG_TO_BU_ID.items():
            inst = self.get_running(ws_id, slug, refresh_rss=include_rss)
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
            _evict_pid_rss_cache(managed.instance.pid)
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
