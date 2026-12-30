# GaitLogic 统一前端开发与验证记录

2026-12-25 · feat/unified-v71 · 基线 e1b4abc · 未发布

## 本地源码替换

按用户指示，统一项目已经接管 web/src。mobile 通过 npm 调用同一套源码，原 web 和 mobile 已整体迁移至 legacy，连同原未提交内容保留。独立管理端沿用 legacy/web。旧生产环境未操作。下文为替换前的审计与回归记录。需要在本机回看旧版时，在 legacy/web 运行 npm run dev，旧小程序打开 legacy/mobile。

## 结论与交付边界

在 [web](../../web/README.md) 建立了独立的 Vue 3、TypeScript、uni-app 工程，锁文件可重建 H5 和 MP-WEIXIN。两个目标能运行。真实 H5 链路、模拟器基础交互与微信真机验收分开记录。当前可供开发联调和人工评审，**不满足生产替换条件**。保留独立 Web、小程序和管理员入口，继续共享请求、契约、领域逻辑、主题与组件。遇到微信网络能力差异时，保留原端完整流程，禁止改写服务端方法或在前端模拟成功。

依据 AGENTS.md、单工作区政策与已有工程进行审计、隔离、构建验证和收尾。未找到独立的 Reol Model 工作流文本。已加载用户补充的两份正式文件，并在禁用外部网络的独立 Chrome 上下文中渲染、切页并检查。对照了桌面与移动端的导航、主题、训练工作台、工具箱、个人页和对话工作区。只参考设计和交互，没有引入原型脚本、评审工具、样例账户、模拟提案、模拟设备操作或模拟训练结果。

## V7.1 定稿对照

- 桌面参考《GaitLogic · Web V7.1 — 桌面网页端原型定稿版.html》。
- 移动参考《GaitLogic · Mobile V7.1 (设计收尾与一致性定稿版).html》。未采用同目录名称相近的交互修正版。
- 设计文件保留在原位置，不写入工程、交付包或公开仓库。未另建 HTML 原型。

| 区域 | 正式工程落地 | 边界与差异 |
|---|---|---|
| 导航与外观 | 暖橙默认主题、轻灰背景、白色折叠侧栏、五个主入口、底部待办、桌面快捷搜索、手机悬浮底栏。个人中心与设置共用本机外观面板。 | 微信保留原生 Tab，以及安全区和胶囊避让。搜索范围为页面及近 28 天最近 20 条活动，支持 Ctrl+K 和 Escape。提问入口独立。 |
| 今日 | 桌面 1280px 起按周摘要、当日训练、Gilo 三列排布，次行展示恢复、反馈与未来训练。窄屏以当日记录为首。自然周对照计划里程，可展开日跑量。实心柱为已发生日期的实际记录，斜纹柱为未来计划。 | 真实日期取自服务端。已记录不等于已完成。数据缺失不推算恢复结论。预置问题只填入 Gilo 草稿，RPE 只预填日志，仍须用户核对提交。布局设置提供活动优先，未复制自由编排、联合分析或虚构的 Gilo 结论。 |
| 训练中心 | 进度、日历、活动按定稿排序。滚动跑量、近期训练次数、平均 RPE、覆盖率和每周复盘入口。保留训练类型、负荷、趋势与设备原生负荷切换。 | 用服务端实际提供的记录与质量字段，未仿造原型 sRPE 负荷比。每日课表与日志提供结构化计划入口，复杂课程模板仍沿用原 Web。 |
| Gilo | 宽桌面分会话、对话、训练上下文三栏。上下文来自今日计划、活动、近七日汇总和最近 HRV。窄屏可从会话抽屉、今日、训练和我的进入。 | 不将页面上下文自动写入模型记忆。加载失败可重试。实际回答由服务端提供。 |
| 工具箱及我的 | 先展示 VDOT、配速和 AI 制定计划，再分组显示计划与文件、快捷入口及设备。个人页区分活动周期、设备、教练和外观。 | 按真实指标显示周期与近 28 天数据。没有可用成绩时不填入原型 VDOT、比赛目标或倒计时。五种强调色用于主要控件，语义色、部分图标和跑道装饰保留原有配色。 |

