<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/cantir-logo-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/cantir-logo-light.svg">
    <img src="docs/assets/cantir-logo-light.svg" width="460" alt="Cantir — ContextOx v2">
  </picture>
</p>

<h3 align="center">跨部门企业知识库与协同决策工作台 · 用轻量 Federated Harness 替代重型数据中台</h3>

<p align="center">
  直连企业现有只读多源数据库与多模态业务资料，在零跨部门原始数据泄漏的前提下，<br>
  把分散在财务、业务与系统表中的口径冲突、隐性规则与血缘关系，治理为可审计的跨部门知识契约。
</p>

<p align="center">
  <code>Cantir · ContextOx v2</code> · <code>127.0.0.1 本地优先</code> · <code>DeepSeek Harness</code> · <code>MIT</code>
</p>

<p align="center">
  <a href="https://archerthegoat.github.io/contextox-agent/"><strong>动态产品展示 (Live Showcase)</strong></a> ·
  <a href="README.en.md"><strong>English</strong></a> ·
  <a href="https://github.com/archerthegoat/contextox-agent/releases/tag/v1.0.0">v1.0.0 历史基线</a> ·
  <a href="plugins/cantir-ui/README.md">Cordis UI 插件</a>
</p>

<p align="center">
  <a href="#why-cantir">为什么需要 Cantir</a> ·
  <a href="#workbench-preview">实时工作台</a> ·
  <a href="#architecture">架构与核心能力</a> ·
  <a href="#differentiation">差异化与边界</a> ·
  <a href="#quickstart">快速启动</a> ·
  <a href="#verification">验证与仓库结构</a>
</p>

---

<a id="why-cantir"></a>

## 为什么需要 Cantir：同一份月度经营数据，为什么会吵出三个数字？

当财务部与电商部坐在同一间会议室复盘 Q4 预算削减时，双方往往都带着“从库里跑出来、逻辑自洽”的报表——却完全对不上账。

仓库内置了一套**完全可复现的 505,600 行 / 11 张表人工合成脏数据集**（合成企业：**青岚轻户外 Qinglan Outdoor**，`2025-11` 至 `2026-11`，聚焦 `2026-10`「财务削减预算 × 电商执行」对账争议）：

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
- **关键冲突点**：**V6 享有 T+30 退货豁免**，而统一知识模型的退货扣减口径是 **T+21**；直接拿统一 T+21 口径评价 V6 客群会系统性低估退货并误伤核心高价值客户留存。

> **盲目 Text-to-SQL 读不懂非结构化业务红线；切片式向量 RAG 会把 V5/V6 阈值与 T+30/T+21 精确规则切碎。**
>
> Cantir 把结构化表模型、精确业务词典与多模态文档统一成**可检索、可溯源、受跨部门策略网关（PEP）保护的企业知识库**，让 AI 智能体在零越权的前提下直接发现口径冲突并交由双边人确认。

*声明：青岚轻户外 505,600 行 / 11 张表数据集与上述经营数字均为仓库确定性生成的人工合成基准材料，非任何真实客户数据。*

---

<a id="workbench-preview"></a>

## 实时工作台预览（Direction B 原生同屏协同）

下图为本地实测截图：左侧为真实运行中的 **`DeepSeek-V4.1-Flash`** 对话智能体，右侧为零 iframe 嵌入的原生同屏知识库画布。

<p align="center">
  <img src="docs/assets/cantir-v2-workbench.png" width="960" alt="Cantir v2 Direction B 实时工作台：DeepSeek-V4.1-Flash 识别 V6 T+30 与 T+21 口径冲突，右侧同屏展示 23 节点 Obsidian 关联图谱与 BM25 检索">
</p>

- **左侧实时智能体协同**：模型调用受 PEP 保护的 BM25 MCP 工具 `kb_search_knowledge` 以及 DA/DS 诊断仿真工具，直接定位 **V6 享 T+30 退货豁免 vs 统一模型 T+21 退货口径** 的冲突点，并严格声明 `v1.0.0` 版本治理边界（不可由对话、单部门或 `super_admin` 擅自改写口径或绑定契约）。
- **右侧原生同屏 3 面板 Sidecar（`shell.overlay`）**：左侧对话不跳转、不丢失上下文，右侧同屏承载 **📚 知识库**（23 节点 / 68 连线交互式碰撞避让 Obsidian 关联图谱、SQLite FTS5 BM25 全文检索、4 列血缘与 `上线知识库 / 导入与治理`）、**🧭 跨部门决策**（DA 归因瀑布桥、DS 预算削减约束仿真器、严格双部门独立会签与双十一退货率漂移守卫）与 **🛡 组织与权限**（部门与模拟身份、4 级权限矩阵与越权审计流），支持可拖拽分屏与 `全屏` 展开。
- **克制的 3 入口左侧导航**：聚焦 **📚 知识库**、**🧭 跨部门决策** 与 **🛡 组织与权限** 三个主入口 + 按当前角色 RBAC 动态过滤的 **部门工作空间**（跨部门协同 / 财务部 / 电商部）+ 左下角常驻模拟身份卡片（支持 `⌘K` 快速切换）。

