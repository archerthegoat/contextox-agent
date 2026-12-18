# Contributing to Cantir / 参与贡献指南

欢迎参与 **Cantir** 开源项目！无论是新增行业业务场景包、接入新的只读数据源适配器、打磨工作台交互体验，还是补充测试与文档，都非常欢迎提交 Issue 或 Pull Request。

Welcome to **Cantir**! We welcome contributions of all kinds—declarative industry scenario packs, read-only data source adapters, workbench UX refinements, tests, and documentation.

---

## 1. 本地开发环境搭建 / Local Development Setup

### 环境要求 / Prerequisites
- **Python**: `3.14`（项目通过 [UV](https://docs.astral.sh/uv/) 管理虚拟环境与锁定依赖 `uv.lock`）
- **Node.js**: 仅用于静态语法检查工作台插件与展示脚本（`node --check`），仓库运行时不引入额外 npm 依赖

### 一键初始化 / Bootstrap
```bash
git clone https://github.com/archerthegoat/cantir.git
cd cantir
uv sync --frozen
uv run cantir doctor --json
```

启动本地服务（仅绑定回环地址 `127.0.0.1`）：
```bash
uv run cantir start
# 浏览器打开 http://127.0.0.1:8765/
```

如需独立重置并重新生成演示基准数据（505,600 行「青岚轻户外」公开合成数据）：
```bash
uv run cantir data seed
```

---

## 2. 项目结构速览 / Repository Overview

| 路径 | 职责说明 |
|---|---|
| `src/` | **Python 后端核心**：FastAPI 服务与接口契约、DuckDB 只读分析与物理清洗引擎、SQLite 权限/审计/决策状态机、声明式场景与预算约束优化器、受控工具网关及 CLI |
| `plugins/cantir-ui/` | **原生零构建前端工作台插件**（`index.js`、`client.js`）：覆盖「知识库」「导入与治理」「跨部门决策」「组织与权限」四大同屏工作面 |
| `skills/` | 仓库内置的 3 套领域技能包（口径体检、归因诊断、预算约束推演） |
| `tests/` | 基于 Python 标准库 `unittest` 的端到端、权限隔离、沙箱计算与前端插件测试套件 |
| `site/` | GitHub Pages 动态交互展示页与产品发布片素材 |
| `scripts/` | 展示包完整性校验等本地辅助脚本 |

---

## 3. 推荐贡献方向 / Ways to Contribute

1. **新行业声明式场景包（Scenario Packs）**
   - 参考内置「青岚轻户外」案例，使用声明式配置与可复现的公开合成数据生成器（严禁包含任何真实客户/企业私密数据）拓展零售、SaaS、供应链、制造等跨部门协同场景。
2. **只读数据源适配器（Read-Only `SourceAdapter`）**
   - 保持对原库严格只读、绝不写回原表的底线，为更多常见数据库或文件格式实现只读接入、抽样体检与脏数据标注能力。
3. **工作台交互与可视化打磨**
   - 改进 `plugins/cantir-ui/client.js` 的信息密度、状态反馈（loading / empty / partial / blocked / conflict / drift）与键盘可访问性；保持零外部前端框架与零构建依赖。
4. **安全边界测试与文档完善**
   - 补充跨部门越权 403 负向用例、k-匿名保护校验、双部门会签状态机边界测试，以及中英双语使用指南。

---

## 4. 提交前的必备检查 / Required Checks Before Opening a PR

请从最新的 `main` 分支切出短生命周期分支，命名建议使用：
- `feat/<short-purpose>`（新功能）
- `fix/<short-purpose>`（缺陷修复）
- `docs/<short-purpose>`（文档与展示）

提交 PR 前，请在本地完整运行以下验证命令并确保全部通过：

```bash
# 1. 校验锁定依赖与 Python 编译
uv sync --frozen
uv run python -m compileall -q src tests

# 2. 运行全量标准库单元测试（开启 ResourceWarning 严格模式）
uv run python -W error::ResourceWarning -m unittest discover -s tests -v

# 3. 校验原生工作台插件与展示脚本语法
node --check plugins/cantir-ui/index.js
node --check plugins/cantir-ui/client.js
node --check site/interactive.js

# 4. 运行环境自检、展示校验与空白字符检查
uv run cantir doctor --json
python3 scripts/check_showcase.py
git diff --check
```

---

## 5. 安全、隐私与设计底线 / Core Guardrails

- **绝不提交敏感信息**：禁止将 `.env`、API Key、真实企业/个人隐私数据或大体积原始私密文件提交到 Git、测试或示例脚本中；所有示例与测试必须使用可复现的合成数据。
- **只读不侵扰原库**：数据源连接与物理清洗严格在只读隔离层完成，绝不向外部业务原库写入或变更数据。
- **权限在服务端强制裁决**：所有跨部门密级隔离、k-匿名阈值、双部门独立签字与审计回执必须由服务端代码强制执行，绝不依赖提示词口头约束。
- **保持轻量克制**：优先使用 Python 标准库与现有依赖；新增任何第三方依赖（Python 或 npm）前，请先在 Issue 中说明具体需求与许可评估。
- **不弱化测试**：禁止通过删除失败测试、跳过断言或放宽校验门槛来凑过 CI。

---

## 6. 提交流程 / Pull Request Checklist

1. Fork 本仓库并在本地创建功能分支（`feat/...`、`fix/...` 或 `docs/...`）。
2. 保持单次 PR 聚焦单一目标，并在 PR 描述中说明：解决的问题、改动范围、以及本地实际跑过的检查结果。
3. 如涉及界面交互改动，请附上一张改动前/后的工作台截图或录屏以便快速评审。

感谢你的贡献，期待一起把跨部门协同决策做得更透明、更可信！
