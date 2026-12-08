"""Run the three-configuration comparison and report accuracy + model spend.

    python -m agriconnect.evaluate

Compares model-only vs. retrieval vs. retrieval+tools on the same labeled
benchmark, scores accuracy per test slice, and estimates model spend by pricing
measured token usage at gpt-4o-mini rates. Writes agriconnect/data/eval_results.json
(read by the in-app /metrics dashboard) and prints a summary table.
"""
from __future__ import annotations
import json
import sys
import time
from pathlib import Path

from . import agent, benchmark, config, cost, db
from .benchmark import CASES, SLICES, score

RESULTS_PATH = Path(config.DATA_DIR) / "eval_results.json"

MODE_LABELS = {
    "model_only": "Model only",
    "retrieval": "Retrieval (RAG)",
    "full": "Retrieval + tools",
}


def _blank_slice_counts() -> dict:
    return {s: {"correct": 0, "total": 0} for s in SLICES}


def run() -> dict:
    db.init_db(reset=False)
    if not db.list_tenants():
        raise SystemExit("No data. Seed first:  python -m agriconnect.seed")

    per_mode: dict[str, dict] = {}
    for mode in agent.MODES:
        slices = _blank_slice_counts()
        correct = 0
        tokens_in = tokens_out = 0
        model_calls = 0
        for case in CASES:
            result = agent.respond(case["tenant"], case["question"], mode=mode)
            ok = score(result, case)
            slices[case["slice"]]["total"] += 1
            if ok:
                slices[case["slice"]]["correct"] += 1
                correct += 1
            tokens_in += result["tokens_in"]
            tokens_out += result["tokens_out"]
            if result["tokens_in"] or result["tokens_out"]:
                model_calls += 1

        total = len(CASES)
        spend = cost.cost_usd(tokens_in, tokens_out)
        per_mode[mode] = {
            "label": MODE_LABELS[mode],
            "accuracy": round(correct / total, 4),
            "correct": correct,
            "total": total,
            "by_slice": {
                s: {
                    "correct": slices[s]["correct"],
                    "total": slices[s]["total"],
                    "accuracy": round(slices[s]["correct"] / slices[s]["total"], 4)
                    if slices[s]["total"] else 0.0,
                }
                for s in SLICES
            },
            "cost": {
                "tokens_in": tokens_in,
                "tokens_out": tokens_out,
                "model_calls": model_calls,
                "total_usd": round(spend, 6),
                "usd_per_resolved": round(spend / correct, 6) if correct else 0.0,
            },
        }

    return {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "provider": config.PROVIDER,
        "model": cost.MODEL_NAME,
        "estimated": cost.ESTIMATED and config.PROVIDER != "openai",
        "n_cases": len(CASES),
        "slices": SLICES,
        "modes": list(agent.MODES),
        "results": per_mode,
    }


def _print(report: dict) -> None:
    print(f"\nAgriConnect evaluation  ({report['n_cases']} cases, "
          f"provider={report['provider']}, prices={report['model']}"
          f"{' estimated' if report['estimated'] else ''})\n")
    header = f"{'Configuration':<20}{'Overall':>9}" + "".join(f"{s[:9]:>11}" for s in SLICES)
    print(header)
    print("-" * len(header))
    for mode in report["modes"]:
        r = report["results"][mode]
        row = f"{r['label']:<20}{r['accuracy']*100:>7.0f}% "
        for s in SLICES:
            row += f"{r['by_slice'][s]['accuracy']*100:>9.0f}% "
        print(row)
    print("\nEstimated model spend (per full benchmark run):")
    print(f"{'Configuration':<20}{'Calls':>7}{'Tokens':>10}{'Spend USD':>12}{'USD/resolved':>14}")
    print("-" * 63)
    for mode in report["modes"]:
        c = report["results"][mode]["cost"]
        toks = c["tokens_in"] + c["tokens_out"]
        print(f"{report['results'][mode]['label']:<20}{c['model_calls']:>7}{toks:>10}"
              f"{c['total_usd']:>12.5f}{c['usd_per_resolved']:>14.6f}")
    if report["estimated"]:
        print("\n(Spend is ESTIMATED: the local run makes no real API calls; token")
        print(" usage is priced at gpt-4o-mini published rates.)")


def _got(result: dict) -> str:
    """Describe what the agent actually did, for a failing-case hint."""
    if result["handoff"]:
        return "handoff"
    if result["abstained"]:
        return "abstain"
    return "answer"


def print_cases(mode: str = "full") -> None:
    """Print every benchmark case with PASS / FAIL for one configuration.

        python -m agriconnect.evaluate --cases [mode]

    Shows the individual tests (passing and failing) behind the accuracy table.
    """
    db.init_db(reset=False)
    if not db.list_tenants():
        raise SystemExit("No data. Seed first:  python -m agriconnect.seed")

    print(f"\nPer-case results  |  configuration: {MODE_LABELS.get(mode, mode)}  "
          f"({len(CASES)} tests)\n")
    passed = 0
    last_slice = None
    for case in CASES:
        if case["slice"] != last_slice:
            last_slice = case["slice"]
            print(f"\n  [{last_slice}]")
        result = agent.respond(case["tenant"], case["question"], mode=mode)
        ok = score(result, case)
        passed += ok
        tag = "PASS" if ok else "FAIL"
        line = f"    {tag}  {case['id']:<4} {case['question'][:62]}"
        if not ok:
            line += f"   <- expected {case['outcome']}, got {_got(result)}"
        print(line)

    total = len(CASES)
    print(f"\n  {passed}/{total} passed, {total - passed} failed  "
          f"({round(100 * passed / total)}% in the '{mode}' configuration).")
    if total - passed:
        print("  (Failures are expected in weaker configurations and on the 'hard' "
              "stress slice - that contrast is the point.)")


def main() -> None:
    args = sys.argv[1:]
    if args and args[0] in ("--cases", "cases"):
        mode = args[1] if len(args) > 1 else "full"
        if mode not in agent.MODES:
            raise SystemExit(f"Unknown mode '{mode}'. Choose from: {', '.join(agent.MODES)}")
        print_cases(mode)
        return
    report = run()
    RESULTS_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    _print(report)
    print(f"\nSaved: {RESULTS_PATH}")


if __name__ == "__main__":
    main()
