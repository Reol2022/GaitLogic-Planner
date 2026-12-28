---
document_id: load-srpe-internal-load-monitoring
title: 主观内部负荷量化：Session RPE（sRPE）、单调性与应变度
category: LOAD_MANAGEMENT
tags:
  - load-management
  - srpe
  - rpe
  - monotony
  - strain
  - internal-load
applicable_phases:
  - BASE
  - BUILD
  - SPECIFIC
  - PEAK
source_id: foster-2001-session-rpe
source_type: PAPER_SUMMARY
evidence_level: SECONDARY
knowledge_version: "2.0.0"
language: zh-CN
status: ACTIVE
reviewed_at: 2026-12-23
limitations:
  - sRPE 依赖跑者在训练结束后约 30 分钟按一致性标准打分；缺失 RPE 数据时不得用 0 填补。
  - 内部负荷指标不能单独预测特定伤病，必须与外部跑量、疼痛与主观恢复结合。
---

## 核心公式与定义

Foster 等（2001）提出使用 **Session RPE（sRPE）** 低成本量化训练课的内部负荷：

- **单次课负荷（AU）** = 训练持续时间（分钟）× 课后整体主观疲劳度（CR-10 量表，0–10）
- **训练单调性（Monotony）** = 周日均负荷 / 周负荷标准差（反映每天强度是否缺乏起伏，过度单调会放大疲劳风险）
- **训练应变度（Strain）** = 周总负荷 × 训练单调性

## 适用场景与统计口径约束

- sRPE 可将轻松跑、间歇、交叉训练与力量课统一折算为可比较的内部负荷单位。
- 必须明确记录缺失值（如未填写 RPE），**缺失的 sRPE 保持未知，绝不能视作 0 负荷**。
- 与外部跑量（km / min）配合时，可在高温、高原或高疲劳期更早识别“跑量未变但生理代价显著上升”的情况。

## Evidence

- Source: Foster C, Florhaug JA, Franklin J, Gottschall L, Hrovatin LA, et al. (2001). *A new approach to monitoring exercise training*. J Strength Cond Res 15(1):109-115.
- DOI: 10.1519/00124278-200102000-00019; PMID: 11708692.
