# GaitLogic 前端架构与 V7.1 视觉品质根因审计报告（Phase 0）

> 审计日期：2026-12-28  
> 工作区：`E:\我的项目\Gaitlogic-planner`  
> 基线 HEAD：`e1b4abc`（原分支 `feat/unified-mobile-v71`，本次新建隔离分支 `feat/web-v71-client`，保留全部 532 项既有 WIP 未改动）  
> 目标：定位既有前端实现与 V7.1 定稿原型之间的视觉差距根因，确定可复用资产与标准 Vue 3 + 共享层落地路径。

---

## 1. 审计范围与参考资产

| 资产 | 路径 | 当前定位 |
| --- | --- | --- |
| Mobile V7.1 定稿原型 | `原型/GaitLogic · 移动端 V7.1 原型.html`（165,311 B，2,302 行） | 移动端设计基准（液态玻璃悬浮底栏、3 层底部渐进模糊、动态环境光球、弹性滑块、手势抽屉、7 区间强度条） |
| Web V7.1 定稿原型 | `原型/GaitLogic · Web端 V7.1 原型.html`（149,096 B，2,063 行） | 桌面端设计基准（折叠侧栏、滚动响应玻璃顶栏、3 栏 Bento 今日工作台、3 栏 Gilo AI 工作台、居中液态玻璃模态框与右侧抽屉） |
| Codex 重构候选版 | `web/`（uni-app H5 / MP-WEIXIN alpha） | 既有统一前端候选（`web/package.json` 使用 `@dcloudio/*@3.0.0-alpha-5040120261223001`） |
| Antigravity 重构候选版 | `mobile/`（uni-app H5 / MP-WEIXIN alpha） | 在 Codex 基础上增加 `effects-h5.css` 与 `effects.ts` 的候选版 |
| 原标准 Vue 3 生产版 | `legacy/web/`（与 `e1b4abc:web/` 完全一致，222 个源码文件） | 标准 `vue@3.5.13` + `vue-router@4.5.0` + `vite@5.4.11` + `axios` + `echarts` + `element-plus`；实测 **51 套测试 / 253 用例全通过** |
| 旧原生/uni-app x 工程 | `legacy/mobile/` | 含跨端共享契约 `utils/coachPresentation.ts`、`utils/runnerMemory.ts` |

---

## 2. 视觉品质未达 V7.1 预期的 6 大源码级根因

### 根因 1：`web/`（Codex 候选）完全缺失玻璃材质、环境光与动效体系
- **`backdrop-filter` 实测出现次数为 0**：检索 `web/src/styles/`（`layout.css`、`tokens.css`、`v71.css`），不存在任何 `backdrop-filter`、`-webkit-backdrop-filter`、`.liquid-glass`、`.ambient` 或 `--scroll-p`。
- **底栏为实色容器**：`web/src/styles/v71.css:139` 中 `uni-tabbar .uni-tabbar` 直接使用 `background: var(--tone-surface)`，仅设置单层 `box-shadow: 0 3px 24px #221b141e`，无透明度、无模糊、无高光边框。
- **桌面顶栏无模糊且图标退化**：`web/src/components/common/DesktopNav.vue:112,126` 侧栏与顶栏未设置 `backdrop-filter`、`--scroll-p` 渐进模糊或底缘羽化裙边；图标依赖栅格 PNG + CSS `filter: grayscale(1)` / `invert(35%) sepia(94%) ...`（`:118,121`），导致非橙色主题下图标颜色错位。
- **动效体系完全缺失**：`web/src/styles/v71.css:190-192` 与 `:204,226` 存在关闭动效的规则，但全工程零 `@keyframes`、零弹性曲线 `--spring`、零 Tab 滑块拉伸、零消息入场动画。
- **深色模式非橙色主题退化为灰色**：`web/src/styles/v71.css:209-211` 将 `.theme-dark.accent-blue/green/violet/teal` 的 `--tone-brand` 统一硬编码为 `#ebedf0`、`--tone-primary-ink` 为 `#f1f1f1`，丢失了动态主题色个性。

### 根因 2：`mobile/`（Antigravity 候选）移动端环境光与 3 层底部渐进模糊被 `display: none` 隐藏
- 在 `mobile/src/components/common/DesktopNav.vue:2-11`，`.ambient`（背景环境光球）和 `.mobile-bottom-blur`（3 层底部渐进模糊幕布）被嵌套在 `.wide-shell` 内部。
- 同文件 `mobile/src/components/common/DesktopNav.vue:363-372` 却规定：
  - 默认（`< 1024px`）：`.wide-shell { display: none; }`
  - 仅 `@media (min-width: 1024px)`：`.wide-shell { display: contents; }`
- **后果**：在 `320px–1023px` 的所有手机和平板视口下，即使 `effects-h5.css:138-174` 和 `:287-322` 定义了环境光球与 3 层渐进模糊样式，其父容器为 `display: none`，**浏览器完全不渲染这两个图层**。

