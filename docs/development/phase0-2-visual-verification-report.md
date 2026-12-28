# GaitLogic 全端架构升级 Phase 0–2 视觉与动效验收报告

> 验收日期：2026-12-28
> 分支：`feat/web-v71-client`（基于 `e1b4abc`）
> 本地预览入口：`http://127.0.0.1:5174`（后端代理至隔离 MySQL 8 + FastAPI `http://127.0.0.1:18732`，测试账号 `v71_preview` / `PreviewPass!2026`）
> 一键本地启动脚本：`apps/web/scripts/start-local-preview.ps1`

## 1. 自动化测试与构建结果（最终代码）

| 检查项 | 命令 | 结果 | 说明 |
| --- | --- | --- | --- |
| TypeScript 类型检查 | `npm --prefix apps/web run typecheck` | **PASS (EXIT 0)** | 含 `@gaitlogic/shared` 与设计系统组件 |
| 单元与组件测试 | `npm --prefix apps/web run test` | **PASS (53/53 套件，264/264 用例)** | 含新增设计系统与共享层测试；既有 Gilo/登录/同步/状态测试零删改零跳过 |
| 生产构建 | `npm --prefix apps/web run build` | **PASS (EXIT 0)** | 2,562 modules transformed，耗时 `14.32s` |
| Playwright 真实浏览器验收 | `node apps/web/scripts/visual_motion_verify.cjs` | **PASS (EXIT 0)** | Chrome headless（`--no-sandbox --enable-webgl`），真实隔离 MySQL 8 + FastAPI 联调 |

注：构建存在既有的 `chunk > 500 kB`（ECharts / Element Plus vendor bundle）与 `@vueuse/core` `/* #__PURE__ */` Rollup 警告，未引入新报错。

## 2. 9 宽度响应式与无溢出矩阵（`/today`）

| 视口宽度 (px) | `docOverflow` | `stageOverflow` | 结果 |
| ---: | ---: | ---: | --- |
| 320 | 0 | 0 | PASS |
| 390 | 0 | 0 | PASS |
| 430 | 0 | 0 | PASS |
| 768 | 0 | 0 | PASS |
| 1024 | 0 | 0 | PASS |
| 1280 | 0 | 0 | PASS |
| 1440 | 0 | 0 | PASS |
| 1920 | 0 | 0 | PASS |
| 2560 | 0 | 0 | PASS |

额外交互与状态保持验证：
- 视口从 `1440×900` 切换至 `390×844` 时，Gilo 输入框未发送草稿完整保留（`draftPreservedAcrossResize: true`）。
- 桌面端侧栏折叠宽度正确切换至 `74px`（`sidebarCollapsedWidth: "74px"`）。

## 3. 玻璃材质层级与滚动联动实测

本工程明确区分 3 个玻璃层级，不将普通半透明卡片宣称为完整 Liquid Glass：
1. `frosted`（基础毛玻璃）：`backdrop-filter` 实时模糊 + 半透明底色 + 边缘高光。
2. `liquid`（液态玻璃）：多层镜面高光 + 动态饱和度 + 指针交互光晕 + 内外阴影。
3. `liquid-refract`（光学折射）：在 `liquid` 基础上叠加 SVG 微量位移折射边缘滤镜（非 WebGL 全屏折射）。

真实浏览器计算样式（`getComputedStyle`）实测结果：

| 元素 / 场景 | 实测值 | 状态 |
| --- | --- | --- |
| 桌面端滚动前 `--scroll-p` | `0.000` | PASS |
| 桌面端滚动后 `--scroll-p` | `0.938` | PASS |
| 桌面端 `ScrollHeader` `backdropFilter` | `blur(20.636px) saturate(1.6566)` | PASS |
| 桌面端环境光 `.gl-ambient` | `display: block`, `opacity: 1` | PASS |
| `Ctrl+K` 指令面板 `.gl-dialog-panel` | `blur(26px) saturate(1.85)` | PASS |
| Gilo 液态玻璃输入框 `.gl-composer-glass` | `blur(26px) saturate(1.85)` | PASS |
| 移动端 `BottomSheet` `.gl-sheet-box` | `blur(26px) saturate(1.85)` | PASS |
| 移动端 `/today` `MobileTabBar` & 三层渐进模糊 | `blur(26px) saturate(1.85)`, `ambientDisplay: block`, `bottomBlurDisplay: block` | PASS |
| 移动端 `/coach` `MobileTabBar` & 底部遮挡控制 | `blur(26px) saturate(1.85)`, `bottomBlurDisplay: hidden`, `composerBottom: 735 <= dockTop: 772` | PASS |

## 4. 真实 `requestAnimationFrame` 帧耗时记录

测试环境：Windows 桌面本机 Chrome headless（`--no-sandbox --enable-webgl`），统计口径为 `droppedFrames = frameMs > 20ms` 的帧数。

| 场景 | 采样帧数 | avgFrameMs | p95FrameMs | maxFrameMs | droppedFrames |
| --- | ---: | ---: | ---: | ---: | ---: |
| `desktop-scroll` | 27 | `16.66` | `16.7` | `16.8` | `0` |
| `theme-switch-dark-teal`（优化前） | 13 | `79.48` | `166.7` | `166.7` | `11` |
| `theme-switch-dark-teal`（优化后） | 38 | `18.84` | `33.3` | `33.4` | `5` |
| `mobile-tab-switch` | 42 | `17.44` | `16.8` | `49.9` | `1` |

