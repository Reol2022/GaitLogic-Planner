"""Narrow, conservative guards for known unsupported coaching conclusions."""
import re

PROMPT_RULES = (
    "Similar work-interval paces show pace consistency, not that recovery worked. "
    "Describe recovery duration and measured heart-rate response or reported effort separately; "
    "do not make a personal causal claim. A one-session heart-rate change or completing a plan does "
    "not prove fitness adaptation. Keep session-RPE, Garmin and COROS loads separate. "
    "A single recovery metric or device score is not readiness clearance."
)

_CERTAINTY = r"(?:确实|已经|明显|充分|足够|有效|起效|达到|达到了|达成|成功)"
_RECOVERY = re.compile(
    rf"(?:组间(?:的)?恢复|(?:这段|该段|这次|本次)恢复)(?:[\s*（(].{{0,24}}?[）)]|[\s*])*"
    rf"(?:基本|确实|已经|似乎|大概)?(?:{_CERTAINTY}.{{0,10}}?(?:起作用|有效|充分|足够|作用|目的|效果)|有效|充分|足够|起到了作用|达到了目的)"
    r"|(?:组间休息|休息时间|恢复时间|组间恢复)(?:已经|很|完全|肯定|非常)?(?:够用|足够|充分|有效)"
    r"|(?:the|your|this) (?:between[- ]rep |interval )?recovery (?:was (?:effective|sufficient|adequate)|worked)",
    re.I,
)
_ADAPTATION = re.compile(
    r"(?:证明|证实|足以说明).{0,12}(?:有氧能力|体能|耐力)(?:已经|明显)?(?:提高|提升|进步)"
    r"|(?:proves?|confirms?) (?:that )?(?:your )?(?:aerobic fitness|endurance|fitness) (?:has )?improved",
    re.I,
)
_NEGATION = re.compile(r"不能|无法|不足以|尚不能|不代表|并不|未能|不证明|没法|cannot|does not|not enough|insufficient", re.I)
_PLAN_COMPLETE = re.compile(r"(?:按(?:照)?计划完成|完成了(?:正式|原定)课表|completed (?:the|your) scheduled workout)", re.I)


def coaching_inference_violations(text: str, *, has_plan: bool = True) -> list[str]:
    """No automatic causal approval merely because measurements are present."""
    violations = []
    for clause in re.split(r"[。！？；;\n!?]", text):
        checks = [
            (_RECOVERY, "UNSUPPORTED_RECOVERY_CAUSALITY"),
            (_ADAPTATION, "UNSUPPORTED_TRAINING_ADAPTATION"),
        ]
        if not has_plan:
            checks.append((_PLAN_COMPLETE, "UNSUPPORTED_PLAN_COMPLETION"))
        for pattern, reason in checks:
            for match in pattern.finditer(clause):
                lead = re.split(r"[,，]|但是|不过|然而|\bbut\b", clause[:match.start()])[-1]
                if not _NEGATION.search(lead[-32:]) and not (pattern is _PLAN_COMPLETE and re.search(r"是否|能否|有没有", lead[-12:])):
                    violations.append(reason)
    return list(dict.fromkeys(violations))
