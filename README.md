<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/cantir-logo-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/cantir-logo-light.svg">
    <img src="docs/assets/cantir-logo-light.svg" width="460" alt="Cantir — 跨部门协同决策工作台">
  </picture>
</p>

<h3 align="center">不建重型数据中台，不搬迁企业数据。<br>几分钟对齐跨部门口径，算清每一分预算收益，同时守死绝密数据绝不越界。</h3>

<p align="center">
  <a href="https://archerthegoat.github.io/cantir/#film"><strong>🎬 观看 52s 产品发布片</strong></a> &nbsp;·&nbsp;
  <a href="https://archerthegoat.github.io/cantir/"><strong>🌐 体验动态交互展示页</strong></a> &nbsp;·&nbsp;
  <a href="README.en.md">English</a>
</p>

<p align="center">
  <a href="https://archerthegoat.github.io/cantir/#film">
    <img src="site/assets/cantir-v2-film-poster.png" width="880" alt="点击观看 Cantir 52 秒产品发布片：从三数撕裂到多赚 ¥68.44 万与权限物理隔离">
  </a>
</p>

---

## 为什么需要 Cantir

同一个月，电商报 **¥3,200 万**、经营算 **¥2,640 万**、财务认 **¥2,190 万**；看板上 ROI 排名第一的渠道，算完退货与达人坑位费其实净亏 **-¥140 万**。

问题不在谁算错了，而在于各部门口径、脏数据、隐藏规则散落在不同库表和纪要里——既没法为了一次预算会花半年建数据中台，也不可能把达人底价、集团损益这些绝密表交出去混算。

## Cantir 带来的 3 项直接产出

1. **几分钟统一认账口径** — 不动原库、不迁数据，自动标出脏数据与口径差，双部门独立确认才生效；
2. **把「拍脑袋砍预算」变成多赚 `+¥68.44 万`** — 同样压降 20% 营销预算，守住高复购老客与高毛利渠道；双十一退货飙升至 `49.5%` 时自动预警冻结 `¥60 万` 并重开会签；
3. **绝密数据物理不出边界** — 财务看财务的、业务看业务的，绝密表天然拦截（`403`），跨部下钻须经审批脱敏，每一步可回溯。

---

## 精选实景预览

### 1. 同屏对话与双部门定案
提问即输出可追溯的对账拆解与预算方案，右侧直接完成财务与电商双方独立签字，单方拍板不生效。

<p align="center">
  <img src="docs/assets/cantir-v2-workbench.png" width="880" alt="Cantir 同屏工作台：对话出对账依据，右侧双部门独立签字定案">
</p>

### 2. 不搬数据的只读体检与脏数据标亮
原地连接各部门现有数据表，自动揪出「分/元单位混用」等物理脏数据，自动剥离隐私敏感列，绝密表直接拒入画布。

<p align="center">
  <img src="docs/assets/cantir-v2-data-pool.png" width="880" alt="Cantir 数据源体检：只读接入、脏数据高亮标出、绝密表默认拦截">
</p>

### 3. 渠道真实盈亏排位、预算沙箱与异常熔断
一眼看清「表面第一、实际亏损」的渠道倒挂，动态比较不同预算压降方案对真实利润的影响，退货飙升即时冻结风险预算。

<p align="center">
  <img src="docs/assets/cantir-v2-decisions.png" width="880" alt="Cantir 跨部门决策沙箱：渠道盈亏排名倒挂、预算压降收益对比与异常熔断">
</p>

---

## 3 行本地启动体验

```bash
git clone https://github.com/archerthegoat/cantir.git && cd cantir
uv sync
uv run cantir start
```

启动后在浏览器打开 **`http://127.0.0.1:8765/`** 即可完整体验（本地回环运行，不外传业务数据）。

---

<sub>演示使用内置 505,600 行公开合成案例「青岚轻户外」，非真实企业私密数据；自动化检查通过与人工工作台验收分道披露。本项目基于 <a href="LICENSE">MIT License</a> 开源。</sub>
