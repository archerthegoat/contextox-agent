"""Empirical boot & contract verification for 100% Native `plugins/cantir-ui/` inside `dsh --profile web`."""

from __future__ import annotations

import http.cookiejar
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import unittest
import urllib.request

from deepseek_harness_runtime import bundled_runtime_path

REPO_ROOT = Path(__file__).resolve().parents[1]
PLUGIN_DIR = REPO_ROOT / "plugins" / "cantir-ui"


class TestCantirUiPlugin(unittest.TestCase):
    """Verify 100% native `plugins/cantir-ui/` manifest, syntax, 4-panel Cordis contracts, VM smoke, and live `dsh --profile web` boot."""

    def test_zero_outer_shell_manifest_and_js_syntax(self) -> None:
        pkg_path = PLUGIN_DIR / "package.json"
        index_path = PLUGIN_DIR / "index.js"
        client_path = PLUGIN_DIR / "client.js"
        self.assertTrue(pkg_path.is_file(), "plugins/cantir-ui/package.json missing")
        self.assertTrue(index_path.is_file(), "plugins/cantir-ui/index.js missing")
        self.assertTrue(client_path.is_file(), "plugins/cantir-ui/client.js missing")

        # Strict zero outer shell / zero iframe artifacts invariant
        for forbidden_file in ("shell.html", "shell.js", "workbench.js"):
            self.assertFalse(
                (PLUGIN_DIR / forbidden_file).exists(),
                f"Legacy outer-shell artifact must not exist: plugins/cantir-ui/{forbidden_file}",
            )

        client_src = client_path.read_text(encoding="utf-8")
        for forbidden_ref in ("<iframe", "createElement(\"iframe\"", "postMessage", "cantir-embed-chat:", "cantir-embed-studio", "/workbench/"):
            self.assertNotIn(
                forbidden_ref,
                client_src,
                f"Native Cordis plugin must not contain legacy iframe/outer-shell reference: {forbidden_ref}",
            )

        pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
        self.assertEqual(pkg["name"], "cantir-ui")
        self.assertEqual(pkg["exports"]["./client"], "./client.js")
        self.assertEqual(pkg["exports"]["./package.json"], "./package.json")
        self.assertEqual(pkg["dsh"]["client"]["platform"], "web")
        inject_list = pkg["dsh"]["client"]["inject"]
        for required_dep in (
            "@deepseek-ai/dsh-client-ui-renderer",
            "@deepseek-ai/dsh-client-ui-slots",
            "@deepseek-ai/dsh-client-ui-layout",
            "@deepseek-ai/dsh-client-ui-sidebar",
            "@deepseek-ai/dsh-client-ui-conversation",
            "@deepseek-ai/dsh-client-ui-sidebar-right",
        ):
            self.assertIn(required_dep, inject_list, f"Missing required dsh client inject: {required_dep}")

        node_bin = shutil.which("node")
        if node_bin:
            for js_file in (index_path, client_path):
                res = subprocess.run(
                    [node_bin, "--check", str(js_file)],
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )
                self.assertEqual(
                    res.returncode,
                    0,
                    f"node --check failed for {js_file.name}: {res.stderr}",
                )

    def test_native_cordis_slots_security_kb_builder_org_and_ai_sync_contracts(self) -> None:
        client_src = (PLUGIN_DIR / "client.js").read_text(encoding="utf-8")

        # 1. Exact Scheme A Twin-L SVG geometry + #22D3EE contract line + Chinese branding
        for token in (
            'id: "cantir-ui"',
            "0 0 60 32",
            "M0 8H8V24H44V32H0Z",
            "M16 0H60V24H52V8H16Z",
            "#22D3EE",
            "Cantir — 跨部门企业知识库工作台",
            "企业知识库工作台",
        ):
            self.assertIn(token, client_src, f"Missing branding token: {token}")

        # 2. First-class native Cordis UI slots & 4 native panel keys + --dsw-* design tokens
        for slot_marker in (
            "sidebar.brand.mark",
            "sidebar.brand.name",
            "conversation.hero.brand.mark",
            "conversation.hero.frame",
            "conversation.header.leading",
            "sidebar.panellist",
            "sidebar.panellist.trailing",
            "sidebar.footer.action",
            'name: "main"',
            "shell.overlay",
            "cantir-kb",
            "cantir-builder",
            "cantir-org",
            "cantir-security",
            "selectPanel",
            "var(--dsw-alias-bg-base",
            "var(--dsw-alias-bg-subtle",
            "var(--dsw-alias-border-l1",
            "var(--dsw-alias-label-primary",
            "var(--dsw-alias-label-secondary",
            "padding: 2px 4px 2px 44px",
            "Preview Notice",
            "Continue",
        ):
            self.assertIn(slot_marker, client_src, f"Missing native Cordis slot/theme marker: {slot_marker}")

        # 3. Security Lockdown, Red-Team & 4-Tier PEP markers MUST stay strictly intact
        for sec_marker in (
            "local-simulated-bu-actor",
            "Lockdown Active · session-log OFF · 0 coding tools",
            "安全沙箱已锁",
            "安全与审计",
            "finance_read_ecom_pii",
            "finance_read_sku_cost",
            "ecom_read_finance_pnl",
            "forged_hmac_token",
            "k_anonymity_small_bucket",
            "财务越权读电商手机号",
            "财务越权读SKU底价",
            "电商越权读财务总账",
            "伪造签名令牌",
            "k-匿名小样本拦截",
            "绝密不跨境",
            "审批脱敏可见",
            "仅聚合可见",
            "共享口径",
            "权限网关已拦截（403）",
            "🔒 绝密不可提权",
            "验证 403 拦截",
        ):
            self.assertIn(sec_marker, client_src, f"Missing security/PEP marker: {sec_marker}")

        # 4. Exact 11 seeded Chinese table labels & 4 Chinese Starter Prompt Cards
        for tbl_or_prompt in (
            "dim_channel_campaign_map_dirty",
            "ecom_ad_creatives_bids",
            "ecom_sku_supplier_cost",
            "ods_ad_spend_daily_raw",
            "ods_ch_order_events_raw",
            "ods_erp_returns_clawbacks_raw",
            "ods_wms_logistics_cost_raw",
            "fin_accrued_mktg_ledger",
            "fin_company_pnl",
            "fin_fixed_cost_payroll",
            "fin_recognized_rev_gl",
            "① 查看原库脏数据",
            "② 物理清洗与字段设计",
            "③ 跨部门口径对账",
            "④ 越权隔离安全测试",
        ):
            self.assertIn(tbl_or_prompt, client_src, f"Missing 11-table / starter prompt marker: {tbl_or_prompt}")

        # 5. Panel 1 (KB 5 Multi-Views + Lineage SVG + Custom Views + Clone)
        for kb_marker in (
            "📊 实时数据表",
            "📋 字段与口径表",
            "🕸 血缘关系图",
            "🗂 密级看板",
            "🧬 JSON 契约与存证",
            "+ 新建视图",
            "/view-data",
            "/views",
            "/clone-draft",
            "💬 让 AI 分析当前视图",
            "💬 让 AI 解读/问数",
            "✏️ 基于此库迭代新版本",
            "源库原表",
            "只读清洗",
            "知识库实体",
            "授权消费部门",
        ):
            self.assertIn(kb_marker, client_src, f"Missing KB Multi-View marker: {kb_marker}")

        # 6. Panel 2 (3-Stage Wide Builder Canvas + Drag-and-Drop + Reconciliation + Final Approve)
        for builder_marker in (
            "阶段 1 · 接入与多表拖拽预览",
            "阶段 2 · 物理清洗与 JSON 建模",
            "阶段 3 · 口径对账确认与终审入库",
            "+ 上传散落文件",
            "+ 配置只读数据库",
            "可用数据表池",
            "已选入知识库画布",
            "draggable: true",
            "onDragStart",
            "onDragOver",
            "onDrop",
            "/kb/canvas-tables",
            "✨ AI 推荐关联与字段",
            "💬 让 AI 诊断此表",
            "自动检测并执行只读清洗",
            "清洗前（原库）",
            "清洗后（标准视图）",
            "💬 AI 解读清洗变化",
            "从已选源表快速添加字段",
            "✨ AI 帮我优化字段与口径",
            "保存并推送业务确认 →",
            "¥3,200万",
            "¥2,640万",
            "¥2,190万",
            "¥1,000万",
            "¥1,140万",
            "财务部口径确认",
            "电商部业务确认",
            "👑 超管一键双边代签（演示快捷）",
            "/kb/super-admin-quick-confirm",
            "💬 AI 生成口径对账说明",
            "高权限终审 · 正式合入知识库",
            "已正式入库 · 企业知识库 v1.0 生效",
            "在「📚 知识库多视图」中查看 →",
            "/kb/final-approve",
        ):
            self.assertIn(builder_marker, client_src, f"Missing 3-Stage Builder marker: {builder_marker}")

        # 7. Panel 3 (Org RBAC + 4-Tier Grants + Process Warm) & Cmd+K + Bidirectional AI Sync
        for org_sync_marker in (
            "/org/overview",
            "/org/departments",
            "/org/personas",
            "/org/grants",
            "/org/processes/",
            "部门与隔离进程",
            "成员与身份角色",
            "4级权限矩阵与提权审批",
            "⚡ 预热进程",
            "切入该部门对话 →",
            "+ 新建业务部门",
            "以此身份体验 →",
            "+ 新增成员角色",
            "+ 签发脱敏临时授权",
            "撤销授权",
            "⌘K",
            "buNavigationLocked",
            "switchingBu",
            "切换中…",
            "/bu/finance/",
            "/bu/ecommerce/",
            "/bu/federation/",
            "🔗 AI联动",
            "✨ AI 正在查看",
            "← 返回对话",
            "kb_ui_focus",
            "kb_tables_updated",
            "org_updated",
            "kb_views_updated",
            "policy_audit_receipt",
            "silver_views_compiled",
        ):
            self.assertIn(org_sync_marker, client_src, f"Missing Org/CmdK/AI-Sync marker: {org_sync_marker}")

    def test_node_vm_native_panels_cmdk_rbac_and_sse_sync_smoke(self) -> None:
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary not available on PATH for VM smoke check")

        client_path = (PLUGIN_DIR / "client.js").resolve()
        smoke_script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

