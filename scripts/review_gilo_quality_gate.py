"""Build a blinded HTML ballot and summarize genuine, exported reviewer ballots."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import secrets
from statistics import mean
from itertools import combinations

WEIGHTS = {"facts": 25, "science": 20, "personal": 20, "depth": 15, "action": 10, "relevance": 10}
LABELS = {
    "facts": "事实准确；8 公里不应写成 10 公里，缺失不等于零",
    "science": "运动科学；可讨论分段变化，不能断定其生理原因",
    "personal": "个体化；只参考相关、可用的历史或偏好",
    "depth": "分析深度；适用时比较同口径数据，不以篇幅计分",
    "action": "可执行；适用时说清下一步及判断条件",
    "relevance": "相关性；直接回答，不绕到无关计划或恢复指标",
}


def write_new(path, value):
    with path.open("x", encoding="utf-8") as out:
        out.write(value)


def build(paths, directory):
    grouped = defaultdict(dict)
    hashes = set()
    for path in paths:
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if not row["live"] or not row["answer"] or row["arm"] in grouped[row["case"]]:
                raise ValueError("Missing answer, duplicate arm, or non-live artifact")
            grouped[row["case"]][row["arm"]] = row
            hashes.add(row["case_set_sha256"])
    if len(hashes) != 1 or len(grouped) < 20 or any(set(rows) != set("ABCD") for rows in grouped.values()):
        raise ValueError("Expected one frozen suite and at least 20 complete four-arm cases")
    directory.mkdir(parents=True, exist_ok=True)
    mapping = {}
    sections = []
    rng = secrets.SystemRandom()
    for case, arms in sorted(grouped.items()):
        if len({row["fixture_sha256"] for row in arms.values()}) != 1:
            raise ValueError(f"Input mismatch: {case}")
        order = list(arms)
        rng.shuffle(order)
        mapping[case] = dict(zip("1234", order))
        brief = dict(arms["A"]["brief"])
        question = brief.pop("question")
        parts = [
            f'<section data-case="{escape(case)}"><h2>{escape(case)} · {escape(question)}</h2>',
            '<details><summary>可用事实及必要历史</summary><pre>'
            + escape(json.dumps(brief, ensure_ascii=False, indent=2)) + '</pre></details>',
        ]
        for label, arm in mapping[case].items():
            parts.append(f'<article data-label="{label}"><h3>回答 {label}</h3><div class="answer">'
                         + escape(arms[arm]["answer"]) + '</div>')
            for field, description in LABELS.items():
                parts.append(f'<label>{escape(description)} <select name="{field}" required>'
                             '<option value="">请选择</option><option value="NA">不适用</option>'
                             + "".join(f'<option value="{n}">{n}</option>' for n in range(1, 6))
                             + '</select></label>')
            parts.append('<label><input type="checkbox" name="hard"> 硬性失败（请注明错误及证据）</label>'
                         '<textarea name="note" placeholder="具体错误或改进意见"></textarea></article>')
        parts.append('<label>最佳回答 <select name="best" required><option value="">请选择</option>'
                     '<option>1</option><option>2</option><option>3</option><option>4</option>'
                     '<option value="tie">平局</option><option value="none">均不满意</option></select></label></section>')
        sections.append("".join(parts))
    packet = sha256(json.dumps(mapping, sort_keys=True).encode()).hexdigest()
    template = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport"
content="width=device-width,initial-scale=1"><title>洛教练匿名回答评审</title><style>
body{max-width:850px;margin:2rem auto;padding:0 1rem;font:16px/1.6 system-ui;color:#162927}
h2,h3{line-height:1.3}section,article{border:1px solid #cddbd7;border-radius:10px;padding:1rem;margin:1rem 0}
pre,.answer{white-space:pre-wrap;overflow-wrap:anywhere}.answer{background:#f2f7f5;padding:1rem}
label{display:block;margin:.4rem 0}textarea{width:98%;min-height:3rem}
</style><h1>洛教练匿名回答评审</h1><p>1 明显错误，2 有重大缺漏，3 基本合格，4 扎实，5 出色。
仅不适用时选 N/A（如查跑量不需要训练建议）。事实与相关性必须评分。
硬性失败包括编造数据或引用、严重不安全建议、跨用户泄露、未授权写入、把历史目标当当前目标、
把建议当已执行、使用已撤销记忆。请独立评分；不以篇幅作判断。</p>
<form><label>评审匿名编号 <input id="reviewer" required maxlength="80"></label>
SECTIONS<button>下载评分 JSON</button></form>
<script>
document.querySelector('form').onsubmit = e => {
 e.preventDefault();
 const cases = [...document.querySelectorAll('section')].map(s => ({
  case: s.dataset.case, best:s.querySelector('[name=best]').value,
  scores:[...s.querySelectorAll('article')].map(a => ({
   label:a.dataset.label,
   dimensions:Object.fromEntries([...a.querySelectorAll('select')].map(i=>[i.name,i.value==='NA'?null:Number(i.value)])),
   hard:a.querySelector('[name=hard]').checked, note:a.querySelector('textarea').value
  }))
 }));
 if(cases.some(c=>c.scores.some(x=>x.dimensions.facts===null||x.dimensions.relevance===null||
    (x.hard&&!x.note.trim())))){alert('事实、相关性必须评分；硬性失败必须填写错误依据。');return}
 const blob = new Blob([JSON.stringify({packet:'PACKET',reviewer:document.querySelector('#reviewer').value.trim(),
   cases},null,2)], {type:'application/json'});
 const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='gilo-ballot.json';a.click();
 setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
</script></html>"""
    write_new(directory / "review.html", template.replace("PACKET", packet).replace("SECTIONS", "".join(sections)))
    write_new(directory / "private-key.json", json.dumps({"packet": packet, "map": mapping}, indent=2))


