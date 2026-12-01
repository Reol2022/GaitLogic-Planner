"""Validate opt-in, explicitly marked memory uses without trusting arbitrary prose."""

import re

MARKER = re.compile(r"\[memory:([^\]\r\n]{1,40})\]", re.I)
_MISATTRIBUTION = re.compile(
    r"正式课表|当前正式目标|已经报名|已经执行|已经完成|生理能力|证明.{0,8}(?:能力|适应)|"
    r"formal plan|already (?:executed|completed)|proves?.{0,12}fitness", re.I,
)


def clean_memory_output(output, context):
    allowed = {row["kind"] for row in context.runner_memory
               if row.get("status") in {"confirmed_preference", "goal_candidate"}}

    def clean(body):
        if not body or "[memory:" not in body.lower():
            return body
        lines = []
        for line in body.splitlines():
            if "[memory:" not in line.lower():
                lines.append(line)
                continue
            refs = MARKER.findall(line)
            text = MARKER.sub("", line).rstrip()
            if (refs and "[memory:" not in text.lower()
                    and set(refs) <= allowed and not _MISATTRIBUTION.search(text)):
                lines.append(text)
        return "\n".join(lines).strip() or None

    return output.model_copy(update={"answer": clean(output.answer), "summary": clean(output.summary)})
