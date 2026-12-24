"""Rerun the Hypothesis results that the verdict rests on, without harvested constants.

Hypothesis collects literals from local source files and tries them as inputs. In the main run it
could read ``problems.py``, which also builds the data. This turns that feature off completely,
which is stricter than real use, where it could still read the pipeline under test.

    python -B benchmark/sensitivity.py --out benchmark/sensitivity.json
"""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hypothesis.internal.conjecture import providers  # noqa: E402

from benchmark.run import table, work  # noqa: E402

NOTHING = providers.Constants()
providers._get_local_constants = lambda: NOTHING  # private name, checked with Hypothesis 6.178.0

EXPERT = ["shipments", "sales", "bookings", "trips", "orders", "tickets", "usage", "accounts"]
TASKS = [(n, a, i) for a, names in (("H-schema", EXPERT[:4]), ("H-expert", EXPERT))
         for i in range(20) for n in names]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("the output file already exists")
    with ProcessPoolExecutor(6) as pool:
        records = sorted(pool.map(work, TASKS), key=lambda r: EXPERT.index(r["problem"]))
    print(table(records))
    args.out.write_text(json.dumps({"records": records}, indent=1) + "\n", encoding="utf-8",
                        newline="\n")


if __name__ == "__main__":
    main()
