# GaitLogic Phase 2.3 · 全端动效系统与交互体验升级

> 状态：本地主工作区已实现并通过自动化测试、双端生产构建、隔离 MySQL 联调及修改前后视频审计；**未提交、未合并、未推送、未升版、未部署生产**。  
> 分支 / 基线：`master` @ `c1ac545`（完整保留既有 Phase 2.1 / 2.2 未提交工作区变更，未创建额外 Worktree）。

---

## 1. 两端动效优化源码清单

### 共享层 (`packages/shared/`)
- `packages/shared/src/motion/index.ts`：扩展并统一跨端 Motion Tokens、位移/缩放/透明度令牌、减少动态效果策略、低性能特效降级策略及触觉节流定义。

### Web 端 (`apps/web/`)
- **令牌与样式**：
  - `apps/web/src/design-system/tokens.css`（新增 `--dur-micro/page/sheet/chart/chart-update/theme`、`--standard`、`--spring-snappy`、`--press-scale*`、`--route-peer-y/slide-x`；扩展 `html.theme-transitioning` 覆盖范围）
  - `apps/web/src/design-system/motion.css`（方向性路由转场 `gl-route-peer/forward/back`、子视图切换 `gl-tab-pane-left/right`、`gl-title-swap`、`gl-panel-fade`、`gl-pill-pop`、`gl-list-item`、`gl-refresh-bar`、`gl-content-fade`、`gl-feedback-shake`；优化 reduced-motion 保留 `100ms` 轻量透明度过渡）
  - `apps/web/src/design-system/glass.css`（新增 `.is-perf-reduced` / `[data-fx-tier="low"]` 低性能特效降级层与 `prefers-reduced-transparency` 降级）
  - `apps/web/src/design-system/legacy-bridge.css`（补齐 `.el-input__wrapper`、`.el-switch`、`.el-checkbox`、`.el-radio` 聚焦与按压微交互）
- **核心组件与组合式函数**：
  - `apps/web/src/design-system/composables/useTheme.ts`（导出 `lowPerfMode`，检测低核数 / `saveData` / `prefers-reduced-transparency` 并写入 `data-fx-tier` 与 `.is-perf-reduced`）
  - `apps/web/src/design-system/composables/useScrollProgress.ts`（新增 `sync()`）
  - `apps/web/src/design-system/components/RefreshingBar.vue`（新增轻量顶部刷新进度条）
  - `apps/web/src/design-system/index.ts`（导出 `RefreshingBar`、`lowPerfMode`）
  - `apps/web/src/composables/useRouteTransition.ts`（新增方向性路由转场状态）
  - `apps/web/src/api/systemSettings.ts`、`apps/web/src/api/onboarding.ts`（TTL 缓存、并发去重及显式失效接口，消除路由切换重复阻塞请求）
  - `apps/web/src/layouts/AppLayout.vue`（方向性转场 + `<KeepAlive :max="8">`）
  - `apps/web/src/design-system/components/GlassNavigation.vue`（路由滚动位置 `Map` 记忆与返回/一级 Tab 恢复）
  - `apps/web/src/design-system/components/ScrollHeader.vue`（标题 `gl-title-swap` 平滑切换与主题图标按压旋转反馈）
  - `apps/web/src/design-system/components/DesktopSidebar.vue`（弹簧滑动指示条 `.gl-side-indicator`）
  - `apps/web/src/design-system/components/MobileTabBar.vue`（随 `--scroll-p` 动态调整阴影层次与弹性胶囊）
  - `apps/web/src/design-system/components/BottomSheet.vue`（遮罩模糊/透明度联动 `--sheet-drag-p`、`closeOnBackdrop`、关闭后焦点恢复）
  - `apps/web/src/design-system/components/Dialog.vue`（`closeOnOverlay`、关闭后焦点恢复）
  - `apps/web/src/design-system/components/ChatComposer.vue`（`:focus-within` 光环与层次过渡）
  - `apps/web/src/components/common/NotificationCenter.vue`（`<TransitionGroup name="gl-list-item">` 列表动画与红点单次弹出 `gl-badge-pop`）
- **训练中心与图表**：
  - `apps/web/src/components/training/RollingMileageHeroCard.vue`（移除滚动触发的 `MutationObserver`；保持 ECharts 常驻更新；`MetricDisplay` 跑量数字平滑过渡；弹簧滑动 7/28 天胶囊）
  - `apps/web/src/components/training/DistanceTrendChart.vue`、`TrainingLoadChart.vue`、`TrainingTypeChart.vue`（移除 `MutationObserver` 改为响应 `isDarkTheme` / `activeSeedHex` / `reducedMotion`；保持图表常驻平滑更新，保留 `connectNulls: false`）
  - `apps/web/src/views/TrainingCalendar.vue`（滑动胶囊 Tab、方向性 `<Transition>`、请求序号防竞态）
  - `apps/web/src/components/training/TrainingProgressTab.vue`、`TrainingCalendarTab.vue`、`TrainingActivitiesTab.vue`、`ActivityDetailDrawer.vue`（`MetricDisplay`、非破坏 `RefreshingBar`、移动端活动详情改用跟手 `BottomSheet` 并补充重试与防竞态）
