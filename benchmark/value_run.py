"""Run the evaluation described in docs/export-plan.md.

    python -B benchmark/value_run.py --set dev       tune on the three bugs refused before
    python -B benchmark/value_run.py --set all --out benchmark/value_results.json
"""
from __future__ import annotations

import argparse
import dataclasses
import functools
import json
import platform
import statistics
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pandas as pd
from hypothesis import strategies as st
from hypothesis.errors import Unsatisfiable
from hypothesis.internal.conjecture import providers

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from benchmark.approaches import LimitReached, Meter, rowwitness  # noqa: E402
from benchmark.problems import PROBLEMS  # noqa: E402
from benchmark.public_lists import LISTS  # noqa: E402
from rowwitness import (PASS, Alias, Choose, Rank, Refusal, blocking_columns,  # noqa: E402
                        find_substitution, from_payload, to_payload, verify)

try:
    from benchmark.value_experts import VALUE_EXPERTS
    from benchmark.value_problems import PARTIAL, VALUE_PROBLEMS
except ImportError:  # not written yet, only the development set works
    VALUE_EXPERTS, PARTIAL, VALUE_PROBLEMS = {}, {}, {}

# Hypothesis must not read the bugs from the source files next to it. See sensitivity.py.
NOTHING = providers.Constants()
providers._get_local_constants = lambda: NOTHING  # private name, checked with Hypothesis 6.178.0

REFUSED_BEFORE = ["orders", "tickets", "usage"]
MAX_ATTEMPTS = 500
ALL = PROBLEMS | VALUE_PROBLEMS


def public_lists(problem):
    """The blind lists are written per column. Columns with one domain share the first list."""
    result = {}
    for table, columns in problem.domains.items():
        for column, domain in columns.items():
            values = LISTS[problem.name].get(f"{table}.{column}")
            if values:
                result.setdefault(domain, tuple(values))
    return result


def checker(problem):
    return lambda left, right: problem.check(left, right, problem.pipeline)


def reloaded(problem, tables):
    """The case after a JSON round trip, if the failure and the correct repair both hold."""
    payload = json.loads(json.dumps([to_payload(t) for t in tables]))
    case = [from_payload(p) for p in payload]
    verify(*case, checker(problem), problem.is_valid, expected=problem.label)
    good = (problem.judge(*case, problem.pipeline) == problem.label
            and problem.judge(*case, problem.fixed) == PASS)
    return case if good else None


def share(problem, case, source):
    """What a user would do: plain rules, then lists where needed, then lists everywhere."""
    names = problem.left, problem.right
    tables, source = dict(zip(names, case)), dict(zip(names, source))
    lists, check = public_lists(problem), checker(problem)

    def rules(chosen):
        return {t: {c: Choose(d, lists[d]) if d in chosen
                    else Alias(d, f"new_{d}_") if tables[t][c].dtype == object else Rank(d)
                    for c, d in problem.domains[t].items()} for t in names}

    counts = {}
    for t in names:
        for c, d in problem.domains[t].items():
            counts.setdefault(d, set()).update(tables[t][c].tolist())
    blocked = {problem.domains[t][c] for t, c in
               (name.split(".", 1) for name in
                blocking_columns(tables, rules(()), check, problem.is_valid, problem.label))}
    enough = {d for d in lists if len(counts[d]) <= len(lists[d])}
    stages = [("plain", set())]
    if blocked and blocked <= enough:
        stages.append(("blocking", blocked))
    if enough and enough != blocked:
        stages.append(("all lists", enough))
    left, reason = MAX_ATTEMPTS, None
    for stage, chosen in stages:
        try:
            found = find_substitution(tables, rules(chosen), check, problem.is_valid, problem.label,
                                      source=source, max_attempts=left)
        except Refusal as refusal:
            reason = refusal.reason
            if reason == "budget-exhausted":
                break
            continue
        return {"stage": stage, "attempts": found.attempts, "public_values": found.public_values,
                "blocked": sorted(blocked)}, tuple(found.tables.values())
    return {"refused": reason, "blocked": sorted(blocked)}, None


def run_rowwitness(problem, number, source):
    record = {}

    def one_case(target):
        meter = Meter(target)
        try:
            rowwitness(target, meter, source, number)
        except LimitReached as limit:
            return {"stopped": f"limit: {limit}"}, None
        except Refusal as refusal:
            return {"stopped": f"refused: {refusal.reason}"}, None
        details, tables = share(target, meter.best, source)
        details |= {"rows": [len(t) for t in meter.best], "checks": meter.checks}
        return details, tables and reloaded(target, tables)

    details, first = one_case(problem)
    record |= details | {"shareable": first is not None}
    partial = PARTIAL.get(problem.name)
    if first is not None and partial:
        accepted = problem.check(*first, partial) == PASS
        record["partial_passes_first_case"] = accepted
        if accepted:
            details, second = one_case(dataclasses.replace(problem, pipeline=partial))
            record["second_case"] = details | {
                "shareable": second is not None and problem.check(*second, partial) != PASS}
    return record


