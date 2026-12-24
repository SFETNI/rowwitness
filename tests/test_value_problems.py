import random
import unittest

import numpy as np
import pandas as pd

from benchmark.value_problems import PARTIAL, VALUE_PROBLEMS

TINY_CASES = 30
DAY = 86_400


def frame(columns, rows):
    """A frame with int64 numbers and object text, from column names and row tuples."""
    data = {}
    for i, name in enumerate(columns.split()):
        values = [row[i] for row in rows]
        data[name] = np.array(values, dtype=object if isinstance(values[0], str) else "int64")
    return pd.DataFrame(data)


def some(rng, pool):
    return rng.sample(pool, rng.randint(1, len(pool)))


def left_rows(rng, *pools):
    count = rng.randint(1, 4)
    return [(i, *(rng.choice(pool) for pool in pools)) for i in range(1, count + 1)]


def tiny(name, rng):
    if name == "samples":
        codes = ["OSL01", "BRN02", "ATH03", "LUX04", "KRT05"]
        left = left_rows(rng, codes + ["LAB-" + c for c in codes])
        return (frame("sample_id site", left),
                frame("site city", [(c, rng.choice("xy")) for c in codes]))
    if name == "devices":
        keys, versions = ["a", "b", "c"], ["1.2", "1.9", "1.10", "9.0", "10.0", "0.0"]
        right = [(k, v) for k in some(rng, keys) for v in rng.sample(versions, rng.randint(1, 2))]
        return (frame("device_id device", list(enumerate(some(rng, keys), 1))),
                frame("device version", right))
    if name == "deliveries":
        blocks, flats = [1, 2, 6], [1, 2, 101, 501]
        doors = some(rng, [(b, f) for b in blocks for f in flats])
        right = [(b, f, f"r{b}-{f}") for b, f in doors]
        return (frame("delivery_id block flat", left_rows(rng, blocks, flats)),
                frame("block flat resident", right))
    if name == "checkouts":
        spans = [0, 1, 3600, 3601, DAY - 1, DAY, DAY + 1, 2 * DAY + 5, 30 * DAY]
        left = [(i, tool, start, start + rng.choice(spans))
                for i, tool, start in left_rows(rng, ["a", "b"], [0, 7, 5000])]
        return (frame("checkout_id tool out_at back_at", left),
                frame("tool hourly_fee", [("a", 1), ("b", rng.choice([2, 500]))]))
    if name == "parcels":
        weights = [1, 500, 501, 5000, 5001, 20_000, 20_001, 25_000, 25_001, 30_000]
        right = [(k, band, rng.randint(1, 9)) for k in "ab"
                 for band in ["small", "medium", "large"]]
        return (frame("parcel_id carrier grams", left_rows(rng, ["a", "b"], weights)),
                frame("carrier band fee", right))
    right = [(k, rng.choice([0, 5, 100_000_000])) for k in some(rng, ["a", "b"])]
    return (frame("expense_id employee cents",
                  left_rows(rng, ["a", "b", "c"], [1, 5, 6, 100_000_000])),
            frame("employee limit_cents", right))


def valid_cases(name, count, seed=None):
    rng, found = random.Random(name if seed is None else seed), 0
    while found < count:
        left, right = tiny(name, rng)
        if VALUE_PROBLEMS[name].is_valid(left, right):
            found += 1
            yield left, right


def disagreements(name, count):
    """Compare check with judge on tiny inputs; return the number of pipeline failures."""
    p = VALUE_PROBLEMS[name]
    failures = 0
    for left, right in valid_cases(name, count):
        for run in (p.pipeline, PARTIAL.get(name, p.fixed), p.fixed):
            out = run(left.copy(), right.copy())

            def cached(a, b):
                return out

            got, other = p.check(left, right, cached), p.judge(left, right, cached)
            if got != other or (run is p.fixed and got != "pass"):
                raise AssertionError(f"{name}: {got} / {other}\n{left}\n{right}\n{out}")
            failures += run is p.pipeline and got != "pass"
    return failures


def responsible(name, left, right):
    """How many left rows or keys can make the pipeline fail."""
    if name == "samples":
        return int(left.site.str[-5:].str[0].isin(list("LAB")).sum())
    if name == "devices":
        double = right.version.str.fullmatch(r"\d\d\..*|.*\.\d\d")
        return right.device[double].nunique()
    if name == "deliveries":
        door = right.block * 100 + right.flat
        return int((left.block * 100 + left.flat).isin(door[door.duplicated()]).sum())
    if name == "checkouts":
        return int((left.back_at - left.out_at >= DAY).sum())
    return int((left.grams > 20_000).sum())