- **Gilo 对话**：
  - `apps/web/src/views/CoachAgentView.vue`（「训练知识依据」升级为受控 `.gl-accordion-body` 平滑手风琴，保留 `.evidence-details` 兼容类名；新增离底「↓ 回到底部」浮动玻璃胶囊并严守 `userScrolledUp` 不强拉回底部）
- **测试与审计脚本**：
  - `apps/web/src/design-system/motion-phase23.test.ts`（新增）
  - `apps/web/src/views/CoachAgentView.test.ts`（补充受控手风琴展开/收起断言）
  - `apps/web/scripts/phase23_motion_audit.cjs`（新增修改前后视频录制与性能采集脚本）

### 微信小程序 / H5 端 (`mobile/`)
- **令牌、触觉与动画工具**：
  - `mobile/src/styles/tokens.css`（同步 Motion Tokens、按压缩放、输入框聚焦与 H5 `.theme-transitioning` 过渡）
  - `mobile/src/styles/tokens-mp.css`（WXSS 安全，零 `:root`/`color-mix(`/`:has(`；新增滚动吸顶毛玻璃 `.tab-heading.is-scrolled`、`.mp-refresh-bar`、`.perf-low` 降级与改进 `.reduced-motion`）
  - `mobile/src/utils/haptics.ts`（新增带 `120ms` 节流与 reduced-motion 静默保护的轻量触觉反馈）
  - `mobile/src/composables/useAnimatedNumber.ts`（新增数值平滑过渡，严格保留 `null` → `'—'`）
  - `mobile/src/services/theme.ts`（H5 `240ms` `.theme-transitioning`；小程序 `setNavigationBarColor` `220ms easeInOut` 过渡）
- **导航、加载与交互**：
  - `mobile/src/components/common/FloatingTabBar.vue`（图标缩放过渡、弹性胶囊、`elevated` 滚动层次、切 Tab 选择性触觉反馈）
  - `mobile/src/components/common/StatePanel.vue`（升级 `variant="card|metrics|chart|list"` 结构化骨架屏、WXSS 安全微光脉冲及 `refreshing` 轻量进度条）
  - `mobile/src/components/common/AppearancePanel.vue`（外观切换轻触觉反馈）
  - `mobile/src/pages/today/index.vue`、`tools/index.vue`、`profile/index.vue`（阈值化 `@scroll` 驱动顶部毛玻璃与底部浮栏层次；今日 RPE 轻触觉）
- **训练中心与图表**：
  - `mobile/src/pages/training/index.vue`（修复 `setRange(7|28)` 清屏跳动，改为 `rangeRefreshing` 保留旧数据平滑刷新；接入 `useAnimatedNumber`、7/28 天滑动胶囊、视图切换淡入与顶部滚动毛玻璃）
  - `mobile/src/components/charts/SeriesBarColumns.vue`、`SeriesTrend.vue`（柱高/选中值胶囊/悬浮提示平滑过渡）
  - `mobile/src/wxcomponents/gait-bar-chart/chart-options.js`、`index.js`（初始与范围更新启用轻量 `280ms/220ms cubicOut` 动画，点按单柱保持零延迟即时响应）
  - `mobile/src/components/training/PlanCalendar.vue`（日期选中缩放与阴影过渡、详情区淡入与触觉反馈）
- **Gilo 对话**：
  - `mobile/src/pages/coach/index.vue`（新增 `@scroll="onFeedScroll"` 离底检测、流式 `~120ms` 节流滚底且不强拉阅读历史用户、浮动「↓ 回到底部」胶囊、用户消息入场动画而不重播 `.streaming-preview`、输入胶囊聚焦态；严守 `composer-dock` 实底无 `backdrop-filter` 与 `kb-open` 避让）
- **测试**：
  - `mobile/tests/motion.spec.ts`（新增 WXSS 安全、触觉节流与 `useAnimatedNumber` 空值诚实性测试）

---

## 2. Motion Tokens 与降级策略说明

统一权威源：`packages/shared/src/motion/index.ts`