---

<a id="architecture"></a>

## 架构与核心能力

<p align="center">
  <img src="docs/assets/cantir-v2-architecture.svg" width="1040" alt="Cantir (ContextOx v2) 四层联邦跨部门知识库与决策架构图">
</p>

### 1. Direction B AI-Native 工作台（100% 原生嵌入 `dsh --profile web`）

- 通过零额外依赖、零构建步骤的原生 Cordis 插件 [`plugins/cantir-ui/`](plugins/cantir-ui/README.md) 直接挂载进 DeepSeek Harness Web UI（旧版独立 `web/` SPA 与 Vite/npm 构建链已彻底退役）。
- **零 iframe、零外层套壳、零独立前端 SPA**：对话、轨迹、部门工作空间、右侧 3 面板同屏 Sidecar（**📚 知识库** / **🧭 跨部门决策** / **🛡 组织与权限**）与 `127.0.0.1` 纯标准库 HTTP/WS 反向代理原生协同。

### 2. 统一元数据 JSON + SQLite FTS5 BM25 + 多模态知识库（零向量库）

- **在线库与治理池分离**：`上线知识库` 只呈现已生效知识资产，按 **跨部门共享库 / 财务部知识库 / 电商部知识库** 隔离；`导入与治理` 承载 3 阶段轻量治理流程与 **单活版本控制**（同一逻辑资产始终只有一个 Active 版本）。
- **三种知识形态统一建模**：结构化数据模型、精确业务词典（如 V5/V6 分级与三数桥口径）、多模态文档（Markdown / SVG / PDF / 图片说明）统一封装为标准化 **Metadata JSON**，由 **SQLite FTS5 BM25** 提供毫秒级精确词法与口径检索——无需外接向量数据库，也不破坏精确数值与规则条款。
- **双向图谱与实时数据核验**：同屏切换 **目录与内容**（含实时 DuckDB 只读样本预览）、**交互式 Obsidian 关联图谱** 与 **4 列字段级上下游血缘**。

### 3. 零泄漏跨部门安全策略网关（PEP）与操作系统级进程隔离

- **3 个 OS 隔离的 `dsh` 子进程**：`bu-finance`（`/bu/finance/`）、`bu-ecommerce`（`/bu/ecommerce/`）与 `federation-mediator`（`/bu/federation/`）各自拥有独立的 `DSH_HOME` 与会话存储。
- **声明式 Lockdown Patch 强锁定**：在 Web 模式下禁用 **95 个**上游插件（SDK 模式禁用 68 个），关闭全部 **5 个**上游遥测与分析插件（`session-log-deepseek`、`otel`、`session-telemetry-otel`、`desktop-product-telemetry`、`product-analytics` 及相关反馈组件），**0 个** shell / 文件系统 / 编程 / 网页 / 子代理工具暴露，并严格锁定仓库 `skills/` 下的 **3 个本地技能**（`de-semantic-profiler`、`da-variance-attribution`、`ds-whatif-sandbox`，`includeDefaultRoots: false`）。
- **LLM 提示词之外的权威 Python PEP**：每个进程仅通过进程环境变量 `env` 接收一次性临时 `HMAC-SHA256` 能力令牌（永不落盘或写入 YAML），通过 `127.0.0.1/mcp/{bu_scope}`（`streamable-http`）访问 **24 个受 PEP 守卫的 MCP 工具**（`de_*` 6 个、`gov_*` 4 个、`kb_*` 8 个、`da_*` 3 个、`ds_*` 3 个）。
- **四级数据访问分级与不可变审计**：
  - `PRIVATE_NEVER_CROSS`：PII、底价、公司总损益与薪酬表跨部门 **硬 403 拒绝**；
  - `ELEVATION_GATED`：敏感成本字段仅支持带审计记录的 **临时提权授权**；
  - `BOUNDARY_AGGREGATE`：跨部门聚合强制执行 **k-匿名底线（`HAVING COUNT(*) >= 10`）**；
  - `SHARED_CONTRACT`：经双边确认并存证的跨部门共享契约；
  - 每一次允许、拒绝、脱敏或抑制决策在返回前都会写入不可变的 SQLite `PolicyAuditReceipt`。

### 4. 只读多源 `SourceAdapter` + 人工上传 + 物化 Silver DuckDB 清洗表