def vocabulary_tables(problem, source):
    """The generic generator of approaches.py, with the public lists where there are any."""
    number = st.integers(0, 10) | st.integers(0, 2**31) | st.integers(-2**63, 2**63 - 1)
    text = st.text(st.characters(min_codepoint=32, max_codepoint=126), min_size=1, max_size=20)
    lists = public_lists(problem)

    def cell(name, column, frame):
        values = lists.get(problem.domains[name][column])
        generic = number if frame[column].dtype.kind == "i" else text
        return st.sampled_from(values) if values else generic

    @st.composite
    def tables(draw):
        names, keys = (problem.left, problem.right), (problem.left_key, problem.right_key)
        pool = draw(st.lists(cell(names[0], keys[0], source[0]), min_size=1, max_size=5, unique=True))
        result = []
        for name, frame, key in zip(names, source, keys):
            row = {c: cell(name, c, frame) for c in frame} | {key: st.sampled_from(pool)}
            rows = draw(st.lists(st.fixed_dictionaries(row), min_size=1, max_size=30))
            table = pd.DataFrame({c: pd.Series([r[c] for r in rows], dtype=frame[c].dtype)
                                  for c in frame})
            if name == problem.left:
                table[frame.columns[0]] = np.arange(1, len(rows) + 1)
            result.append(table)
        return tuple(result)

    return tables()


def run_hypothesis(problem, strategy, number):
    meter, stopped = Meter(problem), None
    try:
        meter.search(strategy, number)
    except LimitReached as limit:
        stopped = f"limit: {limit}"
    except Unsatisfiable:
        stopped = "no valid input built"
    case = None
    if meter.best is not None:
        try:
            case = reloaded(problem, meter.best)
        except Refusal as refusal:
            stopped = f"refused: {refusal.reason}"
    return {"stopped": stopped, "shareable": case is not None, "checks": meter.checks,
            "validity_calls": meter.validity_calls,
            "rows": [len(t) for t in meter.best] if meter.best else None}


@functools.lru_cache(maxsize=None)
def source(name):
    return ALL[name].make_data()


def work(task):
    name, approach, number = task
    problem, data, started = ALL[name], source(name), time.perf_counter()
    try:
        if approach == "RowWitness":
            record = run_rowwitness(problem, number, data)
        elif approach == "H-vocab":
            record = run_hypothesis(problem, vocabulary_tables(problem, data), number)
        else:
            record = run_hypothesis(problem, VALUE_EXPERTS[name], number)
    except Exception as error:
        record = {"stopped": f"crashed: {type(error).__name__}: {error}", "shareable": False}
    return {"problem": name, "approach": approach, "run": number,
            "seconds": round(time.perf_counter() - started, 3)} | record


def separate_process(batch):
    """Run a batch in its own Python. Shared process pools crashed at random on Windows."""
    done = subprocess.run([sys.executable, "-B", __file__, "--batch", json.dumps(batch)],
                          capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        raise RuntimeError(f"batch {batch[0]} failed:\n{done.stderr[-2000:]}")
    return json.loads(done.stdout.splitlines()[-1])


def table(records):
    lines = ["| Problem | Approach | Shareable | Rows (median) | Seconds (median) | How or why not |",
             "|---|---|---:|---:|---:|---|"]
    for name, approach in dict.fromkeys((r["problem"], r["approach"]) for r in records):
        runs = [r for r in records if (r["problem"], r["approach"]) == (name, approach)]
        rows = [sum(r["rows"]) for r in runs if r["shareable"]]
        how = sorted({str(r.get("stage") or r.get("refused") or r.get("stopped") or
                          ("found" if r["shareable"] else "nothing found")) for r in runs})
        lines.append(f"| {name} | {approach} | {len(rows)}/{len(runs)} | "
                     f"{statistics.median(rows) if rows else '':} | "
                     f"{statistics.median(r['seconds'] for r in runs):.1f} | {', '.join(how)} |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--set", choices=["dev", "all"], default="dev")
    parser.add_argument("--runs", type=int, default=20)
    parser.add_argument("--processes", type=int, default=4)
    parser.add_argument("--out", type=Path, help="new JSON file for the raw records")
    parser.add_argument("--batch", type=json.loads, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.batch:
        return print(json.dumps([work(task) for task in args.batch]))
    if args.out and args.out.exists():
        parser.error("the output file already exists")
    if args.set == "all" and not VALUE_PROBLEMS:
        parser.error("the new problems are missing")
    names = REFUSED_BEFORE if args.set == "dev" else list(ALL)
    batches = [[(n, a, i) for i in range(first, min(first + 5, args.runs))]
               for first in range(0, args.runs, 5) for n in names
               for a in ("RowWitness", "H-vocab", "H-expert")
               if a != "H-expert" or n in VALUE_EXPERTS]
    started = time.perf_counter()
    with ThreadPoolExecutor(args.processes) as pool:
        records = [r for batch in pool.map(separate_process, batches) for r in batch]
    records.sort(key=lambda r: (names.index(r["problem"]), r["approach"], r["run"]))
    print(table(records))
    print(f"\n{len(records)} runs in {time.perf_counter() - started:.0f} s")
    if args.out:
        about = {"python": platform.python_version(), "processes": args.processes,
                 **{p: version(p) for p in ("pandas", "numpy", "hypothesis")}}
        args.out.write_text(json.dumps({"about": about, "records": records}, indent=1) + "\n",
                            encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
