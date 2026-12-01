"""Frozen synthetic contract fixture; these are not model or human quality scores."""

import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from server.agent.memory_response import clean_memory_output
from server.agent.schemas import AgentModelOutput
from server.domain.runner_memory import extract_candidate
from server.services.runner_memory_insights import observation
from tests.test_runner_memory_completion import row

FIXTURE = json.loads((Path(__file__).resolve().parents[1] / "evaluation/coach_agent/gilo_memory_v211.json").read_text(encoding="utf-8"))
DAY = date.fromisoformat(FIXTURE["as_of"])
CASES = [pytest.param(op, data, id=f"{split}-{op}-{index:02d}")
         for split in ("development", "holdout")
         for op, cases in FIXTURE[split].items()
         for index, data in enumerate(cases, 1)]


@pytest.mark.parametrize("op,data", CASES)
def test_frozen_memory_completion(op, data):
    if op == "extract":
        message, kind, value = data
        candidate = extract_candidate(message, DAY)
        assert ((candidate.kind, candidate.value) if candidate else (None, None)) == (kind, value)
    elif op == "claim":
        available, ref, claim, expected = data
        context = SimpleNamespace(runner_memory=[] if available is None else [
            {"kind": available, "status": "goal_candidate" if available.startswith("GOAL_") else "confirmed_preference"}
        ])
        output = AgentModelOutput(intent="PERSONAL_TRAINING_ANALYSIS", answer=f"已记录本次训练。\n[memory:{ref}]{claim}")
        assert clean_memory_output(output, context).answer == "已记录本次训练。" + ("\n" + claim if expected else "")
    else:
        scenario, expected = data
        rows = [row(1, "2026-11-29"), row(2, "2026-11-22"), row(3, "2026-11-16")]
        edits = {
            "changed_source": {"source": "manual"}, "changed_distance": {"distance_km": 11.01},
            "changed_duration": {"duration_seconds": 2761}, "inferred_type": {"actual_type_confirmation": "MODEL"},
            "duplicate_ref": {"record_ref": "workout_log:2"}, "different_type": {"actual_training_type": "easy"},
            "old_sample": {"date": "2026-10-01"}, "missing_time": {"duration_seconds": None},
            "zero_distance": {"distance_km": 0}, "invalid_ref": {"record_ref": "invalid"},
            "edge_distance": {"distance_km": 11},
        }
        if scenario in edits:
            rows[2].update(edits[scenario])
        if scenario == "one_sample":
            rows.pop()
        if scenario in {"too_old", "future_target", "missing_source"}:
            rows[0].update({"too_old": {"date": "2026-11-20"}, "future_target": {"date": "2026-12-01"},
                            "missing_source": {"source": None}}[scenario])
        assert (observation(rows, DAY) is not None) is expected