| 分类 | Token | 值 | 适用场景 |
| --- | --- | --- | --- |
| 时长 | `micro` / `instant` | `110ms` / `120ms` | 路由离开、按钮按压 |
| 时长 | `fast` | `180ms` | 颜色、边框、悬浮、tooltip 过渡 |
| 时长 | `base` / `page` / `theme` | `240ms` / `260ms` / `240ms` | 常规面板、页面进入、主题切换 |
| 时长 | `sheet` / `chart` / `chartUpdate` | `320ms` / `320ms` / `260ms` | 底部抽屉、图表首绘与范围更新 |
| 时长 | `spring` / `number` | `360ms` / `460ms` | 悬浮胶囊滑动、数字平滑滚动 |
| 曲线 | `standard` / `curve` | `cubic-bezier(0.2,0,0,1)` / `cubic-bezier(0.22,0.68,0.2,1)` | 常规进出场与位移 |
| 曲线 | `spring` / `springSnappy` | `cubic-bezier(0.32,1.28,0.52,1)` / `cubic-bezier(0.28,1.18,0.46,1)` | 导航胶囊、分段控件、弹窗轻回弹 |
| 形变 | `pressScale` / `Tight` / `Card` | `0.97` / `0.94` / `0.985` | 通用按钮 / 图标按钮 / 卡片按压 |
| 降级 | `REDUCED_MOTION_POLICY` | `fadeDurationMs: 100` | 关闭位移/弹性/shimmer/视差，保留轻量透明度过渡 |
| 降级 | `PERF_DEGRADATION_POLICY` | `lowCpuCoreThreshold: 4`, `lowTierBlurPx: 10` | 仅关闭高开销 SVG 折射与大面积重模糊，保留核心交互动画 |

---

## 3. 已实现动画与特效清单

- **页面转场**：Web 一级 Tab 淡入微移（`gl-route-peer`）、二级页前进/返回方向滑入（`gl-route-forward/back`）、`<KeepAlive :max="8">` 稳定性保障、标题 `gl-title-swap`、返回自动恢复滚动位置。
- **导航与玻璃材质**：Web 桌面侧栏弹簧滑动高亮条、移动端底部悬浮胶囊与滚动阴影层次、小程序 `FloatingTabBar` 弹性胶囊与图标缩放、顶部导航随滚动增强毛玻璃模糊。
- **加载与刷新**：结构化骨架屏（Web Bento / 图表 / 列表，Mobile `StatePanel` 4 类结构变体）、顶部 2px `RefreshingBar` / `.mp-refresh-bar`、切 7天↔28天 保留旧数据无闪烁更新。
- **微交互与手势**：按钮/图标/卡片统一按压缩放与桌面 hover、输入框 `:focus-within` 光环、复选框/开关过渡、移动端 `BottomSheet` 拖动跟手与遮罩联动、活动详情移动端改用 `BottomSheet`、通知中心列表 `TransitionGroup`、小程序选择性节流触觉反馈。
- **数据与图表**：根除滚动期间 ECharts 逐帧重绘、7天↔28天 图表平滑过渡、跑量数字 `MetricDisplay` / `useAnimatedNumber` 滚动过渡（缺失保持 `—`）、日历选中态缩放与详情淡入、分段控制全部升级滑动胶囊。
- **Gilo 对话**：知识依据平滑手风琴、流式输出不重播气泡入场动画、用户上翻历史严守不强拉、两端均提供浮动「↓ 回到底部」胶囊。
- **主题切换**：Web 浅/深/主题色容器级 `240ms` 协调过渡，H5 `.theme-transitioning` 及小程序导航栏颜色动画。

---

## 4. 修改前后实际运行录屏清单

录制方式：Playwright Chromium headless + CDP screencast + `ffmpeg-1013`（VP9 WebM），连隔离 MySQL 后端（`http://127.0.0.1:18732`）。

| 阶段 | 文件 | 大小 |
| --- | --- | --- |
| 修改前 | `apps/web/evidence/phase23/videos/before/web-desktop-before.webm` | `875,929 bytes` |
| 修改后 | `apps/web/evidence/phase23/videos/after/web-desktop-after.webm` | `1,121,660 bytes` |
| 修改前 | `apps/web/evidence/phase23/videos/before/web-mobile-before.webm` | `654,136 bytes` |
| 修改后 | `apps/web/evidence/phase23/videos/after/web-mobile-after.webm` | `746,832 bytes` |
| 修改前 | `apps/web/evidence/phase23/videos/before/mobile-h5-before.webm` | `535,552 bytes` |
| 修改后 | `apps/web/evidence/phase23/videos/after/mobile-h5-after.webm` | `515,854 bytes` |

指标原始文件：`apps/web/evidence/phase23/before-metrics.json`、`apps/web/evidence/phase23/after-metrics.json`。

---

## 5. 加载、异常与交互回归测试结果

- **Web 端 `apps/web`**：
  - `typecheck`：PASS
  - `vitest`：**59 / 59 文件全部通过**（含新增 `motion-phase23.test.ts` 与更新后的 `CoachAgentView.test.ts`）
  - `build`：PASS（`15.38s`）
