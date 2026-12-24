"""Sales example: find case A, see a repair pass it and still fail, find case B.

    python -B sales_demo.py --out out/sales

All data is invented. This adapter owns every sales-specific name and rule.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict
from pathlib import Path

from demo import Tables, expected, make_data, outcome
from joins import by_sale_time, keep_latest, plain_join
from rowwitness import (PASS, Alias, Link, Rank, Refusal, from_payload, reduce_tables,
                        require_absent, substitute, to_payload, verify, write_new_directory)

LINK = Link("sales", "prices", "sku", "sku")
RULES = {
    "sales": {"ticket": Rank("ticket"), "sku": Alias("sku", "item_"), "sold_at": Rank("time")},
    "prices": {"sku": Alias("sku", "item_"), "valid_from": Rank("time"), "price": Rank("price", 10)},
}
FAILURES = {"duplicate-ticket", "lost-or-added-ticket", "future-price", "wrong-price"}
CANDIDATES = {f.__name__: f for f in (plain_join, keep_latest, by_sale_time)}
TEMPLATE = Path(__file__).parent / "templates" / "sales_regression.py"
EXPORT_README = """# Synthetic sales regression cases

Run from this directory, with pandas installed:

    python -B test_regression.py
    python -B test_regression.py --matrix

**Review before sharing.** Cell values were replaced, but column names, row
counts, orderings and which rows match are real structure and can be sensitive.
Replacement is not anonymization. The recorded failure label matches the original
label. That does not prove both failures have the same root cause.
"""


def is_valid(sales, prices):
    """Unique tickets, unambiguous price history, and a known price for every sale."""
    if sales.empty or prices.empty or sales["ticket"].duplicated().any():
        return False
    if prices.duplicated(["sku", "valid_from"]).any():
        return False
    first = sales["sku"].map(prices.groupby("sku")["valid_from"].min())
    return bool((first <= sales["sold_at"]).all())


def make_check(candidate):
    """The candidate gets its own copies, so it cannot edit what it is judged against."""
    def check(sales, prices):
        return outcome(Tables(sales, prices), lambda s, p: candidate(s.copy(), p.copy()))
    return check


def scan_expected(sales, prices):
    """Expected rows by reading each history in plain Python, without any join."""
    rows = []
    for sale in sales.to_dict("records"):
        history = [p for p in prices.to_dict("records")
                   if p["sku"] == sale["sku"] and p["valid_from"] <= sale["sold_at"]]
        best = max(history, key=lambda p: p["valid_from"])
        rows.append({**sale, "valid_from": best["valid_from"], "price": best["price"]})
    return sorted(rows, key=lambda row: row["ticket"])


def build_case(name, reduction, candidate, source):
    """Substitute, serialize, reload, and require the same failure after each step."""
    if reduction.label not in FAILURES:
        raise Refusal("unapproved-label", "only known failure labels may be exported")
    check = make_check(candidate)
    synthetic = substitute(reduction.tables, RULES, source=source)
    verify(*synthetic.values(), check, is_valid, expected=reduction.label)
    payload = json.loads(json.dumps({k: to_payload(t) for k, t in synthetic.items()}, allow_nan=False))
    reloaded = {k: from_payload(p) for k, p in payload.items()}
    if not all(table.equals(reloaded[key]) for key, table in synthetic.items()):
        raise Refusal("serialization-changed", "the reloaded tables differ")
    verify(*reloaded.values(), check, is_valid, expected=reduction.label)
    rows = scan_expected(**reloaded)
    reference = expected(Tables(**reloaded)).sort_values("ticket")
    if reference[list(rows[0])].to_dict("records") != rows:
        raise Refusal("reference-disagreement", "two expected-result calculations differ")
    return {"name": name, "failure": reduction.label, **payload, "expected": rows}


def case_tables(case):
    return from_payload(case["sales"]), from_payload(case["prices"])


def repair_loop(source, candidates=CANDIDATES, max_evaluations=1000):
    """Try candidates in order. Each new failure on the full data becomes a new case."""
    cases, log = [], []
    for name, candidate in candidates.items():
        check = make_check(candidate)
        caught = [c["name"] for c in cases
                  if verify(*case_tables(c), check, is_valid) != PASS]
        if caught:
            log.append({"candidate": name, "result": "rejected by " + ", ".join(caught)})
            continue
        started = time.perf_counter()
        if verify(source["sales"], source["prices"], check, is_valid) == PASS:
            log.append({"candidate": name, "result": "passes all cases and the full data"})
            continue
        reduction = reduce_tables(source, LINK, check, is_valid, max_evaluations=max_evaluations)
        case = build_case(f"case_{chr(ord('a') + len(cases))}", reduction, candidate, source)
        cases.append(case)
        log.append({"candidate": name, "result": f"fails the full data, produced {case['name']}",
                    "failure": case["failure"], "counts": asdict(reduction.stats),
                    "rows": {k: len(t) for k, t in reduction.tables.items()},
                    "seconds": round(time.perf_counter() - started, 3)})
    return cases, log


def result_matrix(cases, source, candidates=CANDIDATES):
    inputs = {c["name"]: case_tables(c) for c in cases}
    inputs["full"] = source["sales"], source["prices"]
    return {name: {key: verify(*tables, make_check(f), is_valid) for key, tables in inputs.items()}
            for name, f in candidates.items()}


def export_files(cases, matrix):
    recorded = [{**case, "outcomes": {n: row[case["name"]] for n, row in matrix.items()}}
                for case in cases]
    return {"cases.json": json.dumps({"cases": recorded}, indent=2, allow_nan=False) + "\n",
            "test_regression.py": TEMPLATE.read_text(encoding="utf-8"),
            "README.md": EXPORT_README}


def main(argv=None):
    parser = argparse.ArgumentParser(description="RowWitness sales example on invented data")
    parser.add_argument("--out", type=Path, required=True, help="new directory for the export")
    parser.add_argument("--reverse", action="store_true", help="reverse the row order of both tables")
    parser.add_argument("--max-evaluations", type=int, default=1000)
    args = parser.parse_args(argv)
    try:
        require_absent(args.out)  # fail before the work, write_new_directory checks again
    except Refusal as refusal:
        print(f"Refused, nothing exported. {refusal}", file=sys.stderr)
        return 1
    source = make_data()._asdict()
    if args.reverse:
        source = {name: frame.iloc[::-1] for name, frame in source.items()}
    started = time.perf_counter()
    try:
        cases, log = repair_loop(source, max_evaluations=args.max_evaluations)
        matrix = result_matrix(cases, source)
        write_new_directory(args.out, export_files(cases, matrix))
    except Refusal as refusal:
        print(f"Refused, nothing exported. {refusal}", file=sys.stderr)
        return 1
    print(json.dumps({"input_rows": {k: len(t) for k, t in source.items()}, "steps": log,
                      "matrix": matrix, "seconds": round(time.perf_counter() - started, 3)}, indent=2))
    print(f"Exported for human review. Replay: python -B {args.out / 'test_regression.py'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
