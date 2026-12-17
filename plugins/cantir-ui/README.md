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
| `shell.overlay` | **单行精简表头右侧 Sidecar 画布**（含 AI 同屏联动横幅、切页自动归顶与全屏保持、容器查询自适应分屏、多模态图表 Lightbox、顶部居中可关闭 Toast `top: 56px`） |

### 右侧同屏 Sidecar 三大内置能力（`shell.overlay`）

1. **📚 知识库（`cantir-kb`）**：
   - **模式切换**：`📚 上线知识库` 与 `📥 导入与治理`（顶部 6 步治理进度条 + ① 筛选/拖拽式数据源池、物理脏数据单元格高亮与脱敏列标识、二进制 Base64/文本文件导入与已挂载只读库展示 → ② 可切换对比表、只读清洗规则/隔离行数与干跑差值卡片、完整元数据草案编辑器 → ③ 锁定草案摘要、附注/退回修订与知识库管理员终审门禁）。
   - **严格双边治理门禁**：第 ③ 步禁止超管或跨部门代签，每个部门的口径确认按钮仅对归属部门身份启用；终审发布门禁要求 `kb_admin` 角色（并提供一键切换/前往创建引导）且传递真实操作角色至 `POST /kb/final-approve`。
   - **部门分库与防抖检索**：300ms 防抖与回车去重全文检索（展示资产类型、分库、相关度与涉及源表）；模型详情支持 `compiled_json_schema`、自定义视图（表格/分级看板/字段词典 + 密级筛选）与一键重置隐藏列。
   - **三视图同屏切换**：`📊 目录与内容`（容器 `>=720px` 自动 270px 双栏）、**非被动滚轮交互式 Obsidian 关联图谱**（节点搜索筛选、图例与统计汇总、AABB 防重叠、悬停/选中边标注、键盘 `+/-`/`0` 缩放重置）、`🔀 上下游血缘`（模型字段血缘高亮、悬停边标注、4 列正交绕行路由）。
2. **🧭 跨部门决策（`cantir-decision`）**：
   - **高管 KPI 总览与 DA 归因瀑布桥**：6 项核心指标条、收入口径桥与权责营销桥（含占比与悬浮口径说明）、结构化 `V6 T+30` 预留条、渠道明细表含 `直投+补计`、`k≥10`、`退货率`、`CM2`、`排名变化 (电商→财务)`。
   - **DS 预算削减约束仿真器**：支持比例快捷按钮 + `10%–30%` 滑块、单渠道削减上限（`35%/45%/55%`）、推荐策略依据、6 项约束校验状态与多方案同时展开对比（`🛡️保护`、直投/补计削减、预计净确收、`ΔCM2`、预计净 ROI、弹性 `β`）；**`BOUND_CONTRACT` 生效期间自动锁定仿真与方案切换**；单边已签状态下切换方案前显式二次确认。
   - **双部门独立会签与双态契约导出**：支持会签附注与待审提权快捷提醒，展示双方签字人/附注/回执与绑定证据指纹；完成双部门会签生效或熔断重开后解锁 **📄 导出高管决策简报 (`.md`)** 与 **📦 导出 AI 执行契约包 (`.json`)**。
   - **双十一退货率漂移守卫**：展示基线→观测→偏移幅度→冻结额度指标条及 **4 渠道漂移对比表**，并支持一键熔断重开会签。
3. **🏢 组织与权限（`cantir-org`）**：
   - **部门与成员**：管理员（`super_admin`/`org_admin`/`kb_admin`）可新建部门与成员（动态读取含自定义部门在内的全部组织列表，内置默认包含 `林晓 · 电商权限管理员` 与 `赵明轩 · 知识库管理员`），部门卡片展示资产计数与一键进入空间。
   - **完整 4 部门 × 4 级权限矩阵与待审批提权队列**：权限矩阵完整展示 `💼 财务部`、`🛒 电商部`、`🌐 跨部门协同`、`👑 超管` 4 列彩色权限胶囊及行内签发/撤销/403 验证；待审批队列支持时长选择（`12h/24h/72h`）与驳回原因，并在侧栏与标签页实时提示待审角标。
   - **安全审计与红队演练**：5 项红队隔离演练（展示拦截状态、回执与抑制桶详情）+ 实时审计存证流（支持全部/已拦截/脱敏放行/合规放行筛选与关键词检索，展示密级、审计回执与已展示/总数计数）。

## 验证命令

```bash
node --check plugins/cantir-ui/index.js && node --check plugins/cantir-ui/client.js
uv run python -m unittest tests.test_cantir_ui_plugin -v
```
