"""Run the comparison described in docs/hypothesis-comparison.md.

    python -B benchmark/run.py --set dev       tune on the three development problems
    python -B benchmark/run.py --set all --out benchmark/results.json
"""
from __future__ import annotations

import argparse
import functools
import json
import os
import platform
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from benchmark.approaches import APPROACHES, MAX_CHECKS, MAX_SECONDS, run_one  # noqa: E402
from benchmark.problems import PROBLEMS  # noqa: E402


@functools.lru_cache(maxsize=None)
def source(name):
    return PROBLEMS[name].make_data()


def work(task):
    name, approach, number = task
    return run_one(PROBLEMS[name], approach, number, source(name))


def table(records):
    lines = ["| Problem | Approach | Success | Shareable | Rows (median) | Checks (median) | "
             "Seconds (median) | Why not |", "|---|---|---:|---:|---:|---:|---:|---|"]
    for name in dict.fromkeys(r["problem"] for r in records):
        for approach in APPROACHES:
            runs = [r for r in records if (r["problem"], r["approach"]) == (name, approach)]
            if not runs:
                continue
            won = [r for r in runs if r["success"]]
            rows = f"{statistics.median(sum(r['rows']) for r in won):g}" if won else ""
            why = sorted({r.get("export_refused") or r["stopped"] or "nothing found"
                          for r in runs if not r["shareable"]})
            lines.append(f"| {name} | {approach} | {len(won)}/{len(runs)} | "
                         f"{sum(r['shareable'] for r in runs)}/{len(runs)} | {rows} | "
                         f"{statistics.median(r['checks'] for r in runs):g} | "
                         f"{statistics.median(r['seconds'] for r in runs):.1f} | {', '.join(why)} |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--set", choices=["dev", "all"], default="dev")
    parser.add_argument("--runs", type=int, default=20)
    parser.add_argument("--processes", type=int, default=4)
    parser.add_argument("--out", type=Path, help="new JSON file for the raw records")
    args = parser.parse_args()
    if args.out and args.out.exists():
        parser.error("the output file already exists")
    names = [n for n, p in PROBLEMS.items() if args.set == "all" or not p.held_out]
    tasks = [(n, a, i) for i in range(args.runs) for n in names for a in APPROACHES]
    started = time.perf_counter()
    with ProcessPoolExecutor(args.processes) as pool:
        records = list(pool.map(work, tasks))
    order = {key: i for i, key in enumerate([*names, *APPROACHES])}
    records.sort(key=lambda r: (order[r["problem"]], order[r["approach"]], r["run"]))
    print(table(records))
    print(f"\n{len(records)} runs in {time.perf_counter() - started:.0f} s")
    if args.out:
        about = {"python": platform.python_version(), "system": platform.system(),
                 **{p: version(p) for p in ("pandas", "numpy", "hypothesis")}, "cpus": os.cpu_count(),
                 "processes": args.processes, "max_checks": MAX_CHECKS, "max_seconds": MAX_SECONDS}
        args.out.write_text(json.dumps({"about": about, "records": records}, indent=1) + "\n",
                            encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