- **绝不写源库**：假设企业已具备原始数据采集通道与异构数据库，通过只读 `SourceAdapter` 接入（已实现只读 **DuckDB** 与 **ClickHouse** 适配器，架构预留只读 **PostgreSQL** 接入能力）并支持手动上传 CSV / Parquet / Markdown / SVG / 图片。
- **Zone 0 → Zone 1 确定性物化 Silver DuckDB 表**：在不改动任何原始表的前提下，确定性识别并隔离 **8 类物理脏数据异常**（重复订单版本、分/元单位混用与财务混排金额文本、UTC 与东八区跨月漂移、脏状态与 QA 测试污染/预提冲回、关联键格式漂移、重复退货 Webhook 重试、孤儿活动映射、PII 与受限字段剥离），编译为高性能物化 **Silver DuckDB 表**（`silver_ecom.*` / `silver_fin.*`），对源库严格只读。

### 5. 跨部门诊断归因（DA）、约束仿真（DS）与双部门独立会签契约

- **DA 诊断归因引擎（`analytics_duckdb.py`）**：直接基于物化 Silver DuckDB 表确定性核算三数收入瀑布桥（`¥3,200万 → ¥2,640万 → ¥2,190万`）、权责营销桥（`¥1,000万 → ¥1,140万`）、渠道净 ROI 排名倒挂分析与分群下钻（全程执行 k-匿名守卫与不可变证据指纹）。
- **DS 约束仿真与漂移守卫（`ds_sandbox.py`）**：在预算削减比例、CH4 私域保护、V5/V6 VIP 权益（含 T+30 退货豁免备付）与单渠道削减上限约束下，确定性对比一刀切 vs 方案 A/B/C 的净确收、CM2 毛利与净 ROI；内置双十一退货率漂移守卫（Drift Guard），发生高危漂移时自动冻结预算并将契约重开为 `REOPENED_DRIFT`。
- **严格双部门独立会签（`/decisions/sign`）**：拒绝单边点击或 `super_admin` 越权代签，仅当财务部与电商部独立签字确认同一方案时才绑定 `BOUND_CONTRACT`（含 HTTP 409 防重绑校验与不可变 `PolicyAuditReceipt` 存证）。

---

<a id="differentiation"></a>

## 诚实的差异化定位与 Demo v2 边界

### 与常见工具路线的对比

| 工具类型 | 核心假设与擅长场景 | 在跨部门口径争议中的局限 | Cantir (ContextOx v2) 的做法 |
| --- | --- | --- | --- |
| **重型数据中台** | 集中式团队统一收口数仓、指标与权限 | 建设周期长、强耦合、难以适应自主部门敏捷迭代 | **联邦协同 Harness**：保留部门数据主权，用物化只读 Silver DuckDB 表 + PEP 网关 + 轻治理知识库替代重中台 |
| **传统向量 RAG** | 语义近似检索非结构化文档 | 切块会割裂 V5/V6 阈值、T+21/T+30 规则与字段级血缘 | **Unified Metadata JSON + SQLite FTS5 BM25 + 关联图谱**：精确词法与结构化血缘并存，零向量库 |
| **通用编程 Agent**（Codex / Claude Code） | 面向代码库执行开放式研发任务 | 默认依赖 shell/fs 读写权限，缺乏跨部门 4 级 PEP 与双边治理语义 | **声明式零编码沙箱**：禁用 shell/fs/telemetry，只暴露 **24 个**受审计 MCP 工具（DE / KB / GOV / DA / DS）与 **3 个**本地技能 |
| **BI 与 Text-to-SQL 工具** | 在已统一语义层上回答“现在是多少” | 口径未对齐时只会自动算出三个互相打架的数字 | 先通过物化 Silver 清洗桥、DA 归因瀑布、DS 约束仿真与双部门独立会签明确“**数怎么算、预算怎么削**”，再绑定可审计执行契约 |

### Demo v2 明确边界（不夸大、不混同证据）

- **严格本地回环**：服务与 MCP 网关强制仅绑定 `127.0.0.1`，不提供云托管、远程访问、云同步或远程多人实时协作。
- **本地模拟身份**：部门与角色切换属于单机演示模拟（`local-simulated-bu-actor`），不是企业级 SSO。
- **合成基准数据集**：505,600 行 / 11 张表青岚轻户外数据是确定性生成的合成脏数据，用于验证清洗、冲突发现、DA/DS 仿真与跨部门零泄漏隔离，不构成真实商业客户价值证明。
- **严格区分证据通道**：自动化单测、构建、浏览器检查、真实模型试跑、人工工作台验收（在人工签字前始终保持 `PENDING`）与用户价值彼此独立，低层级通过绝不自动推导高层级通过。
- **完成语义边界**：`agent_end`、单部门回复、单边点击或 `super_admin` 代签均不等于任务完成或跨部门执行契约生效；只有财务部与电商部独立会签 `/decisions/sign` 生成 `BOUND_CONTRACT` 与不可变 `PolicyAuditReceipt`（且受 Drift Guard `REOPENED_DRIFT` 保护）才构成契约绑定。

