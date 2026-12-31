# GaitLogic 中文架构图

中英文 README 的系统介绍使用以下三张图，替代原字符架构图，保留项目目录树。[下载对应图集](../architecture/GaitLogic-Layered.pdf)。

1. [系统技术架构](../architecture/01-system-layered.png) 基于 47b5ac3 本地代码，按逻辑层次展示主要依赖。MCP HTTP 为可选入口，计划写入默认关闭。
2. [Gilo 教练](../architecture/02-gilo.svg) 依据 server/agent/orchestrator.py 展示证据来源、推理循环和输出校验。
3. [周复盘与自适应调整](../architecture/03-weekly.svg) 依据 server/weekly_review_graph/workflow.py 与审批服务展示提案和版本管理。里程为示例。

图集首页为位图，后两页使用原中文矢量图。图中展示逻辑依赖，部署和授权以实际配置为准。参见[首页与本地预览验收记录](readme-cleanup.md)。
