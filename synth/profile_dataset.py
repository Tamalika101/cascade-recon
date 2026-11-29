#!/usr/bin/env python3
"""Measure the patterns in a bank + ledger pair, so the generator can be calibrated to it.

Point it at real data (an anonymised month of your own books, or a public dataset such as
BenchRec) and at a generated month, and compare the two reports side by side:

    python synth/profile_dataset.py --bank real/bank.csv --ledger real/ledger.csv \\
        --bank-mapping my_bank_mapping.json --ledger-mapping my_ledger_mapping.json
    python synth/profile_dataset.py --bank data/bank.csv --ledger data/ledger.csv

Without labels it reports what can be seen in the files: volumes, how often amounts repeat,
round amounts, reference and description coverage. With a labels file (one row per matched
pair, columns `bank_row,ledger_row`, 1-based data rows) it also reports date lags and the
share of one-to-many matches. A generated truth.csv works as a labels file too.

Prints JSON. Only aggregate statistics are printed, never individual transactions, so the
output is safe to share even when the input isn't.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from cascade_recon.normalize import load_mapping, normalize_file  # noqa: E402
from cascade_recon.text import clean  # noqa: E402


def side_stats(txns) -> dict:
    n = len(txns)
    if not n:
        return {"lines": 0}
    amounts = Counter(t.amount_cents for t in txns)
    repeated_lines = sum(c for c in amounts.values() if c > 1)
    days = sorted({t.txn_date for t in txns})
    return {
        "lines": n,
        "days_covered": (days[-1] - days[0]).days + 1,
        "lines_per_day": round(n / max(1, (days[-1] - days[0]).days + 1), 2),
        "inflow_share": round(sum(1 for t in txns if t.amount_cents > 0) / n, 3),
        "amount_median": round(statistics.median(abs(t.amount_cents) for t in txns) / 100, 2),
        "amount_p90": round(sorted(abs(t.amount_cents) for t in txns)[int(0.9 * (n - 1))] / 100, 2),
        "share_in_repeated_amounts": round(repeated_lines / n, 3),
        "largest_same_amount_group": max(amounts.values()),
        "share_whole_dollars": round(sum(1 for t in txns if t.amount_cents % 100 == 0) / n, 3),
        "share_whole_tens": round(sum(1 for t in txns if t.amount_cents % 1000 == 0) / n, 3),
        "share_with_reference": round(sum(1 for t in txns if t.reference_id) / n, 3),
        "share_with_description": round(sum(1 for t in txns if clean(t.description)) / n, 3),
        "description_words_median": statistics.median(len(clean(t.description).split()) for t in txns),
    }


def label_stats(bank, ledger, labels_path: Path) -> dict:
    b_by_row = {t.source_row: t for t in bank}
    l_by_row = {t.source_row: t for t in ledger}
    groups: dict[tuple, set] = defaultdict(set)   # connected bank/ledger rows
    with open(labels_path) as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        if "expected_outcome" in r and r["expected_outcome"] != "matched":
            continue
        brs = [int(x) for x in str(r.get("bank_row", "")).split(";") if x]
        lrs = [int(x) for x in str(r.get("ledger_row", r.get("ledger_rows", ""))).split(";") if x]
        if brs and lrs:
            groups[(tuple(brs), tuple(lrs))] = set()
    lags, shared_ref, one_to_many, exact_amount = [], 0, 0, 0
    for brs, lrs in groups:
        bs = [b_by_row[x] for x in brs if x in b_by_row]
        ls = [l_by_row[x] for x in lrs if x in l_by_row]
        if not bs or not ls:
            continue
        lags.append((min(b.txn_date for b in bs) - min(l.txn_date for l in ls)).days)
        if len(bs) > 1 or len(ls) > 1:
            one_to_many += 1
        if sum(b.amount_cents for b in bs) == sum(l.amount_cents for l in ls):
            exact_amount += 1
        if any(b.reference_id and b.reference_id in {l.reference_id for l in ls} for b in bs):
            shared_ref += 1
    n = len(lags)
    if not n:
        return {"matched_groups": 0}
    lag_counts = Counter(lags)
    return {
        "matched_groups": n,
        "share_one_to_many": round(one_to_many / n, 3),
        "share_exact_amount": round(exact_amount / n, 3),
        "share_shared_reference": round(shared_ref / n, 3),
        "lag_days_median": statistics.median(lags),
        "lag_days_p90": sorted(lags)[int(0.9 * (n - 1))],
        "lag_days_min": min(lags),
        "lag_days_max": max(lags),
        "lag_distribution": {str(k): round(v / n, 3) for k, v in sorted(lag_counts.items())},
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bank", required=True)
    ap.add_argument("--ledger", required=True)
    ap.add_argument("--bank-mapping", default=str(ROOT / "mappings/bank_default.json"))
    ap.add_argument("--ledger-mapping", default=str(ROOT / "mappings/ledger_default.json"))
    ap.add_argument("--labels", help="CSV of matched pairs (bank_row,ledger_row) or a generated truth.csv")
    args = ap.parse_args()

    bank = normalize_file(args.bank, load_mapping(args.bank_mapping))
    ledger = normalize_file(args.ledger, load_mapping(args.ledger_mapping))
    report = {
        "rows_rejected": {"bank": len(bank.issues), "ledger": len(ledger.issues)},
        "bank": side_stats(bank.transactions),
        "ledger": side_stats(ledger.transactions),
    }
    if args.labels:
        report["matches"] = label_stats(bank.transactions, ledger.transactions, Path(args.labels))
    print(json.dumps(report, indent=2, default=str))


if __name__ == "__main__":
    main()
