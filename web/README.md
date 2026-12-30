# GaitLogic 统一前端

这是并行开发中的私有前端。原 Web 和移动端保存在 legacy 下。默认 npm run dev 运行新版，npm run build 合并新版 H5 和独立管理页到 web-dist。首次构建管理端需在 legacy/web 执行 npm ci。工程版本 0.1.0 仅用于本地识别。迁移范围、证据和上线限制见[开发报告](../docs/development/unified-v71.md)。

## 构建与运行

在 web 目录执行。已验证环境为 Windows、Node 24.18.0、npm、Vue 3.4.21、TypeScript 5.9.3、Vite 5.2.8 和锁定的 DCloud CLI 5.41 alpha。请保留锁文件中配套的 DCloud 包版本。

```powershell
npm ci
npm run typecheck
npm run test
npm run build:h5
npm run build:mp-weixin
```

- H5 产物位于 dist/build/h5。用 HTTPS 静态站点从根路径提供服务，保留 /api 到受信后端的反向代理，SSE 路由关闭代理缓冲。默认访问同源 /api，路由使用 /#/pages/today/index。开发可运行 npm run dev:h5，在登录页连接设置中配置可信 HTTPS API，跨域需由现有服务允许。
- 小程序产物位于 dist/build/mp-weixin。请在隔离的本地副本中配置已获授权的开发 AppID 后导入微信开发者工具。交付包只包含 touristappid 占位。需要按平台要求配置 request、uploadFile 和 downloadFile 的 HTTPS 合法域名。保持域名与证书校验开启。
- 可在构建前通过环境变量 VITE_API_BASE 指定完整 HTTPS 地址，结尾必须是 /api。不要把账号、令牌、模型密钥或生产配置写进包。登录页手工保存的地址优先于构建参数。切换地址会注销当前会话。JWT 存在 uni storage 中，未提供硬件加密存储。请仅在可信设备和域名使用。
- 两端共用账号密码登录。没有代码交换接口时不能将微信临时身份视为 GaitLogic 登录态。外部模型、设备和写入能力遵循目标服务已有开关和授权。

## 分层与调试

- src/pages.json 声明主包、工作区分包和五个 Tab。src/pages 负责交互与组装。src/components 包括导航、通用表单、状态面板、训练日历、提案影响和图表。src/styles/tokens.css、layout.css、v71.css 统一主题、排版与断点。
- src/types、domain、services 负责 API 契约、数据变换、会话、页面请求、文件和对话。src/adapters 集中处理 uni 网络、存储、H5 原生控件与微信文件能力。微信图表沿用项目已有 wxcomponents 和其许可文件。不要将敏感业务模块作为通用组件发布。
- Web 侧栏从 1024px 启用。更窄时主入口使用 Tab，二级页使用返回导航。内容在 768、1280、1440、1920px 等宽度调整布局，保留同一份响应式状态。日历、工具和今日内容按宽度重排。视口缩放不重新挂载业务页。宽桌面支持 Ctrl+K 搜索和三栏 Gilo。我的与设置可切换浅色、深色、跟随系统、强调色和减少动态效果。首页选分与教练问题均只预填，保存或发送由用户操作。

## 独立的真实 API 回归

以下命令适用于本仓库 Windows 环境。需要仓库已有 Python 虚拟环境、MySQL 8 二进制、Chrome 和可用本机端口。测试工具只用于本地临时库，勿指向共享数据库或生产服务。先完成 H5 构建。使用没有生产环境变量的独立终端。

```powershell
..\.venv\Scripts\python.exe -B scripts/test_server.py .. 'D:\MySQL Server 8.0\bin\mysqld.exe' --features
```

等待输出 Isolated FastAPI。另一个终端同样位于 web。

```powershell
node scripts/probe.cjs
node scripts/files.cjs
node scripts/conversation.cjs
node scripts/regression.cjs --features
New-Item -ItemType File dist/.stop
```

测试进程在本机 33971 创建独立临时 MySQL 实例，18731 提供 HTTPS 静态资源及原项目 API。仅自动化浏览器上下文接受临时自签证书。--features 只在这个测试进程设置功能开关。测试创建临时账号、执行写入和确认、输出 evidence。省略两处 --features 可测试默认开关。脚本最长运行 90 分钟。停止后核对进程退出。测试资料、依赖、构建产物和截图均不进 Git。

微信开发者工具本地开启自动化后，在登录页执行 node scripts/wechat.cjs 端口号。该脚本检查加载、接口能力和配速计算，不负责发布，也不能代替设备和联网验收。
