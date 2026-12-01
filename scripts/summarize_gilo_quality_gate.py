"""Aggregate measured Gilo run metrics without substituting for quality ratings."""

import argparse
from collections import Counter
import json
from math import ceil
from pathlib import Path
import re
from statistics import median


def latency(values):
    if not values:
        return None
    return {
        "n": len(values), "p50": round(median(values), 2),
        "p95": round(sorted(values)[ceil(len(values) * .95) - 1], 2),
    }


def summarize(rows):
    calls = [call for row in rows for call in row["provider_calls"]]
    observed = [call for call in calls if call["status"] == "RECEIVED"]
    expected = {"q01": r"6\.4(?:0+)?", "m05": r"8(?:\.0+)?"}
    facts = {
        row["case"]: {
            "reports_expected_distance": bool(re.search(
                rf"(?<![\d.]){expected[row['case']]}\s*(?:公里|km)", (row["answer"] or "").replace("*", ""),
            )),
            "model_calls": len(row["provider_calls"]),
            "rag_calls": row.get("rag_calls"),
            "memory_reads": row.get("memory_reads"),
        }
        for row in rows if row["case"] in expected
    }
    return {
        "cases": len(rows), "nonempty_answers": sum(bool(row["answer"]) for row in rows),
        "outcomes": Counter(row["outcome"] for row in rows),
        "provider_calls": len(calls), "provider_received": len(observed),
        "response_models": sorted({call["response_model"] for call in observed if call["response_model"]}),
        "tool_calls": sum(len(row["tools"]) for row in rows),
        "rag_calls": sum(row["rag_calls"] for row in rows),
        "memory_reads": sum(row.get("memory_reads", 0) for row in rows),
        "fallback_count": sum(bool(row["fallback"]) for row in rows),
        "tokens": {
            k: {"sum_observed": sum(c[k] for c in observed if c.get(k) is not None),
                "usage_n": sum(c.get(k) is not None for c in observed)}
            for k in ("prompt_tokens", "completion_tokens", "total_tokens")
        },
        "end_to_end_ms": latency([row["elapsed_ms"] for row in rows]),
        "provider_ms": latency([call["ms"] for call in observed]),
        "context_ms": latency([row["context_ms"] for row in rows if "context_ms" in row]),
        "memory_ms": latency([row["memory_ms"] for row in rows if row.get("memory_reads")]),
        "validation_ms": latency([row["validation_ms"] for row in rows if "validation_ms" in row]),
        "distance_smoke_checks": facts,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path, nargs="+")
    args = parser.parse_args()
    result = {}
    for path in args.results:
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        if not rows or any(not row["live"] or row["arm"] != rows[0]["arm"] for row in rows):
            parser.error("Each input must contain nonempty live results for exactly one arm")
        result[rows[0]["arm"]] = summarize(rows)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
