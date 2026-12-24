import random
import unittest

import numpy as np
import pandas as pd

from benchmark import problems

PROBLEMS = problems.PROBLEMS
TINY_CASES = 30  # 300 per problem were checked once before the comparison was frozen


def frame(columns, rows):
    """A frame with int64 numbers and object text, from column names and row tuples."""
    data = {}
    for i, name in enumerate(columns):
        values = [row[i] for row in rows]
        text = bool(values) and isinstance(values[0], str)
        data[name] = np.array(values, dtype=object if text else "int64")
    return pd.DataFrame(data)


def some(rng, pool, low=1):
    return rng.sample(pool, rng.randint(low, len(pool)))


def left_rows(rng, *makers):
    return [(i, *(make() for make in makers)) for i in range(1, rng.randint(1, 5) + 1)]


def pick(rng, pool):
    return lambda: rng.choice(pool)


def tiny(name, rng):
    keys = ["a", "b", "c"]
    days = [0, 1, 2, 3649, 3650]
    if name == "shipments":
        right = [(k, rng.choice(["s", "t"]), p) for k in keys for p in some(rng, [1, 2, 9], 0)]
        return (frame(["shipment_id", "sku"], left_rows(rng, pick(rng, keys))),
                frame(["sku", "supplier", "priority"], right))
    if name == "sales":
        right = [(k, t, rng.randint(1, 3)) for k in keys for t in some(rng, [0, 1, 2, 3], 1)]
        return (frame(["ticket", "item", "sold_at"],
                      left_rows(rng, pick(rng, keys), pick(rng, [0, 1, 2, 3, 4]))),
                frame(["item", "valid_from", "price"], right))
    if name == "bookings":
        right = [(k, rng.choice(["FR", "DE"])) for k in some(rng, keys)]
        return (frame(["booking_id", "guest"], left_rows(rng, pick(rng, keys))),
                frame(["guest", "country"], right))
    if name == "trips":
        right = [(k, *sorted([rng.choice(days), rng.choice(days)])) for k in some(rng, keys)]
        return (frame(["trip_id", "vehicle", "day"],
                      left_rows(rng, pick(rng, keys), pick(rng, days))),
                frame(["vehicle", "valid_from", "valid_to"], right))
    if name == "orders":
        statuses = ["PAID", "PAID", "NEW", "UNPAID", "paid", "PAID ", "SHIPPED"]
        right = [(k, rng.choice(["n", "s"])) for k in keys]
        return (frame(["order_id", "customer", "status", "amount"],
                      left_rows(rng, pick(rng, keys), pick(rng, statuses),
                                pick(rng, [1, 2, 10_000]))),
                frame(["customer", "region"], right))
    if name == "tickets":
        codes = ["a", "A", " a", "a ", "b", "B ", "c d", "cd"]
        right = [(k, rng.choice(["g", "s"])) for k in rng.sample(codes, rng.randint(1, 3))]
        return (frame(["ticket_id", "client"], left_rows(rng, pick(rng, codes))),
                frame(["client", "tier"], right))
    if name == "usage":
        right = [(k, rng.choice([1, 3, 2148, 10_000])) for k in keys]
        return (frame(["reading_id", "meter", "units"],
                      left_rows(rng, pick(rng, keys), pick(rng, [0, 1, 999_999, 1_000_000]))),
                frame(["meter", "rate"], right))
    if name == "accounts":
        right = [(k, n) for k in some(rng, keys)
                 for n in range(rng.choice([1, 1, 2, 2, 50, 51, 55]))]
        return (frame(["account_id", "account"],
                      [(i, k) for i, k in enumerate(some(rng, keys), 1)]),
                frame(["account", "event_no"], right))
    right = [(k, rng.choice(days)) for k in some(rng, keys)]
    return (frame(["loan_id", "member", "day"], left_rows(rng, pick(rng, keys), pick(rng, days))),
            frame(["member", "joined"], right))


def responsible(name, left, right):
    """How many left rows or keys can make the pipeline fail."""
    if name == "shipments":
        many = right.sku[right.sku.duplicated()]
        return left.sku[left.sku.isin(many)].nunique()
    if name == "sales":
        pairs = left.merge(right, on="item")
        return pairs.item[pairs.sold_at < pairs.valid_from].nunique()
    if name == "bookings":
        return int((~left.guest.isin(right.guest)).sum())
    if name == "trips":
        return int((left.day == left.vehicle.map(right.set_index("vehicle").valid_to)).sum())
    if name == "orders":
        return int((left.status == "UNPAID").sum())
    if name == "tickets":
        normal = left.client.str.strip(" ").str.lower()
        known = normal.isin(right.client.str.lower())
        return int((known & ~left.client.isin(right.client)).sum())
    if name == "usage":
        cost = left.units * left.meter.map(right.set_index("meter").rate)
        return int((cost.groupby(left.meter).sum() > np.iinfo("int32").max).sum())
    sizes = right.account.value_counts()
    assert sizes[sizes <= 50].max() <= 5 and sizes[sizes > 50].between(55, 70).all()
    return int((sizes > 50).sum())


def changed(table, column, value):
    out = table.copy()
    out.loc[out.index[0], column] = value
    return out


def repeated(table):
    return pd.concat([table, table.iloc[:1]], ignore_index=True)