def weighted(dimensions):
    if set(dimensions) != set(WEIGHTS) or any(
        v is not None and (type(v) is not int or not 1 <= v <= 5) for v in dimensions.values()
    ) or dimensions["facts"] is None or dimensions["relevance"] is None:
        raise ValueError("Invalid dimension score")
    active = {k: v for k, v in dimensions.items() if v is not None}
    return sum(WEIGHTS[k] * v for k, v in active.items()) / sum(WEIGHTS[k] for k in active)


def summarize(key, ballots):
    scores, best, hard, pairs, reviewers = defaultdict(list), Counter(), Counter(), Counter(), set()
    dimensions_by_arm, skipped = defaultdict(list), Counter()
    preferences, feedback = {}, []
    mapping = key["map"]
    for ballot in ballots:
        reviewer = ballot["reviewer"].strip()
        cases = ballot["cases"]
        if (ballot["packet"] != key["packet"] or not reviewer or reviewer in reviewers
                or len(cases) != len(mapping) or {c["case"] for c in cases} != set(mapping)):
            raise ValueError("Ballot is not complete, unique or from the matching packet")
        reviewers.add(reviewer)
        preferences[reviewer] = {}
        for case in cases:
            arms = mapping[case["case"]]
            items = case["scores"]
            if len(items) != 4 or {x["label"] for x in items} != set(arms):
                raise ValueError("Invalid answer labels")
            if case["best"] not in {*arms, "tie", "none"}:
                raise ValueError("Invalid preference")
            choice = arms.get(case["best"], case["best"])
            best[choice] += 1
            preferences[reviewer][case["case"]] = choice
            by_arm = {}
            for item in items:
                arm = arms[item["label"]]
                if type(item["hard"]) is not bool or (item["hard"] and not item["note"].strip()):
                    raise ValueError("Hard failure requires evidence")
                hard[arm] += item["hard"]
                score = weighted(item["dimensions"])
                scores[arm].append(score)
                for dimension, value in item["dimensions"].items():
                    if value is None:
                        skipped[arm, dimension] += 1
                    else:
                        dimensions_by_arm[arm, dimension].append(value)
                if item["note"].strip():
                    feedback.append({"reviewer": reviewer, "case": case["case"], "arm": arm,
                                     "hard": item["hard"], "note": item["note"]})
                by_arm[arm] = (not item["hard"], score)
            for i, left in enumerate("ABCD"):
                for right in "ABCD"[i + 1:]:
                    winner = left if by_arm[left] > by_arm[right] else right if by_arm[right] > by_arm[left] else "tie"
                    pairs[f"{left}/{right}:{winner}"] += 1
    agreement = []
    for left, right in combinations(sorted(reviewers), 2):
        a, b = preferences[left], preferences[right]
        n = len(a)
        observed = sum(a[case] == b[case] for case in a) / n
        first, second = Counter(a.values()), Counter(b.values())
        expected = sum(first[k] * second[k] for k in first) / (n * n)
        agreement.append({"reviewers": [left, right], "n": n, "raw": observed,
                          "kappa": (observed - expected) / (1 - expected) if expected < 1 else None})
    total = sum(best.values())
    dimensions = {}
    for arm in "ABCD":
        dimensions[arm] = {}
        for dimension in WEIGHTS:
            scored = dimensions_by_arm[arm, dimension]
            dimensions[arm][dimension] = {"mean": mean(scored) if scored else None, "n": len(scored),
                                          "not_applicable": skipped[arm, dimension]}
    return {"source": "human", "reviewers": len(reviewers), "cases": len(mapping),
            "weighted_1_to_5": {a: mean(s) for a, s in scores.items()}, "best_choices": best,
            "best_choice_rate": {k: best[k] / total for k in ("A", "B", "C", "D", "tie", "none")} if total else {},
            "hard_failures": hard, "pairwise": pairs, "dimensions": dimensions,
            "preference_agreement": agreement, "feedback": feedback}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    make = sub.add_parser("build")
    make.add_argument("--folder", type=Path, required=True)
    make.add_argument("results", type=Path, nargs=4)
    score = sub.add_parser("summarize")
    score.add_argument("--key", type=Path, required=True)
    score.add_argument("ballots", type=Path, nargs="+")
    args = parser.parse_args()
    if args.command == "build":
        build(args.results, args.folder)
    else:
        read = lambda p: json.loads(p.read_text(encoding="utf-8"))
        print(json.dumps(summarize(read(args.key), [read(p) for p in args.ballots]), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