const clientCode = fs.readFileSync(process.argv[1], "utf8");

function createMockEnv({ pathname = "/bu/federation/" } = {}) {
  const origin = "http://127.0.0.1:8788";
  const fetchCalls = [];
  const navigatedTo = [];
  const windowListeners = new Map();
  const esInstances = [];
  let previewNoticeClicked = false;
  let sendBtnClicked = false;

  const mockSendBtn = { disabled: false, closest: () => null, click: () => { sendBtnClicked = true; } };
  const mockTextarea = {
    tagName: "TEXTAREA",
    value: "",
    focused: false,
    events: [],
    focus() { this.focused = true; },
    closest: (sel) => (sel === "form" ? { querySelector: () => mockSendBtn } : null),
    dispatchEvent(ev) { this.events.push(ev.type); return true; },
  };
  const mockPreviewContinueBtn = { textContent: "Continue", click() { previewNoticeClicked = true; } };
  const mockPreviewDialog = {
    textContent: "Preview Notice: experimental build",
    querySelectorAll: (sel) => (sel === "button" ? [mockPreviewContinueBtn] : []),
  };

  const sessionMap = new Map();
  const sessionStorage = {
    getItem: (k) => (sessionMap.has(k) ? sessionMap.get(k) : null),
    setItem: (k, v) => sessionMap.set(k, String(v)),
    removeItem: (k) => sessionMap.delete(k),
  };

  class MockEventSource {
    constructor(url) {
      this.url = url;
      this.listeners = new Map();
      this.closed = false;
      esInstances.push(this);
    }
    addEventListener(type, fn) {
      if (!this.listeners.has(type)) this.listeners.set(type, []);
      this.listeners.get(type).push(fn);
    }
    emitEvent(type, dataObj) {
      const ev = { type, data: JSON.stringify(dataObj) };
      for (const fn of this.listeners.get(type) || []) fn(ev);
    }
    close() { this.closed = true; }
  }

  class MockMutationObserver {
    constructor(cb) { this.cb = cb; }
    observe() {}
    disconnect() {}
  }

  class MockEvent {
    constructor(type, init) { this.type = type; Object.assign(this, init || {}); }
  }

  const sha64 = "a".repeat(64);
  const sampleSources = [
    { table_name: "ods_ch_order_events_raw", bu_id: "ecom_bu", access_tier: "PRIVATE_NEVER_CROSS", row_count: 320000 },
    { table_name: "ecom_sku_supplier_cost", bu_id: "ecom_bu", access_tier: "ELEVATION_GATED", row_count: 1500 },
    { table_name: "fin_recognized_rev_gl", bu_id: "fin_bu", access_tier: "BOUNDARY_AGGREGATE", row_count: 24000 },
    { table_name: "fin_accrued_mktg_ledger", bu_id: "fin_bu", access_tier: "BOUNDARY_AGGREGATE", row_count: 18000 },
    { table_name: "dim_channel_campaign_map_dirty", bu_id: "ecom_bu", access_tier: "SHARED_CONTRACT", row_count: 420 },
  ];
  const sampleEntries = [
    {
      entry_id: "kbe_baseline_channel_sku",
      version: "v1.0.0",
      title_zh: "《青岚轻户外 · 渠道与商品主数据标准库》",
      entity_name_zh: "《青岚轻户外 · 渠道与商品主数据标准库》",
      summary_zh: "统一全渠道编码、活动归属与商品主数据标准",
      source_tables: ["dim_channel_campaign_map_dirty", "ods_ch_order_events_raw"],
      fields: [
        { key: "channel_id", label_zh: "渠道编码", json_type: "string", access_tier: "SHARED_CONTRACT", selected: true, source_mapping: "dim.channel_id", formula_zh: "统一标准码" },
        { key: "gmv_paid_wan", label_zh: "支付GMV", json_type: "number", access_tier: "BOUNDARY_AGGREGATE", selected: true, source_mapping: "ods.pay_amount_fen", formula_zh: "SUM/100/10000" },
      ],
      schema_sha256: sha64,
      approved_by: "陈明（企业超管）",
      approver_name: "陈明（企业超管）",
      audit_receipt_id: "aud_base_1",
      business_confirmers: [],
      compiled_json_schema: { type: "object", properties: { channel_id: { type: "string" } } },
      status: "active",
    },
    {
      entry_id: "kbe_baseline_rev_recognition",
      version: "v1.0.0",
      title_zh: "《青岚轻户外 · 财务收入确认与退货口径规范》",
      entity_name_zh: "《青岚轻户外 · 财务收入确认与退货口径规范》",
      summary_zh: "明确 GMV -> 有效成交 -> 财务净确收三数对账规则",
      source_tables: ["fin_recognized_rev_gl", "ods_erp_returns_clawbacks_raw", "ods_ch_order_events_raw"],
      fields: [{ key: "fiscal_month", label_zh: "财务月份", json_type: "string", access_tier: "SHARED_CONTRACT", selected: true }],
      schema_sha256: sha64,
      approved_by: "陈明（企业超管）",
      approver_name: "陈明（企业超管）",
      audit_receipt_id: "aud_base_2",
      business_confirmers: [],
      compiled_json_schema: { type: "object", properties: {} },
      status: "active",
    },
  ];
  const sampleDraft = {
    draft_id: "draft_1",
    workspace_id: "ws_demo",
    version: 1,
    schema_sha256: sha64,
    status: "in_review",
    entity_name_zh: "青岚轻户外·跨部门月度经营对账知识条目",
    fields: [
      { key: "fiscal_month", label_zh: "财务月份", json_type: "string", access_tier: "SHARED_CONTRACT", selected: true },
      { key: "fin_net_revenue_wan", label_zh: "财务净确收", json_type: "number", access_tier: "BOUNDARY_AGGREGATE", selected: true },
    ],
    compiled_json_schema: { type: "object", properties: {} },
  };
  let savedCustomViews = [];
  let activeGrants = [];

  async function mockFetch(url, opts) {
    const method = (opts && opts.method) || "GET";
    const body = opts && opts.body ? JSON.parse(opts.body) : null;
    fetchCalls.push({ url, method, body });

    const okJson = (obj, status = 200) => ({
      ok: status >= 200 && status < 300,
      status,
      text: async () => JSON.stringify(obj),
    });

    if (url.startsWith("/api/cantir/bootstrap")) {
      return okJson({ workspace_id: "ws_demo", enterprise_name: "Qinglan Outdoor (青岚轻户外)", total_rows: 505600 });
    }
    if (url === "/api/workspaces/ws_demo") {
      return okJson({ workspace_id: "ws_demo", enterprise_name: "Qinglan Outdoor (青岚轻户外)", seeded: true, total_rows: 505600, business_units: [] });
    }
    if (url.startsWith("/api/workspaces/ws_demo/sources?")) {
      return okJson({ workspace_id: "ws_demo", sources: sampleSources });
    }
    if (url === "/api/workspaces/ws_demo/org/overview") {
      return okJson({
        workspace_id: "ws_demo",
        enterprise_name: "Qinglan Outdoor (青岚轻户外)",
        departments: [
          { dept_id: "federation_mediator", slug: "federation", name_zh: "跨部门总控", owner_name: "林岚", dsh_bu_scope: "federation_mediator", accent_color: "#818CF8", table_count: 11, kb_count: 2, process_status: "running", process_pid: 1001 },
          { dept_id: "fin_bu", slug: "finance", name_zh: "财务部", owner_name: "周远", dsh_bu_scope: "fin_bu", accent_color: "#F59E0B", table_count: 4, kb_count: 1, process_status: "stopped", process_pid: null },
          { dept_id: "ecom_bu", slug: "ecommerce", name_zh: "电商部", owner_name: "苏禾", dsh_bu_scope: "ecom_bu", accent_color: "#22D3EE", table_count: 7, kb_count: 2, process_status: "stopped", process_pid: null },
        ],
        personas: [
          { persona_id: "persona_super_admin", display_name: "陈明", title_zh: "超级管理员", dept_id: "federation_mediator", actor_bu: "federation_mediator", actor_role: "super_admin", scope_summary_zh: "全局监管", is_default: true },
          { persona_id: "persona_fed_officer", display_name: "林岚", title_zh: "跨部门治理官", dept_id: "federation_mediator", actor_bu: "federation_mediator", actor_role: "federation_mediator", scope_summary_zh: "聚合对账" },
          { persona_id: "persona_fin_bp", display_name: "周远", title_zh: "财务BP", dept_id: "fin_bu", actor_bu: "fin_bu", actor_role: "bu_analyst", scope_summary_zh: "财务视角" },
          { persona_id: "persona_ecom_ops", display_name: "苏禾", title_zh: "电商运营", dept_id: "ecom_bu", actor_bu: "ecom_bu", actor_role: "bu_analyst", scope_summary_zh: "电商视角" },
        ],
        grants: activeGrants,
        permission_matrix: [
          {
            table_name: "ods_ch_order_events_raw", owner_bu: "ecom_bu", access_tier: "PRIVATE_NEVER_CROSS", row_count: 320000,
            access_by_bu: {
              fin_bu: { effect: "denied", label_zh: "绝密拦截", can_grant: false },
              ecom_bu: { effect: "owner", label_zh: "本部门全权", can_grant: false },
              federation_mediator: { effect: "denied", label_zh: "绝密拦截", can_grant: false },
              super_admin: { effect: "super_admin_masked", label_zh: "超管脱敏", can_grant: false },
            },
          },
          {
            table_name: "ecom_sku_supplier_cost", owner_bu: "ecom_bu", access_tier: "ELEVATION_GATED", row_count: 1500,
            access_by_bu: {
              fin_bu: activeGrants.some((g) => g.status === "active")
                ? { effect: "elevated", label_zh: "已脱敏授权", grant_id: "grt_1", can_grant: false }
                : { effect: "denied", label_zh: "需审批提权", can_grant: true },
              ecom_bu: { effect: "owner", label_zh: "本部门全权", can_grant: false },
              federation_mediator: { effect: "denied", label_zh: "需审批提权", can_grant: true },
              super_admin: { effect: "super_admin_masked", label_zh: "超管脱敏", can_grant: false },
            },
          },
        ],
      });
    }
    if (url === "/api/workspaces/ws_demo/org/grants" && method === "POST") {
      if (body.target_table === "ods_ch_order_events_raw") {
        return okJson({ code: "private_never_cross_cannot_elevate", message: "绝密不跨境禁止提权", detail: { audit_receipt_id: "aud_deny_priv" } }, 403);
      }
      const g = { grant_id: "grt_1", target_table: body.target_table, grantee_bu: body.grantee_bu, granted_by: body.granted_by, reason_zh: body.reason_zh, status: "active" };
      activeGrants = [g];
      return okJson(g, 201);
    }
    if (url === "/api/workspaces/ws_demo/org/grants/grt_1" && method === "DELETE") {
      activeGrants = activeGrants.map((g) => ({ ...g, status: "revoked" }));
      return okJson({ grant_id: "grt_1", status: "revoked" }, 200);
    }
    if (url.startsWith("/api/workspaces/ws_demo/org/processes/") && url.endsWith("/warm") && method === "POST") {
      return okJson({ bu_slug: "finance", status: "running", pid: 9988 }, 200);
    }
    if (url.includes("/preview?")) {
      if (url.includes("actor_role=bu_analyst") && url.includes("ods_ch_order_events_raw")) {
        return okJson({
          code: "policy_denied", message_zh: "跨部门 403 拦截", receipt_id: "rcpt_403",
          requested_tier: "PRIVATE_NEVER_CROSS", owner_bu: "ecom_bu", table_name: "ods_ch_order_events_raw",
        }, 403);
      }
      return okJson({
        workspace_id: "ws_demo", table_name: "ods_ch_order_events_raw", stage: "raw",
        access_tier: "PRIVATE_NEVER_CROSS", total_rows: 320000,
        columns: [{ name: "order_id", dtype: "VARCHAR" }, { name: "user_phone", dtype: "VARCHAR", sensitive_stripped: true }],
        rows: [{ order_id: "O-1", user_phone: "[绝密列 · 超管脱敏展示]" }],
        dirty_highlights: [{ row_index: 0, column: "order_id", badge_zh: "分单位", detail_zh: "金额为分" }],
        receipt_id: "rcpt_super_1",
      });
    }
    if (url === "/api/workspaces/ws_demo/kb/pipeline") {
      return okJson({
        workspace_id: "ws_demo", steps: [], uploads: [], connections: [],
        schema_draft: sampleDraft,
        business_review: { pushed: true, pushed_sha256: sha64, fin_confirmed: false, ecom_confirmed: false, confirmations: [] },
        final_approval: { unlocked: true, approved: false, silver_ready: true, schema_locked: true, business_confirmed: false },
        kb_entries: sampleEntries,
        selected_tables: ["ods_ch_order_events_raw", "fin_recognized_rev_gl"],
      });
    }
    if (url === "/api/workspaces/ws_demo/kb/entries") {
      return okJson({ workspace_id: "ws_demo", entries: sampleEntries });
    }
    if (url.includes("/kb/entries/") && url.includes("/view-data")) {
      return okJson({
        workspace_id: "ws_demo", entry_id: "kbe_baseline_channel_sku", entity_name_zh: sampleEntries[0].entity_name_zh,
        data_columns: [
          { key: "channel_id", label_zh: "渠道编码", dtype: "VARCHAR", access_tier: "SHARED_CONTRACT" },
          { key: "gmv_paid_wan", label_zh: "支付GMV(万)", dtype: "DOUBLE", access_tier: "BOUNDARY_AGGREGATE" },
        ],
        data_rows: [{ channel_id: "CH_DOUYIN", gmv_paid_wan: 1420.5 }],
        lineage: {
          source_nodes: [{ id: "src:ods", table_name: "ods_ch_order_events_raw", label_zh: "电商订单流水", owner_bu: "ecom_bu", access_tier: "PRIVATE_NEVER_CROSS", row_count: 320000 }],
          transform_nodes: [{ id: "tr:silver", label_zh: "只读物理清洗", rules_count: 5 }],
          kb_node: { id: "kb:kbe_baseline_channel_sku", label_zh: "渠道主数据标准库", version: "v1.0.0", field_count: 2 },
          consumer_nodes: [{ id: "bu:fin", label_zh: "财务部", access_label: "聚合可见" }],
          edges: [
            { from: "src:ods", to: "tr:silver", label_zh: "只读抽取" },
            { from: "tr:silver", to: "kb:kbe_baseline_channel_sku", label_zh: "标准建模" },
            { from: "kb:kbe_baseline_channel_sku", to: "bu:fin", label_zh: "受控授权" },
          ],
        },
        saved_views: [
          { view_id: "view_builtin_table", name_zh: "实时数据表", view_type: "table", is_builtin: true },
          ...savedCustomViews,
        ],
        receipt_id: "aud_vd_1",
      });
    }
    if (url.includes("/kb/entries/") && url.endsWith("/views") && method === "POST") {
      const v = { view_id: "view_custom_1", ...body, is_builtin: false };
      savedCustomViews = [v];
      return okJson(v, 201);
    }
    if (url.includes("/views/view_custom_1") && method === "DELETE") {
      savedCustomViews = [];
      return okJson({ view_id: "view_custom_1", deleted: true }, 200);
    }
    if (url === "/api/workspaces/ws_demo/kb/canvas-tables" && method === "PUT") {
      return okJson({ workspace_id: "ws_demo", tables: body.tables, updated_at: "2026-10-01T12:00:00Z" });
    }
    if (url.includes("/clone-draft") && method === "POST") {
      return okJson({ schema_draft: { ...sampleDraft, version: 2, status: "draft" }, selected_tables: ["fin_recognized_rev_gl"] });
    }
    if (url === "/api/workspaces/ws_demo/kb/super-admin-quick-confirm" && method === "POST") {
      return okJson({ final_approval_unlocked: true });
    }
    if (url === "/api/workspaces/ws_demo/kb/final-approve" && method === "POST") {
      return okJson({ entry: { ...sampleEntries[0], entry_id: "kbe_new_1", version: "v1.0.1" }, audit_receipt: { receipt_id: "aud_fin_1" } });
    }
    if (url.startsWith("/api/workspaces/ws_demo/audit-receipts")) {
      return okJson({
        workspace_id: "ws_demo",
        receipts: [{ receipt_id: "aud_1", created_at: "2026-10-01T10:00:00Z", bu_id: "fin_bu", actor_role: "bu_analyst", tool_name: "preview", target_resource: "ods_ch_order_events_raw", requested_tier: "PRIVATE_NEVER_CROSS", decision: "deny", reason_code: "cross_bu_private_denied", detail: "已拦截" }],
        total_count: 1,
        denied_count: 1,
      });
    }
    return okJson({ plans: [], receipts: [], total_count: 0, denied_count: 0 });
  }

  const document = {
    title: "DeepSeek Harness",
    head: { appendChild: (n) => n },
    body: { classList: { toggle() {}, has: () => false } },
    createElement: (tag) => ({ tagName: tag.toUpperCase(), setAttribute() {}, parentNode: { removeChild() {} } }),
    querySelectorAll: (sel) => (sel === '[role="dialog"]' ? [mockPreviewDialog] : []),
    querySelector: (sel) => {
      if (sel === "[data-composer-input]") return mockTextarea;
      if (sel === "title") return { textContent: "DeepSeek Harness" };
      return null;
    },
  };

  const windowObj = {
    location: {
      pathname, origin, href: origin + pathname,
      assign: (p) => navigatedTo.push(p),
    },
    addEventListener: (type, fn) => {
      if (!windowListeners.has(type)) windowListeners.set(type, []);
      windowListeners.get(type).push(fn);
    },
    removeEventListener: (type, fn) => {
      windowListeners.set(type, (windowListeners.get(type) || []).filter((x) => x !== fn));
    },
    __ModuleLoader__: { loaded: null, load(def) { this.loaded = def; } },
  };

  const mockReact = {
    Fragment: Symbol("Fragment"),
    Component: class Component { constructor(p) { this.props = p; this.state = {}; } },
    createElement(type, props, ...children) { return { type, props: { ...(props || {}), children } }; },
    useState: (init) => [typeof init === "function" ? init() : init, () => {}],
    useEffect: () => {},
    useRef: (init) => ({ current: init }),
    useSyncExternalStore: (_sub, getSnap) => getSnap(),
  };

  function renderTree(node, depth = 0) {
    if (node == null || typeof node === "boolean" || typeof node === "string" || typeof node === "number") return node;
    if (Array.isArray(node)) return node.map((c) => renderTree(c, depth + 1));
    if (depth > 28) return node;
    if (typeof node.type === "function") {
      if (node.type.prototype && node.type.prototype.render) {
        const inst = new node.type(node.props);
        return renderTree(inst.render(), depth + 1);
      }
      return renderTree(node.type(node.props), depth + 1);
    }
    if (node.props && node.props.children) return { ...node, renderedChildren: renderTree(node.props.children, depth + 1) };
    return node;
  }

  // Mock native `dsh` layout service (`ctx.layout.selectPanel` + `panelInfo` store)
  let layoutActivePanelId = null;
  const layoutSubs = new Set();
  const mockLayout = {
    selectedHistory: [],
    panelInfo: {
      getSnapshot: () => ({ activePanelId: layoutActivePanelId }),
      subscribe: (fn) => { layoutSubs.add(fn); return () => layoutSubs.delete(fn); },
    },
    selectPanel(panelId) {
      layoutActivePanelId = panelId;
      this.selectedHistory.push(panelId);
      for (const fn of layoutSubs) fn();
    },
  };

  const sandbox = {
    window: windowObj, globalThis: windowObj, document, sessionStorage,
    fetch: mockFetch, EventSource: MockEventSource, MutationObserver: MockMutationObserver,
    Event: MockEvent, InputEvent: MockEvent, KeyboardEvent: MockEvent,
    requestAnimationFrame: () => 1, cancelAnimationFrame: () => {},
    setTimeout: (fn, delay) => { if ((delay || 0) <= 100) fn(); return 1; },
    clearTimeout: () => {}, console,
  };
  vm.createContext(sandbox);
  vm.runInContext(clientCode, sandbox, { filename: "client.js" });

  const def = windowObj.__ModuleLoader__.loaded;
  assert(def && def.id === "cantir-ui", "Module did not register cantir-ui");
  const modExports = def.factory((id) => { assert.strictEqual(id, "react"); return mockReact; });

  const registeredSlots = [];
  const effectCleanups = [];
  const ctx = {
    layout: mockLayout,
    get: (k) => (k === "layout" ? mockLayout : null),
    effect(fn) {
      const cleanup = fn();
      if (typeof cleanup === "function") effectCleanups.push(cleanup);
    },
    slots: {
      inject(_name, fn) { return fn(); },
      register(meta, comp) {
        registeredSlots.push({ meta, comp });
        return () => {};
      },
    },
    inject(deps, fn) {
      if (deps.includes("layout")) fn({ layout: mockLayout, effect: (e) => { const c = e(); if (typeof c === "function") effectCleanups.push(c); } });
    },
  };

  const store = modExports.apply(ctx);
  return {
    store, registeredSlots, fetchCalls, navigatedTo, esInstances, mockLayout, sessionStorage,
    mockTextarea, renderTree,
    getPreviewNoticeClicked: () => previewNoticeClicked,
    getSendBtnClicked: () => sendBtnClicked,
    cleanup: () => effectCleanups.forEach((fn) => fn()),
  };
}

