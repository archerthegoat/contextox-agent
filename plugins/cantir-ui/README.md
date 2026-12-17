# `cantir-ui` — Cantir v2 Direction B 原生 Cordis UI 插件

零新增依赖、零构建步骤、零 iframe、零外层套壳的原生 Cordis UI 插件（`v0.6.0`），直接注入 DeepSeek Harness（`dsh --profile web`），将其原生升级为 **Cantir · 跨部门企业知识库与协同决策工作台**。

## 架构文件

- `package.json`：声明 `"exports": { "./client": "./client.js" }` 与 `"dsh": { "client": { "platform": "web", "inject": [...] } }`，注入 `dsh` 官方 UI 渲染、槽位、布局、侧边栏与对话服务。
- `index.js`：极简宿主 Cordis 入口，通过 `--patch` 挂载，使 `dsh-web-app` 将 `cantir-ui` 注册进 `window.__DSH_BOOT__` 并在 `plugins/??cantir-ui/client.js` 提供客户端脚本。
- `client.js`：精简自包含的 `window.__ModuleLoader__.load({ id: "cantir-ui", ... })` React 模块（纯 `React.createElement` + 4 个核心 UI 原语 + 统一 `fetchResource`/`runMutation` Store + Token 化 CSS Container Queries，无需 JSX 编译或额外 npm 包）。
  - 业务标签字典（表名、字段、渠道、工具与快捷提问）由 `GET /api/cantir/bootstrap` 的 `ui_pack` 动态驱动（内置轻量兜底）。
  - 面向 React 18 并发渲染优化：宿主 `sessions` 快照签名级 Memo 化 + `queueMicrotask` 批处理 + 无 React-DOM `MutationObserver` 冲突，杜绝流式响应期间 React `#185` 递归渲染错误。

## Direction B 原生挂载槽位与界面结构

`cantir-ui` **绝不劫持 `mainPanel`**，而是保持左侧真实对话流始终在线，通过右侧原生同屏 Sidecar（支持指针与键盘方向键调节宽度、`⛶ 全屏 / ◫ 分屏` 切换、窄屏自动折叠左侧栏及跨部门状态保持）与左侧部门工作空间双向联动：

| 挂载槽位 (Cordis Slot) | 用途与交互设计 |
| --- | --- |
| `sidebar.brand.mark` / `sidebar.brand.name` | Cantir Scheme A 双 L 悬臂 SVG 标志（`#0F172A` / `#F8FAFC` + `#22D3EE` 契约线）与品牌字标 |
| `conversation.hero.brand.mark` / `conversation.hero.frame` | 动态部门徽标、当前可见资产计数与来自 `bootstrap.ui_pack` 的分部门零越权高管快捷提问卡 |
| `conversation.header.leading` | 极简企业/部门/角色上下文胶囊（点击或按 `⌘K` 切换模拟身份）与不截断的 AI 同屏联动开关 |
| `sidebar.panellist` & `sidebar.panellist.trailing` | **3 个主入口**：`📚 知识库`（可见资产角标）、`🧭 跨部门决策`（已签 / 待签 / 漂移角标）与 `🏢 组织与权限`（越权拦截计数角标），点击仅切换右侧同屏 Sidecar |
| `sidebar.workspaces` | 按当前模拟角色 RBAC 动态过滤的 **部门工作空间**（`跨部门协同` / `财务部` / `电商部` 及自定义部门）与最近专题对话列表 |
| `sidebar.footer.action` | 左下角常驻模拟身份卡片（支持 `⌘K` 打开无障碍焦点锁定弹窗并直达组织权限管理） |
| `shell.overlay` | **单行精简表头右侧 Sidecar 画布**（含 AI 同屏联动横幅、容器查询自适应分屏、多模态图表 Lightbox、右下角非遮挡 Toast） |

### 右侧同屏 Sidecar 三大内置能力（`shell.overlay`）

1. **📚 知识库（`cantir-kb`）**：
   - **模式切换**：`📚 上线知识库` 与 `📥 导入与治理`（① 选表与预览 → ② 清洗与元数据草案 → ③ 口径核对与入库，支持上传文件一键发布与本地只读分析库挂载）。
   - **严格双边治理门禁**：第 ③ 步禁止超管或跨部门代签，每个部门的口径确认按钮仅对归属部门身份启用；终审发布传递真实操作角色至 `POST /kb/final-approve`。
   - **部门分库与防抖检索**：300ms 防抖与回车去重全文检索，显式加载/错误重试反馈；目录轨与详情区在分屏/全屏下均独立滚动且保持最小高度。
   - **三视图同屏切换**：`📊 目录与内容`、**非被动滚轮交互式 Obsidian 关联图谱**（AABB 防重叠、悬停/选中边按需显示标注、键盘 `+/-`/`0` 缩放重置）、`🔀 上下游血缘`（4 列正交绕行路由，避免斜线穿透中间卡片）。
2. **🧭 跨部门决策（`cantir-decision`）**：
   - **DA 归因瀑布桥**：收入口径桥与权责营销桥（窄分屏自动纵向堆叠），渠道明细表含 `退货率`、`CM2`、`排名变化 (电商→财务)`。
   - **DS 预算削减约束仿真器**：支持展开各方案渠道投放明细（`allocations`）、`V6 T+30` 豁免预留与约束校验结果；**`BOUND_CONTRACT` 生效期间自动锁定仿真与方案切换**（需漂移熔断重开）；单边已签状态下切换方案前显式二次确认。
   - **双部门独立会签与双态契约导出**：动态展示各部门签字人，完成双部门会签生效或熔断重开后解锁 **📄 导出高管决策简报 (`.md`)** 与 **📦 导出 AI 执行契约包 (`.json`)**。
   - **双十一退货率漂移守卫**：基于真实清洗视图检测退货率漂移，展示本地化中文说明并支持重开会签。
3. **🏢 组织与权限（`cantir-org`）**：
   - **部门与成员**：超管可新建部门与成员（含 `org_admin` / `kb_admin` / `bu_analyst` / `federation_mediator`）。
   - **4 级权限矩阵与待审批提权队列**：在权限矩阵页内展示 `pending_grants` 待审批提权队列，仅资源归属部门的 `org_admin`（且非申请方）可点击 `✅ 批准（24h 脱敏授权）` 或 `✕ 驳回`。
   - **安全审计与红队演练**：5 项红队隔离演练 + 服务端中文化实时审计存证流（SSE `after_seq` 断点续连 + 防抖合流）。

## 验证命令

```bash
node --check plugins/cantir-ui/index.js && node --check plugins/cantir-ui/client.js
uv run python -m unittest tests.test_cantir_ui_plugin -v
```
