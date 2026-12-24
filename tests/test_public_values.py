"""Exports that need a declared public value, and what they may not reveal."""
import random
import unittest

import pandas as pd

from rowwitness import (Alias, Choose, Link, Rank, Refusal, blocking_columns, find_substitution,
                        reduce_tables, substitute, to_payload)

STATUS = Choose("status", ("NEW", "PAID", "SHIPPED", "UNPAID"))
RULES = {
    "orders": {"id": Rank("id"), "customer": Alias("customer", "customer_"), "status": STATUS,
               "units": Rank("units")},
    "customers": {"customer": Alias("customer", "customer_"), "region": Alias("region", "region_")},
}


def tables(status=("UNPAID",), customers=("Ann",), units=None, regions=None):
    n = len(status)
    return {
        "orders": pd.DataFrame({"id": range(7, 7 + n), "customer": [customers[i % len(customers)]
                                                                      for i in range(n)],
                                "status": list(status), "units": units or [5] * n}),
        "customers": pd.DataFrame({"customer": list(customers),
                                   "region": regions or ["North"] * len(customers)}),
    }


def valid(orders, customers):
    return customers["customer"].is_unique


def paid_bug(orders, customers):
    wrong = orders["status"].str.contains("PAID") & (orders["status"] != "PAID")
    return "wrong-status" if wrong.any() else "pass"


def find(data, rules=RULES, check=paid_bug, label="wrong-status", **options):
    return find_substitution(data, rules, check, valid, label, source=data, **options)


class SearchTests(unittest.TestCase):
    def refuses(self, reason, *args, **options):
        with self.assertRaises(Refusal) as caught:
            find(*args, **options)
        self.assertEqual(caught.exception.reason, reason)

    def test_finds_a_public_trigger_that_plain_rules_lose(self):
        data = tables()
        plain = {t: {c: Alias("status", "status_") if r is STATUS else r for c, r in cols.items()}
                 for t, cols in RULES.items()}
        self.refuses("failure-changed", data, plain)
        found = find(data)
        self.assertEqual(found.tables["orders"]["status"].tolist(), ["UNPAID"])
        self.assertEqual(found.public_values, {"status": ["UNPAID"]})
        self.assertEqual(found.tables["customers"]["customer"].tolist(), ["customer_0"])

    def test_private_values_do_not_change_the_export(self):
        """Same structure, different private values: the exports must be byte-identical."""
        pick = random.Random(4)
        kept = set()
        for _ in range(40):
            names = pick.sample(["Zoe", "bob", "Ann ", "x", "Łukasz", "O'Neil", "10"], 2)
            words = pick.sample(["UNPAID", "PREPAID", "PAID?", "PAIDX", "REPAID"], 2)
            low = pick.randint(-9, 9)
            data = tables([words[0], words[1], words[0]], names,
                          [low, low + pick.randint(1, 9**6), low],
                          pick.sample(["North", "Süd", "EU"], 2))
            data["orders"]["id"] = sorted(pick.sample(range(10**6), 3))
            rules = {**RULES, "orders": {**RULES["orders"], "units": Choose("units", (0, 10, 99))}}
            exported = find(data, rules).tables
            kept.add(repr([to_payload(frame) for frame in exported.values()]))
        self.assertEqual(len(kept), 1)

    def test_equality_and_integer_order_survive(self):
        data = tables(["b", "a", "b", "c"], units=[900, -5, 900, 40])
        rules = {**RULES, "orders": {**RULES["orders"], "units": Choose("units", (50, 1, 7))}}

        def ordered(orders, customers):
            s, u = orders["status"].tolist(), orders["units"].tolist()
            return "same" if s[0] == s[2] and len(set(s)) == 3 and u[1] < u[3] < u[0] else "pass"

        found = find(data, rules, ordered, "same")
        self.assertEqual(found.tables["orders"]["units"].tolist(), [50, 1, 50, 7])
        self.assertEqual(found.tables["orders"]["status"].tolist(), ["NEW", "PAID", "NEW", "SHIPPED"])

    def test_refusals(self):
        self.refuses("too-few-candidates", tables(["a", "b", "c", "d", "e"]))
        harmless = {**RULES, "orders": {**RULES["orders"], "status": Choose("status", ("NEW", "PAID"))}}
        self.refuses("no-candidate-works", tables(), harmless)
        many = Choose("status", tuple(f"s{i}" for i in range(50)) + ("UNPAID",) + ("PAID", "NEW"))
        few = {**RULES, "orders": {**RULES["orders"], "status": many}}
        self.refuses("budget-exhausted", tables(), few, max_attempts=10)
        with self.assertRaises(Refusal) as caught:
            substitute(tables(), RULES, source=tables())
        self.assertEqual(caught.exception.reason, "missing-rule")

    def test_another_error_is_not_the_same_failure(self):
        def fussy(orders, customers):
            if (orders["status"] == "NEW").any():
                raise KeyError("other bug")
            return paid_bug(orders, customers)

        self.assertEqual(find(tables(), check=fussy).public_values, {"status": ["UNPAID"]})

    def test_a_different_failure_label_is_skipped(self):
        def two_bugs(orders, customers):
            return "other" if (orders["status"] == "NEW").any() else paid_bug(orders, customers)

        self.assertEqual(find(tables(), check=two_bugs).public_values, {"status": ["UNPAID"]})

    def test_invalid_assignments_are_skipped(self):
        def no_unpaid(orders, customers):
            return not (orders["status"] == "UNPAID").any()

        with self.assertRaises(Refusal) as caught:
            find_substitution(tables(), RULES, paid_bug, no_unpaid, "wrong-status", source=tables())
        self.assertEqual(caught.exception.reason, "no-candidate-works")

    def test_generated_names_may_not_occur_in_the_source(self):
        data = tables(customers=("customer_0",))
        self.refuses("value-collision", data)

    def test_rules_must_be_well_formed(self):
        for values in ((), ("a", "a"), ("a", 1), (1.5, 2.5), (True, False)):
            with self.assertRaises(ValueError):
                Choose("d", values)
        too_big = {**RULES, "orders": {**RULES["orders"], "units": Choose("units", (5, 2**63))}}
        self.refuses("unsupported-input", tables(), too_big)
        text = {**RULES, "orders": {**RULES["orders"], "units": Choose("units", ("a",))}}
        self.refuses("unsupported-input", tables(), text)

    def test_blocking_columns_names_columns_and_no_values(self):
        self.assertEqual(blocking_columns(tables(), RULES, paid_bug, valid, "wrong-status"),
                         ["orders.status"])


