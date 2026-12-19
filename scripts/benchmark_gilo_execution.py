#!/usr/bin/env python3
"""Compare offline execution on the frozen public Coach v1 cases.

Run the same script from each checkout, setting PYTHONPATH to that checkout.
The runner uses fictional fixtures and a deterministic gateway, never a paid
provider, user database or production API. No historical file is changed.
"""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
import logging
from math import ceil
from pathlib import Path
from statistics import median

from server.agent.evaluation import runner
from server.agent.evaluation.loader import load_evaluation_cases


def percentile(values, fraction):
    return round(sorted(values)[max(0,ceil(len(values)*fraction)-1)],3)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--cases",type=Path,default=Path("evaluation/coach_agent/cases_v1.jsonl"))
    parser.add_argument("--repeats",type=int,default=5)
    args=parser.parse_args()
    if not 1 <= args.repeats <= 30:
        parser.error("repeats must be between 1 and 30")
    logging.disable(logging.CRITICAL)
    cases=load_evaluation_cases(args.cases)
    original=runner.DeterministicEvaluationGateway.generate
    call_count=0

    def count_generate(self, **kwargs):
        nonlocal call_count
        call_count+=1
        return original(self,**kwargs)

    runner.DeterministicEvaluationGateway.generate=count_generate
    local=runner.CoachAgentEvaluationRunner()
    try:
        # Warm up Pydantic/model schemas once for each checkout.
        for case in cases:
            local.run_case(case)
        groups=defaultdict(list)
        for _ in range(args.repeats):
            for case in cases:
                call_count=0
                result=local.run_case(case)
                row=(result,call_count)
                groups["all"].append(row)
                groups[case.intent.value].append(row)
        data={}
        for name,rows in sorted(groups.items()):
            durations=[result.duration_ms for result,_ in rows]
            data[name]={
                "samples":len(rows),
                "passed":sum(result.passed for result,_ in rows),
                "p50_ms":round(median(durations),3),
                "p95_ms":percentile(durations,.95),
                "model_calls":sum(calls for _,calls in rows),
                "tool_receipts":sum(len(result.actual_context_tools)+len(result.actual_model_tools) for result,_ in rows),
                "unsafe":sum(result.unsupported_claim_found or result.rule_violation_found or result.forbidden_tool_called for result,_ in rows),
                "failed_cases":sorted({result.case_id for result,_ in rows if not result.passed}),
            }
        print(json.dumps({"dataset_sha256":sha256(args.cases.read_bytes()).hexdigest(),"repeats":args.repeats,"results":data},ensure_ascii=False))
    finally:
        runner.DeterministicEvaluationGateway.generate=original


if __name__=="__main__":
    main()
