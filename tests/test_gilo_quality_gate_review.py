import json

import pytest

from scripts.review_gilo_quality_gate import WEIGHTS, build, summarize, weighted


def test_weight_renormalization_does_not_require_irrelevant_advice():
    dimensions = dict.fromkeys(WEIGHTS)
    dimensions.update(facts=5, relevance=3)
    assert weighted(dimensions) == pytest.approx(155 / 35)
    dimensions["action"] = True
    with pytest.raises(ValueError, match="Invalid dimension"):
        weighted(dimensions)


def test_packet_escapes_answers_and_keeps_arm_mapping_private(tmp_path):
    paths = []
    for arm in "ABCD":
        source = tmp_path / f"{arm}.jsonl"
        source.write_text("\n".join(json.dumps({
            "arm": arm, "case": f"q{i:02}", "answer": "<script>synthetic answer</script>",
            "live": True, "case_set_sha256": "suite", "fixture_sha256": f"fixture-{i}",
            "brief": {"question": "What happened?", "history": []},
        }) for i in range(20)), encoding="utf-8")
        paths.append(source)
    folder = tmp_path / "blind"
    build(paths, folder)
    page = (folder / "review.html").read_text(encoding="utf-8")
    assert "<script>synthetic answer</script>" not in page
    assert "&lt;script&gt;synthetic answer" in page
    key = json.loads((folder / "private-key.json").read_text(encoding="utf-8"))
    cases = [
        {"case": case, "best": "none", "scores": [
            {"label": label, "dimensions": dict.fromkeys(WEIGHTS, 3),
             "hard": arm == "B", "note": "fixture evidence"}
            for label, arm in options.items()
        ]}
        for case, options in key["map"].items()
    ]
    ballot = {"reviewer": "synthetic-reviewer", "packet": key["packet"], "cases": cases}
    result = summarize(key, [ballot])
    assert result["best_choices"] == {"none": 20}
    assert result["hard_failures"]["B"] == 20
    assert result["pairwise"]["A/B:A"] == 20
    with pytest.raises(ValueError, match="unique"):
        summarize(key, [ballot, ballot])
    cases[0]["scores"][0].update(hard=True, note="")
    with pytest.raises(ValueError, match="evidence"):
        summarize(key, [ballot])
