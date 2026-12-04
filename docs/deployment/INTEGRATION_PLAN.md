# GaitLogic Beta 集成计划

## 实际基线

2026-12-03 从两个公开版本接口读到相同的应用版本 `0.16.8` 和运行提交 `649f101`。这只证明端点报告的运行源码提交，不证明线上可选功能开关、数据库形状或任意 MCP 客户端权限。两套远程跟踪引用的本地快照和本地 `master` 均为 `ce7e96e`；未刷新远程引用。

```text
96f32d4（Mobile/COROS 共同分叉点）
├─ 27c5541  Mobile MCP v1.1（含 UI Redesign、Today Layout）
├─ 627f952  COROS 禁用集成基础（不进入本轮）
└─ 1b4dcfd  多来源负荷
   └─ a498b74 → 4b2c5a2 → 01825b2 → faae13b → 604a26f → ce7e96e → 649f101 → 6c2d405
      Gilo v2.0   Memory  Model Gateway  Context v3.1   master        线上       MCP v2.2
```

图中省略中间提交；箭头表示已验证的祖先方向，不代表相邻提交或运行环境。Gilo v2.0、Runner Memory、Model Gateway 和 Context 已在 master、线上提交与 MCP 候选的祖先链中。不重放、不重新合并。Garmin 下发表 `8dd05d4` 为独立离线分支，不纳入。旧 Core Experience 合并点不作为新增功能来源。

| 候选 | 与 master 的差异 | 处理 |
| --- | --- | --- |
| MCP `6c2d405` | 0 / 15；生产提交 `649f101` 是其祖先 | 作为隔离候选后端与 Web |
| Mobile `27c5541` | 23 / 8；包含两条较早 UI 分支 | 后续只选经过评审的 Mobile 路径。不得从该分支退回 API，不覆盖 dirty UI |
| COROS `627f952` | 23 / 1；未合入 | 保持隔离与禁用，不加入候选迁移 |
| Garmin Workout Delivery `8dd05d4` | 22 / 2；独立于主线 | 排除设备写入 |

只读三向检查显示已提交的 Mobile 分支与 MCP 候选在更新历史有冲突标记；另含一个全局 `.gitignore` 变更，需单独审查，不能用整树覆盖解决。另发现主移动 UI、Core Experience、Gilo Professional、旧 RAG、旧 Recovery 等工作树有未提交事项；master 工作树有独立未跟踪附件。全部未改动，不纳入候选。

## 已批准的本地集成

基于 `6c2d405` 建立 `integration/beta-v1` 及独立工作树。只从 `27c5541` 取 124 个经过审查的 [Mobile 文件](BETA_MOBILE_SOURCE_MANIFEST.md)；不合并源分支，不引入其全局忽略规则，不吸收其他工作树中的 98 项未提交 UI。应用仅 Web 路由说明，同时将 Beta 关闭发布用 AppID 并默认使用开发环境，避免意外联系生产 API。两份 README 及更新历史按实际本地验收同步。

## 后续操作及独立授权

1. 以[统一门禁](../evaluation/INTEGRATION_ACCEPTANCE_REPORT.md)为准；未批准回合其他 Git 历史，也不合并至 master。
2. 再由操作者独立批准隔离 HTTPS、合成白名单账号、模型使用及预算。需要生产结构差异时，由 DBA 按[只读方案](PRODUCTION_SCHEMA_READONLY.md)另行执行。
3. 完整 Mobile 功能只在能展示 v4 差异及后端有效审批的版本开放。真机、真实 ChatGPT、Garmin 各按独立授权门禁执行。
4. 最后再申请推送、部署及权限启用，不能把此次本地批准延续到 Staging 或生产。

目前停在独立本地分支，未推送和部署。