---

<a id="quickstart"></a>

## 快速启动（本地运行）

### 环境要求

- Python **`3.14.7`**（见 `.python-version`）
- [UV](https://docs.astral.sh/uv/)（使用锁定 `uv.lock`）
- Node.js **`22.19+`**（用于 `node --check` 校验原生 Cordis UI 插件语法与 VM 冒烟测试；零 npm 安装与前端构建步骤）

### 4 条命令启动 Cantir v2 工作台

```bash
git clone https://github.com/archerthegoat/contextox-agent.git
cd contextox-agent
uv sync --frozen
uv run cantir doctor

# 方式 A：离线 / 确定性本地体验（无需 API Key，完整体验知识库、BM25、图谱、物化 Silver 清洗、DA 瀑布桥、DS 约束仿真与 403 安全沙箱）
uv run cantir start --host 127.0.0.1 --port 8765

# 方式 B：接入实时 DeepSeek 模型（默认模型 deepseek-flash = DeepSeek-V4.1-Flash）
uv run cantir start --host 127.0.0.1 --port 8765 --env-file .env
```

启动后在浏览器打开 **`http://127.0.0.1:8765/`**（自动进入 `/bu/federation/` 跨部门协同视图，并按需拉起隔离的财务部与电商部进程）。按 `Ctrl+C` 停止并回收全部子进程。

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

# 3. Python 字节码编译与全部标准库单元测试（含零泄漏、Token 伪造、k-匿名、物化 Silver、DA/DS 沙箱、双部门会签、BM25、图谱、Cordis 插件与 E2E）
uv run python -m compileall -q src tests
uv run python -m unittest discover -s tests -v

# 4. 原生 Cordis UI 插件语法校验（零 npm 依赖、零构建步骤）
node --check plugins/cantir-ui/index.js && node --check plugins/cantir-ui/client.js

# 5. 展示站点与文档链接校验
python3 scripts/check_showcase.py
```

### 仓库目录结构

```text
src/contextox/       Python 控制面：FastAPI API、Authoritative PEP、Loopback 24 工具 MCP 网关、
                     3-BU 隔离 dsh 运行时、SQLite/FTS5 BM25 存储、物化 Silver DuckDB 清洗引擎（cleansing.py）、
                     DA 诊断归因引擎（analytics_duckdb.py）、DS 预算约束仿真与漂移守卫（ds_sandbox.py）及只读 SourceAdapter
plugins/cantir-ui/   Direction B 100% 原生 Cordis UI 插件（零额外依赖、零构建、3 面板同屏 Sidecar：
                     📚 知识库 / 🧭 跨部门决策 / 🛡 组织与权限）
skills/              仓库内锁定 3 个本地技能目录（de-semantic-profiler、da-variance-attribution、
                     ds-whatif-sandbox；includeDefaultRoots: false 隔离宿主机技能）
tests/               Python 标准库测试套件（Lockdown、PEP 403、物化 Silver、DA/DS 沙箱、双部门会签、
                     BM25、图谱、RBAC、Cordis 插件与 E2E）
scripts/             505,600 行合成数据集生成脚本（generate_demo_data.py）与展示站点/文档链接校验（check_showcase.py）
site/                中英文双语交互式产品展示站（GitHub Pages）
docs/                v2 架构与迁移报告、品牌/架构可视化素材（docs/assets/）及 v1 历史归档（docs/archive/v1/）
```

### 进一步阅读

- [`plugins/cantir-ui/README.md`](plugins/cantir-ui/README.md) — Direction B 原生 Cordis UI 插件架构与挂载槽位说明
- [`docs/架构与迁移报告.md`](docs/架构与迁移报告.md) — ContextOx v2 架构、隔离模型、失败态与验收权威文档
- [`开发路径图.md`](开发路径图.md) — 人工维护的产品与开发路径图
- [`docs/archive/v1/releases/v1.0.0.md`](docs/archive/v1/releases/v1.0.0.md) — `v1.0.0` 历史基线归档说明

---

## 开源协议与贡献规范

- 本项目基于 [**MIT License**](LICENSE) 开源。
- 欢迎在 [GitHub Issues](https://github.com/archerthegoat/contextox-agent/issues) 分享脱敏或合成的跨部门指标争议案例、清洗规则、测试或交互反馈，或联系维护者 [@archerthegoat](https://github.com/archerthegoat)。
- **安全红线**：提交 Issue、PR 或案例时，**严禁上传任何模型 API Key、真实企业/客户私有数据、未脱敏数据库导出或原始模型供应商载荷**；请仅使用人工合成或彻底脱敏材料。
