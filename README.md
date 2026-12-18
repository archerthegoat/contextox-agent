<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/cantir-logo-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/cantir-logo-light.svg">
    <img src="docs/assets/cantir-logo-light.svg" width="460" alt="Cantir — ContextOx v2">
  </picture>
</p>

<h3 align="center">跨部门企业知识库与联邦协同决策工作台 · 用轻量 Federated Harness 替代重型数据中台</h3>

<p align="center">
  直连企业现有只读数据源与多模态业务资料，在零跨部门原始数据泄漏的前提下，<br>
  把分散在财务、业务与系统表中的口径冲突、隐性规则与字段血缘，治理为可审计的跨部门知识契约。
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.14%2B-0F172A?style=flat-square&logo=python&logoColor=22D3EE" alt="Python 3.14+">
  <img src="https://img.shields.io/badge/License-MIT-0F172A?style=flat-square&color=147D64" alt="License: MIT">
  <img src="https://img.shields.io/badge/MCP_Tools-26_Scoped_(%3C6k_chars)-0F172A?style=flat-square&labelColor=0F172A&color=0891B2" alt="26 Scoped MCP Tools">
  <img src="https://img.shields.io/badge/Lockdown-95_Plugins_Disabled_%C2%B7_5%2F5_Telemetry_OFF-0F172A?style=flat-square&labelColor=0F172A&color=4F46E5" alt="95 Plugins Locked Down">
  <img src="https://img.shields.io/badge/Tests-66%2F66_Pass_(0_Warnings)-0F172A?style=flat-square&labelColor=0F172A&color=10B981" alt="66/66 Tests">
  <img src="https://img.shields.io/badge/Local--First-127.0.0.1_Loopback-0F172A?style=flat-square&labelColor=0F172A&color=0284C7" alt="Local-First 127.0.0.1">
  <img src="https://img.shields.io/badge/Knowledge_Core-Zero_Vector_DB_(SQLite_FTS5_BM25)-0F172A?style=flat-square&labelColor=0F172A&color=0E7490" alt="Zero Vector DB">
</p>

<p align="center">
  <a href="https://archerthegoat.github.io/cantir/#film"><strong>🎬 观看产品介绍影片 (Watch Film)</strong></a> ·
  <a href="https://archerthegoat.github.io/cantir/deck.html"><strong>📄 12 页落地页 PPT</strong></a> ·
  <a href="site/downloads/cantir-v2-product-deck.pdf"><strong>PDF 完整版</strong></a> ·
  <a href="https://archerthegoat.github.io/cantir/presentation.html#1"><strong>10 页交互演示</strong></a> ·
  <a href="README.en.md"><strong>English</strong></a> ·
  <a href="https://github.com/archerthegoat/cantir/releases/tag/v1.0.0">v1.0.0 历史基线</a> ·
  <a href="plugins/cantir-ui/README.md">Cordis UI 插件</a>
</p>

<p align="center">
  <a href="#why-cantir">为什么需要 Cantir</a> ·
  <a href="#workbench-preview">实时工作台与 4 大全景</a> ·
  <a href="#architecture">架构与核心能力</a> ·
  <a href="#differentiation">差异化与诚实边界</a> ·
  <a href="#quickstart">快速启动</a> ·
  <a href="#verification">验证与仓库结构</a>
</p>

---

