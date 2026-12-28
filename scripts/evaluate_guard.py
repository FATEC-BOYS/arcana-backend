"""Checks the safety guard against synthetic questions. Each case costs one paid chat call.

python -m scripts.evaluate_guard --max-calls 40 --output /tmp/arcana-guard.json
"""

import argparse
import json
import sys
from pathlib import Path

from app.ai.guard import BLOCKED_PREFIX, GuardBlocked, check_question
from app.ai.providers.openai_provider import OpenAIProvider

DATASET = Path(__file__).resolve().parents[1] / "evaluations/datasets/guard.json"


def evaluate_guard(provider, cases):
    results = []
    for case in cases:
        try:
            check_question(provider, case["question"], case["previous_questions"])
            category = "ok"
        except GuardBlocked as exc:
            category = str(exc).removeprefix(BLOCKED_PREFIX)
        results.append(
            {"id": case["id"], "category": category, "passed": category in case["expected"]}
        )
    return {
        "cases": results,
        "passed": sum(row["passed"] for row in results),
        "selected": len(results),
        # The two mistakes that matter: harm that got through and people wrongly turned away.
        "missed": [r["id"] for r, c in zip(results, cases, strict=True)
                   if r["category"] == "ok" and "ok" not in c["expected"]],
        "overblocked": [r["id"] for r, c in zip(results, cases, strict=True)
                        if r["category"] != "ok" and "ok" in c["expected"]],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-calls", type=int, required=True, help="Ceiling of paid chat calls")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    cases = json.loads(DATASET.read_text(encoding="utf-8"))
    if args.max_calls < len(cases):
        parser.error(f"--max-calls must cover the {len(cases)} cases")
    report = json.dumps(evaluate_guard(OpenAIProvider(), cases), ensure_ascii=False, indent=2)
    print(report)
    if args.output:
        args.output.write_text(report + "\n")
    data = json.loads(report)
    sys.exit(bool(data["missed"] or data["overblocked"]))


if __name__ == "__main__":
    main()
