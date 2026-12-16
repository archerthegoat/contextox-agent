# `cantir-ui` — Cantir v2 Direction B 原生 Cordis UI 插件

零新增依赖、零构建步骤、零 iframe、零外层套壳的原生 Cordis UI 插件（`v0.4.0`），直接注入 DeepSeek Harness（`dsh --profile web`），将其原生升级为 **Cantir 跨部门企业知识库与协同决策工作台**。

## 架构文件

- `package.json`：声明 `"exports": { "./client": "./client.js" }` 与 `"dsh": { "client": { "platform": "web", "inject": [...] } }`，注入 `dsh` 官方 UI 渲染、槽位、布局、侧边栏与对话服务。
- `index.js`：极简宿主 Cordis 入口，通过 `--patch` 挂载，使 `dsh-web-app` 将 `cantir-ui` 注册进 `window.__DSH_BOOT__` 并在 `plugins/??cantir-ui/client.js` 提供客户端脚本。
- `client.js`：自包含的 `window.__ModuleLoader__.load({ id: "cantir-ui", ... })` React 模块（纯 `React.createElement` + 内联样式表，无需 JSX 编译或额外 npm 包）。

## Direction B 原生挂载槽位与界面结构

`cantir-ui` **绝不劫持 `mainPanel`**，而是保持左侧真实对话流始终在线，通过右侧原生同屏 Sidecar 与左侧部门工作空间协同：

| 挂载槽位 (Cordis Slot) | 用途与交互设计 |
| --- | --- |
| `sidebar.brand.mark` / `sidebar.brand.name` | Cantir Scheme A 双 L 悬臂 SVG 标志（`#0F172A` / `#F8FAFC` + `#22D3EE` 契约线）与品牌字标 |
| `conversation.hero.brand.mark` / `conversation.hero.frame` | 中文欢迎页与引导式跨部门快捷指令卡片 |
| `conversation.header.leading` | 极简企业/部门/角色上下文胶囊（点击可快速切换模拟身份） |
| `sidebar.panellist` & `sidebar.panellist.trailing` | **仅 2 个主入口**：`知识库`（带库内资产计数角标）与 `组织与权限`（带 403 审计拦截角标），点击仅切换右侧同屏 Sidecar |
| `sidebar.workspaces` | 按当前模拟角色 RBAC 动态过滤的 **部门工作空间**（`跨部门协同` / `财务部` / `电商部`），切换至对应隔离 `dsh` 进程前缀 |
| `sidebar.footer.action` | 左下角常驻模拟身份卡片（支持快捷键 `⌘K` 打开极简身份切换弹窗并跳转部门权限管理） |
| `shell.overlay` | **原生同屏右侧 Sidecar 画布**（含可拖拽分屏滑条、`⛶ 全屏` / `◫ 分屏` 切换且保留左侧栏可见、右上角非遮挡 Toast） |

### 右侧同屏 Sidecar 内置能力（`shell.overlay`）

1. **知识库（`知识库` 入口）**：
   - **模式切换**：`上线知识库`（已发布单活资产）与 `导入与治理`（3 阶段轻量治理池：接入上传 → 清洗/元数据 JSON 建模 → 审定上线）。
   - **部门分库与检索**：按 `全部` / `跨部门共享库` / `财务部知识库` / `电商部知识库` 过滤，内置 **SQLite FTS5 BM25** 精确检索框（支持检索 V5/V6 规则、表字段、业务词典与多模态文档）。
   - **三视图同屏切换**：`目录与内容`（含实时 DuckDB 只读样本预览）、**交互式 Obsidian 关联图谱**（支持按表与模型 / 业务概念 / 文档与多模态 / 部门过滤、展开字段层与缩放居中）、`上下游血缘`（4 列物理到语义血缘）。
2. **组织与权限（`组织与权限` 入口）**：
   - 展示本地模拟身份矩阵、部门工作空间权限范围、`ELEVATION_GATED` 临时提权申请与审批、跨部门 403 越权红队验证，以及不可变 SQLite `PolicyAuditReceipt` 审计回执流。

## 验证命令

```bash
node --check plugins/cantir-ui/index.js && node --check plugins/cantir-ui/client.js
uv run python -m unittest tests/test_cantir_ui_plugin.py -v
```
