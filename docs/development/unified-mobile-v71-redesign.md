# GaitLogic Unified Frontend V7.1 全端视觉重构开发记录（`mobile/`）

> 记录日期：2026-12-26  
> 分支：`feat/unified-mobile-v71`（基线 HEAD：`e1b4abc`，未提交）  
> 目标目录：`mobile/`（独立自包含的 `uni-app + Vue 3 + TypeScript` 统一前端工程）

## 1. 任务范围与现有工程审计

- 按用户明确要求，将重构后的全端统一前端代码直接落在 `mobile/`，保持 `web/`（含 `web/evidence/` 改版前截图基线）、`legacy/`、`server/`、`planner_core/`、`knowledge/`、`AGENTS.md`、`forge.project.json` 等文件不被本次改动修改或删除。
- 在启动改造前复用主工作区 `E:\我的项目\Gaitlogic-planner`，并基于 `e1b4abc` 建立任务分支 `feat/unified-mobile-v71`，完整保留此前工作区中的未提交变更（包括 `web/`、`legacy/`、`RAG 2.0` 等既有 WIP）。
- 审计并复用了现有 uni-app 跨端候选架构（API Client、类型契约、认证会话隔离、提案授权确认、流式 Gilo 解析、VDOT/配速域逻辑及测试脚本），避免无意义推倒重来；重构聚焦于 V7.1 视觉系统、动态主题引擎、矢量图标体系、跨端布局、交互细节与图表可读性。
- 未复制 V7.1 HTML 原型中的任何模拟数据（`DB`）进入正式业务代码；缺失数据（如未连接的睡眠、静息心率、HRV、Garmin 设备）均保持诚实占位显示。

## 2. 核心实现与设计决策

### 2.1 动态主题与材质系统

- `mobile/src/services/theme.ts`：实现基于相对亮度的动态色阶校准引擎（`computeThemeTokens`、`relativeLuminance`、`isValidHex`、`activeSeedHex`），内置 5 套预设（橙 / 青 / 蓝 / 绿 / 紫，保留 `name` 与 `shortName`）并支持自定义十六进制主题色，持久化于 `gaitlogic.unified.appearance.v71`。
- 使用纯 TypeScript `mixRgb` 预混所有派生 Token，消除对 `color-mix()` 的依赖，兼容微信小程序与旧版 WebView。
- 新增 `--icon-accent`（深色模式取高可读强调色，浅色模式取饱和强调色）、`themeStyle` 动态注入及 `initTheme()`（启动阶段不触发平台导航栏/TabBar 异步调用）；`syncDocumentTheme()` 同步更新 `document.documentElement` 与 `document.body`。
- `uni.setNavigationBarColor` 严格限定在 `#ifdef MP-WEIXIN`，`setTabBarStyle` 显式吞吐 H5 返回的 Promise rejection，消除未捕获异常。
- `mobile/src/styles/tokens.css` / `layout.css` / `v71.css`：将浅色变量从 `page, .theme-light` 改为 `:root, .theme-light`，避免 `uni-page-body` 元素选择器覆盖 `document.documentElement` 上的深色动态变量；H5 端为 `uni-button` 继承 `var(--ink)`，保障深色模式文字对比度；保留 7 档 VDOT 强度色阶（`--z-REC`..`--z-R`）与等宽紧凑数字样式（`--gl-number`）；液态玻璃材质仅用于导航、悬浮操作与弹窗等关键层，微信小程序端回退为视觉一致的实色材质。

### 2.2 统一桌面壳层与矢量图标体系

- `mobile/src/components/common/AppIcon.vue`：H5 使用内联 SVG，微信小程序使用编码 SVG data-URI `<image>`，替换原有栅格橙色滤镜图标。
- `mobile/src/components/common/DesktopNav.vue`：桌面端（`>= 1024px`）提供可折叠左侧导航栏（`224/236/244px ↔ 74px`）、64px 粘性液态玻璃顶栏、覆盖 30 个已登录页面的路由标题与返回按钮、环境柔光装饰以及升级版 `Ctrl+K` 分组命令面板（保留 `.desk-link` 语义类名）。
- 移动端与平板端（`< 1024px`）H5 自动切换为悬浮液态玻璃胶囊底部 TabBar，不显示微信专属胶囊按钮；微信小程序保留状态栏、安全区与右上胶囊按钮避让。
- 全面覆盖 5 档响应式断点（`320–767px`、`768–1023px`、`1024–1439px`、`1440–1919px`、`>= 1920px`）并在宽屏限制内容最大舞台宽度，避免 1920px/2560px 无限制拉伸。

### 2.3 核心页面与二级工作区精修

