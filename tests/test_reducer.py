"""Behaviour of reduce_tables, verify and shrink on tiny invented tables."""
import unittest

import pandas as pd

from rowwitness import PASS, Link, Refusal, reduce_tables, verify

LINK = Link("left", "right", "k", "k")


def tables(left_keys, right_keys):
    return {"left": pd.DataFrame({"k": left_keys, "v": range(len(left_keys))}),
            "right": pd.DataFrame({"k": right_keys, "w": range(len(right_keys))})}


def always(left, right):
    return True


def has_seven(left, right):
    """Fails while the left row with v == 7 is present."""
    return "seven" if (left["v"] == 7).any() else PASS


def unmatched_left(left, right):
    return "unmatched" if (~left["k"].isin(right["k"])).any() else PASS


class Base(unittest.TestCase):
    def assert_refused(self, reason, data, check=has_seven, is_valid=always, **options):
        with self.assertRaises(Refusal) as caught:
            reduce_tables(data, LINK, check, is_valid, **options)
        self.assertEqual(caught.exception.reason, reason)
        return caught.exception


class ResultTests(Base):
    def test_keeps_order_dtypes_and_labels_and_leaves_source_alone(self):
        data = tables(list(range(12)), list(range(12)))
        data["left"]["v"] = data["left"]["v"].astype("int32")
        data["left"].index = [5, 5, 5, 9, 9, 9, 1, 1, 1, 2, 2, 2]
        before = {name: frame.copy() for name, frame in data.items()}

        def check(left, right):
            return "pair" if {2, 7} <= set(left["v"]) else PASS

        result = reduce_tables(data, LINK, check, always)
        small = result.tables["left"]
        self.assertEqual(small["v"].tolist(), [2, 7])
        self.assertEqual(small.index.tolist(), [5, 1])
        self.assertEqual(small.dtypes.to_dict(), before["left"].dtypes.to_dict())
        self.assertEqual(result.tables["right"].dtypes.to_dict(), before["right"].dtypes.to_dict())
        for name in data:
            pd.testing.assert_frame_equal(data[name], before[name])

    def test_mutating_check_changes_neither_source_nor_result(self):
        self.run_mutating(mutate_check=True)

    def test_mutating_validity_changes_neither_source_nor_result(self):
        self.run_mutating(mutate_check=False)

    def run_mutating(self, mutate_check):
        data = tables(list(range(10)), list(range(10)))
        before = {name: frame.copy() for name, frame in data.items()}
        clean = reduce_tables(data, LINK, has_seven, always)

        def vandalize(left, right):
            for frame in (left, right):
                frame.loc[:, "k"] = -1
                frame["extra"] = 1

        def check(left, right):
            label = has_seven(left, right)
            if mutate_check:
                vandalize(left, right)
            return label

        def is_valid(left, right):
            if not mutate_check:
                vandalize(left, right)
            return True

        result = reduce_tables(data, LINK, check, is_valid)
        for name in data:
            pd.testing.assert_frame_equal(data[name], before[name])
            pd.testing.assert_frame_equal(result.tables[name], clean.tables[name])

    def test_changing_the_callers_frame_during_the_run_has_no_effect(self):
        data = tables(list(range(10)), list(range(10)))
        clean = reduce_tables(data, LINK, has_seven, always)

        def check(left, right):
            data["left"].loc[:, "v"] = -1
            data["right"].loc[:, "w"] = -1
            return has_seven(left, right)

        result = reduce_tables(data, LINK, check, always)
        for name in clean.tables:
            pd.testing.assert_frame_equal(result.tables[name], clean.tables[name])

    def test_no_single_further_deletion_is_accepted(self):
        data = tables([1, 1, 2, 3, 4, 5, 6, 3], [1, 2, 3, 4, 5, 6, 1, 8])

        def check(left, right):
            joined = left.merge(right, on="k")
            return "fanout" if len(joined) >= len(left) + 2 else PASS

        def is_valid(left, right):
            return not left.empty

        result = reduce_tables(data, LINK, check, is_valid)
        left, right = result.tables["left"], result.tables["right"]
        had_partner = left["k"].isin(data["right"]["k"])

        def still_fails(new_left, new_right):
            return is_valid(new_left, new_right) and check(new_left, new_right) == "fanout"

        for i in range(len(left)):
            new_left = left.drop(left.index[i])
            gone = left["k"].iloc[i]
            orphaned = (right["k"] == gone) & (gone not in set(new_left["k"]))
            self.assertFalse(still_fails(new_left, right[~orphaned]), f"left row {i}")
        for i in range(len(right)):
            new_right = right.drop(right.index[i])
            if (had_partner & ~left["k"].isin(new_right["k"])).any():
                continue
            self.assertFalse(still_fails(left, new_right), f"right row {i}")
        self.assertEqual(check(left, right), "fanout")


class RelationshipTests(Base):
    def test_keeps_the_genuinely_unmatched_row(self):
        data = tables([1, 2, 3, 99, 4], [1, 2, 3, 4])
        result = reduce_tables(data, LINK, unmatched_left, always)
        self.assertEqual(result.tables["left"]["k"].tolist(), [99])

    def test_never_fabricates_an_unmatched_row(self):
        data = tables([1, 2, 3, 99, 4], [1, 2, 3, 4])

        def check(left, right):
            return unmatched_left(left, right) if len(left) >= 2 else PASS

        def is_valid(left, right):
            return not right.empty

        result = reduce_tables(data, LINK, check, is_valid)
        left, right = result.tables["left"], result.tables["right"]
        self.assertIn(99, left["k"].tolist())
        self.assertEqual(left.loc[~left["k"].isin(right["k"]), "k"].tolist(), [99])
        self.assertGreater(result.stats.rejected_relationship, 0)

    def test_keeps_an_originally_unmatched_right_row_when_needed(self):
        data = tables([1, 2, 3], [1, 2, 3, 50])

        def check(left, right):
            return "orphan" if (~right["k"].isin(left["k"])).any() else PASS

        result = reduce_tables(data, LINK, check, always)
        self.assertEqual(result.tables["right"]["k"].tolist(), [50])


