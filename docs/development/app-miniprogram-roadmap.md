# GaitLogic 全端客户端演进路线图：Capacitor APP 与原生微信小程序

> 编写日期：2026-12-28  
> 状态：架构预留阶段（本轮不提前开发 `apps/capacitor` 或 `apps/mp-weixin`，仅冻结共享层与适配边界）

---

## 1. 跨端共享架构分层

```text
packages/shared/          ← 平台无关 TypeScript 共享层（已建立）
  ├── theme/              ← V7.1 相对亮度动态主题引擎、5 预设、7 区间色、玻璃 Token
  ├── motion/             ← Motion Tokens、缓动曲线、手势回弹阈值、5 档断点
  ├── domain/             ← 配速换算、今日状态机、训练类型分布、记忆描述、格式化
  ├── protocol/gilo/      ← Gilo 结构化展示契约、术语高亮、UTF-8 分块 SSE 解析器
  └── adapters/           ← 最小平台适配接口（Storage / HttpTransport / FilePicker / Notification / DeviceCapability）

apps/web/                 ← PC + 手机响应式 Web 主工程（Vue 3 + TS + Vite 5）
apps/capacitor/ (后续)    ← 基于 apps/web dist 打包的 Android / iOS App
apps/mp-weixin/ (后续)    ← 原生 WXML / WXSS / TypeScript 微信小程序
```

---

## 2. Capacitor Android / iOS APP 开发计划

### 技术方案
- 直接复用 `apps/web` 的生产构建产物（`dist/`），通过 Capacitor 壳层封装为原生 Android / iOS 应用。
- 平台差异全部经 `packages/shared/src/adapters/` 注入原生插件实现：
  - **StorageAdapter**：`@capacitor/preferences`（或安全存储插件存放 JWT Token）。
  - **DeviceCapabilityAdapter**：`@capacitor/status-bar`、安全区 CSS `env(safe-area-inset-*)`、触觉反馈 `@capacitor/haptics`（用于 Tab 切换、RPE 评分、提案确认）。
  - **NotificationAdapter**：本地训练提醒 & 远端推送（`@capacitor/local-notifications` / `push-notifications`）。
  - **FilePickerAdapter**：原生文件选择与分享导入 XLSX/CSV。
  - **按需 Kotlin / Swift 原生扩展**：HealthKit（iOS）/ Health Connect（Android）读写、后台 GPS 预留、系统级深链 OAuth 回调。

### 关键前置验证项（正式开发前必测）
1. **iOS WKWebView 液态玻璃验证**：实机测试 `backdrop-filter: blur(26px) saturate(185%)`、`-webkit-backdrop-filter`、底部 3 层 `mask-image` 渐进模糊与 SVG `<filter id="gl-liquid-refract">` 在 WKWebView 上的渲染正确性与滚动帧率（60fps/120fps ProMotion）。
2. **Android WebView 兼容性与功耗**：在中低端机型（如 Snapdragon 7 系）实测 `backdrop-filter` 掉帧情况；若 `liquid-refract`（Tier 3）出现 GPU 掉帧，默认降为 `liquid`（Tier 2）或 `frosted`（Tier 1），绝不直接禁用全部动画。
3. **软键盘与安全区**：验证 `Gilo` 对话页在 iOS 键盘弹出/收起与 Android 全面屏手势条下的输入框避让和滚动锁定。
4. **认证与 Cookie/CORS**：配置 Capacitor 原生 Scheme / HTTPS 域白名单与 FastAPI CORS 对齐。

---

## 3. 原生微信小程序开发计划（WXML / WXSS / TypeScript）

### 技术决策：放弃 uni-app 渲染统一，改用原生小程序 + 共享 TS 核心
- **原因**（见 `frontend-architecture-audit-v71.md`）：uni-app H5/MP alpha 对 CSS 级联、SVG、输入控件及滚动容器带来严重阻力，无法兼得 Web 端商业级玻璃质感与小程序包体/性能最优解。
- **直接复用 `@gaitlogic/shared`**：通过构建复制或 TypeScript path 映射，直接复用主题 Token 计算、配速纯函数、Gilo `coachPresentation` 协议、`runnerMemory` 与 `SseProbe`（对接 `wx.request({ enableChunked: true })` + `onChunkReceived`）。
- **UI 层独立实现**：使用原生 WXML / WXSS / TypeScript 组件库复刻 V7.1 信息层级与配色节奏，不强求直接复用 Vue 组件。

### WebView vs Skyline 渲染引擎验证清单
在正式铺开全部页面前，必须搭建一个仅含 **今日卡 + 悬浮底栏 + Gilo 对话列表** 的最小真机实验包，同时在 **iOS 微信** 与 **Android 微信** 对比：

| 验证项 | WebView 模式 | Skyline 模式 |
| --- | --- | --- |
| `backdrop-filter` 毛玻璃实时模糊 | 仅部分新版本系统稳定，需测滚动帧率 | 支持更好但对部分 CSS 属性（如 `mask-image` 多层叠加、复杂阴影）有限制 |
| 渐进式模糊与环境光球 | 需测 GPU 合成开销 | 需核实 `filter: blur()` 节点性能 |
| 手势驱动 BottomSheet（下拉跟手回弹） | 易与页面 `scroll-view` 冲突 | `worklet` + 手势系统丝滑度优势明显 |
| 流式分块响应 `enableChunked` | 稳定（需验证真机 UTF-8 分包） | 与渲染引擎无关，共用 `SseProbe` |
| 图表组件（ECharts Canvas 2D） | 成熟稳定 | 需验证 Canvas 2D 层级与触摸事件 |

### 小程序前置阻塞项（需维护者确认后解锁）
1. 合法备案的 HTTPS 业务域名与 `request` / `uploadFile` / `downloadFile` 白名单。
2. 微信 `wx.login` `code` 与 GaitLogic 账号绑定的后端认证契约（若暂未立项则沿用手机号/账号密码登录）。
3. 主包 2 MB / 分包策略：核心 5 Tab 放主包，次级工具/导入/同步/复盘放 `pages/workspace` 分包。
