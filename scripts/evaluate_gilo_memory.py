"""Deterministic extraction benchmark, no database, LLM or user data."""

import json
from datetime import date
from pathlib import Path

from server.domain.runner_memory import extract_candidate


def main():
    path = Path(__file__).resolve().parents[1] / "evaluation/coach_agent/gilo_memory_v21_extraction.json"
    fixture = json.loads(path.read_text(encoding="utf-8"))
    day = date.fromisoformat(fixture["as_of"])
    failed = []
    for split in ("development", "holdout"):
        tp = fp = fn = exact = 0
        for case_id, message, expected in fixture[split]:
            result = extract_candidate(message, day)
            actual = None if result is None else [
                result.kind, result.value, result.valid_until.isoformat() if result.valid_until else None,
            ]
            exact += actual == expected
            tp += actual is not None and actual == expected
            fp += actual is not None and actual != expected
            fn += expected is not None and actual != expected
            if actual != expected:
                failed.append(case_id)
        print(json.dumps({"split": split, "cases": len(fixture[split]), "exact": exact,
                          "tp": tp, "fp": fp, "fn": fn, "precision": tp / (tp + fp),
                          "recall": tp / (tp + fn)}))
    if failed:
        print("Failed case IDs:", ", ".join(failed))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
