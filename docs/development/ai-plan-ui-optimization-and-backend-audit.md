# AI 训练计划生成器：课表 UI 优化与后端生成逻辑审查报告

> 记录日期：2026-12-30  
> 工作区：`E:\我的项目\Gaitlogic-planner`（分支 `master`，基线 HEAD `5d2ce32`）  
> 状态：`IMPLEMENTED / VERIFIED / REVIEWED / AWAITING_APPROVAL`（未提交、未推送、未部署生产）  
> 版本判断：维持现有版本（后端 / `apps/web` `0.18.0`，`mobile` `0.1.0`，MCP `0.18.0-facts-v3.4-quality`），不升版。

---

## 1. 第一阶段：课表预览 UI 优化与开源边界

### 1.1 核心改动

- **统一自然周与单位格式化公共模块（未来开源候选）**：
  - `packages/shared/src/domain/planSchedule.ts`（并从 `packages/shared/src/index.ts` 导出）
  - `mobile/src/domain/plan-schedule.ts`（自包含镜像，适配 `uni-app H5 + mp-weixin`）
  - 纯 UTC 自然日计算（规避夏令时偏移），不修改原始训练日期、内容与业务数据。
  - 按周一至周日自然周组织；首尾非完整周精确计算覆盖范围，计划范围外日期标为 `out_of_range`（不补虚假训练或休息日，不计入休息日统计）。
  - 统一 `km` 主单位格式化（`formatPlanKm` 不重复转换已有 km 字段，`formatMetersAsKm` 将整数米转为 km 并在 `<1000 m` 时附注如 `0.4 km（400 m）`）；结构化处方直接从 `structured_workout.steps` 解析，不对自由文本做粗暴正则替换；纯文本历史草稿保持原文。
- **Web 端（`apps/web/`）**：
  - 新增 `apps/web/src/components/AIPlanSchedulePreview.vue`，重构 `apps/web/src/views/AIPlanGenerator.vue` 与 `apps/web/src/types/models.ts`。
  - 生成或打开草稿后切换至**全宽预览工作区**（不再限制在右侧窄栏），`返回修改` 保留表单状态。
  - 顶部汇总计划名称、目标、周期/天数/自然周数、阶段标签、总跑量、完整周均跑量及训练结构；突出 `保存并启用` 与 `返回修改`，其余操作（仅保存暂不启用、重新生成、7 种导出格式、拒绝草稿）收敛至 `更多` 菜单；保留既有规则预检与二次确认弹窗。
  - 所有周次复用同一套可折叠自然周组件，不再区分「第一周完整预览」与后续周简化表格；提供 `展开全部`、`折叠全部` 与周次快速定位条；单日支持展开查看热身、主课、间歇组数与距离、组间恢复、冷身、配速/强度要求与完整训练目的/执行提示；同日双跑拆分为独立 `第 1 练 / 第 2 练` 行。
  - 移除前端伪造的 `smoothTimer` 百分比插值：后端返回真实 `progress_percent` 时显示进度条，未返回时仅显示不确定状态流动条（`.gl-refresh-bar`）；详情加载接入 `.gl-skeleton` 骨架屏。
  - 历史草稿区在 `<720px` 视口切换为纵向卡片（消除手机端 `el-table` 横向滚动条）。
- **统一移动端 / 微信小程序（`mobile/`）**：
  - 新增 `mobile/src/components/training/AiPlanSchedulePreview.vue`，更新 `mobile/src/pages/workspace/ai-plan.vue`。
  - 全宽预览模式、纵向自然周卡片、水平周次快速定位、`展开全部 / 折叠全部`、`更多` 折叠菜单、独立双跑条目、单日结构化详情展开、km 单位统一及无伪造百分比的不确定进度条；保留全部现有确认机制与 `mobile/tests/ai-plan.spec.ts` 契约。
  - **未改动** `server/domain/structured_workout.py` 的 `render_workout_steps()`（因 `ai_plan_service.py` 依赖该文本校验历史草稿结构一致性），也未改动 `web/`（旧基线）与 `legacy/`。

### 1.2 开源候选 vs 私有边界

| 分类 | 内容 |
| --- | --- |
| **未来开源候选** | `packages/shared/src/domain/planSchedule.ts`、`mobile/src/domain/plan-schedule.ts`、通用自然周展示组件与单位/时长格式化工具 |
| **保持私有** | AI 规划核心算法、Prompt 编排、`workout_compiler.py`、私有训练知识库（`knowledge/`）、安全约束/规则引擎与用户私有训练数据 |

### 1.3 修改前后截图与构建验证