## 基线与风险审查

- 主仓库在 E 盘，原 master 上带有 32 个已跟踪文件的未暂存修改、51 个未跟踪条目，暂存区为空。原位新建分支，没有 stash、切换已有文件版本或提交。原 AGENTS、RAG、后端、Web 对话开发内容保留。未建立额外 Git 工作树。使用宿主可写目录暂存新增工程、测试副本与模拟器配置，经文件校验同步到主仓库。最终编译和回归脚本从主仓库执行。
- 既有 Web 用 Vue Router、Element Plus、Axios、ECharts 和独立管理部署，普通账号与管理态分开。既有 mobile 用 uni-app x、UTS/UVue、Vapor 与微信图表组件，31 个页面。两者依赖、路由、状态存储和视图生命周期不同。新工程迁入可复用页面与服务，重新提供 Vue SFC、浏览器原生控件和平台适配。旧版项目仍可独立工作。
- 既有测试在开发前及开发后都运行过。web 的 typecheck、test 共 51 套 253 项通过，已有组件注册与路由警告。mobile 的 verify 通过，含类型与 81 项逻辑测试，test:components 10 套 53 项通过。旧版未重新发布或覆写构建目录。旧测试仅证明原端的现有覆盖。
- 统一工程 npm ci、vue-tsc、Vitest 2 套 23 项及两个正式目标构建通过。公共类型检查覆盖 Vue 与 TypeScript；平台条件编译分别由两次 uni build 验证。微信原生 JS 和设备运行时仍需单独验收。锁定的 DCloud 包是 alpha 版，升级需成组验证。
- 仅前端与测试、文档发生改动。未修改服务端 API、现有数据库或训练规则。测试库按现有模型临时创建，测试进程禁用项目 .env 读取，没有调用真实生产账号或设备。文件、人工确认和授权仍由服务端裁决。私有工程未发布。只有通用样式、基础组件和非业务适配未来可另行审查开源。

## 信息架构与平台契约

| 模块 | 实现与核对重点 |
|---|---|
| 今日与训练 | 手机突出训练动作、执行和本周数据。桌面改为弹性网格，日历与月度摘要、当日详情并排。训练详情以 record_ref 读取。图表可单独滚动，微信原生组件不可用时使用共享视图。 |
| 账号 | 现有注册、密码登录、/auth/me 恢复、受限站内返回地址。令牌按构建环境存入 uni storage，服务地址变更退出。页面隐藏或身份世代变化后丢弃过期响应。管理员继续用既有独立会话。 |
| Gilo | 桌面会话侧栏和主对话，手机抽屉与独立会话管理。支持搜索、上下文、历史、追问、删除确认、进度、预览、终态与恢复核对。H5 fetch，微信 RequestTask.onChunkReceived，按字节处理 UTF-8 和 SSE 分帧。发送前判定流能力，不支持时调用原消息接口并轮询。中断后不自动重新发起生成。取消生成调用服务端，停止等待只中止本页请求。 |
| 课表写入 | Gilo 复盘开关与课表授权、提案、内容摘要校验、人工确认和回读。MCP 权限与提案独立，批准后仍由授权客户端执行。组合或课程库提案保留旧 Web 完整预览。 |
| 周期与复盘 | 周期、训练块、课表、日志、启用预览、恢复、历史状态、周事实和报告。AI 作业、周复盘图和调整提案遵循真实服务返回。 |
| 文件 | H5 chooseFile、微信 chooseMessageFile，uni.uploadFile 发送带幂等键的 multipart。校验后缀与 2 MB 上限，服务端复验。支持 XLSX、CSV、JSON、TXT、MD。明确区分上传、校验、确认应用。改编号清空已审阅状态。H5 系统下载与微信文档预览按平台分流。 |
| 设备与设置 | Garmin 连接、验证、智能同步、任务状态与重试遵守服务端灰度。设置包括主题、档案、教练偏好和记忆。权限不足、未开放、网络错误与空数据分开呈现。 |
| 平台 | H5 使用 hash 及侧栏或底部导航，原 HTML5 链接尚未全部兼容。微信使用页面栈、原生导航和胶囊避让。底部安全区和输入框键盘留白随事件更新，真实键盘仍待测。 |