def changed(table, column, value):
    out = table.copy()
    out.loc[out.index[0], column] = value
    return out


def repeated(table):
    return pd.concat([table, table.iloc[:1]], ignore_index=True)


def violations(name, left, right):
    """Pairs that each break one specific rule."""
    common = [(left, right.iloc[:0]), (left.iloc[:0], right), (left, right.assign(extra=1)),
              (repeated(left), right), (left, repeated(right))]
    if name == "samples":
        specific = [(changed(left, "site", "ZZZ99x"), right),
                    (changed(left, "site", "LAB-QQQ00"), right.iloc[:1]),
                    (left, changed(right, "site", "ab123"))]
    elif name == "devices":
        specific = [(left, changed(right, "version", "1.05")),
                    (left, changed(right, "version", "100.0")),
                    (left, changed(right, "device", "none"))]
    elif name == "deliveries":
        specific = [(changed(left, "flat", 1000), right), (changed(left, "block", 0), right),
                    (left, changed(right, "flat", 0))]
    elif name == "checkouts":
        row = left.iloc[:1].assign(out_at=10, back_at=9)
        specific = [(row, right), (row.assign(back_at=30 * DAY + 11), right),
                    (changed(left, "tool", "none"), right),
                    (left, changed(right, "hourly_fee", 501))]
    elif name == "parcels":
        specific = [(changed(left, "grams", 30_001), right), (left, right.iloc[1:]),
                    (left, changed(right, "band", "huge")),
                    (changed(left, "carrier", "none"), right)]
    else:
        specific = [(changed(left, "cents", 0), right),
                    (left, changed(right, "limit_cents", -1)),
                    (changed(left, "employee", "m\u00e9"), right)]
    return common + specific


class ValueProblemTests(unittest.TestCase):
    def test_registry(self):
        self.assertEqual(len(VALUE_PROBLEMS), 6)
        self.assertEqual(set(PARTIAL), {n for n, p in VALUE_PROBLEMS.items() if p.label})
        self.assertEqual(len(PARTIAL), 5)
        for name, p in VALUE_PROBLEMS.items():
            self.assertEqual((name, p.held_out), (p.left, True))

    def test_full_data(self):
        for name, p in VALUE_PROBLEMS.items():
            for seed in (0, 1):
                with self.subTest(problem=name, seed=seed):
                    left, right = p.make_data(seed)
                    self.assertEqual(len(left), 20_000)
                    self.assertTrue(5_000 <= len(right) <= 40_000, len(right))
                    self.assertEqual(left.iloc[:, 0].dtype, np.int64)
                    self.assertTrue(left.iloc[:, 0].is_unique)
                    for table, domains in ((left, p.domains[p.left]),
                                           (right, p.domains[p.right])):
                        self.assertEqual(set(domains), set(table.columns))
                        for column in table:
                            self.assertIn(table[column].dtype, (np.int64, object))
                            if table[column].dtype == object:
                                self.assertTrue(all(type(v) is str for v in table[column]))
                    self.assertTrue(p.is_valid(left, right))
                    self.assertEqual(p.check(left, right, p.pipeline), p.label or "pass")
                    self.assertEqual(p.check(left, right, p.fixed), "pass")
                    if p.label:
                        self.assertEqual(p.check(left, right, PARTIAL[name]), p.label)
                        self.assertIn(responsible(name, left, right), range(1, 6))

    def test_judge_on_full_data(self):
        for name, p in VALUE_PROBLEMS.items():
            with self.subTest(problem=name):
                left, right = p.make_data(0)
                self.assertEqual(p.judge(left, right, p.pipeline), p.label or "pass")

    def test_partial_repairs_some_failures(self):
        for name, partial in PARTIAL.items():
            p = VALUE_PROBLEMS[name]
            with self.subTest(problem=name):
                self.assertTrue(any(
                    p.check(a, b, p.pipeline) != "pass" and p.check(a, b, partial) == "pass"
                    for a, b in valid_cases(name, 500, seed=1)))

    def test_check_and_judge_agree_on_tiny_inputs(self):
        for name, p in VALUE_PROBLEMS.items():
            with self.subTest(problem=name):
                failures = disagreements(name, TINY_CASES)
                self.assertEqual(failures > 0, p.label is not None)

    def test_validity_rejects_violations(self):
        for name, p in VALUE_PROBLEMS.items():
            left, right = p.make_data(0)
            for i, (bad_left, bad_right) in enumerate(violations(name, left, right)):
                with self.subTest(problem=name, violation=i):
                    self.assertFalse(p.is_valid(bad_left, bad_right))


if __name__ == "__main__":
    unittest.main()
