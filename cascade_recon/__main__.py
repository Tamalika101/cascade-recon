"""Command line.

Rules only:

    python -m cascade_recon run --bank examples/sample/bank.csv --ledger examples/sample/ledger.csv

Full cascade (rules, then the model stages in a funnel config):

    python -m cascade_recon run --bank ... --ledger ... --funnel benchmarks/configs/rules_decider_llm_local.json

Add --truth examples/sample/truth.csv to score the run against known answers.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from .engine import run_matching, write_results
from .evaluate import evaluate, format_report
from .models import MatchConfig
from .normalize import NormalizationError, load_mapping, normalize_file

HERE = Path(__file__).resolve().parent.parent


def cmd_run(args: argparse.Namespace) -> int:
    bank_res = normalize_file(args.bank, load_mapping(args.bank_mapping))
    ledger_res = normalize_file(args.ledger, load_mapping(args.ledger_mapping))
    issues = bank_res.issues + ledger_res.issues
    if issues:
        print(f"Validation failed: {NormalizationError(issues)}", file=sys.stderr)
        return 2

    period_end = date.fromisoformat(args.period_end) if args.period_end else None
    if args.funnel:
        from .funnel import load_config, run_funnel
        fc = load_config(args.funnel)
        print(f"Funnel: {fc.name}")
        result = run_funnel(bank_res.transactions, ledger_res.transactions, fc, period_end, args.truth)
    else:
        cfg = MatchConfig.from_dict(json.loads(Path(args.config).read_text())) if args.config else MatchConfig()
        result = run_matching(bank_res.transactions, ledger_res.transactions, cfg, period_end)
    write_results(result, Path(args.out))

    s = result.summary
    print(f"Matched {s['matched']['bank']}/{s['transactions']['bank']} bank and "
          f"{s['matched']['ledger']}/{s['transactions']['ledger']} ledger lines "
          f"({s['match_rate']:.1%}). By layer: {s['matches_by_layer']}")
    print(f"Exceptions: {s['exceptions']['by_suggested_bucket']}. "
          f"Unreconciled: bank {s['unreconciled_amount']['bank']:.2f}, "
          f"ledger {s['unreconciled_amount']['ledger']:.2f}")
    if result.usage:
        cost = sum(u.get("cost_usd", 0) for u in result.usage)
        secs = sum(u.get("latency_s", 0) for u in result.usage)
        print(f"Model calls: {len(result.usage)}, est. cost ${cost:.4f}, model time {secs:.1f}s")
    print(f"Results written to {args.out}/")

    if args.truth:
        ev = evaluate(result, args.truth)
        Path(args.out, "evaluation.json").write_text(json.dumps(ev, indent=2, default=str))
        print("\n" + format_report(ev))
    return 0


def main() -> None:
    ap = argparse.ArgumentParser(prog="cascade-recon",
                                 description="Cascade Reconciliation: tiered matching with cost-aware escalation")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="normalize, match and classify one reconciliation run")
    r.add_argument("--bank", required=True)
    r.add_argument("--ledger", required=True)
    r.add_argument("--bank-mapping", default=str(HERE / "mappings/bank_default.json"))
    r.add_argument("--ledger-mapping", default=str(HERE / "mappings/ledger_default.json"))
    g = r.add_mutually_exclusive_group()
    g.add_argument("--config", help="rules-only matching config JSON (defaults otherwise)")
    g.add_argument("--funnel", help="funnel config JSON: rules plus model stages")
    r.add_argument("--period-end", help="YYYY-MM-DD; defaults to the latest transaction date")
    r.add_argument("--out", default="results")
    r.add_argument("--truth", help="truth.csv to score the run against")
    args = ap.parse_args()
    sys.exit(cmd_run(args))


if __name__ == "__main__":
    main()