### 根因 3：玻璃顶栏与悬浮底栏下方无内容滚过，`backdrop-filter` 实际“空转”
- `mobile/src/styles/layout.css:425-427` 给 `uni-page-body:has(.desk-top)` 设置了 `padding-top: var(--topbar-h)`（64px），内部内容又放在 `<scroll-view>` 中，滚动区域起始于顶栏下方而非顶栏背后。
- 移动端 uni-app H5 运行时将页面内容限制在 `uni-page-wrapper` 内（减去 `--tab-bar-height`），卡片无法滚到悬浮胶囊底栏与底部渐进模糊幕布后方。
- **后果**：`backdrop-filter` 采样到的只是纯色 `var(--bg)`，用户感受不到真实的“内容透出模糊”与液态玻璃折射层次。

### 根因 4：CSS 导入顺序反向覆写了 `.liquid-glass` 与胶囊底栏样式
- `mobile/src/main.ts:4` 在 `App.vue` 之前导入 `./styles/effects-h5.css`。
- `mobile/src/App.vue:18-20` 随后导入 `./styles/tokens.css`、`./styles/layout.css`、`./styles/v71.css`。
- 后加载的 `mobile/src/styles/tokens.css:621-625` 定义了实色回退 `.liquid-glass { background-color: var(--paper); border: 1px solid var(--edge); box-shadow: inset 0 1px 0 var(--hi), var(--sh); }`，覆写了 `effects-h5.css:129-132` 的 3 层内高光 + 深外投影（仅 `background-color` 因 `!important` 侥幸保留）。
- 后加载的 `mobile/src/styles/layout.css:254-301` 覆写了 `effects-h5.css:328-349` 中的 `uni-tabbar .uni-tabbar` 圆角（`34px` 覆盖 `42px`）、模糊参数（`blur(24px) saturate(175%)` 覆盖 `blur(26px) saturate(180%)`）与阴影。

### 根因 5：uni-app H5 编译与运行时对现代 Web 交互的固有阻力
- **标签被改写**：`<svg><text>` 被 uni-app H5 编译为 `<uni-text>` 导致 SVG 文本不可见；`<input type="color">` 被改写为 `<uni-input>` 导致原生取色器异常。
- **底栏图标仍是预渲染青色 PNG**：`mobile/src/static/navigation/*-active.png` 无法响应动态主题色。
- **伪造组件联动**：`mobile/src/services/effects.ts:46-117` 必须依赖 `MutationObserver` + `setTimeout(30/180ms)` 去探测 `uni-tabbar` 的 `img[src*="-active"]` 来猜测当前激活 Tab；缺少 Vue 原生 `<Transition>` 路由过渡和真实 Pointer 手势拖拽 `BottomSheet`。
- **生态锁定风险**：`web/package.json` 与 `mobile/package.json` 均锁定 `@dcloudio/*@3.0.0-alpha-5040120261223001`，不适合作为标准商业级 PC/Mobile Web 主栈。

### 根因 6：`mp-lite` 模式与动效禁用规则核查
- **原型 `mp-lite`**：`原型/GaitLogic · 移动端 V7.1 原型.html:128-136` 定义的 `#phone.mp-lite`（降级模糊、关闭环境光、关闭底部 3 层模糊、`animation-duration: .01ms!important; transition-duration: .08s!important`）**未被直接拷贝**到 `web/` 或 `mobile/`。
- **全局动效开关核查**：
  - `legacy/web/src/styles/global.css:52-60`、`web/src/styles/v71.css:190-192`、`mobile/src/styles/layout.css:540-545`、`mobile/src/styles/effects-h5.css:611-618` 均仅在 OS `@media (prefers-reduced-motion: reduce)` 下关闭动画，或用户显式开启 `.reduced-motion` 类时关闭，**未发现默认全局关闭动画的代码**。
  - **但需要注意**：`legacy/web/` 旧版 Element Plus 页面仅拥有零星 150ms hover 过渡，没有系统化的 Motion Tokens、弹性滑动 Tab、波浪流式进度、跑道描边绘制或页面过渡动画；`web/` 候选则事实上整体处于无玻璃、无环境光、无动效的“类 `mp-lite`”平面状态。

---

## 3. 详细技术核查对照表

