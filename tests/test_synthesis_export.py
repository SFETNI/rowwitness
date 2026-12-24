"""Substitution rules, payload round trips and all-or-nothing writes."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from rowwitness import (Alias, Rank, Refusal, from_payload, substitute, to_payload,
                        write_new_directory)

OUT = Path(__file__).resolve().parent.parent / "out"


def source_tables():
    return {
        "a": pd.DataFrame({"who": ["zed", "amy", "zed"],
                           "at": pd.Series([500, 100, 300], dtype="int32")}),
        "b": pd.DataFrame({"who": ["amy", "zed"], "since": [300.0, 50.0]}),
    }


RULES = {"a": {"who": Alias("who", "item_"), "at": Rank("time")},
         "b": {"who": Alias("who", "item_"), "since": Rank("time")}}


class Base(unittest.TestCase):
    def assert_refused(self, reason, call, *args, **kwargs):
        with self.assertRaises(Refusal) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.reason, reason)


class SubstituteTests(Base):
    def test_consistent_names_shared_ranks_dtypes_and_index(self):
        tables = source_tables()
        tables["a"].index = [7, 7, 9]
        result = substitute(tables, RULES, source=tables)
        self.assertEqual(result["a"]["who"].tolist(), ["item_0", "item_1", "item_0"])
        self.assertEqual(result["b"]["who"].tolist(), ["item_1", "item_0"])
        # 50 < 100 < 300 (in both tables) < 500
        self.assertEqual(result["a"]["at"].tolist(), [4, 2, 3])
        self.assertEqual(result["b"]["since"].tolist(), [3, 1])
        for name, frame in result.items():
            self.assertEqual(frame.dtypes.to_dict(), tables[name].dtypes.to_dict())
            self.assertIsInstance(frame.index, pd.RangeIndex)
            self.assertEqual(frame.index.tolist(), list(range(len(frame))))

    def test_missing_rule(self):
        tables = source_tables()
        extra = {**tables, "a": tables["a"].assign(note="x")}
        self.assert_refused("missing-rule", substitute, extra, RULES, source=extra)
        fewer = {**tables, "a": tables["a"].drop(columns="at")}
        self.assert_refused("missing-rule", substitute, fewer, RULES, source=fewer)
        clash = {**RULES, "b": {**RULES["b"], "since": Rank("time", 2)}}
        self.assert_refused("missing-rule", substitute, tables, clash, source=tables)

    def test_unsupported_input(self):
        def refuse(values, dtype, rule):
            tables = {"t": pd.DataFrame({"x": pd.Series(values, dtype=dtype)})}
            with self.subTest(dtype=dtype, rule=rule):
                self.assert_refused("unsupported-input", substitute, tables,
                                    {"t": {"x": rule}}, source=tables)

        refuse([1.0, None], "float64", Rank("n"))
        refuse([1, 2], "int8", Rank("n", 100))
        refuse([1, 2], "int64", Alias("n", "item_"))

    def test_value_collision(self):
        tables = {"t": pd.DataFrame({"x": ["real", "item_0"]})}
        self.assert_refused("value-collision", substitute, tables,
                            {"t": {"x": Alias("x", "item_")}}, source=tables)


class PayloadTests(unittest.TestCase):
    def test_round_trip(self):
        frame = pd.DataFrame({"i": pd.Series([1, 2], dtype="int32"), "f": [1.5, 2.0],
                              "s": ["a", "b"], "b": [True, False]})
        for case in (frame, frame.iloc[:0]):
            with self.subTest(rows=len(case)):
                payload = json.loads(json.dumps(to_payload(case)))
                again = from_payload(payload)
                self.assertEqual(again.columns.tolist(), case.columns.tolist())
                self.assertEqual(again.dtypes.to_dict(), case.dtypes.to_dict())
                self.assertTrue(again.equals(case.reset_index(drop=True)))


class WriteTests(Base):
    def setUp(self):
        OUT.mkdir(exist_ok=True)
        self.root = Path(tempfile.mkdtemp(prefix="test-write-", dir=OUT))
        self.addCleanup(shutil.rmtree, self.root)

    def test_existing_directory_is_untouched(self):
        destination = self.root / "there"
        destination.mkdir()
        (destination / "sentinel").write_text("keep", encoding="utf-8")
        self.assert_refused("destination-exists", write_new_directory, destination, {"a": "1"})
        self.assertEqual([p.name for p in destination.iterdir()], ["sentinel"])
        self.assertEqual((destination / "sentinel").read_text(encoding="utf-8"), "keep")

    def test_existing_file_is_untouched(self):
        destination = self.root / "file"
        destination.write_text("keep", encoding="utf-8")
        self.assert_refused("destination-exists", write_new_directory, destination, {"a": "1"})
        self.assertEqual(destination.read_text(encoding="utf-8"), "keep")

    def test_failure_halfway_leaves_nothing(self):
        real, calls = Path.write_text, []

        def fail_second(path, *args, **kwargs):
            calls.append(path)
            if len(calls) == 2:
                raise OSError("disk full")
            return real(path, *args, **kwargs)

        with mock.patch("pathlib.Path.write_text", fail_second):
            with self.assertRaises(OSError):
                write_new_directory(self.root / "new", {"a": "1", "b": "2"})
        self.assertEqual(len(calls), 2)
        self.assertEqual(list(self.root.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