## 路由迁移清单

根据 mobile/migration-map.json 和实际注册路径核对。表内“已接入”仅表示已有页面与对接逻辑。“部分”表示功能范围或行为对齐仍待完成。旧链接映射描述目的地，不代表部署层已重定向。

| 原 Web 路径 | 新页面或保留入口 | 迁移范围 |
|---|---|---|
| `/login` | `pages/auth/login` | 已接入 |
| `/register` | `pages/auth/register` | 已接入 |
| `/` | `pages/today/index` | 旧站重定向，按新入口访问 |
| `/welcome` | `pages/workspace/onboarding` | 已接入 |
| `/dashboard` | `pages/analytics/index` | 部分 |
| `/training-readiness` | `pages/workspace/recovery` | 部分 |
| `/runner-state` | `pages/workspace/status` | 部分 |
| `/runner-memory` | `pages/profile/runner-memory` | 部分 |
| `/coach` | `pages/coach/index` | 部分，另有会话管理与课表授权 |
| `/today` | `pages/today/index` | 已接入 |
| `/training-calendar` | `pages/training/index` | 部分，训练页的日历标签 |
| `/todos` | `pages/workspace/tasks` | 部分 |
| `/training-plan` | `pages/workspace/resources` | 部分，按周期进入训练块与课表 |
| `/data-management` | `pages/workspace/imports` | 部分，导出另见 workspace/exports |
| `/weekly-review` | `pages/workspace/weekly` | 部分 |
| `/adaptive-weekly-review` | `pages/workspace/weekly` | 部分 |
| `/ai-plan` | `pages/workspace/ai-plan` | 部分 |
| `/ai-coach-preference` | `pages/workspace/preferences` | 已接入 |
| `/cycles` | `pages/workspace/resources?kind=cycles` | 部分 |
| `/blocks` | `pages/workspace/resources?kind=blocks` | 部分 |
| `/workouts` | `pages/workspace/resources?kind=workouts` | 部分 |
| `/workouts/:id/log` | `pages/workspace/log?workout_id=…` | 部分 |
| `/pace-calculator` | `pages/workspace/pace` | 部分，另有 VDOT 档案 |
| `/pace-rules` | `pages/workspace/resources?kind=pace-rules` | 部分 |
| `/excel-import` | `pages/workspace/imports` | 旧站重定向，按新入口访问 |
| `/my-training-plan` | `pages/workspace/resources` | 旧站重定向，按新入口访问 |
| `/plan-import` | `pages/workspace/imports` | 旧站重定向，按新入口访问 |
| `/plan-imports` | `pages/workspace/imports` | 部分 |
| `/workout-import` | `pages/workspace/imports` | 部分 |
| `/garmin-sync` | `pages/workspace/sync` | 旧站重定向，按新入口访问 |
| `/data-sync` | `pages/workspace/sync` | 部分 |
| `/data-sync/garmin` | `pages/workspace/sync` | 部分 |
| `/feedback` | `pages/workspace/feedback` | 已接入 |
| `/my` | `pages/profile/index` | 部分，含设置与 MCP 提案 |
| `/admin` | `—` | 保留原管理员 Web |
| `/admin/ai-settings` | `—` | 保留原管理员 Web |
| `/admin/users` | `—` | 保留原管理员 Web |
| `/admin/system-settings` | `—` | 保留原管理员 Web |
| `/admin/rule-governance` | `—` | 保留原管理员 Web |
| `/404` | `—` | 使用平台路由，旧错误页待对齐 |
| `/:pathMatch(.*)*` | `—` | 使用平台路由，旧错误页待对齐 |