优化说明：将 `apps/web/src/design-system/tokens.css` 中的通配选择器 `html.theme-transitioning *` 改为仅作用于顶层外壳与核心卡片容器（`body`、`.gl-theme-root`、`.gl-sidebar`、`.gl-scroll-header`、`.gl-training-card`、`.gl-coach-main`、`.gl-coach-rail`、`.gl-mobile-dock` 等），主题切换平均帧耗时由 `79.48ms` 降至 `18.84ms`（约 4.2× 提速）。

## 5. 网络与控制台错误检查

- `httpErrors`: `[]`（**0 条** 4xx/5xx 异常）。
- `consoleErrors`: 仅 1 条登录前未携带 token 访问 `/api/auth/me` 的预期 `401 (Unauthorized)`（登录后页面交互零异常）。
- `/coach` 桌面端审计：`messageCount: 2`, `evidenceCount: 1`, `errorToasts: []`, `headerTopNotClipped: true`（`headerTop: 81 >= scrollHeaderBottom: 64`）。

## 6. 视觉验证闭环中发现并修复的问题

1. **隔离后端 Gilo 种子校验 HTTP 500**：`apps/web/scripts/start_isolated_backend.py` 的 `evidence_refs_json` 含未允许字段 `applicability_notes` 且缺少 `AgentKnowledgeReference` 必填项（`source_id`、`source_title`、`knowledge_version`、`evidence_level`、`limitations`）。修复后会话正常返回 HTTP 200，无错误 toast，且可展开 `训练知识依据（1）`。
2. **Gilo 移动端输入框被 `MobileTabBar` 与底部渐进模糊遮挡**：`GlassNavigation.vue` 修复 `.gl-shell.is-desktop .gl-stage-inner--immersive` 特异性覆盖；`MobileTabBar.vue` 增加 `:hide-bottom-blur="immersive"`；`CoachAgentView.vue` 将移动端工作区高度修正为减去顶栏与安全区，并将 `.gl-composer-dock` 抬升至 `MobileTabBar` 上方且增加底部柔和渐变 scrim。
3. **Gilo 桌面端消息流与标题栏留白**：增加 `.gl-coach-head` `min-height: 68px` 与 `.gl-msg-stream` `padding-bottom: 200px`，`.gl-empty-wrap` 预留足够底部安全空间避免欢迎页文案与输入框重叠。
4. **深色模式 `TrainingTypeBadge` 配色与窄屏配速间距**：在 `TrainingTypeBadge.vue` 添加非 scoped `html.theme-dark .gl-type-badge` 规则，使其融合深色背景；在 `TodayView.vue` 为 `.gl-stats-3 > div` 增加右侧内边距与窄屏字号阶梯。
5. **主题切换掉帧优化**：以定向容器选择器替换 `html.theme-transitioning *` 全局通配过渡。

## 7. Antigravity 浏览器子代理实测复核

通过 `browser` 子代理（`http://127.0.0.1:5174`）完成桌面（`1440×900`）与移动（`390×844`）端到端实测：
- **通过**：`/login` 登录、`/today` 三栏 Bento 与真实数据、滚动顶栏毛玻璃、深色 + 科技青主题与 `TrainingTypeBadge` 融合、`Ctrl+K` 指令面板、`/coach` 零错误 toast、标题未裁剪、2 条历史消息及 `训练知识依据（1）` 展开、上下文侧栏开关、移动端 `/coach` 输入框位于 `MobileTabBar` 上方无遮挡、移动端 `/today` 浅深色环境光与底部渐进模糊、`BottomSheet` 主题面板。
- **记录的轻微体验项（待 Phase 3 按需打磨）**：
  - 桌面 3 栏宽度下 `/coach` 副标题与横向快捷提问第 3 个 chip 在边缘截断/滚动显示（符合横向滚动芯片设计）。
  - 展开 `训练知识依据（1）` 后消息底部 `复制` 按钮接近输入框渐变区，继续下滚即可完全露出。
  - 在打开 `BottomSheet` 期间跨桌面/移动端断点缩放窗口时，需留意过渡动画完成时机（正常在移动端点击关闭无问题）。

## 8. 截图证据索引（`apps/web/evidence/`）

- 数据汇总：`report.json`
- 登录页：`login-light-1440.png`
- 今日工作台（桌面）：`today-light-1440.png`、`today-dark-teal-1440.png`、`cmd-palette-1440.png`、`theme-panel-1440.png`
- 今日工作台（多宽度）：`today-light-320.png`、`today-light-390.png`、`today-light-430.png`、`today-light-768.png`、`today-light-1024.png`、`today-light-1280.png`、`today-light-1920.png`、`today-light-2560.png`、`today-dark-390.png`、`sheet-light-390.png`
- Gilo 教练：`coach-light-1440.png`、`coach-dark-1440.png`、`coach-light-390.png`、`coach-dark-390.png`

## 9. 已验证与未验证边界

- **已验证**：本机桌面 Chrome（Playwright + Antigravity 浏览器子代理）上的真实 FastAPI + 临时 MySQL 8 联调、浅/深色/科技青主题、`backdrop-filter` 实测、9 宽度零溢出、类型检查、53/53 单测与组件测试、生产构建。
- **未验证（不作已完成宣称）**：iOS Safari / Android Chrome 真机帧率与软键盘联动、微信小程序 Skyline/WebView 实机渲染、Capacitor 原生壳构建、外部真实 LLM 流式输出与 Garmin 线上同步接口。
