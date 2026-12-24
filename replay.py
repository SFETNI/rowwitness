"""Replay the two tiny synthetic examples. No original data or generator needed."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from pandas.testing import assert_frame_equal

from joins import by_sale_time, keep_latest, plain_join


def check_case(fn, case):
    actual = fn(pd.DataFrame(case["sales"]), pd.DataFrame(case["prices"]))
    expected = pd.DataFrame(case["expected"])
    if set(expected.columns) != set(actual.columns):
        raise AssertionError("Unexpected columns")
    actual = actual[list(expected.columns)].sort_values("ticket").reset_index(drop=True)
    assert_frame_equal(actual, expected.sort_values("ticket").reset_index(drop=True), check_exact=True)


def cases():
    path = Path(__file__).parent / "examples" / "cases.json"
    return json.loads(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    for n, case in enumerate(cases(), 1):
        for fn in (plain_join, keep_latest, by_sale_time):
            try:
                check_case(fn, case)
            except AssertionError:
                print(f"Case {n}  {fn.__name__:16}  FAIL")
            else:
                print(f"Case {n}  {fn.__name__:16}  PASS")