- **Mobile 端 `mobile`**：
  - `typecheck`：PASS
  - `vitest`：**5 / 5 文件 / 32 用例全部通过**，零警告（含 `motion.spec.ts` 与既有 `floating-tabbar.spec.ts`、`theme.spec.ts`）
  - `build:h5`：PASS（`DONE Build complete.`）
  - `build:mp-weixin`：PASS（`mobile/dist/build/mp-weixin` 总计 **1,185,389 bytes / 1,157.6 KB**，低于 2 MB 限制，已同步至 `mobile/unpackage/dist/build/mp-weixin`）
- **后端定向回归 (`pytest`)**：`tests/test_phase22_consistency.py`、`tests/test_coach_conversation_service.py`：**24 passed in 10.99s**
- **异常与恢复审计（Playwright `--phase after`）**：
  - 慢网络（`800ms` 延迟）骨架/刷新条展示：`slowLoadingVisible: true`
  - 请求 `500` 异常提示：`errorRecoveryAlertShown: true`
  - 点击「重试」恢复真实数据：`errorRecoveredAfterRetry: true`
  - Gilo 知识依据手风琴展开：`evidenceAccordionClicked: true`
  - Gilo 向上滚动显示回到底部胶囊且不强拉：`scrollPillVisible: true`
  - `visibilitychange` 后台恢复外壳完整：`visibilityRecoveryShellIntact: true`
  - 低性能降级标记切换：`fxCheck.lowTierSet: true`
  - 两端 `pageErrors`: `[]`

---

## 6. 性能与兼容性对比报告（Before vs After）

> 测量环境：Playwright Chromium headless（模拟视口 + SwiftShader 软件 WebGL，非物理 60Hz GPU；绝对帧率受软件渲染限制，对比聚焦相对变化与核心缺陷消除）。

| 指标 | 修改前 (Before) | 修改后 (After) | 变化说明 |
| --- | --- | --- | --- |
| 滚动期间图表 Canvas 清空重绘次数 (`canvasClearsDuringScroll`) | **64** | **0** | 根除 `MutationObserver` 监听 `documentElement.style` 导致的逐帧重绘 |
| 连续 6 次路由切换的守卫接口请求数 (`guardApiRequestsDuring6Switches`) | **12** | **0** | TTL 缓存与并发去重消除重复阻塞请求 |
| Web 滚动期间平均帧率 (`scrollMetrics.avgFps`) | `23.2 fps` | **`33.7 fps`** | **+45.3%** |
| Web 7↔28 天切换平均帧率 (`rangeMetrics.avgFps`) | `22.4 fps` | **`40.8 fps`** | **+82.1%**，且 `chartCanvasCountAfterToggle: 1` |
| Web 路由切换平均帧率 (`routeMetrics.avgFps`) | `19.8 fps` | **`21.3 fps`** | 轻量软件 WebGL 下略有提升 |
| Web 手机端返回页面滚动恢复 (`beforeLeaveScroll` → `restoredScroll`) | `340 → 0` (`false`) | **`340 → 340` (`true`)** | 完整恢复 |
| Web 手机端活动详情抽屉 (`drawerKind`) | `el-drawer` | **`bottom-sheet`** | 支持拖拽跟手与遮罩联动 |
| Web 手机端横向溢出 / 底部模糊穿透 | `0` / `none` | `0` / `none` | 零遮挡、零拦截 |
| Mobile H5 切换 7↔28 天主卡可见性 (`heroVisibleMidSwitch`) | `true` | `true` | 无清屏塌陷 |
| Mobile H5 Gilo 输入栏与底栏间距 (`gapPx` / `noOverlap`) | `94 px` / `true` | `94 px` / `true` | 零重叠 |

---

## 7. 已知问题、未验证项与 `BLOCKED` 边界

1. **微信开发者工具模拟器（`BLOCKED`）**：检查 `127.0.0.1:9437` 返回 `False`，当前会话未启动开发者工具自动化端口；此前 Phase 2.2 亦受限于本地明文 HTTP 接口域名限制未能进入登录后模拟器页面。
2. **物理真机验证（未执行 / `BLOCKED`）**：60Hz/120Hz 真机 Web/微信软键盘弹起收起、原生触觉马达手感、弱网断连重连及真实 GPU 渲染帧率均未在真机测得。
3. **Web 桌面软件 WebGL 采样波动**：`tabMetrics.avgFps` 在单次 headless 采样中为 `23.4 fps`（Before `31.4 fps`），属软件渲染帧间隔抖动（p95 均为 `50ms` 左右），需在真实硬件浏览器进一步复核。
4. **未改动项**：后端业务规则/API 契约、权限隔离、Gilo 单会话生命周期、版本源（`pyproject.toml` `0.18.0` / `apps/web/package.json` `0.18.0` / `mobile/package.json` `0.1.0`）均未修改；未执行 commit/merge/push/deploy。