- **今日（`pages/today/index.vue`）**：桌面 `>= 1280px` 三栏 Bento 布局；SVG 多跑道视觉装饰（MP 端 CSS 降级）；SVG 周跑量进度环配合 HTML `.ring-pct` 居中叠层（解决 uni-app H5 将 `<svg><text>` 编译为 `<uni-text>` 导致百分比不可见的问题）；交互式 7 日柱状图与垂直发丝线分隔；3 列横向 `.recovery-preview`（最近睡眠 / 静息心率 / HRV）；1–10 级 Session RPE 快捷网格；底部 Garmin 状态条。
- **训练（`pages/training/index.vue`）**：滑动分段器（进度 / 日历 / 活动，保留 `.switch`）；深色主题色衬底的跑量 Hero 卡（保留 `.chart-panel` / `.mileage-heading`）内嵌 `7天 / 28天` 切换；升级 `SeriesBars.vue`、`SeriesBarColumns.vue`、`SeriesTrend.vue`（SVG 折线/柱体配合 HTML 独立 Y 轴与 X 轴日期标签，缺失日断线显示，支持悬浮读数）、`TrainingTypeDistribution.vue` / `TrainingTypeDonut.vue`（语义横向堆叠条与交互式图例）及 `PlanCalendar.vue`（右侧联动当天活动、月历/所选周滑动切换、清晰选中态）。
- **Gilo（`pages/coach/index.vue`）**：桌面三栏工作台 / 移动沉浸式对话；移除用户消息冗余“你”标签；保留流式 4 柱波形指示、可折叠上下文面板、悬浮液态玻璃输入胶囊、真实流式响应/停止生成/失败重试/历史会话/提案确认机制；移动端 `.chat-note` 增加 `calc(92px + env(safe-area-inset-bottom))` 底部避让；优化 `CoachStructuredResponse.vue`（引用与证据按需折叠、提案确认突出显示）与 `MarkdownMessage.vue`（术语解释在移动为 Bottom Sheet、桌面为居中弹窗）。
- **工具（`pages/tools/index.vue`）**：突出 VDOT 与配速换算主卡、AI 制定计划入口与桌面 3 列矢量工具目录。
- **我的（`pages/profile/index.vue`）**：简洁跑者身份行、种子色深炭黑周期卡（`CycleSummary.vue`）、Garmin 连接卡、统一矢量图标菜单、升级版 `AppearancePanel.vue`（三段滑动主题模式切换、`shortName` 无障碍标签、基于 `<component :is="'input'" type="color">` 的自定义取色胶囊）。
- **认证与二级页面**：升级 `auth/login.vue`、`auth/register.vue`（桌面分栏 Hero，主标题“每一步，都有迹可循。”不再出现孤字换行）、`training/detail.vue`、`workspace/pace.vue`、`workspace/pace-profile.vue`（保留 `{{ item.name }} →`）、`workspace/weekly.vue`、`workspace/ai-plan.vue` 及 `ClockWheel.vue`（H5 滚轮+数值直输双轨联动，MP 原生 `picker-view`）；其余 20 个二级页面全部补齐 `:style="themeStyle"` 动态主题绑定并确认全部 30 个已登录页面接入 `<DesktopNav>`。

## 3. 两轮真实浏览器视觉审查与修复闭环

### 第一轮发现并已在第二轮修复的问题

1. **深色模式背景发白泄漏**：`tokens.css` 的 `page, .theme-light` 选择器覆盖了 `document.documentElement` 上的深色变量 → 改为 `:root, .theme-light` 后 32 个页面深色主题统一生效。
2. **H5 未捕获 `Object` JS 异常**：`uni.setNavigationBarColor` / `setTabBarStyle` 在 H5 返回 rejected Promise → 将 `setNavigationBarColor` 收敛至 `#ifdef MP-WEIXIN`，并对 `setTabBarStyle` 做安全 Promise 捕获，`App.vue` 改调 `initTheme()`；第二轮全脚本 0 JS 异常。
3. **SVG `<text>` 不可见**：uni-app H5 将 `<svg><text>` 编译为 `<uni-text>` → 进度环百分比改为 HTML 叠层，`SeriesTrend.vue` 的 Y/X 轴刻度改为 SVG 外部 HTML 弹性容器。
4. **恢复概览文字碰撞**：窄宽下“最近睡眠/暂无”纵向挤压 → 调整为 3 列横向发丝线布局。
5. **自定义取色输入重叠**：`<input type="color">` 被编译为 `<uni-input>` 导致色值文字与“自定义”重叠 → 改用 `<component :is="'input'" type="color">` 隐藏原生取色器并呈现实色圆点胶囊。
6. **深色模式快捷入口偏暗、移动端 Gilo 免责声明贴近 TabBar**：统一使用 `--icon-accent` 与 `color: var(--ink)`，并为 `.chat-note` 增加安全区底部间距。
7. **回归脚本契约选择器兼容与小文案修正**：恢复 `.desk-link`、`.mode-btn`、`shortName` aria-label、`.switch`、`.chart-panel`、`.mileage-heading`、`.head-button`、`删除消息` 与 `{{ item.name }} →`；修正 `PlanCalendar.vue` 星期判断笔误。

### 第二轮自动化验证结果（实跑）

