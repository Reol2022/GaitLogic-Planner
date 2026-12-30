# GaitLogic 统一前端（mobile）

基于 `uni-app` + `Vue 3` + `TypeScript` 的 GaitLogic 全端统一前端工程，同时覆盖：

- PC 网页端（`>= 1024px` 可折叠侧栏 + 毛玻璃顶栏工作台）
- 手机浏览器端（`< 1024px` 自适应布局 + 液态玻璃悬浮底栏）
- 微信小程序端（原生 TabBar + 胶囊避让 + 实色材质降级）

原 uni-app x 源码保留在 `../legacy/mobile`，原管理端保留在 `../legacy/web`。

## 安装与构建

在 `mobile` 目录执行：

```powershell
npm ci
npm run typecheck
npm run test
npm run dev:h5
npm run build:h5
npm run build:mp-weixin
```

- H5 产物：`dist/build/h5`
- 微信小程序产物：`dist/build/mp-weixin`（同步至 `unpackage/dist/build/mp-weixin` 供微信开发者工具导入）

## 隔离本地回归与视觉验收

```powershell
..\.venv\Scripts\python.exe -B scripts/test_server.py .. 'D:\MySQL Server 8.0\bin\mysqld.exe' --features
```

另一终端（同样位于 `mobile`）：

```powershell
node scripts/probe.cjs
node scripts/files.cjs
node scripts/conversation.cjs
node scripts/regression.cjs --features
New-Item -ItemType File dist/.stop
```
