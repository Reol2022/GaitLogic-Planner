---
document_id: general-evidence-uncertainty-and-missing-data
title: 证据不足、缺失数据与未知指标的保守处理原则
category: GENERAL
tags:
  - general
  - evidence-boundaries
  - missing-data
  - uncertainty
  - safety
applicable_phases:
  - BASE
  - BUILD
  - SPECIFIC
  - PEAK
  - RECOVERY
source_id: gaitlogic-original-training-principles
source_type: ORIGINAL_CONTENT
evidence_level: INTERNAL
knowledge_version: "2.0.0"
language: zh-CN
status: ACTIVE
reviewed_at: 2026-12-23
limitations:
  - 内部工程治理与安全约束文档；不替代专业教练或医疗诊断。
---

## 核心原则

1. **缺失值绝不当作零值**：若未同步心率、睡眠、HRV、RPE、周跑量或历史成绩，系统必须将其保留为 `unknown / missing`，不得按 `0` 计算或据此断定跑者"没有疲劳"或"零跑量"。
2. **明确区分五层证据**：实际观测事实（Observed Fact）、确定性派生事实（Derived Fact）、估算/预测指标（Estimated Metric）、具出处训练知识（Knowledge Evidence）以及综合推断（Model Inference）。
3. **允许诚实拒答**：面对不存在的文献、已撤回来源、研究证据冲突且无个体依据的问题，或涉及医疗诊断的问题，系统应明确告知"证据不足 / 存在争议 / 需专业医疗评估"，禁止虚构文献或过度确定性结论。

## Evidence

- Source: GaitLogic Original Training Principles (2026), internal governance policy.