class RefusalTests(Base):
    def setUp(self):
        self.data = tables(list(range(16)), list(range(16)))

    def test_passing_input(self):
        self.assert_refused("passing-input", self.data, lambda left, right: PASS)

    def test_invalid_input(self):
        self.assert_refused("invalid-input", self.data, is_valid=lambda left, right: False)

    def test_callback_errors(self):
        def explode(left, right):
            raise KeyError("PLANTED-SECRET-4411")

        refusal = self.assert_refused("callback-error", self.data, explode)
        self.assertNotIn("PLANTED-SECRET-4411", str(refusal))
        refusal = self.assert_refused("callback-error", self.data, is_valid=explode)
        self.assertNotIn("PLANTED-SECRET-4411", str(refusal))
        self.assert_refused("callback-error", self.data, lambda left, right: 1)
        self.assert_refused("callback-error", self.data, is_valid=lambda left, right: 1)

    def test_error_on_smaller_inputs_is_never_success(self):
        def check(left, right):
            if len(left) < 16:
                raise RuntimeError("boom")
            return "full"

        result = reduce_tables(self.data, LINK, check, always)
        self.assertEqual(result.label, "full")
        self.assertEqual(len(result.tables["left"]), 16)
        self.assertGreater(result.stats.rejected_error, 0)

    def test_another_label_on_smaller_inputs_is_never_accepted(self):
        def check(left, right):
            return "original" if len(left) == 16 else "different"

        result = reduce_tables(self.data, LINK, check, always)
        self.assertEqual(result.label, "original")
        self.assertEqual(len(result.tables["left"]), 16)

    def test_alternating_check_is_unstable(self):
        calls = []

        def check(left, right):
            calls.append(1)
            return "a" if len(calls) % 2 else "b"

        self.assert_refused("unstable", self.data, check)

    def test_change_at_final_verification_is_unstable(self):
        calls, changed_from = [], [10**9]

        def check(left, right):
            calls.append(1)
            return "later" if len(calls) >= changed_from[0] else has_seven(left, right)

        reduce_tables(self.data, LINK, check, always)
        total = len(calls)
        for first_changed in (total, total - 1):  # one final run differs, then both
            with self.subTest(first_changed=first_changed):
                calls.clear()
                changed_from[0] = first_changed
                self.assert_refused("unstable", self.data, check)

    def test_budget_bounds_check_calls(self):
        calls = []

        def check(left, right):
            calls.append(1)
            return has_seven(left, right)

        self.assert_refused("budget-exhausted", self.data, check, max_evaluations=6)
        self.assertLessEqual(len(calls), 6)

    def test_budget_bounds_trials_that_are_all_invalid(self):
        data = tables(list(range(64)), list(range(64)))
        calls = []

        def is_valid(left, right):
            calls.append(1)
            return len(left) == 64 and len(right) == 64

        self.assert_refused("budget-exhausted", data, is_valid=is_valid, max_evaluations=10)
        self.assertLessEqual(len(calls), 10)

    def test_unsupported_input(self):
        good = tables([1, 2], [1, 2])
        left = good["left"]
        cases = {
            "categorical": left.assign(c=pd.Categorical(["a", "b"])),
            "object with None": left.assign(c=pd.Series(["a", None], dtype=object)),
            "object with lists": left.assign(c=pd.Series([[1], [2]], dtype=object)),
            "duplicate columns": pd.concat([left, left[["v"]]], axis=1),
            "key dtype": left.astype({"k": "int32"}),
            "missing key": left.drop(columns="k"),
        }
        for name, frame in cases.items():
            with self.subTest(name):
                self.assert_refused("unsupported-input", {**good, "left": frame})
        with self.subTest("three tables"):
            self.assert_refused("unsupported-input", {**good, "third": left})


class DeterminismTests(Base):
    def test_repeated_runs_are_equal(self):
        data = tables([1, 2, 3, 99, 4, 98], [1, 2, 3, 4])
        first = reduce_tables(data, LINK, unmatched_left, always)
        second = reduce_tables(data, LINK, unmatched_left, always)
        self.assertEqual(first.stats, second.stats)
        self.assertEqual(first.label, second.label)
        for name in first.tables:
            pd.testing.assert_frame_equal(first.tables[name], second.tables[name])

    def test_verify_gives_every_run_fresh_copies(self):
        data = tables([7, 8], [7, 8])

        def check(left, right):
            label = "seen" if 0 in left["v"].tolist() else PASS
            left.loc[:, "v"] = -1  # would change the next run's label if shared
            return label

        self.assertEqual(verify(data["left"], data["right"], check, always), "seen")
        self.assertEqual(data["left"]["v"].tolist(), [0, 1])

    def test_verify_needs_two_runs(self):
        data = tables([1], [1])
        with self.assertRaises(ValueError):
            verify(data["left"], data["right"], has_seven, always, runs=1)


if __name__ == "__main__":
    unittest.main()
