# `cantir-ui` — Cantir v2 Direction B 原生 Cordis UI 插件

零新增依赖、零构建步骤、零 iframe、零外层套壳的原生 Cordis UI 插件（`v0.5.0`），直接注入 DeepSeek Harness（`dsh --profile web`），将其原生升级为 **Cantir · 跨部门企业知识库与协同决策工作台**。

## 架构文件

- `package.json`：声明 `"exports": { "./client": "./client.js" }` 与 `"dsh": { "client": { "platform": "web", "inject": [...] } }`，注入 `dsh` 官方 UI 渲染、槽位、布局、侧边栏与对话服务。
- `index.js`：极简宿主 Cordis 入口，通过 `--patch` 挂载，使 `dsh-web-app` 将 `cantir-ui` 注册进 `window.__DSH_BOOT__` 并在 `plugins/??cantir-ui/client.js` 提供客户端脚本。
- `client.js`：自包含的 `window.__ModuleLoader__.load({ id: "cantir-ui", ... })` React 模块（纯 `React.createElement` + 内联样式表 + CSS Container Queries，无需 JSX 编译或额外 npm 包）。

## Direction B 原生挂载槽位与界面结构

`cantir-ui` **绝不劫持 `mainPanel`**，而是保持左侧真实对话流始终在线，通过右侧原生同屏 Sidecar（支持分屏宽度上限保护、窄屏自动折叠左侧栏、`⛶ 全屏 / ◫ 分屏` 切换及跨部门切换状态保持）与左侧部门工作空间双向联动：

| 挂载槽位 (Cordis Slot) | 用途与交互设计 |
| --- | --- |
| `sidebar.brand.mark` / `sidebar.brand.name` | Cantir Scheme A 双 L 悬臂 SVG 标志（`#0F172A` / `#F8FAFC` + `#22D3EE` 契约线）与品牌字标 |
| `conversation.hero.brand.mark` / `conversation.hero.frame` | 动态部门徽标、当前可见资产计数与分部门零越权快捷指令卡片 |
| `conversation.header.leading` | 极简企业/部门/角色上下文胶囊（点击可快速切换模拟身份）与 AI 同屏联动开关 |
| `sidebar.panellist` & `sidebar.panellist.trailing` | **3 个主入口**：`📚 知识库`（当前身份可见资产角标）、`🧭 跨部门决策`（会签/漂移状态角标）与 `🏢 组织与权限`（越权拦截审计角标），点击仅切换右侧同屏 Sidecar |
| `sidebar.workspaces` | 按当前模拟角色 RBAC 动态过滤的 **部门工作空间**（`跨部门协同` / `财务部` / `电商部` 及自定义部门），保证身份与工作空间强一致并跨切保持右侧画布状态 |
| `sidebar.footer.action` | 左下角常驻模拟身份卡片（支持快捷键 `⌘K` 打开极简身份切换弹窗并跳转部门权限管理） |
| `shell.overlay` | **原生同屏右侧 Sidecar 画布**（含 AI 同屏联动横幅、容器查询自适应分屏、多模态图表放大 Lightbox、右下角非遮挡 Toast） |

### 右侧同屏 Sidecar 三大内置能力（`shell.overlay`）

1. **📚 知识库（`cantir-kb`）**：
   - **模式切换**：`📚 上线知识库`（单活已发布资产）与 `📥 导入与治理`（3 阶段轻量治理池：选表与预览 → 清洗与元数据草案 → 口径核对与入库，支持已导入文件 1 键发布上线与只读数据库连接台账）。
   - **部门分库与全文检索**：按 `全部` / `跨部门共享库` / `财务部知识库` / `电商部知识库` 过滤，支持精确全文检索与加载/错误重试反馈。
   - **三视图同屏切换**：`📊 目录与内容`（含可折叠目录轨与实时只读样本、多模态图表 Lightbox）、**碰撞避让交互式 Obsidian 关联图谱**（AABB 矩形防重叠、`useMemo` 缓存、滚轮缩放、AI 节点自动居中、全屏自适应高度）、`🔀 上下游血缘`（4 列物理到语义血缘与折叠字段高亮条）。
2. **🧭 跨部门决策（`cantir-decision`）**：
   - **DA 归因瀑布桥**：可视化展示收入口径桥（`¥3,200万 → ¥2,640万 → ¥2,190万`）与权责营销桥（`¥1,000万 → ¥1,140万`）及证据指纹。
   - **DS 预算削减约束仿真器**：支持 `10% / 15% / 20% / 25%` 削减比例与 `CH4 私域 / V5-V6 VIP` 保护开关，实时对比一刀切 vs 方案 A（推荐）/ B / C 的净确收、CM2 毛利与净 ROI。
   - **双部门独立会签与执行契约**：严格按部门身份区分财务部与电商部独立会签，单边签字绝不生效，双边会签完成后锁定 `✅ 已生效执行契约`。
   - **双十一退货率漂移守卫**：1 键演练 49.5% 退货率冲击，触发高危熔断、冻结 ¥60万 预算并重开会签。
3. **🏢 组织与权限（`cantir-org`）**：
   - 展示部门与模拟身份管理（新增部门/成员严格仅超管可见）、4 级权限矩阵（含全表数量统计与审批脱敏授权台账）、5 项红队越权演练与全中文实时审计回执流（SSE 防历史回放 + 防抖合流，杜绝轮询风暴）。

## 验证命令

```bash
node --check plugins/cantir-ui/index.js && node --check plugins/cantir-ui/client.js
uv run python -m unittest tests/test_cantir_ui_plugin.py -v
```