def violations(name, left, right):
    """Pairs that each break one specific rule."""
    empty = (left, right.iloc[:0])
    wider = (left, right.assign(extra=1))
    specific = {
        "shipments": lambda: [(left, repeated(right)), (left, changed(right, "priority", 10)),
                      (changed(left, "sku", "nowhere"), right)],
        "sales": lambda: [(left, repeated(right)), (changed(left, "sold_at", -1), right),
                  (left, changed(right, "price", 0))],
        "bookings": lambda: [(left, repeated(right)), (repeated(left), right),
                     (changed(left, "guest", ""), right)],
        "trips": lambda: [(changed(left, "day", 3651), right), (left, repeated(right)),
                  (left, changed(right, "valid_from", 3650).assign(valid_to=0))],
        "orders": lambda: [(changed(left, "amount", 0), right), (left, repeated(right)),
                   (changed(left, "customer", "nobody"), right)],
        "tickets": lambda: [(changed(left, "client", "  "), right),
                    (left, pd.concat([right, changed(right.iloc[:1], "client",
                                                     right.client.iloc[0].lower() + " ")]))],
        "usage": lambda: [(changed(left, "units", 1_000_001), right),
                  (left, changed(right, "rate", 0)),
                  (changed(left, "meter", "none"), right)],
        "accounts": lambda: [(left, repeated(right)), (repeated(left), right),
                     (left.astype({"account_id": "int32"}), right)],
        "loans": lambda: [(changed(left, "day", -1), right), (left, repeated(right)),
                  (changed(left, "member", "m\u00e9"), right)],
    }
    return [*specific[name](), empty, wider]


class BenchmarkProblemTests(unittest.TestCase):
    def test_order_and_splits(self):
        self.assertEqual(list(PROBLEMS), ["shipments", "sales", "bookings", "trips", "orders",
                                          "tickets", "usage", "accounts", "loans"])
        self.assertEqual([p.held_out for p in PROBLEMS.values()], [False] * 3 + [True] * 6)

    def test_full_data(self):
        for name, p in PROBLEMS.items():
            for seed in (0, 1):
                with self.subTest(problem=name, seed=seed):
                    left, right = p.make_data(seed)
                    self.assertEqual(len(left), 20_000)
                    self.assertTrue(5_000 <= len(right) <= 40_000, len(right))
                    for table, column_domains in ((left, p.domains[p.left]),
                                                  (right, p.domains[p.right])):
                        self.assertEqual(set(column_domains), set(table.columns))
                        for column in table:
                            self.assertIn(table[column].dtype, (np.int64, object))
                            if table[column].dtype == object:
                                self.assertTrue(all(type(v) is str for v in table[column]))
                    self.assertTrue(p.is_valid(left, right))
                    self.assertEqual(p.check(left, right, p.pipeline), p.label or "pass")
                    self.assertEqual(p.check(left, right, p.fixed), "pass")
                    if p.label:
                        self.assertIn(responsible(name, left, right), range(1, 6))

    def test_checks_ignore_order_index_and_mutation(self):
        for name, p in PROBLEMS.items():
            with self.subTest(problem=name):
                left, right = p.make_data(0)
                left.index = left.index * 0
                right.index = right.index[::-1]

                def reordered(a, b):
                    out = p.fixed(a.copy(), b.copy()).iloc[::-1]
                    a.iloc[:, 0] = a.iloc[::-1, 0].to_numpy()
                    return out

                self.assertEqual(p.check(left, right, reordered), "pass")
                self.assertEqual(p.judge(left, right, reordered), "pass")
                self.assertEqual(p.judge(left, right, p.pipeline), p.label or "pass")

    def test_check_and_judge_agree_on_tiny_inputs(self):
        for name, p in PROBLEMS.items():
            with self.subTest(problem=name):
                rng = random.Random(name)
                cases, failures = 0, 0
                while cases < TINY_CASES:
                    left, right = tiny(name, rng)
                    if not p.is_valid(left, right):
                        continue
                    cases += 1
                    for pipeline in {p.pipeline, p.fixed}:
                        out = pipeline(left.copy(), right.copy())

                        def cached(a, b):
                            return out

                        got = p.check(left, right, cached)
                        other = p.judge(left, right, cached)
                        if got != other or (pipeline is p.fixed and got != "pass"):
                            self.fail(f"{got} / {other}\n{left}\n{right}\n{out}")
                        failures += pipeline is not p.fixed and got != "pass"
                if p.label:
                    self.assertGreater(failures, 0)

    def test_other_labels(self):
        p = PROBLEMS["loans"]
        left, right = tiny("loans", random.Random(3))
        good = p.fixed(left, right)
        for label, result in (
            ("duplicated", repeated(good)),
            ("row-lost", good.iloc[1:]),
            ("row-added", pd.concat([good, good.iloc[:1].assign(loan_id=99)])),
            ("wrong-value", good.assign(early=~good.early)),
        ):
            with self.subTest(label=label):
                self.assertEqual(p.check(left, right, lambda a, b: result), label)
                self.assertEqual(p.judge(left, right, lambda a, b: result), label)

    def test_validity_rejects_violations(self):
        for name, p in PROBLEMS.items():
            left, right = p.make_data(0)
            for i, (bad_left, bad_right) in enumerate(violations(name, left, right)):
                with self.subTest(problem=name, violation=i):
                    self.assertFalse(p.is_valid(bad_left, bad_right))


if __name__ == "__main__":
    unittest.main()