class KnownBugTests(unittest.TestCase):
    """The three bugs that could not be exported before, with lists written knowing the bug."""

    LISTS = {
        "orders": {"status": ("NEW", "PAID", "SHIPPED", "CANCELLED", "UNPAID")},
        "tickets": {"client": ("a", "b", "A", "a ", "B")},
        "usage": {"units": (0, 1, 100, 10**4, 10**6), "rate": (1, 100, 10**4)},
    }

    def test_known_refusals_can_now_be_shared(self):
        from benchmark.problems import PROBLEMS

        for name, lists in self.LISTS.items():
            with self.subTest(name):
                problem = PROBLEMS[name]
                left, right = problem.make_data(0)
                source = {problem.left: left, problem.right: right}

                def check(a, b):
                    return problem.check(a, b, problem.pipeline)

                link = Link(problem.left, problem.right, problem.left_key, problem.right_key)
                case = reduce_tables(source, link, check, problem.is_valid, max_evaluations=10**6)
                rules = {t: {c: Choose(d, lists[d]) if d in lists
                             else Alias(d, f"{d}_") if pd.api.types.is_object_dtype(frame[c])
                             else Rank(d) for c, d in problem.domains[t].items()}
                         for t, frame in source.items()}
                found = find_substitution(case.tables, rules, check, problem.is_valid,
                                          problem.label, source=source)
                self.assertEqual(check(*found.tables.values()), problem.label)
                self.assertEqual(problem.check(*found.tables.values(), problem.fixed), "pass")
                blocked = blocking_columns(case.tables, rules, check, problem.is_valid,
                                           problem.label)
                self.assertEqual({problem.domains[t][c] for t, c in
                                  (b.split(".") for b in blocked)}, set(lists))


if __name__ == "__main__":
    unittest.main()
