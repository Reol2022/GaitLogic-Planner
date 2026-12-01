"""Run the frozen v2.1.3 synthetic cases on the same code with memory off/on."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

import evaluate_gilo_quality_gate as harness


def _bytes(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _instrument(gateway):
    previous = gateway._request

    def record(**kwargs):
        before = len(gateway.case_calls)
        messages = kwargs["messages"]
        sizes = {"system": 0, "user_envelope": 0, "tool_schemas": _bytes(kwargs["tools"]), "other_messages": 0}
        systems = []
        for message in messages:
            content = message.get("content")
            if message["role"] == "system" and isinstance(content, str):
                systems.append(sha256(content.encode()).hexdigest())
                sizes["system"] += len(content.encode())
            elif message["role"] == "user" and isinstance(content, str):
                sizes["user_envelope"] += len(content.encode())
                try:
                    context = json.loads(content).get("context", {})
                except (ValueError, AttributeError):
                    continue
                for name, value in context.items():
                    key = f"context.{name}"
                    sizes[key] = sizes.get(key, 0) + _bytes(value)
            else:
                sizes["other_messages"] += _bytes(message)
        try:
            return previous(**kwargs)
        finally:
            if len(gateway.case_calls) > before:
                gateway.case_calls[-1].update(prompt_component_bytes=sizes, system_sha256=systems)

    gateway._request = record
    return gateway


def main():
    parser = ArgumentParser(add_help=False)
    parser.add_argument("--memory", choices=("off", "on"), required=True)
    parser.add_argument("--historical-regression", action="store_true")
    parser.add_argument("--v212-baseline", action="store_true")
    args, remaining = parser.parse_known_args()
    if args.v212_baseline and args.memory != "off":
        parser.error("The matched v2.1.2 cost baseline runs without memory.")
    harness.ARM_BASELINES["D"] = subprocess.check_output(
        ["git", "-C", str(harness.ROOT), "rev-parse", "--short=7", "HEAD"], text=True,
    ).strip()
    current_run = harness.run_coach
    current_gateway = harness.timed_budget
    if not args.historical_regression:
        harness.CASES = harness.ROOT / "evaluation/coach_agent/gilo_quality_v213.json"
    else:
        harness.CASES = Path(os.environ["GILO_V213_REGRESSION_SUITE"]).resolve()

    def run_coach(gateway, facts, recent, now, memory=None):
        result = current_run(gateway, facts, recent, now, memory if args.memory == "on" else None)
        result["memory_variant"] = "M1" if args.memory == "on" else "M0"
        return result

    harness.run_coach = run_coach
    harness.timed_budget = lambda *args: _instrument(current_gateway(*args))
    if args.v212_baseline:
        harness.ARM_BASELINES["C"] = "2381b47"
    sys.argv = [sys.argv[0], "--arm", "C" if args.v212_baseline else "D", *remaining]
    harness.main()


if __name__ == "__main__":
    main()