基于从本地 MySQL 只读导出的真实草稿 `#4`（`2026-09-01..2026-09-28`，纯文本历史格式）及跨年 61 天结构化草稿（`2026-12-30..2027-02-28`，9 个自然周、非完整首周 5 天、周一固定休息日、周四双跑、短距离 `100m/400m/800m` 与定时 `90s` 休息），通过 Playwright + Chrome 采集：

- 修改前（artifact 目录 `screenshots/before/`）：`web-pc-1440-top.png`、`web-pc-1440.png`、`web-mobile-390.png`、`mobile-h5-1440.png`、`mobile-h5-390.png`
- 修改后（artifact 目录 `screenshots/after/`）：`web-pc-1440-top.png`、`web-pc-1440.png`、`web-pc-legacy-draft4.png`、`web-mobile-390.png`、`web-mobile-390-history.png`、`mobile-h5-1440-hero.png`、`mobile-h5-1440.png`、`mobile-h5-390-hero.png`、`mobile-h5-390.png`
- 全部 9 张修改后截图实测 `overflow = 0px`、`pageErrors = 0`。
- `mobile` 小程序产物 `mobile/unpackage/dist/build/mp-weixin` 总计 **1,195.2 KB**（主包 `1,024.8 KB`、分包 `pages/workspace` `170.4 KB`，均低于 2 MB 限制）。

---

## 2. 第二阶段：后端生成逻辑独立审查

### 2.1 完整生成链路

```text
用户输入 (AIPlanGenerateRequest)
  → server/api/routes/ai_plan.py (/context, /context/assess, /jobs, /generate)
  → server/services/ai_plan_context_service.py::build_plan_context (56 天完成日志、RunnerState、PaceProfile、runner_ability、硬约束/软偏好/可行性)
  → server/services/ai_plan_knowledge_service.py::retrieve_ai_plan_knowledge (非 PII 受控查询 → RAG 2.0 ContextAwareHybridRetriever)
  → server/services/ai_plan_prompt.py (system + 单次 user 或两阶段 outline + batch prompt)
  → server/services/ai_plan_service.py + server/model_tasks.py (OpenAI-compatible SDK, 默认非思考 + 2 周并行批次)
  → server/services/workout_compiler.py (prescription → structured_workout 1.0)
  → server/services/ai_plan_service.py::validate_generated_plan + validate_ai_output
  → server/services/ai_plan_constraints.py::validate_plan_constraints + server/services/ai_plan_quality.py
  → server/services/ai_plan_service.py::save_draft (ai_plan_job + ai_plan_quota + ai_plan_draft 同事务)
  → GET /api/ai-plan/drafts/{id} → 前端全宽自然周预览
```

### 2.2 自然周 vs 滚动 7 天分裂审查（`2026-12-30` 至 `2027-02-28`）

- 区间共 **61 天**（周三至周日）。
- **生成器 / 校验器现状**（`server/services/ai_plan_calendar.py:14-17`、`ai_plan_constraints.py:62`、`ai_plan_quality.py:71`）：按 `start + 7*i` **滚动 7 天**分组，将非完整 5 天周放在**末尾**（第 9 周 `2027-02-24..2027-02-28`）。
- **规则引擎现状**（`server/services/training_facts/plan_facts.py:58-60`）：按**周一自然周**分组，共 **9 个自然周**，非完整 5 天周位于**首周**（自然周 `2026-12-28..2027-01-03`，覆盖 `12-30..01-03`）。
- **实测失真证据**：在 `2026-12-30..2027-01-10` 每天固定 `6.0 km`（无负荷跃升）时，`plan_facts._analyze()` 产出 `weekly_distance_km: {'2026-12-28': 30.0, '2027-01-04': 42.0}`、`weekly_distance_change_ratios: {'2027-01-04': 0.4}`、`weekly_volume_change_notice: True`——因首周仅 5 天被误报 +40% 跑量跳升。此外，滚动周通过 `available_training_days_per_week=5` 时，跨入同一自然周的 7 天内仍可能落入 >5 个训练日。

### 2.3 十项训练约束审查矩阵

