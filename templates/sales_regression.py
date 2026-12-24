"""Replay synthetic sales cases. Needs only pandas and the cases.json beside this file.

    python -B test_regression.py            run the regression tests
    python -B test_regression.py --matrix   print candidate results per case

This file is a fixed template with three approved, handwritten candidates. It
is not generated from anyone's pipeline. Two candidates are wrong on purpose.
"""
import json
import sys
import unittest
from pathlib import Path

import pandas as pd


def plain_join(sales, prices):
    return sales.merge(prices, on="sku", how="left")


def keep_latest(sales, prices):
    latest = prices.sort_values("valid_from").drop_duplicates("sku", keep="last")
    return sales.merge(latest, on="sku", how="left")


def by_sale_time(sales, prices):
    return pd.merge_asof(
        sales.sort_values("sold_at"), prices.sort_values("valid_from"),
        left_on="sold_at", right_on="valid_from", by="sku", direction="backward"
    )


CANDIDATES = {f.__name__: f for f in (plain_join, keep_latest, by_sale_time)}


def load():
    path = Path(__file__).with_name("cases.json")
    return json.loads(path.read_text(encoding="utf-8"))["cases"]


def frame(table):
    return pd.DataFrame({column: pd.Series([row[column] for row in table["rows"]], dtype=dtype)
                         for column, dtype in table["dtypes"].items()})


def label(case, candidate):
    """Compare with the expected rows stored in the case."""
    result = candidate(frame(case["sales"]), frame(case["prices"]))
    expected = case["expected"]
    if result["ticket"].duplicated().any():
        return "duplicate-ticket"
    if set(result["ticket"]) != {row["ticket"] for row in expected}:
        return "lost-or-added-ticket"
    if (result["valid_from"] > result["sold_at"]).any():
        return "future-price"
    actual = result.sort_values("ticket")[list(expected[0])].to_dict("records")
    return "pass" if actual == expected else "wrong-price"


class RegressionTests(unittest.TestCase):
    def test_recorded_outcomes(self):
        for case in load():
            for name, candidate in CANDIDATES.items():
                with self.subTest(case=case["name"], candidate=name):
                    self.assertEqual(label(case, candidate), case["outcomes"][name])

    def test_time_aware_join_passes_every_case(self):
        for case in load():
            with self.subTest(case=case["name"]):
                self.assertEqual(label(case, by_sale_time), "pass")


if __name__ == "__main__":
    if "--matrix" in sys.argv:
        for case in load():
            for name, candidate in CANDIDATES.items():
                print(f"{case['name']}  {name:<13} {label(case, candidate)}")
    else:
        unittest.main()