| 检查项 | 命令 / 环境 | 结果 |
| --- | --- | --- |
| TypeScript 类型检查 | `mobile`: `npm run typecheck` | EXIT 0 |
| 单元测试 | `mobile`: `npm run test` (`vitest`) | EXIT 0（3 个文件 / 26 个用例通过：`coverage.spec.ts` 4、`transport.spec.ts` 19、`theme.spec.ts` 3） |
| H5 生产构建 | `mobile`: `npm run build:h5` | EXIT 0（产物：`mobile/dist/build/h5`） |
| 微信小程序构建 | `mobile`: `npm run build:mp-weixin` | EXIT 0（产物：`mobile/unpackage/dist/build/mp-weixin`） |
| 小程序包体积核对 | `mobile/unpackage/dist/build/mp-weixin` | **总计 `1,121.0 KB`**（主包 `952.7 KB`、分包 `pages/workspace` `168.3 KB`，均低于 2 MB 限制） |
| 视觉多主题/多视口审计 | 隔离 MySQL 8（74 表）+ FastAPI + H5 (`https://127.0.0.1:18731`)：`node scripts/visual_audit.cjs` | EXIT 0（`issuesCount: 0`，深青色 `#0c1015` / `#24c7c8` 校验通过） |
| 端到端探针 | `node scripts/probe.cjs` | EXIT 0（0 JS 错误、登录回跳、统计、导入选择器、Gilo 流式回复） |
| 文件与导入导出验证 | `node scripts/files.cjs` | EXIT 0（XLSX 模板下载、冲突校验、CSV 草稿确认回读、VDOT 计算保存回读） |
| 会话取消与降级验证 | `node scripts/conversation.cjs` | EXIT 0（取消 200 failed、旧版单次 POST 回退） |
| 全量功能与 10 档宽度回归 | `node scripts/regression.cjs --features` | EXIT 0（**21/21** API 2xx、**118** 采样点、覆盖 **35** 个视图命名项与全部 **10 档宽度** `320/360/390/430/768/1024/1280/1440/1920/2560px`、`maxOverflow: 0`、**0** JS 错误、10 项核心功能检查全通过） |

### 视觉证据对照

- 改版前基线（保留未动）：`web/evidence/*.png`（124 张截图）
- 改版后第二轮实跑截图与报告：`mobile/evidence/*.png`（135 张截图）及 `mobile/evidence/regression.json`
- 已逐张人工审阅的核心截图：
  - 深浅色与主题切换：`audit-today-dark-teal-1440.png`、`audit-today-dark-teal-390.png`、`audit-today-light-1440.png`、`audit-today-light-390.png`、`audit-training-light-1440.png`、`audit-training-dark-teal-1440.png`、`audit-profile-blue-1440.png`、`audit-tools-blue-1440.png`、`audit-coach-light-390.png`、`audit-coach-light-1440.png`、`audit-calendar-light-1440.png`、`audit-pace-light-1440.png`、`audit-login-1440.png`
  - 极限与过渡宽度：`today-320.png`、`today-768.png`、`today-1024.png`、`today-1920.png`、`today-2560.png`

## 4. 已知轻微遗留项与阻塞边界

- **轻微视觉遗留（不阻塞当前功能验收）**：
  1. 移动端 H5 底部 TabBar 激活态沿用既有预渲染青绿色 PNG 资源（`mobile/src/static/navigation/*-active.png`），在橙色等非青色主题下激活图标与主题色存在轻微色偏；后续可在不破坏 `coverage.spec.ts` 资产断言的前提下替换为动态矢量/遮罩图标。
  2. 桌面登录页（`audit-login-1440.png`）表单底部免责声明存在末行孤字换行（“师。”），可在下一轮细节打磨时微调容器宽度或 `text-wrap`。
- **外部与真机阻塞（诚实标记，未虚报完成）**：
  - 微信小程序开发者工具实机模拟验收：**BLOCKED / 未执行**（当前会话无微信开发者工具自动化会话）。
  - 手机真机（iOS / Android 微信与真实软键盘）验收：**BLOCKED**。
  - 生产环境替换 / 微信小程序提审发布：**未执行**（需人工验收及明确授权）。
  - 内置 Browser Subagent 未用于自签名本地 HTTPS (`https://127.0.0.1:18731`)；真实浏览器运行与截图由 Playwright Chrome (`ignoreHTTPSErrors: true`) 完成。
  - 真实外部 LLM 与 Garmin 实盘联调：未在隔离回归中执行（隔离环境仅覆盖本地后端契约与确定性/测试回放链路）。

## 5. 回滚方案与安全边界

- 本次所有重构均位于 `mobile/` 与文档中，未触及生产部署、后端业务规则、Agent 决策逻辑、数据库结构、用户隔离或权限校验。
- 原工程 `legacy/` 与候选基线 `web/`（含 `web/evidence/`）均完整保留；如需回滚只需丢弃或切回 `feat/unified-mobile-v71` 分支前状态，无需数据库回退。
- 本次任务未执行 `git commit`、`git merge`、`git push` 或任何发布操作，也未擅自升级任何产品版本号（`mobile/package.json` 维持 `0.1.0`，`pyproject.toml` 维持 `0.18.0`）。