| 核查维度 | V7.1 原型基准 | `web/` (Codex) | `mobile/` (Antigravity) | `legacy/web/` (旧生产版) |
| --- | --- | --- | --- | --- |
| `backdrop-filter` | `blur(26px) saturate(180%)` / 动态 `calc(var(--scroll-p)*22px)` | **0 处** | 有定义，但滚动隔离导致空转，且被 `layout.css` 覆写 | 仅顶栏/底栏静态 `blur(8px)` + 94–97% 近不透明背景 |
| 玻璃高光与阴影 | 135° 镜面渐变 + 顶内亮边 + 底内暗边 + 外投影 | 无 | `tokens.css` 后加载覆写 `effects-h5.css` | 无 |
| 环境柔光球 `.ambient` | 2 颗主题色柔光球 + 滚动视差 | 无 | `< 1024px` 被 `.wide-shell{display:none}` 隐藏 | 无 |
| 渐进式模糊 | 顶部羽化裙边 + 底部 3 层 `mask-image` | 无 | 底部 3 层同样被 `.wide-shell{display:none}` 隐藏 | 无 |
| CSS Keyframes & 弹簧动效 | `--curve` / `--spring` / `drawLane` / `msgIn` / `confirmGlow` / `wavePulse` | 0 个 `@keyframes` | 有定义但缺路由过渡与手势抽屉 | 极少基础过渡 |
| `mp-lite` 误用 | 仅评审栏手动切换 | 未引用类名，但视觉等价于关闭玻璃与动效 | 未引用类名 | 不适用 |
| 动态主题色 | 亮度校准 + 5 预设 + 深浅色统一 | 深色非橙退化为 `#ebedf0` | 已有相对亮度引擎 `theme.ts` | 仅固定蓝 `#1976d2` 浅色 |
| 技术栈风险 | 纯 HTML 参考原型 | uni-app 3.0 alpha | uni-app 3.0 alpha | 标准 Vue 3.5 + Vite 5 + Element Plus |

---

## 4. 可复用资产清单与新架构决策

### 决定：恢复并升级标准 Vue 3 工程 (`apps/web/`) + 抽取平台无关共享层 (`packages/shared/`)

1. **直接复用 `legacy/web/`（零重写后端业务与契约）**：
   - `src/api/*.ts`（35 个 API 模块，覆盖 auth、coachAgent、plannedWorkouts、workoutLogs、trainingCycles、trainingBlocks、trainingReadiness、trainingCalendar、dashboard、weeklyReviews、adaptivePlan、aiPlan、garminSync、dataSync、smartSync、onboarding、paceCalculator、paceRules、runnerMemory、runnerState、planImports、workoutImports、feedback、systemSettings、admin 等）；
   - `src/types/*.ts`（全部 TypeScript 契约）；
   - `src/utils/*.ts`（业务校验、显示格式化、键盘、路由、侧栏偏好）；
   - `src/admin/*`（独立管理控制台入口）；
   - **51 套测试 / 253 个测试用例**（迁移后先跑基线验证，零退化）。
   - **已知脆弱引用修复**：`legacy/web/src/` 中存在 9 处跨目录相对引用 `../../../mobile/utils/{coachPresentation,runnerMemory}`（含 `api/runnerMemory.ts`、`types/coachAgent.ts`、`types/models.ts`、`views/CoachAgentView.vue`、`views/AdaptiveWeeklyReviewView.vue`、`views/RunnerMemoryView.vue` 及对应测试/组件），本次统一迁入 `@gaitlogic/shared`。
2. **从 `mobile/` 复用纯 TypeScript 算法与状态机**：
   - `mobile/src/services/theme.ts` 的相对亮度主题校准算法（`relativeLuminance`、`adjustLuminance`、`computeThemeTokens`）；
   - `mobile/src/domain/pace.ts`（VDOT / 配速纯计算）；
   - `mobile/src/domain/today-state.ts`（生命周期与今日 Hero 状态机）；
   - `mobile/src/domain/training-type-distribution.ts`；
   - `mobile/src/services/chat/stream-parser.ts`（SSE 分帧解析器）；
   - `legacy/mobile/utils/coachPresentation.ts` 与 `legacy/mobile/utils/runnerMemory.ts`。
3. **测试资产复用**：
   - `mobile/scripts/test_server.py` 隔离 MySQL 8 + FastAPI 验证模式；
   - 本机 `MySQL80` 服务已运行，Playwright Chromium（`chromium-1200`）已就绪。

---

## 5. 开源与私有资产边界

| 类别 | 范围 | 处置原则 |
| --- | --- | --- |
| 未来可开源候选 | 通用玻璃材质 CSS/Vue 组件（`GlassSurface`、`ScrollHeader`、`BottomSheet`、`Dialog`、`SegmentedControl`、`MobileTabBar`）、Motion Tokens、相对亮度动态主题引擎、响应式断点 工具、纯数学配速换算工具 | 架构上独立置于 `packages/shared/`（通用部分）与 `apps/web/src/design-system/`，不耦合私有业务 |
| 严格私有 | Gilo Agent 编排与提示词、`knowledge/` 训练知识库与 RAG 2.0 证据、训练决策规则、`runner_memory`、用户数据、`.env` 与生产部署配置 | 留存于原有私有目录，本轮严禁改动或公开 |