| 约束 | 实现位置 | 执行强度 | 审查发现 |
| --- | --- | --- | --- |
| 固定休息日 | `ai_plan_constraints.py:121` | **硬约束** | 已强制拦截 |
| 每日可用时间 | `ai_plan_constraints.py:129-134, 181-183` | **硬约束** | 已校验同日总时长；缺 `planned_duration_minutes` 会拒绝 |
| 是否允许双跑 | `ai_plan_constraints.py:125, 179` | **硬约束** | 已限制同日条数与文本关键词（如 `双跑`） |
| 禁用训练类型 | `ai_plan_constraints.py:41, 123` / `ai_plan_service.py:1066, 1150` | **硬约束（已修复精度缺陷）** | 原代码将原始课型转为粗粒度枚举后比较，导致禁用 `M` 误拦 `Mixed`、禁用 `R` 误拦 `I`、禁用 `T2` 误拦 `T1`；本轮已修复为精确原始课型匹配并兼容历史枚举 |
| 长距离偏好日 | `ai_plan_context_service.py:106, 186` | **软偏好 / Prompt** | 仅检查与固定休息日冲突并写入 prompt，无校验器硬性偏好评分 |
| 关键课次数及间隔（含跨周） | `ai_plan_service.py:398-408` / `ai_plan_constraints.py:186` | **硬约束（已补全）** | `ai_plan_constraints.py` 已做跨周连续高强度检查；但 `validate_ai_output` 原仅在单周内按顺序检查相邻项，遗漏周日→下周一及乱序日期；本轮已补全跨周集合校验 |
| 周跑量与阶段负荷变化 | `ai_plan_quality.py:59-87` | **风险提示（非阻断）** | 跳升超过 `max(5 km, 35%)` 仅写入 `risk_notes` |
| 目标与能力匹配 | `ai_plan_context_service.py:125-130` | **可行性警告** | 同距离提升 >10% 仅产生 warning |
| 恢复周 / 减量周 / 比赛日 | `ai_plan_calendar.py` / `ai_plan_prompt.py` | **Prompt 主导** | 确定性校验仅保证截止比赛日不超期，未校验减量比例与恢复周节奏 |
| 训练哲学 / 强度风格 | `training_science_policy.py` / `ai_plan_prompt.py` | **Prompt 主导** | 以候选原则与软偏好写入 prompt，无后置结构化一致性验证 |

### 2.4 距离、结构化处方与「配速依据不足」根因

- **距离与恢复段算术**：`server/domain/structured_workout.py`（`prescription_totals` / `validate_prescription_totals`）不重复计算热身、主课、间歇恢复与冷身；`TIME + OPEN` 恢复段诚实返回 `UNKNOWN` 而不凭空造距。
- **存在近 4 周统计仍提示「配速依据不足」的三重根因**：
  1. `server/services/runner_ability_assessment.py:65` 硬编码 `"verified_current_vdot": None`，`VERIFIED` 路径当前不可达。
  2. `server/services/ai_plan_quality.py:39-56` 的 `OBSERVED` 路径要求近 90 天内至少 **2 条同距离**、标有 `GARMIN_EVENT_TYPE=race` 的有效 `ExternalActivity`；常规 4 周训练日志（`aggregate_plan_rows` 未纳入配速/心率/RPE）、已保存 `PaceProfile` 与自述 PB 按现有安全策略均不直接用作精确数值配速依据。
  3. **已修复缺陷**：`server/services/ai_plan_prompt.py:299-305` 的 `_compact_context_summary()` 原先读取了 `runner_ability` 不存在的顶层键（`status/vdot/basis/reference_pace_seconds`），导致并行生成模式下 `summary["runner_ability"]` 恒为空字典 `{}`，即使已具备 `OBSERVED` 证据也无法进入 outline/batch prompt。

### 2.5 「训练知识暂时不可用」(`UNAVAILABLE`) 根因与模型模板化风险

1. **相对路径缺陷（已修复）**：`server/services/ai_plan_knowledge_service.py:83-84` 原先使用相对路径 `Path("knowledge/manifests/corpus-v2.json")` 与 `Path("knowledge/cards")`，且 `ContextAwareHybridRetriever` 默认 `repository_root = Path.cwd()`。实测在仓库根目录运行返回 `USED`（4 条引用 + 5 张知识卡），切换到 `server/` 子目录运行立即返回 `UNAVAILABLE`。
2. **部署打包遗漏（已修复）**：`scripts/deploy.ps1` 第 133-140 行 `$Directories` 及第 221/227 行远端备份/`rsync` 循环均遗漏 `"knowledge"` 目录，导致部署环境缺失语料与知识卡，必然降级为 `UNAVAILABLE`。
3. **Batch Prompt 知识利用不足（记录为 V2 升级项）**：`build_ai_plan_batch_prompt` 仅注入前 3 张知识卡标题与结论，丢弃了参考文献、适用条件、冲突提示与局限说明；两周隔离并发批次亦容易产生周期衔接模板化与阶段重复。

---

## 3. 本轮已执行的最小范围后端修复

