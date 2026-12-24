import json
import unittest
from pathlib import Path

from demo import Tables, evaluate, make_data, minimize, outcome, run, synthesize
from joins import by_sale_time, keep_latest, plain_join
from replay import cases, check_case


class ReproTests(unittest.TestCase):
    def test_examples_are_reproducible(self):
        results, data = run()
        saved = Path(__file__).parent / "examples" / "measurements.json"
        self.assertEqual(results, json.loads(saved.read_text(encoding="utf-8")))
        self.assertEqual(data, cases())

    def test_tiny_cases_distinguish_repairs(self):
        a, b = cases()
        check_case(keep_latest, a)
        with self.assertRaises(AssertionError):
            check_case(keep_latest, b)
        for case in [a, b]:
            with self.assertRaises(AssertionError):
                check_case(plain_join, case)
            check_case(by_sale_time, case)

    def test_order_changes_which_case_is_found(self):
        data = make_data(100, earlier_first=True)
        a, _ = minimize(data, plain_join, "duplicate-ticket")
        self.assertEqual(outcome(a, keep_latest), "future-price")

    def test_unseen_fixture(self):
        other = make_data(313, [1, 21, 88, 112], earlier_first=True)
        self.assertEqual(evaluate(other), {"plain_join": "duplicate-ticket",
                                         "keep_latest": "future-price",
                                         "by_sale_time": "pass"})

    def test_clean_data(self):
        clean = make_data(40, specials=[])
        self.assertEqual(set(evaluate(clean).values()), {"pass"})
        with self.assertRaises(ValueError):
            minimize(clean, plain_join, "duplicate-ticket")

    def test_no_single_row_deletion_preserves_failure(self):
        for fn, target in [(plain_join, "duplicate-ticket"), (keep_latest, "future-price")]:
            small, _ = minimize(make_data(100), fn, target)
            for i, frame in enumerate(small):
                for index in frame.index:
                    subset = list(small)
                    subset[i] = frame.drop(index)
                    self.assertNotEqual(outcome(Tables(*subset), fn), target)

    def test_example_does_not_copy_source_cell_values(self):
        data = make_data(100)
        for fn, target in [(plain_join, "duplicate-ticket"), (keep_latest, "future-price")]:
            small, _ = minimize(data, fn, target)
            mini = synthesize(small, fn, target)
            for source, generated in zip(data, mini):
                for col in source:
                    self.assertTrue(set(source[col]).isdisjoint(set(generated[col])))

    def test_substitution_refused_when_failure_disappears(self):
        def depends_on_amount(sales, prices):
            if (prices.price > 20000).any():
                return plain_join(sales, prices)
            return by_sale_time(sales, prices)
        small, _ = minimize(make_data(100), depends_on_amount, "duplicate-ticket")
        with self.assertRaisesRegex(ValueError, "Substitution changed"):
            synthesize(small, depends_on_amount, "duplicate-ticket")


if __name__ == "__main__":
    unittest.main()