(async () => {
  const env = createMockEnv({ pathname: "/bu/federation/" });
  await new Promise((r) => setImmediate(r));
  await new Promise((r) => setImmediate(r));

  // 1. Native Cordis slot registrations (4 sidebar.panellist + 4 trailing + 4 main + footer.action + header + hero + overlay)
  const bySlot = (name) => env.registeredSlots.filter((s) => s.meta.name === name);
  const mainKeys = bySlot("main").map((s) => s.meta.key).sort();
  assert.deepStrictEqual(mainKeys, ["cantir-builder", "cantir-kb", "cantir-org", "cantir-security"]);
  const panellistIds = bySlot("sidebar.panellist").map((s) => s.meta.id).sort();
  assert.deepStrictEqual(panellistIds, ["cantir-builder", "cantir-kb", "cantir-org", "cantir-security"]);
  const trailingIds = bySlot("sidebar.panellist.trailing").map((s) => s.meta.id).sort();
  assert.deepStrictEqual(trailingIds, ["cantir-builder", "cantir-kb", "cantir-org", "cantir-security"]);
  assert.strictEqual(bySlot("sidebar.footer.action").length, 1);
  assert.strictEqual(bySlot("conversation.header.leading").length, 1);
  assert.strictEqual(bySlot("conversation.hero.frame").length, 1);
  assert.strictEqual(bySlot("shell.overlay").length, 1);

  // 2. Hydration & Preview Notice auto-dismiss
  let snap = env.store.getSnapshot();
  assert.strictEqual(snap.activePanelId, null, "Default boot must be pure native dsh AI Chat (activePanelId === null)");
  assert.strictEqual(snap.superAdminMode, true, "Default persona on federation must be super_admin");
  assert.strictEqual(snap.kbEntries.length, 2, "Must hydrate 2 baseline KBs");
  assert.strictEqual(snap.selectedTables.length, 2, "Must hydrate selected canvas tables");
  assert.strictEqual(env.getPreviewNoticeClicked(), true, "Preview Notice modal must be auto-dismissed");

  // 3. Native `selectPanel` switching across all 4 panels & back to conversation (null)
  for (const pid of ["cantir-kb", "cantir-builder", "cantir-org", "cantir-security", null]) {
    env.store.selectPanel(pid);
    assert.strictEqual(env.store.getSnapshot().activePanelId, pid);
    assert.strictEqual(env.mockLayout.panelInfo.getSnapshot().activePanelId, pid);
  }

  // 4. Cmd+K 0ms persona switch -> bu_analyst triggers real 403 preview shield
  await env.store.selectPersona("persona_fin_bp", { navigateIfCrossBu: false });
  snap = env.store.getSnapshot();
  assert.strictEqual(snap.activePersonaId, "persona_fin_bp");
  assert.strictEqual(snap.superAdminMode, false);
  assert(snap.previewDenied && snap.previewDenied.status === 403, "403 shield must trigger for bu_analyst on PRIVATE_NEVER_CROSS");

  // 5. Switch back to super_admin, test drag-and-drop canvas persistence, KB custom view CRUD, clone-draft, quick-confirm, final-approve
  await env.store.selectPersona("persona_super_admin", { navigateIfCrossBu: false });
  assert.strictEqual(env.store.getSnapshot().superAdminMode, true);

  await env.store.updateCanvasTables(["fin_recognized_rev_gl", "ods_ch_order_events_raw"], "user_drag");
  assert(env.fetchCalls.some((c) => c.url === "/api/workspaces/ws_demo/kb/canvas-tables" && c.method === "PUT"));

  await env.store.createKbView("kbe_baseline_channel_sku", { name_zh: "高密级视图", view_type: "board", group_by: "access_tier", filter_tier: "BOUNDARY_AGGREGATE", visible_columns: ["channel_id"] });
  assert(env.fetchCalls.some((c) => c.url.endsWith("/kb/entries/kbe_baseline_channel_sku/views") && c.method === "POST"));
  await env.store.deleteKbView("kbe_baseline_channel_sku", "view_custom_1");
  assert(env.fetchCalls.some((c) => c.url.endsWith("/views/view_custom_1") && c.method === "DELETE"));

  await env.store.cloneEntryToDraft("kbe_baseline_rev_recognition");
  assert.strictEqual(env.store.getSnapshot().activePanelId, "cantir-builder");
  assert.strictEqual(env.store.getSnapshot().builderStage, 2);

  await env.store.superAdminQuickConfirm();
  assert(env.fetchCalls.some((c) => c.url === "/api/workspaces/ws_demo/kb/super-admin-quick-confirm"));
  await env.store.finalApproveKb();
  const finCall = env.fetchCalls.find((c) => c.url === "/api/workspaces/ws_demo/kb/final-approve");
  assert(finCall && finCall.body.actor_role === "kb_admin");

  // 6. Org RBAC 4-Tier Elevation Grants (ELEVATION_GATED grant/revoke + PRIVATE_NEVER_CROSS 403 fail-closed)
  const privDeny = await env.store.issueElevationGrant("ods_ch_order_events_raw", "fin_bu");
  assert.strictEqual(privDeny.status, 403);
  const elevOk = await env.store.issueElevationGrant("ecom_sku_supplier_cost", "fin_bu");
  assert.strictEqual(elevOk.status, 201);
  await env.store.revokeElevationGrant("grt_1");
  assert(env.fetchCalls.some((c) => c.url === "/api/workspaces/ws_demo/org/grants/grt_1" && c.method === "DELETE"));

  // 7. SSE `kb_ui_focus` auto-panel switch + `kb_tables_updated`
  assert(env.esInstances.length >= 1, "EventSource must connect");
  env.esInstances[0].emitEvent("kb_ui_focus", {
    seq: 201,
    payload: { view: "kb_library", highlight_entry_id: "kbe_baseline_channel_sku", message_zh: "AI 已展开现有企业知识库" },
  });
  assert.strictEqual(env.store.getSnapshot().activePanelId, "cantir-kb");
  assert.strictEqual(env.store.getSnapshot().aiHighlightEntryId, "kbe_baseline_channel_sku");

  env.esInstances[0].emitEvent("kb_ui_focus", {
    seq: 202,
    payload: { view: "studio", step: 2, highlight_table: "ods_ch_order_events_raw", message_zh: "AI 正在查看电商订单表" },
  });
  assert.strictEqual(env.store.getSnapshot().activePanelId, "cantir-builder");
  assert.strictEqual(env.store.getSnapshot().builderStage, 1);
  assert.strictEqual(env.store.getSnapshot().aiHighlightTable, "ods_ch_order_events_raw");

  env.esInstances[0].emitEvent("kb_tables_updated", { seq: 203, payload: { tables: ["ods_ch_order_events_raw", "fin_company_pnl"] } });
  assert.deepStrictEqual(Array.from(env.store.getSnapshot().selectedTables), ["ods_ch_order_events_raw", "fin_company_pnl"]);

  // 8. `askAiFromPanel` switches back to conversation (`null`) and submits prompt to composer
  const asked = await env.store.askAiFromPanel("请解读知识库三数收入桥");
  assert.strictEqual(asked, true);
  assert.strictEqual(env.store.getSnapshot().activePanelId, null);
  assert.strictEqual(env.mockTextarea.value, "请解读知识库三数收入桥");
  assert.strictEqual(env.getSendBtnClicked(), true);

  // 9. Render smoke test across ALL slots, all 4 main panels, all KB 5 views, all 3 Builder stages, all 3 Org tabs, and Cmd+K modal
  for (const s of env.registeredSlots) {
    if (s.meta.name === "conversation.hero.frame") env.renderTree({ type: s.comp, props: { hero: true, children: [] } });
    else if (s.meta.name === "sidebar.footer.action") {
      env.renderTree({ type: s.comp, props: { wide: true } });
      env.renderTree({ type: s.comp, props: { wide: false } });
    } else if (s.meta.name === "sidebar.panellist") {
      env.renderTree({ type: s.comp, props: { size: 16, active: true } });
    } else if (s.meta.name === "sidebar.panellist.trailing") {
      env.renderTree({ type: s.comp, props: { wide: true, active: false } });
    } else if (s.meta.name === "main" && s.meta.key === "cantir-kb") {
      for (const vid of ["view_builtin_table", "view_builtin_fields", "view_builtin_lineage", "view_builtin_board", "view_builtin_schema"]) {
        env.store.setKbViewId(vid);
        env.renderTree({ type: s.comp, props: {} });
      }
    } else if (s.meta.name === "main" && s.meta.key === "cantir-builder") {
      for (const st of [1, 2, 3]) {
        env.store.setBuilderStage(st);
        env.renderTree({ type: s.comp, props: {} });
      }
    } else if (s.meta.name === "main" && s.meta.key === "cantir-org") {
      for (const tab of ["departments", "personas", "matrix"]) {
        env.store.setOrgTab(tab);
        env.renderTree({ type: s.comp, props: {} });
      }
    } else if (s.meta.name === "shell.overlay") {
      env.store.setCmdkOpen(true);
      env.renderTree({ type: s.comp, props: {} });
      env.store.setCmdkOpen(false);
    } else {
      env.renderTree({ type: s.comp, props: {} });
    }
  }

  // 10. Cross-BU debounced navigation pre-warms target process & saves panel state
  env.store.selectPanel("cantir-org");
  await env.store.switchBuProcess("finance", { personaId: "persona_fin_bp" });
  assert.strictEqual(env.store.getSnapshot().buNavigationLocked, true);
  assert.strictEqual(env.sessionStorage.getItem("cantir_pending_panel"), "cantir-org");
  assert.strictEqual(env.sessionStorage.getItem("cantir_active_persona_id"), "persona_fin_bp");
  assert.deepStrictEqual(env.navigatedTo, ["/bu/finance/"]);

  env.cleanup();
  console.log("CANTIR_NATIVE_VM_SMOKE_PASS");
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
"""
        res = subprocess.run(
            [node_bin, "-e", smoke_script, str(client_path)],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(
            res.returncode,
            0,
            f"Node VM native smoke failed:\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}",
        )
        self.assertIn("CANTIR_NATIVE_VM_SMOKE_PASS", res.stdout)

    def test_live_dsh_profile_web_boots_cantir_ui_plugin(self) -> None:
        dsh_bin = Path(bundled_runtime_path()).resolve()
        self.assertTrue(dsh_bin.is_file(), f"Bundled dsh binary not found at {dsh_bin}")

        plugin_entry = (PLUGIN_DIR / "index.js").resolve()
        expected_client_js = (PLUGIN_DIR / "client.js").read_text(encoding="utf-8")

        with tempfile.TemporaryDirectory(prefix="cantir_ui_plugin_test_") as td:
            tmp = Path(td)
            dsh_home = tmp / "dsh_home"
            home_dir = tmp / "home"
            dsh_home.mkdir()
            home_dir.mkdir()

            patch_file = tmp / "cantir_plugin_patch.yml"
            patch_file.write_text(
                "- id: ui-brand-official\n"
                "  disabled: true\n"
                "- id: session-log-deepseek\n"
                "  disabled: true\n"
                "- id: otel\n"
                "  disabled: true\n"
                "- id: session-telemetry-otel\n"
                "  disabled: true\n"
                "- id: desktop-product-telemetry\n"
                "  disabled: true\n"
                "- id: product-analytics\n"
                "  disabled: true\n"
                "- insert:\n"
                "    - id: cantir-ui\n"
                f"      name: {plugin_entry}\n",
                encoding="utf-8",
            )

            env = os.environ.copy()
            env["DSH_HOME"] = str(dsh_home)
            env["HOME"] = str(home_dir)

            proc = subprocess.Popen(
                [
                    str(dsh_bin),
                    "--profile",
                    "web",
                    "--patch",
                    str(patch_file),
                    "--no-open",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "0",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                env=env,
                cwd=str(home_dir),
            )

            boot_lines: list[str] = []
            auth_url: str | None = None
            try:
                deadline = time.time() + 20.0
                assert proc.stdout is not None
                while time.time() < deadline:
                    line = proc.stdout.readline()
                    if not line:
                        break
                    boot_lines.append(line.rstrip())
                    m = re.search(r"(http://127\.0\.0\.1:\d+/\?token=[^\s]+)", line)
                    if m:
                        auth_url = m.group(1)
                        break

                self.assertIsNotNone(
                    auth_url,
                    f"dsh --profile web failed to emit auth URL. Output: {boot_lines}",
                )
                for line in boot_lines:
                    low = line.lower()
                    self.assertNotIn("error", low, f"Plugin boot error line: {line}")
                    self.assertNotIn("failed", low, f"Plugin boot failure line: {line}")
                    self.assertNotIn("warn", low, f"Plugin boot warning line: {line}")

                assert auth_url is not None
                cj = http.cookiejar.CookieJar()
                opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
                html_resp = opener.open(auth_url, timeout=10)
                self.assertEqual(html_resp.status, 200)
                html = html_resp.read().decode("utf-8", errors="replace")

                m_boot = re.search(
                    r'globalThis\["__DSH_BOOT__"\]\s*=\s*(\{.*?\});?</script>',
                    html,
                    re.S,
                )
                self.assertIsNotNone(m_boot, "__DSH_BOOT__ payload missing from index.html")
                assert m_boot is not None
                boot_data = json.loads(m_boot.group(1))
                entries = boot_data.get("entries", [])
                by_id = {e["id"]: e for e in entries}

                self.assertIn("cantir-ui", by_id, "cantir-ui missing from __DSH_BOOT__")
                self.assertIn("@deepseek-ai/dsh-client-ui-layout", by_id)
                self.assertNotIn(
                    "@deepseek-ai/dsh-client-ui-brand-official",
                    by_id,
                    "ui-brand-official should be disabled when Cantir white-label is active",
                )

                cantir_entry = by_id["cantir-ui"]
                self.assertIn("cantir-ui/client.js", cantir_entry["url"])

                base_url = auth_url.split("/?")[0]
                client_resp = opener.open(f"{base_url}/{cantir_entry['url']}", timeout=10)
                self.assertEqual(client_resp.status, 200)
                served_js = client_resp.read().decode("utf-8")
                self.assertTrue(
                    served_js.startswith(expected_client_js),
                    "Served client.js does not match on-disk plugins/cantir-ui/client.js",
                )
            finally:
                if proc.stdout is not None:
                    proc.stdout.close()
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