### 32 个注册页面与截图索引

截图是本机临时库的合成测试账号。文件在交付包或本地 web/evidence 下，未纳入版本库。表中为 390px 样本，同名 1440px 可对照。入口检查不代表所有子操作已执行。

| 页面 | 页面标识 | 对应截图 |
|---|---|---|
| 今日训练 | `pages/today/index` | `today-390.png` |
| 训练 | `pages/training/index` | `training-390.png` |
| Gilo · 洛教练 | `pages/coach/index` | `coach-390.png` |
| 分析 | `pages/analytics/index` | `analytics-index-390.png` |
| 我的 | `pages/profile/index` | `profile-index-390.png` |
| 登录 GaitLogic | `pages/auth/login` | `login-390.png` |
| 训练详情 | `pages/training/detail` | `detail-390.png` |
| 设置 | `pages/profile/settings` | `profile-settings-390.png` |
| 洛教练记忆 | `pages/profile/runner-memory` | `profile-runner-memory-390.png` |
| AI 课表权限与提案 | `pages/profile/mcp-plan-write` | `profile-mcp-plan-write-390.png` |
| 训练工具箱 | `pages/tools/index` | `tools-390.png` |
| 注册账号 | `pages/auth/register` | `auth-register-390.png` |
| 训练计划管理 | `pages/workspace/resources` | `workspace-resources-390.png` |
| 训练日志 | `pages/workspace/log` | `workspace-log-390.png` |
| 配速换算 | `pages/workspace/pace` | `workspace-pace-390.png` |
| 恢复记录 | `pages/workspace/recovery` | `workspace-recovery-390.png` |
| 意见反馈 | `pages/workspace/feedback` | `workspace-feedback-390.png` |
| AI 计划草稿 | `pages/workspace/ai-plan` | `workspace-ai-plan-390.png` |
| 周期状态 | `pages/workspace/cycle-state` | `workspace-cycle-state-390.png` |
| 教练偏好 | `pages/workspace/preferences` | `workspace-preferences-390.png` |
| Garmin 同步 | `pages/workspace/sync` | `workspace-sync-390.png` |
| 每周复盘 | `pages/workspace/weekly` | `workspace-weekly-390.png` |
| 待办中心 | `pages/workspace/tasks` | `workspace-tasks-390.png` |
| 训练状态 | `pages/workspace/status` | `workspace-status-390.png` |
| VDOT 与配速档案 | `pages/workspace/pace-profile` | `workspace-pace-profile-390.png` |
| 对话管理 | `pages/workspace/conversations` | `workspace-conversations-390.png` |
| 模板导入 | `pages/workspace/imports` | `workspace-imports-390.png` |
| 下载与导出 | `pages/workspace/exports` | `workspace-exports-390.png` |
| Garmin 连接与设置 | `pages/workspace/garmin-settings` | `workspace-garmin-settings-390.png` |
| 历史与趋势 | `pages/workspace/history` | `workspace-history-390.png` |
| 开始使用 | `pages/workspace/onboarding` | `workspace-onboarding-390.png` |
| Gilo 复盘与授权 | `pages/workspace/automation` | `workspace-automation-390.png` |

## 真实回归结果

在独立临时 MySQL 8 库（74 张表）运行当前 FastAPI，测试浏览器访问本机 HTTPS。默认功能开关及测试进程开放相关功能两种情况分开检查。无共享数据写入。执行方法见工程 README。