1. `server/services/ai_plan_knowledge_service.py`：默认语料与知识卡路径改用 `PROJECT_ROOT` 解析，显式传入自定义路径（如测试 `tmp_path`）的行为保持不变。
2. `scripts/deploy.ps1`：在打包清单 `$Directories`、远端备份与 `rsync` 循环中补齐 `"knowledge"`（未执行部署）。
3. `server/services/ai_plan_prompt.py`：修复 `_compact_context_summary()` 正确投影嵌套 `runner_ability`（`as_of`、`current_ability`、`estimated_ability`、`training_ability.configured_pace`）。
4. `server/services/ai_plan_constraints.py` 与 `server/services/ai_plan_service.py`：新增 `split_disabled_workout_types` / `is_disabled_workout_type`，精确区分原始课型（`M` vs `Mixed`、`I` vs `R`、`T1` vs `T2`）并兼容历史规范化枚举。
5. `server/services/ai_plan_service.py`：在 `validate_ai_output()` 中改为跨全部周收集 `high_intensity_dates` 校验相邻日期，覆盖周日→下周一与乱序日期。
6. `server/services/ai_plan_calendar.py`：保留 `PlanCalendar.week_ranges` 不变，新增只读 `natural_week_ranges(start, end)` 工具函数。

---

## 4. 第三阶段：回归测试与验证证据

| 测试范围 | 命令 / 结果 |
| --- | --- |
| 新增后端审查回归测试 | `tests/test_ai_plan_audit_regressions.py`（涵盖自然周 61 天/9 周、周一/周中开始、固定休息日、双跑允许/禁止、周日→周一跨周高强度拦截、禁用课型精确匹配、有无历史数据、非根目录 CWD RAG `USED/UNAVAILABLE`、`OBSERVED` 投影与 `INSUFFICIENT/DISABLED`、结构化距离无重复统计与定时恢复 `UNKNOWN`） |
| 后端定向全套回归（15 文件） | `.\.venv\Scripts\pytest.exe -q ...` → **174 passed, 4 skipped**（EXIT 0，15.15s） |
| Web 新增与既有测试 | `apps/web`: `planSchedule.test.ts` **5/5 passed**、`AIPlanGeneratorFeedback.test.ts` **11/11 passed**、`aiPlanCalendar.test.ts` **10/10 passed**；全量 `npm run test` **60/62 文件、309/310 用例通过**（唯一失败为工作区既有无关改动 `src/utils/coachAgentDisplay.test.ts` 的 `TRAINING_PLAN_DRAFT` 枚举断言） |
| Web 构建 | `apps/web`: `npm run build` EXIT 0（备注：`vue-tsc` 存在工作区既有无关错误 `src/utils/coachAgentDisplay.ts(18,14)`） |
| Mobile / 小程序校验 | `mobile`: `npm run verify`（`typecheck` + `vitest` **7/7 文件 / 40/40 用例**）EXIT 0；`build:h5` 与 `build:mp-weixin` EXIT 0 |

### 环境与已知限制

- 本地开发 MySQL 的 `ai_plan_job` 表缺少 `async_attempts` / `lease_token` / `lease_until` 新列；本轮未修改主库表结构，前端浏览器验收采用只读导出真实草稿 + 隔离静态服务与 Playwright 路由模拟。
- 未执行生产部署、未调用真实线上 LLM API、未在物理手机与微信开发者工具真机上运行本轮 UI。

---

## 5. 后续训练计划生成能力升级建议（V2 方案）

1. **统一自然周规划引擎**：逐步将 `ai_plan_calendar`、生成器与 `ai_plan_quality` 切换为自然周为主视角、滚动 7 天窗口为负荷滑动辅助视角，并在 `plan_facts._analyze()` 中排除首尾非完整周避免虚假 40% 跑量跳升告警。
2. **多信号跑力与配速校准（仍坚持不凭空推断）**：明确区分「可验证比赛成绩」「近期设备观测」「有氧配速/心率趋势（低置信区间）」与「自述 PB」，并按可信度输出宽窄不同的参考配速带而非二元 `INSUFFICIENT` 截断。
3. **RAG 2.0 深度注入与知识引用闭环**：将完整 `applicability`、`conflicts` 与关键 `limitations` 结构化摘要注入并行批次 prompt，并建立线上 `knowledge/` 健康检查探针防止部署遗漏再次导致静默降级。
4. **减少两周批次模板化**：在宏观大纲中加入每周阶段目标差异、恢复周标记、关键课主题轮换约束与跨批次连续性上下文（前一周末日课程与负荷）。
5. **硬/软约束评估器分层**：为长距离偏好日、恢复周/减量周比例与训练体系匹配度补充可解释的确定性评分报告，供用户确认前审阅。