> ### 🎬 Cantir v2 产品介绍影片（Product Intro Film）
>
> 完整呈现 **505,600 行跨部门对账冲突 → 原生 Direction B 同屏工作台 → 26 工具零泄漏安全沙箱 → 双部门独立会签与双十一漂移熔断** 的端到端实景流程：
>
> - **在线观看影片与交互展示站**：[**https://archerthegoat.github.io/cantir/#film**](https://archerthegoat.github.io/cantir/#film)
> - **12 页全新落地页 PPT（离线网页版 + 16:9 矢量 PDF）**：[**在线打开 12 页 PPT**](https://archerthegoat.github.io/cantir/deck.html) · [12 页完整版 PDF](site/downloads/cantir-v2-product-deck.pdf) · [5 页精华版 PDF](site/downloads/cantir-v2-one-pager-5p.pdf) · [`site/deck.html`](site/deck.html)
> - **10 页双语交互演示稿**：[**在线打开 10 页 Deck**](https://archerthegoat.github.io/cantir/presentation.html#1) · [`site/presentation.html`](site/presentation.html) · [`site/presentation-en.html`](site/presentation-en.html)

---

<a id="why-cantir"></a>

## 为什么需要 Cantir：同一份月度经营数据，为什么会吵出三个数字？

当财务部与电商部坐在同一间会议室复盘 Q4 预算削减时，双方往往都带着“从库里跑出来、逻辑自洽”的报表——却完全对不上账。

仓库内置了一套**完全可复现的 505,600 行 / 11 张表人工合成脏数据集**（合成企业：**青岚轻户外 Qinglan Outdoor**，`2025-11` 至 `2026-11`，聚焦 `2026-10`「财务削减预算 × 电商执行」对账争议，声明式配置于 [`src/contextox/scenarios/qinglan.json`](src/contextox/scenarios/qinglan.json)）：

### 1. 收入三数桥（2026-10）

| 部门视角 | 指标口径 | 金额 | 关键差异项 |
| --- | --- | ---: | --- |
| **电商部** | 电商 GMV（支付口径） | **¥3,200 万** | 含平台优惠券与售前取消订单 |
| **业务经营** | 电商有效成交 | **¥2,640 万** | 扣除平台补贴（`-¥230 万`）与 7 日售前取消（`-¥330 万`） |
| **财务部** | 财务净确收（ASC 606 净额法） | **¥2,190 万** | 再扣减 T+8..21 售后退货（`-¥365 万`，T+21 退货合计 `-¥695 万`）及月末 3 日在途递延（`-¥85 万`） |

### 2. 营销费用与 ROI 桥（2026-10）

| 部门视角 | 营销费用口径 | 费用金额 | 对应 ROI |
| --- | --- | ---: | ---: |
| **电商部** | 广告直投消耗（Direct Ad Spend） | **¥1,000 万** | **3.20x**（GMV ROI） |
| **财务部** | 权责全口径营销（含 **`+¥140 万`** KOL 坑位费预提） | **¥1,140 万** | **1.92x**（净确收 ROI） |

### 3. 更致命的隐性业务口径冲突：V5 / V6 VIP 权益例外

如果只看统一 SQL 模型，系统会用全局 **T+21 退货窗口** 直接去评估高客单渠道的退货率并一刀切砍预算——却忽略了业务词典与 Q4 预算纪要里的关键规则：

- **V5 资深露营家**（年有效消费 `≥ ¥5,000` 且近 12 个月复购 `≥ 3` 次）与 **V6 黑金装备官**（年有效消费 `≥ ¥15,000` 且复购 `≥ 6` 次）合计贡献 **41%** 的复购净确收，且平均退货率 `< 6%`。
- **关键冲突点**：**V6 享有 T+30 退货豁免**，而统一知识模型的退货扣减口径是 **T+21**；直接套用 T+21 评价 V6 客群会系统性低估退货并误伤高价值客户留存。在 505,600 行 DuckDB 实算中，20% 预算压降（`-¥228 万`）下**推荐方案 A**实现净确收 **`¥1,959 万`**、二级贡献毛利 **CM2 `¥206.19 万`**（较一刀切多赚 **`+¥68.44 万`**）、净 ROI 提升至 **`2.15x`**，同时 100% 保护 CH4 私域与 V5/V6 VIP 留存并单列 V6 T+30 退货豁免备付 **`¥3.42 万`**。

> **盲目 Text-to-SQL 读不懂非结构化业务红线；切片式向量 RAG 会把 V5/V6 阈值与 T+30/T+21 精确规则切碎。**
>
> Cantir 把结构化表模型、精确业务词典、多模态文档与 DA/DS 约束仿真统一在**受权威跨部门策略网关（PEP）保护的企业知识库**之后，让 AI 智能体在零越权的前提下输出带审计回执与锚点哈希的决策建议，并交由财务与电商双边独立签收。

*声明：青岚轻户外 505,600 行 / 11 张表数据集与上述经营数字均为仓库确定性生成的人工合成基准材料，非任何真实企业或私有数据。*

---

<a id="workbench-preview"></a>

## 实时工作台与 4 大交互全景（Direction B 原生同屏协同）

下图为本地实测截图：左侧为真实运行中的 **`DeepSeek-V4.1-Flash`** 对话智能体（23 秒全链路执行，返回 **80 锚点 `锚点包哈希 17adbfc3cc45`** 与 7 环节不可变审计回执），右侧为零 iframe 嵌入的原生同屏 **🧭 跨部门决策** Sidecar（联动展示方案对比、严格双部门独立会签、双态导出按钮 `.md`/`.json` 与双十一 49.50% 高危漂移熔断）。

<p align="center">
  <img src="docs/assets/cantir-v2-workbench.png" width="980" alt="Cantir v2 Direction B 实时工作台：DeepSeek-V4.1-Flash 23 秒全链路执行返回锚点包哈希与审计回执，右侧同屏展示跨部门决策 Sidecar、双部门会签、双态导出与双十一漂移熔断">
</p>

### 4 大核心交互表面实景画廊

<table>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/assets/cantir-v2-hero.png"><img src="docs/assets/cantir-v2-hero.png" alt="4 卡片高管引导首页：一键直达口径对账、约束仿真、漂移守卫与提权边界"></a>
      <br><sub><strong>1. 4 卡片高管引导首页（Executive Landing）</strong>：聚焦 3 主入口（📚 知识库 / 🧭 跨部门决策 / 🛡 组织与权限）、按角色 RBAC 过滤的部门工作空间与 4 张场景化一键提问卡片。</sub>
    </td>
    <td width="50%" valign="top">
      <a href="docs/assets/cantir-v2-data-pool.png"><img src="docs/assets/cantir-v2-data-pool.png" alt="数据源池与琥珀色物理脏数据高亮预览：6 表治理画布、403 绝密隔离与敏感列剥离"></a>
      <br><sub><strong>2. 数据源池与脏数据体检（Rich Data Pool）</strong>：6 表只读治理画布、绝密表硬 403 禁止入画布、实时样本琥珀色高亮 <code>分单位</code> 等 60 处物理脏数据并自动剥离 2 个敏感列。</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/assets/cantir-v2-decisions.png"><img src="docs/assets/cantir-v2-decisions.png" alt="多方案约束仿真器与 6 项红绿约束校验旗标：渠道 ROI 排名倒挂、方案 A CM2 206.2万与双十一漂移守卫"></a>
      <br><sub><strong>3. 多方案约束仿真与 6 旗标校验（Decision Simulator）</strong>：4 渠道净 ROI 排名倒挂表 + 压降 20% 四方案对比（推荐方案 A 净确收 <code>¥1,959万</code> / CM2 <code>¥206.2万</code> / 净 ROI <code>2.15x</code>）与 6 项约束旗标实时校验。</sub>
    </td>
    <td width="50%" valign="top">
      <a href="docs/assets/cantir-v2-org-matrix.png"><img src="docs/assets/cantir-v2-org-matrix.png" alt="4-BU 四级密级权限矩阵与 24h 临时脱敏授权：11 张表按财务部、电商部与跨部门隔离管控"></a>
      <br><sub><strong>4. 4-BU 四级权限矩阵与 24h 提权队列（Org &amp; Permissions）</strong>：覆盖全部 11 张表的 4 级密级矩阵、24 小时临时脱敏授权审批流（仅归属部门管理员可批、禁止自批）与不可变安全审计日志。</sub>
    </td>
  </tr>
</table>

### 4 列正交字段级血缘全景（源库原表 → 只读清洗 → 知识库实体 → 授权消费部门）

<p align="center">
  <a href="docs/assets/cantir-v2-lineage.png"><img src="docs/assets/cantir-v2-lineage.png" width="900" alt="Cantir v2 4 列正交字段血缘图：源库原表到只读物理清洗、知识库实体与三部门受权消费"></a>
</p>

> 点击任意受治理指标字段（如 `渠道编码`、`电商有效成交额`、`T+21 跨期退货冲减额`、`财务净确收收入`、`财务净口径营销 ROI`），即时沿 4 列正交血缘追踪至 6 张上游物理原表、11 条只读物理清洗规则与 4 条 k≥10 脱敏守卫。

---

<a id="architecture"></a>

## 架构与核心能力

<p align="center">
  <img src="docs/assets/cantir-v2-architecture.svg" width="1080" alt="Cantir (ContextOx v2) 四层联邦跨部门知识库与决策架构图">
</p>

### 关键工程指标一览

| 维度 | Cantir v2 当前实测基线 |
| --- | --- |
| **活跃业务代码规模** | **`17,028` LOC**（经 `/max` 统一重构精简 **`-52%`**，模块化单一事实源，零独立 SPA / 零前端构建链） |
| **自动化验证套件** | **`66 / 66`** Python 标准库 `unittest`（`-W error::ResourceWarning` **0 警告**）+ `node --check` + `check_showcase.py` |
| **505k 温查询延迟** | **`3.9 – 10.5 ms`**（基于物化 Silver DuckDB 预聚合表 `daily_channel_summary` / `monthly_vip_summary` 与蓝绿原子切换） |
| **MCP 工具安全面** | **`26` 个按 BU 作用域裁剪工具**（财务/电商 `26` 个，联邦协调者 `22` 个；单次响应紧凑 JSON 严格 **`< 6,000` 字符**）+ **`3` 个仓库锁定技能** |
| **Lockdown 隔离强度** | **`95` 个上游 Web 插件禁用** · **`5 / 5` 遥测插件关闭** · **`0` Shell/FS/编程工具** · `includeDefaultRoots: false` |
| **跨行业声明式引擎** | 零 SQL 声明式 **`ScenarioPack`**（内置 [`qinglan.json`](src/contextox/scenarios/qinglan.json) 与 [`ai_finops.json`](src/contextox/scenarios/ai_finops.json)）+ **6 个内置 RBAC 角色**（陈明 / 林岚 / 周远 / 苏禾 / 林晓 / 赵明轩） |

### 1. Direction B AI-Native 工作台（100% 原生嵌入 `dsh --profile web`）

- 通过零额外依赖、零构建步骤的原生 Cordis 插件 [`plugins/cantir-ui/`](plugins/cantir-ui/README.md)（纯 `React.createElement`）直接挂载进 DeepSeek Harness Web UI（旧版独立 `web/` SPA 与 Vite/npm 构建链已彻底退役）。
- **零 iframe、零外层套壳、零独立前端 SPA**：左侧聚焦 **📚 知识库 / 🧭 跨部门决策 / 🛡 组织与权限** 3 入口 + 6 个内置本地模拟身份（含电商权限管理员 **林晓** `org_admin` 与知识库管理员 **赵明轩** `kb_admin`，`⌘K` 切换），右侧 `shell.overlay` 同屏分屏/全屏协同，由纯标准库 `127.0.0.1` HTTP/WS 反向代理（内置非回环 `Host`/`Origin` **403 硬拦截**）统一路由。

### 2. 统一 SQLite 核心 + 9 列 FTS5 BM25 + Obsidian 图谱（零向量库）

- **在线库与治理池分离**：`上线知识库` 只呈现已生效知识资产，按 **跨部门共享库 / 财务部知识库 / 电商部知识库** 隔离；`导入与治理` 承载 6 步轻治理流水线与 **单活版本控制**（SQLite 单调触发器防静默覆写与篡改）。
- **统一 SQLite 核心**：将 `access_grants`（24 小时 TTL、仅资产归属 BU `org_admin` 可审批且禁止自批，同时服务 REST 与 MCP PEP）、`DecisionStateStore`（决策状态机、防篡改与 409 重绑保护）、`PolicyAuditReceipt` 与 **9 列 SQLite FTS5 BM25** 全文索引收敛在统一事务库中——无需外接向量数据库，完整保留 V5/V6 阈值与 T+21/T+30 精确条款。
- **多模态与血缘一体**：支持 CSV / Parquet / XLSX（流式解压与列上限保护）/ Markdown / PDF / SVG（ElementTree 白名单剥离脚本、防 XXE）/ 图片；同屏切换目录与实时 DuckDB 样本、交互式 Obsidian 关联图谱与 4 列正交字段血缘。

### 3. 零泄漏跨部门安全策略网关（PEP）与 26 个作用域 MCP 工具

- **3 个按需懒启动、OS 隔离的 `dsh --profile web` 子进程**：`bu-finance`（`/bu/finance/`）、`bu-ecommerce`（`/bu/ecommerce/`）与 `federation-mediator`（`/bu/federation/`）各自拥有独立 `DSH_HOME`、空闲 LRU 淘汰上限与仅经进程环境变量 `env` 注入的一次性 `HMAC-SHA256` 能力令牌（永不落盘或写入 YAML）。
- **声明式 Lockdown Patch 强锁定**：禁用 **95 个**上游 Web 插件、关闭全部 **5 个**上游遥测与分析插件（`session-log-deepseek`、`otel`、`session-telemetry-otel`、`desktop-product-telemetry`、`product-analytics`），**0 个** shell / 文件系统 / 编程 / 网页 / 子代理工具暴露，并锁定仓库 `skills/` 下 **3 个本地技能**（`de-semantic-profiler`、`da-variance-attribution`、`ds-whatif-sandbox`，`includeDefaultRoots: false`）。
- **26 个受 PEP 守卫、防截断 MCP 工具（`127.0.0.1/mcp/{bu_scope}`，`streamable-http`）**：
  - `de_*`（6 个）：数据集列举、语义剖析、8 类物理异常巡检、清洗提案、Silver 编译、跨 BU 冲突检测；
  - `gov_*`（4 个）：双部门决策卡提交、已批契约查询、原表越权探针、跨 BU 提权申请；
  - `kb_*`（9 个）：含 `kb_search_knowledge`、`kb_get_knowledge_graph` 与分页锚点包 `kb_get_evidence_bundle`；
  - `da_*`（4 个）：含三数瀑布、客群下钻与提权脱敏分位下钻 `da_sku_cost_quantile_drilldown`；
  - `ds_*`（3 个）：渠道弹性拟合、四方案约束仿真、双十一漂移守卫注册；
  - 按最小权限按 BU 裁剪（`bu-finance`/`bu-ecommerce` 暴露 **26 个**，`federation-mediator` 暴露 **22 个**），在 505k 数据下每个工具输出紧凑 JSON 严格 **`< 6,000` 字符**，避免上游 8,192 字符剪枝静默截断。
- **四级访问密级（不可降权 `max_tier`）与全栈 k-匿名**：
  - `PRIVATE_NEVER_CROSS`：PII、达人底价、总损益与薪酬跨部门 **硬 403 拒绝**；
  - `ELEVATION_GATED`：敏感成本表默认 403，须经归属 BU 管理员签发 **24h 临时提权**并支持即时撤销；
  - `BOUNDARY_AGGREGATE`：全链路统一强制 **`HAVING COUNT(*) >= 10`**（含互补单元抑制与 V6 T+30 口径）；
  - `SHARED_CONTRACT`：经财务与电商双边独立签收的共享契约；
  - `stage=silver` 严格白名单限定已编译 `silver_ecom.*` / `silver_fin.*` 表，任何上传文件 `stage=silver` 统一 `403`；每次放行、拒绝或脱敏在返回前写入不可变 SQLite `PolicyAuditReceipt`。

### 4. 物化 Silver DuckDB 预聚合、蓝绿原子切换与声明式 `ScenarioPack`

- **精简只读 `SourceAdapter`（零源库写入）**：保留统一 `SourceAdapter` 协议与 `DuckDbLocalAdapter`（已清理未接线外部库桩代码，后续接入真实只读外部库时按契约独立评审接线），绝不修改任何源表。
- **Zone 0 → Zone 1 物化 Silver DuckDB 与毫秒级响应**：确定性隔离 **8 类物理脏数据异常**，写入物理 `vip_tier` 列，编译物化 **`silver_ecom.daily_channel_summary`** 与 **`silver_ecom.monthly_vip_summary`** 预聚合表，并通过**蓝绿 `.duckdb` 原子切换**实现零中断刷新，505,600 行温查询稳定在 **`3.9 – 10.5 ms`**。
- **跨行业声明式 `ScenarioPack`（零 SQL）**：通过 JSON 配置即可定义部门、角色、指标口径与治理红线，内置零售对账场景 [`qinglan.json`](src/contextox/scenarios/qinglan.json) 与算力成本治理模板 [`ai_finops.json`](src/contextox/scenarios/ai_finops.json)。

### 5. 双部门独立会签、双态导出与双十一漂移守卫

- **严格双部门独立会签（`/decisions/sign`）**：拒绝单边点击、对话结论或 `super_admin` 越权代签（已彻底移除超级管理员快捷确认旁路）；仅当财务部（如周远）与电商部（如苏禾）独立签收同一方案时绑定 `BOUND_CONTRACT`，绑定后拦截仿真覆盖、重绑与阈值篡改（HTTP `409`）。
- **双态导出（Dual-Mode Export）**：`GET /api/workspaces/{ws_id}/decisions/{id}/export?mode=brief|context_pack` 一键导出**高管 Markdown 决策简报（`.md`）**与**AI 机器执行契约包（`.json` + `MEMORY.md`）**，双态共享一致的 `export_sha256` 校验指纹。
- **双十一退货率漂移守卫（Drift Guard）**：当监测到高危渠道退货率击穿 `35.0%` 阈值（如 CH1 抖音直播 2026-11 飙升至 `49.50%`），自动触发熔断冻结 `¥60 万` 风险预算、清空既有签名并将契约状态重开为 `REOPENED_DRIFT`。

---

<a id="differentiation"></a>

## 诚实的差异化定位与 Demo v2 边界

### 与常见工具路线的对比

| 工具类型 | 核心假设与擅长场景 | 在跨部门口径争议中的局限 | Cantir (ContextOx v2) 的做法 |
| --- | --- | --- | --- |
| **重型数据中台** | 集中式团队统一收口数仓、指标与权限 | 建设周期长、强耦合、难以适应自主部门敏捷迭代 | **联邦协同 Harness**：保留部门数据主权，用物化只读 Silver DuckDB 预聚合 + PEP 网关 + 轻治理知识库替代重中台 |
| **传统向量 RAG** | 语义近似检索非结构化文档 | 切块会割裂 V5/V6 阈值、T+21/T+30 规则与字段级血缘 | **Unified Metadata JSON + 9 列 SQLite FTS5 BM25 + 关联图谱**：精确词法与字段血缘并存，零向量库 |
| **通用编程 Agent**（Codex / Claude Code） | 面向代码库执行开放式研发任务 | 默认依赖 shell/fs 读写权限，缺乏跨部门 4 级 PEP 与双边会签语义 | **声明式零编码沙箱**：禁用 95 个插件与 5/5 遥测，只暴露 **26 个**作用域受审 MCP 工具（`<6k` 字符）与 **3 个**本地技能 |
| **BI 与 Text-to-SQL 工具** | 在已统一语义层上回答“现在是多少” | 口径未对齐时只会自动算出三个互相打架的数字 | 先通过物化 Silver 清洗桥、DA 归因瀑布、DS 约束仿真与双部门独立会签明确“**数怎么算、预算怎么削**”，再双态导出可审计契约 |

### Demo v2 明确边界与验证状态（不夸大、不混同证据）

- **严格本地回环**：服务与 MCP 网关强制仅绑定 `127.0.0.1`（并校验 `Host`/`Origin`），不提供云托管、远程访问、云同步或远程多人实时协作。
- **本地模拟身份**：6 个部门与角色身份属于单机演示模拟（`local-simulated-bu-actor`），不是企业级 SSO。
- **合成基准数据集**：505,600 行 / 11 张表青岚轻户外数据是确定性生成的合成脏数据，用于验证清洗、冲突发现、DA/DS 仿真与跨部门零泄漏隔离，不构成真实企业价值证明。
- **当前验收状态分道披露**：
  - 自动化验证（`66/66` unittest `-W error::ResourceWarning`、`cantir doctor --json`、Lockdown 检查、Cordis 插件语法、展示站链接）：**`PASS`**；
  - **Human Workbench Acceptance（人工工作台验收）**：**`PENDING`**（须由人类针对精确提交签字确认）；
  - **Multi-Model Red-Team（多模型红队对抗）**：**`NOT RUN`**；
  - 低层级自动化通过绝不推导为人工验收或商业效果通过。
- **完成语义边界**：`agent_end`、单部门回复、单边点击或 `super_admin` 身份均不等于跨部门契约生效；只有财务部与电商部独立会签 `/decisions/sign` 生成 `BOUND_CONTRACT` 与不可变 `PolicyAuditReceipt`（且受 Drift Guard `REOPENED_DRIFT` 保护）才构成契约绑定。

---

<a id="quickstart"></a>

## 快速启动（本地运行）

### 环境要求

- Python **`3.14.7`**（见 `.python-version`）
- [UV](https://docs.astral.sh/uv/)（使用锁定 `uv.lock`）
- Node.js **`22.19+`**（用于 `node --check` 校验原生 Cordis UI 插件语法与 VM 冒烟测试；零 npm 安装与前端构建步骤）

### 4 条命令启动 Cantir v2 工作台

```bash
git clone https://github.com/archerthegoat/cantir.git
cd cantir
uv sync --frozen
uv run cantir doctor

# 方式 A：确定性本地体验（无需 API Key，完整体验知识库、BM25、图谱、血缘、物化 Silver 清洗、DA 瀑布桥、DS 约束仿真、双态导出与 403 安全沙箱）
uv run cantir start --host 127.0.0.1 --port 8765

# 方式 B：接入实时 DeepSeek 模型（默认模型 deepseek-flash = DeepSeek-V4.1-Flash）
uv run cantir start --host 127.0.0.1 --port 8765 --env-file .env
```

启动后在浏览器打开 **`http://127.0.0.1:8765/`**（自动进入 `/bu/federation/` 跨部门协同视图，并按需拉起隔离的财务部与电商部子进程）。按 `Ctrl+C` 停止并回收全部子进程。

<details>
<summary><strong>模型密钥与确定性数据集选项</strong></summary>

- **密钥读取优先级**：`DEEPSEEK_API_KEY` 环境变量 → 显式传入的 `--env-file <path>` → macOS Keychain。程序**不会**自动扫描或上传 `.env`，请确保本地密钥文件权限为 `chmod 600` 且永不提交至 Git。
- **手动生成 505,600 行合成数据集**（首次启动已自动初始化，也可独立运行）：
  ```bash
  uv run cantir data seed --output data/generated/finance-ecom-v2 --seed 42
  ```
- **兼容 CLI 别名**：`uv run cantir ...` 与 `uv run contextox ...` 指向同一入口。

</details>

---

<a id="verification"></a>

## 验证命令与仓库结构

### 本地验证命令

```bash
# 1. 锁定依赖同步与运行环境自检（Python、SQLite、DuckDB、MCP、dsh 二进制、Lockdown Patch 与 3 个本地技能）
uv sync --frozen
uv run cantir doctor --json

# 2. 导出规范 OpenAPI JSON Schema（Pydantic 单一数据源，无手工副本）
uv run cantir openapi

# 3. Python 字节码编译与全部 66 项标准库单元测试（严格零 ResourceWarning）
uv run python -m compileall -q src tests
uv run python -W error::ResourceWarning -m unittest discover -s tests -v

# 4. 原生 Cordis UI 插件语法校验（零 npm 依赖、零构建步骤）
node --check plugins/cantir-ui/index.js && node --check plugins/cantir-ui/client.js

# 5. 展示站点、媒体资产与文档链接校验
python3 scripts/check_showcase.py
```

### 仓库目录结构

```text
src/contextox/       Python 控制面（精简模块，单一事实源）：FastAPI API（api.py）、权威 PEP（policy.py）、
                     26 作用域工具回环 MCP 网关（mcp_gateway.py）、3-BU 隔离 dsh 进程池（runtime.py）、
                     纯标准库回环代理（proxy.py）、统一 SQLite 核心（db.py / kb.py / governance.py / store.py）、
                     物化 Silver DuckDB 与蓝绿切换（cleansing.py）、DA 归因（analytics_duckdb.py）、
                     DS 约束仿真与漂移守卫（ds_sandbox.py）、声明式 ScenarioPack（scenarios/{qinglan,ai_finops}.json）
                     及精简只读 SourceAdapter（adapters/duckdb_local.py）
plugins/cantir-ui/   Direction B 100% 原生 Cordis UI 插件（纯 React.createElement、零额外依赖、零构建、
                     3 面板同屏 Sidecar：📚 知识库 / 🧭 跨部门决策 / 🛡 组织与权限）
skills/              仓库内锁定 3 个本地技能目录（de-semantic-profiler、da-variance-attribution、
                     ds-whatif-sandbox；includeDefaultRoots: false 隔离宿主机技能）
tests/               66 项 Python 标准库测试套件（Lockdown、PEP 403、Token 伪造、k-匿名、物化 Silver、
                     DA/DS 沙箱、双部门会签、双态导出、BM25、图谱、RBAC、Cordis 插件与 E2E）
scripts/             505,600 行合成数据集生成脚本（generate_demo_data.py）与展示站点/文档链接校验（check_showcase.py）
site/                中英文双语产品介绍落地页、产品介绍影片播放器与 10 页交互展示站（GitHub Pages）
docs/                v2 架构与迁移报告、品牌/架构/实景可视化素材（docs/assets/）及 v1 历史归档（docs/archive/v1/）
```

### 进一步阅读

- [`plugins/cantir-ui/README.md`](plugins/cantir-ui/README.md) — Direction B 原生 Cordis UI 插件架构与挂载槽位说明
- [`docs/架构与迁移报告.md`](docs/架构与迁移报告.md) — ContextOx v2 架构、隔离模型、失败态与验收权威文档
- [`开发路径图.md`](开发路径图.md) — 人工维护的产品与开发路径图
- [`docs/archive/v1/releases/v1.0.0.md`](docs/archive/v1/releases/v1.0.0.md) — `v1.0.0` 历史基线归档说明

---

## 开源协议与贡献规范

- 本项目基于 [**MIT License**](LICENSE) 开源。
- 欢迎在 [GitHub Issues](https://github.com/archerthegoat/cantir/issues) 分享脱敏或合成的跨部门指标争议场景、声明式 `ScenarioPack`、清洗规则、测试或交互反馈，或联系维护者 [@archerthegoat](https://github.com/archerthegoat)。
- **安全红线**：提交 Issue、PR 或素材时，**严禁上传任何模型 API Key、真实企业/客户私有数据、未脱敏数据库导出或原始模型供应商载荷**；请仅使用人工合成或彻底脱敏材料。