| 范围 | 结论与证据 |
|---|---|
| H5 路由与布局 | PASS。Chrome/Playwright 检查 32 个页面及 3 个额外状态，118 个页面宽度组合。今日、训练、日历、Gilo、删除弹窗和工具箱覆盖 320、360、390、430、768、1024、1280、1440、1920、2560px。其余状态测 390 和 1440。未测得文档横向溢出、被检查元素越界或未捕获页面异常。横向图表内部和选择器内部排除在页面越界统计外。见 evidence/regression.json。 |
| H5 操作 | PASS。未登录周复盘深链、注册及登录回跳、刷新、后退、折叠侧栏、快捷搜索与退出、底部切页、RPE 预填、Gilo 问题预填且未自动发送、日历快捷跳转、调整窗口后保留日历视图和输入草稿。验证深色、蓝色主题跨刷新保留，跟随系统明暗切换并恢复默认。抽查桌面与手机截图。首轮发现的跑道元素越界、图表对比度和紧凑桌面搜索框换行已修复，原有越界断言保留。自动化断言无法证明每个文字和覆盖层均无遮挡。 |
| 训练 | PASS。接口创建并启用周期、安排两个训练块、写入四堂计划和执行日志、读取详情、周事实及日历。界面验证每日计划直达、进入周期、详情与返回。部分测试数据通过真实 API 建立，未逐项用表单录入。 |
| 对话 | PARTIAL。真实流式请求、历史恢复、搜索、上下文、撤销删除、兼容模式单次提交通过。取消接口实际收到 HTTP 200，返回轮次状态 failed。无模型提供方时无法证明生成中断生效。测试中遇到服务端 3 秒冷却，按原限制等待后通过，未调低限流。 |
| 授权与确认 | PASS。测试账号选择逐次确认、保存范围、预览一堂轻松跑，确认前回读 4 堂，确认后 5 堂，新增日期仅 1 堂。验证摘要及每周影响渲染。未以真实用户授权。 |
| 文件与配速 | PASS。下载 XLSX 并上传，服务端校验出模板固定日期冲突。CSV 测试验证读草稿、规则校验、改编号撤销确认、重新审阅、确认前 0 条、写入后 1 条。VDOT 计算及保存返回 201。JSON、TXT、MD 仅做格式单元检查。 |
| 微信开发者工具 | PARTIAL。使用本地已有开发 AppID 的隔离副本，检查登录页面、跳转配速页、4:16 /km 输出、返回、分块能力和选择上传下载 API 是否可用。正式产物中只保留占位 AppID。未上传。 |

## 未通过的验收门槛与回滚

1. 两份 V7.1 定稿已核对。待人工复核上述差异、非默认主题和次级流程。未获独立 Reol Model 文本，按仓库实际治理文件执行。
2. **BLOCKED** 微信未有可用的受信测试域名和真机。未验证实际微信网络、流式代理、图表手势、PATCH、文件打开与上传、软键盘和刘海安全区。没有现成微信 code 换 GaitLogic 身份契约。保留账号登录，不伪造授权成功。连接合法域名后需复跑授权、文件、聊天、同步和过期身份流程。
3. **BLOCKED** 未提供可联调的模型服务、Garmin 授权设备或外部写入客户端。长生成与取消、模型周复盘及 AI 计划应用、真实跑后自动复盘、设备同步及 MFA、第三方 MCP 全闭环未验。移动 Safari、安卓浏览器、真实旋转与小程序弱网恢复也待测。
4. **待开发** 管理端仍独立。旧版侧栏定制、课程库与组合提案、导入逐行修订及复杂合并策略、高级统计与设备关联细节、历史 URL 别名和部分复杂表格行为尚未等价。未证明新旧所有核心交互无退化。保留原 Web 与 mobile 作为可用路径，禁止现在切流。
5. **回滚** 目前无生产变更，无须回滚。验收通过且明确授权后才能在独立预览域名和微信体验版验证。未来切换前记录旧静态包、路由代理和微信版本。若出现跨账号、重复提交、对话断流或布局不可用，暂停扩大范围，恢复上一个 Web 静态包及路由并使用微信平台可回退版本。复查登录隔离、今日、课表、Gilo 和导入。对已确认的写入先按请求标识回读，不回滚数据库、不重放提案。
6. **治理** 本次仅做实现和自审。没有修改产品版本、暂存、提交、合并、推送、发布或关闭任务。后续人工评审需隔离原有未提交内容，尤其更新历史仅选本条新增段落。
