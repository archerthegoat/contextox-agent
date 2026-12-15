# `cantir-ui` — Cantir 跨部门企业知识库工作台 Cordis UI 插件

零新增依赖、零构建步骤的 Cordis UI 插件，直接将 DeepSeek Harness（`dsh --profile web`）白标升级为 **Cantir 跨部门企业知识库工作台**，围绕 **6 步可视化知识库构建流程图** 与左侧对话智能体无缝协同。

## 架构文件

- `package.json`：声明 `"exports": { "./client": "./client.js" }` 与 `"dsh": { "client": { "platform": "web", "inject": [...] } }`。
- `index.js`：极简宿主 Cordis 入口，通过 `--patch` 挂载，使 `dsh-web-app` 将 `cantir-ui` 注入 `window.__DSH_BOOT__`。
- `client.js`：自包含的 `window.__ModuleLoader__.load({ id: "cantir-ui", ... })` React 模块（使用 `React.createElement`，无需 JSX 编译或额外 npm 包）。

## 核心界面与 6 步知识库流程

| 挂载槽位 (Slot) | 用途 |
|---|---|
| `sidebar.brand.mark` / `sidebar.brand.name` | Cantir 双 L 悬臂几何标志 + `Cantir · 企业知识库工作台` |
| `conversation.hero.brand.mark` / `conversation.hero.frame` | 中文欢迎页 + 4 张一键引导快捷指令卡片 |
| `conversation.header.leading` | 单行极简中文顶栏：防抖三进程部门切换（`跨部门总控` / `财务部` / `电商部`）、`安全沙箱已锁`、`知识库流程`、`安全与审计` |
| `sidebar.right.pane.tab` + `shell.overlay` | 自动展开的右侧 6 步可视化知识库流程工作台（① 接入与上传 → ② 原库预览 → ③ 清洗重处理 → ④ JSON 设计 → ⑤ 业务确认 → ⑥ 终审入库）及独立「安全与审计」面板 |

## 验证命令

```bash
node --check plugins/cantir-ui/index.js && node --check plugins/cantir-ui/client.js
uv run python -m unittest tests/test_cantir_ui_plugin.py -v
```
