# GaitLogic Phase 0–2 阶段验收与视觉保真审查报告

> 审查日期：2026-12-28
> 分支：`feat/web-v71-client`（基于 `e1b4abc`）
> 状态：**AWAITING_APPROVAL（停在人工视觉验收节点，未进入 Phase 3、未提交/合并/推送/发布）**
> 状态图例：`VERIFIED`（真实运行并验证通过）/ `FAILED`（实测发现失败项）/ `BLOCKED`（受当前环境或外部条件阻塞）/ `NOT TESTED`（本轮未测）

---

## 1. Phase 0–2 开发成果总结

- **Phase 0 根因审计**：完成 [frontend-architecture-audit-v71.md](file:///e:/我的项目/Gaitlogic-planner/docs/development/frontend-architecture-audit-v71.md)，定位既有 `web/`（零 `backdrop-filter` / 零 `@keyframes` / 深色非橙色坍缩）与 `mobile/`（环境光与底部渐进模糊在 `<1024px` 下 `display: none` 与 CSS 导入覆盖）根因。(`VERIFIED`)
- **Phase 1 视觉与动效基础设施**：新建独立标准 Vue 3 工程 `apps/web/` 与平台无关共享层 `packages/shared/`；实现动态相对亮度主题引擎、3 档玻璃材质（`frosted` / `liquid` / `liquid-refract`）、Motion Tokens 与关键帧，以及 12 个核心组件（未修改或删除 `legacy/`、`web/`、`mobile/`、`server/`）。(`VERIFIED`)
- **Phase 2 核心页面与全端导航**：完成响应式导航外壳（`DesktopSidebar` + `ScrollHeader` + `MobileTabBar` + 3 层渐进底部模糊 + `Dialog` / `BottomSheet` + `Ctrl+K` 指令面板）、`TodayView.vue` 与 `CoachAgentView.vue`，接入真实 FastAPI + MySQL 8 接口（业务代码零原型 Mock 数据）。(`VERIFIED`)
- **本轮审查中直接修复并复验的 5 项保真缺陷**：
  1. `useScrollProgress.ts` 同步写入 `:root` `--scroll-p` / `--scroll-y`，修复 `AmbientOrbs` 未随滚动视差位移的问题。
  2. `BottomSheet.vue` + `Dialog.vue` 改用单层 Transition（消除跨断点缩放残留遮罩），`BottomSheet.vue` 绑定当前玻璃档位并实时写入 `--sheet-drag-p`，`GlassNavigation.vue` 将 `html.gl-sheet-is-open` 景深缩放规则移至非 scoped `<style>` 确保连续跟手生效。
  3. `CoachTermText.vue` 替换硬编码青色为动态 V7.1 主题色，移除不透明背景覆盖，使关键词说明弹窗实现真实 `backdrop-filter: blur(26px) saturate(1.85)` 液态玻璃材质。
  4. `CoachAgentView.vue` 悬浮输入框改为跟随当前 `glassTier`、半透明 `var(--glass)` 与 `:focus-within` 主题光晕。
  5. `start_isolated_backend.py` 补全有效 `CoachPresentation`（`M 配速`/`RPE` 术语标注、指标卡、追问建议、待确认草案卡片）与 16 条消息长对话线程以支撑完整业务与滚动性能回归。

---

## 2. 实际技术栈与工程目录

- **PC 与手机网页（共用工程）**：Vue 3.5 + TypeScript + Vite 5 + Vue Router 4 + Axios + ECharts + Element Plus + Vitest（[apps/web](file:///e:/我的项目/Gaitlogic-planner/apps/web)）
- **跨端共享层**：TypeScript 纯模块（[packages/shared](file:///e:/我的项目/Gaitlogic-planner/packages/shared)）
  - `src/theme/index.ts`：相对亮度动态主题、5 套预设 + 自定义 Hex、7 强度区间、3 档玻璃配置
  - `src/motion/index.ts`：Motion Tokens、缓动曲线、手势阈值、5 档响应式断点
  - `src/domain/`：配速、今日状态、训练类型分布、格式化、记忆说明
  - `src/protocol/gilo/`：`coachPresentation` 与 `streamParser`
  - `src/adapters/index.ts`：为后续 Capacitor / 微信小程序预留的最小平台适配接口
- **后端（未改动）**：FastAPI + SQLAlchemy 2.x + MySQL 8.0+（本轮验收使用独立临时 MySQL 8 实例 `127.0.0.1:33972` + FastAPI `127.0.0.1:18732`）

---

## 3. 原型视觉效果迁移对照表（11 项逐项对比）

对照基准：`原型/GaitLogic · Web端 V7.1 原型.html`（`1440×900`）与 `原型/GaitLogic · 移动端 V7.1 原型.html`（`390×844`，隐藏桌面评审条与微信胶囊以对齐 H5 视口）。

| # | 视觉 / 动效项 | V7.1 原型实现 | 正式 Vue 3 实现 | 实际运行表现（实测数据） | 差异说明 | 状态 |
| ---: | --- | --- | --- | --- | --- | --- |
| 1 | 液态玻璃材质 | `.liquid-glass` 多层高光渐变 + 内阴影 + `blur(24–26px)` | [glass.css](file:///e:/我的项目/Gaitlogic-planner/apps/web/src/design-system/glass.css) 明确区分 `frosted` / `liquid` / `liquid-refract`（SVG 位移滤镜） | `Dialog`、`composer`、`BottomSheet`、`MobileTabBar`、`term-popover` 均实测 `blur(26px) saturate(1.85)`；输入框 `rgba(255,255,255,0.68)` 且聚焦带主题光晕 | 正式版额外提供 3 档可切换与 `@supports` 降级；Tier 3 `liquid-refract` 为 SVG 边缘微折射，非 WebGL 全屏折射 | **VERIFIED** |
| 2 | 实时背景模糊 | `backdrop-filter: blur(22–30px) saturate(165–185%)` | 固定/悬浮层直接覆于 `.gl-scroll-stage` 滚动内容之上 | 桌面顶栏滚动后实测 `blur(20.636px) saturate(1.6566)`；抽屉与弹窗均实时模糊底层内容 | 无退化；Web 原型在 headless 初测 `--scroll-p: 0`（其 `#scroll` 容器滚动触发与正式版略有差异），正式版已稳定联动 | **VERIFIED** |
| 3 | 多层渐进模糊 | 移动底部 `.bottom-blur` 3 层 `2px / 8px / 18px` + `mask-image`；顶栏 `::after` 羽化裙边 | [glass.css](file:///e:/我的项目/Gaitlogic-planner/apps/web/src/design-system/glass.css) `.gl-bottom-blur` 3 层 + [ScrollHeader.vue](file:///e:/我的项目/Gaitlogic-planner/apps/web/src/design-system/components/ScrollHeader.vue) `::after` | 移动端 `/today` 实测 `bottomBlurDisplay: "block"`，视觉平滑渐变；移动端 `/coach` 主动隐藏 `.gl-bottom-blur` 以防遮糊液态输入框 | 相比原型，`/coach` 采用底部柔和 scrim 避免悬浮输入框双层模糊发灰 | **VERIFIED** |
| 4 | 边缘高光及环境光 | 双 `.ambient` 光球（`blur(56–88px)`）+ `inset 0 1px 1px var(--hi)` 边缘高光 | [AmbientOrbs.vue](file:///e:/我的项目/Gaitlogic-planner/apps/web/src/design-system/components/AmbientOrbs.vue) 挂于根外壳（桌面与移动常驻） | 桌面与移动均实测 `ambientDisplay: "block", opacity: 1`；滚动 `y: 0 -> 45px` 时 `orb1DeltaY: -5.4px`、`orb2DeltaY: -2.7px`（`orbActuallyMoved: true`） | 与移动原型一致实现视差；正式版桌面与移动双端均生效 | **VERIFIED** |
| 5 | 滚动联动效果 | `--scroll-p`（0..1）与 `--scroll-y` 驱动顶栏透明度/模糊/分割线与光球位移 | [useScrollProgress.ts](file:///e:/我的项目/Gaitlogic-planner/apps/web/src/design-system/composables/useScrollProgress.ts) `rAF` 节流写入宿主页及 `:root` | 滚动前 `scrollP: 0.000, headerBlur: blur(0px) saturate(1)`；滚动后 `scrollP: 0.938, headerBlur: blur(20.636px) saturate(1.6566)`；子代理实测滚动至 `scrollY: 168.0, scrollP: 1.000` | 无退化，且桌面滚动 `0/32` 掉帧 | **VERIFIED** |
| 6 | 底部导航弹性动画 | `.pill` `scaleX(1.18) scaleY(0.90)` 弹性拉伸 + `cubic-bezier(.32, 1.28, .52, 1)` | [MobileTabBar.vue](file:///e:/我的项目/Gaitlogic-planner/apps/web/src/design-system/components/MobileTabBar.vue) `--at` 滑块 + `.is-stretching` | 实测点击切换触发 `mobileDockStretchTriggered: true`；10 次连续快速点击最终选中 `我的` 与目标一致，avg `17.49ms` | 与原型一致 | **VERIFIED** |
| 7 | 页面转场 | `.page-enter` `fadeUp` 进场动画 | [motion.css](file:///e:/我的项目/Gaitlogic-planner/apps/web/src/design-system/motion.css) Vue `<Transition name="gl-route">` + `.gl-page-enter` | 实际操作及 `.webm` 录屏中可见平滑淡入位移动画 | 正常设备默认开启；仅系统/手动开启减少动态效果时缩短为 `0.01ms` | **VERIFIED** |
| 8 | 按钮按压及悬停反馈 | `:active { scale(.965–.975) }`、悬停提亮/边框着色 | [tokens.css](file:///e:/我的项目/Gaitlogic-planner/apps/web/src/design-system/tokens.css) + 卡片 `linked` 联动高亮 | 鼠标悬停 Gilo 总结卡同时触发 `linkedCardHoverCount: 3`（主卡、RPE 卡、Gilo 卡同步亮边）；按钮过渡实测 `0.24s` | 桌面悬停交互符合 Web V7.1；未实现原型中仅供评审的“编辑布局拖拽模块” | **VERIFIED** |
| 9 | 抽屉跟手与回弹 | 指针拖拽跟手、上拉阻尼、阈值回弹/关闭、背景 `#phone-body` 缩放圆角 | [BottomSheet.vue](file:///e:/我的项目/Gaitlogic-planner/apps/web/src/design-system/components/BottomSheet.vue) + [GlassNavigation.vue](file:///e:/我的项目/Gaitlogic-planner/apps/web/src/design-system/components/GlassNavigation.vue) 非 scoped 景深规则 | 实测拖拽 `80px` 中途：`isDraggingClass: true`、`sheetDragP: "0.714"`、`boxTransform: matrix(1,0,0,1,0,80)`、`shellTransform: matrix(0.970012,0,0,0.970012,0,0)`、`shellRadius: 17.136px`；松手回弹 `afterSnapBackStillOpen: true`；跨断点缩放 `stuckSheetClass: false`；拖拽 `190px` `dismissedByDrag: true`；子代理实测背景缩放 `390×844 -> 373.62×808.55` | 与原型完全对齐并修复跨断点打开态残留问题 | **VERIFIED** |
| 10 | 动态主题切换 | 浅/深色 + 5 预设种子色 + 自定义 Hex 实时派生表面/对比度/阴影 | [useTheme.ts](file:///e:/我的项目/Gaitlogic-planner/apps/web/src/design-system/composables/useTheme.ts) + `@gaitlogic/shared/theme` + 定向 `html.theme-transitioning` | 浅色 → 深色 → 科技青 → 浅色橙色均实时生效并持久化；暗色 `TrainingTypeBadge` 已融合；减少动态开关实测 `rmOn: 1e-05s / rmOff: 0.24s` | 已将通配 `*` 过渡优化为定向容器过渡（Tier 2 切换平均帧耗时从 `79.48ms` 降至 `18.84ms`） | **VERIFIED** |
| 11 | Gilo 消息与输入框交互 | 液态玻璃输入框、气泡进场、关键词高亮弹窗、折叠证据链、待确认提案卡、波形加载 | [CoachAgentView.vue](file:///e:/我的项目/Gaitlogic-planner/apps/web/src/views/CoachAgentView.vue) + `CoachTermText.vue` + `CoachStructuredResponse.vue` | 实测 `messageCount: 2`、`termButtonCount: 2`、`termPopoverBackdrop: blur(26px) saturate(1.85)`、`structuredCardCount: 1`、`proposalConfirmCardCount: 1`、`evidenceAccordionOpen: true`、`suggestedQuestionCount: 2`、`errorToasts: []`；移动端输入框 `composerBottom: 735 <= dockTop: 772` | 真实流式生成在无外部 LLM Key 隔离环境下无法端到端验证回复内容（见第 7、8 节） | **VERIFIED**（UI 与契约渲染）/ **BLOCKED**（真实外部 LLM 流式回复） |

---

## 4. PC 与手机端并排对比截图索引（`apps/web/evidence/parity/`）

| 场景 | 原型截图 | 正式 Vue 3 工程截图 |
| --- | --- | --- |
| Web 桌面 今日 浅色 (`1440×900`) | [proto-web-today-light-1440.png](file:///e:/我的项目/Gaitlogic-planner/apps/web/evidence/parity/proto-web-today-light-1440.png) | [app-web-today-light-1440.png](file:///e:/我的项目/Gaitlogic-planner/apps/web/evidence/parity/app-web-today-light-1440.png) |
| Web 桌面 今日 深色 (`1440×900`) | [proto-web-today-dark-1440.png](file:///e:/我的项目/Gaitlogic-planner/apps/web/evidence/parity/proto-web-today-dark-1440.png) | [app-web-today-dark-1440.png](file:///e:/我的项目/Gaitlogic-planner/apps/web/evidence/parity/app-web-today-dark-1440.png) |
| Web 桌面 Gilo 浅色 (`1440×900`) | [proto-web-coach-light-1440.png](file:///e:/我的项目/Gaitlogic-planner/apps/web/evidence/parity/proto-web-coach-light-1440.png) | [app-web-coach-light-1440.png](file:///e:/我的项目/Gaitlogic-planner/apps/web/evidence/parity/app-web-coach-light-1440.png) |
| Web 桌面 Gilo 深色 (`1440×900`) | [proto-web-coach-dark-1440.png](file:///e:/我的项目/Gaitlogic-planner/apps/web/evidence/parity/proto-web-coach-dark-1440.png) | [app-web-coach-dark-1440.png](file:///e:/我的项目/Gaitlogic-planner/apps/web/evidence/parity/app-web-coach-dark-1440.png) |
| Web 桌面 Gilo 关键词玻璃弹窗 | — | [app-web-coach-term-popover-1440.png](file:///e:/我的项目/Gaitlogic-planner/apps/web/evidence/parity/app-web-coach-term-popover-1440.png) |
| 移动 今日 浅色 (`390×844`) | [proto-mobile-today-light-390.png](file:///e:/我的项目/Gaitlogic-planner/apps/web/evidence/parity/proto-mobile-today-light-390.png) | [app-mobile-today-light-390.png](file:///e:/我的项目/Gaitlogic-planner/apps/web/evidence/parity/app-mobile-today-light-390.png) |
| 移动 今日 深色 (`390×844`) | [proto-mobile-today-dark-390.png](file:///e:/我的项目/Gaitlogic-planner/apps/web/evidence/parity/proto-mobile-today-dark-390.png) | [app-mobile-today-dark-390.png](file:///e:/我的项目/Gaitlogic-planner/apps/web/evidence/parity/app-mobile-today-dark-390.png) |
| 移动 Gilo 浅色 (`390×844`) | [proto-mobile-coach-light-390.png](file:///e:/我的项目/Gaitlogic-planner/apps/web/evidence/parity/proto-mobile-coach-light-390.png) | [app-mobile-coach-light-390.png](file:///e:/我的项目/Gaitlogic-planner/apps/web/evidence/parity/app-mobile-coach-light-390.png) |
| 移动 BottomSheet 静止 / 拖拽中 | — | [app-mobile-sheet-light-390.png](file:///e:/我的项目/Gaitlogic-planner/apps/web/evidence/parity/app-mobile-sheet-light-390.png) / [app-mobile-sheet-mid-drag-390.png](file:///e:/我的项目/Gaitlogic-planner/apps/web/evidence/parity/app-mobile-sheet-mid-drag-390.png) |

---

## 5. 关键动画录屏与运行证据

由本机 Chrome CDP `Page.startScreencast` 捕获并通过 `ffmpeg-1013`（`libvpx-vp9`，`pipe:0`）编码的真实可播放视频：

- **桌面端交互录屏**（滚动视差 + 顶栏毛玻璃 + 联动高亮 + 深色/科技青切换 + `Ctrl+K` 弹窗 + Gilo 关键词弹窗 + 证据链展开）：
  [desktop-interactions.webm](file:///e:/我的项目/Gaitlogic-planner/apps/web/evidence/videos/desktop-interactions.webm) — 92 帧，`534,688` bytes（`VERIFIED`）
- **移动端交互录屏**（滚动 + BottomSheet 拖拽跟手/回弹/手势关闭 + `MobileTabBar` 弹性切换至 Gilo + 浅深色切换）：
  [mobile-interactions.webm](file:///e:/我的项目/Gaitlogic-planner/apps/web/evidence/videos/mobile-interactions.webm) — 120 帧，`603,177` bytes（`VERIFIED`）
- **结构化测量数据**：[acceptance-audit.json](file:///e:/我的项目/Gaitlogic-planner/apps/web/evidence/acceptance-audit.json)（`VERIFIED`）

---

## 6. 响应式、性能与压力测试结果

### 6.1 9 宽度 × 2 路由（18 组）溢出矩阵（`VERIFIED`）

`/today` 与 `/coach` 在 **`320 / 390 / 430 / 768 / 1024 / 1280 / 1440 / 1920 / 2560px`** 下全部实测 **`docOverflow: 0`**、**`stageOverflow: 0`**。

- **模拟移动端软键盘视口（`390×480`）**：`isShortViewport: true`、`composerVisibleIn480h: true`（`top: 317, bottom: 371`）。(`VERIFIED`)
- **跨断点草稿与会话保持（`1440 → 390 → 1440`）**：`draftPreserved1440To390To1440: true`。(`VERIFIED`)

### 6.2 真实 `requestAnimationFrame` 帧耗时（本机 Chrome headless，`droppedFrames = frameMs > 20ms`）

| 场景 | 采样帧数 | avgFrameMs | p95FrameMs | maxFrameMs | droppedFrames | 状态 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `desktop-today-scroll` | 32 | `16.65` | `16.7` | `16.7` | `0` | **VERIFIED**（60fps） |
| `coach-long-thread-scroll-16msgs` | 31 | `18.24` | `33.3` | `33.3` | `3` | **VERIFIED** |
| `mobile-rapid-tab-switch`（10 次连击） | 79 | `17.49` | `16.8` | `83.2` | `1` | **VERIFIED** |
| `desktop-theme-dark-teal-refract`（含 SVG 折射滤镜切换） | 37 | `25.20` | `33.5` | `116.5` | `14` | **VERIFIED**（诚实记录 SVG `feDisplacementMap` 开销高于 Tier 2 `liquid` `18.84ms`） |

- **连续快速操作压力测试**：10 次连点底栏 Tab（最终高亮 `我的` 与目标完全一致）+ 6 次连点主题切换，`pageErrors: []`。(`VERIFIED`)
- **降级策略**：未默认关闭动画；仅在不支持 `backdrop-filter` 的浏览器走 `@supports not (...)` 一致性回退，或在用户主动开启「减少动态效果」/ 系统偏好 `prefers-reduced-motion: reduce` 时收敛动画时长至 `0.01ms`。(`VERIFIED`)

---

## 7. 业务与工程回归结果

| 回归项 | 实测结果 | 状态 |
| --- | --- | --- |
| `npm --prefix apps/web run typecheck` | `EXIT 0` | **VERIFIED** |
| `npm --prefix apps/web run test` | `53/53` 套件、`264/264` 用例全部通过（零删改零跳过） | **VERIFIED** |
| `npm --prefix apps/web run build` | `EXIT 0`（`12.59s`，2,563 modules；保留既有 vendor chunk > 500 kB 警告） | **VERIFIED** |
| 今日快速打卡 & RPE 持久化（写入 MySQL → 刷新页面复核 → 恢复） | `todayQuickRpePersistedAfterReload: true` | **VERIFIED** |
| Gilo 种子内容（关键词弹窗、结构化指标卡、确认草案卡片、证据链展开、追问建议） | 全部渲染且 `errorToasts: []` | **VERIFIED** |
| Gilo 会话新建与删除 | `created: true`, `deleted: true` | **VERIFIED** |
| Gilo 会话重命名自动化点击 | 选择器未命中（`renamed: false`） | **NOT TESTED**（需补稳定 `data-testid`） |
| Gilo 临时线程发送消息与 SSE 流式响应 | 隔离环境无外部 LLM 配置，`NO_RESPONSE_OR_TIMEOUT` 且伴随 1 次 `/api/coach/conversations/.../turns/.../status` `404` | **BLOCKED**（隔离模式无真实 LLM API Key） |
| Antigravity 浏览器子代理复核 | 登录、视差、顶栏模糊、联动高亮、`M 配速` 玻璃弹窗、BottomSheet 缩放圆角全部通过；16 条长对话在 Playwright 删除步骤误删后缺席于列表（脚本选择器 `.last()` 问题，非产品 Bug） | **VERIFIED**（核心项） |

---

## 8. 已知问题与未验证事项

- **已记录的轻微体验/性能项**：
  1. `liquid-refract`（Tier 3）使用 SVG `feTurbulence + feDisplacementMap` 滤镜，在主题切换瞬间帧耗时高于 Tier 2 `liquid`（`25.2ms` avg / 14 掉帧 vs `18.84ms` / 5 掉帧）；默认仍推荐 `liquid` 档。
  2. 桌面 3 栏宽度下 `/coach` 副标题与横向快捷 chip 在右侧边缘出现截断/滚动提示。
  3. 本轮自动化脚本 `phase0_2_acceptance_audit.cjs` 临时删除步骤使用了 `.last()` 选择器，误删了隔离预览 DB 中第 2 条种子会话 `长对话性能验收 · 备赛周期复盘`（不影响源码与生产；`coach-long-thread-scroll-16msgs` 在删除前已完成采样）。
- **外部阻塞（`BLOCKED`）**：
  - 真实外部 LLM 流式回复生成（隔离测试后端禁用 `.env` 未配置 API Key）。
  - Garmin 线上 OAuth 与活动同步接口。
- **尚未验证（`NOT TESTED`）**：
  - iOS Safari / Android Chrome 真机帧率、GPU 玻璃渲染与系统软键盘联动。
  - 微信小程序 Skyline / WebView 实机渲染性能。
  - Capacitor 原生 App 打包与权限/存储适配。
  - Gilo 会话 UI 重命名端到端点击回归。

---

## 9. Phase 3 待开发页面清单

本轮严格停留在 Phase 0–2 验收节点，**未启动 Phase 3**。完整后续迁移清单见：[phase3-page-migration-checklist.md](file:///e:/我的项目/Gaitlogic-planner/docs/development/phase3-page-migration-checklist.md)；微信小程序与 Capacitor App 开发计划见：[app-miniprogram-roadmap.md](file:///e:/我的项目/Gaitlogic-planner/docs/development/app-miniprogram-roadmap.md)。

---

## 10. 本地运行命令及访问地址

- **当前已启动预览入口**：`http://127.0.0.1:5174`（后端代理 `http://127.0.0.1:18732`）
- **预览测试账号**：`v71_preview` / `PreviewPass!2026`
- **一键本地启动脚本**：`apps/web/scripts/start-local-preview.ps1`
- **常用工程命令**：
  - 类型检查：`npm --prefix apps/web run typecheck`
  - 单元测试：`npm --prefix apps/web run test`
  - 生产构建：`npm --prefix apps/web run build`
  - 对比与回归审计：`node apps/web/scripts/phase0_2_acceptance_audit.cjs`
  - VP9 录屏脚本：`node apps/web/scripts/record_motion_videos.cjs`
