"""The sales example end to end: two cases, refusals, leaks and isolated replay."""
import ast
import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import sales_demo
from demo import make_data
from joins import by_sale_time, keep_latest, plain_join
from rowwitness import Refusal, reduce_tables, write_new_directory

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
MATRIX = {
    "plain_join": {"case_a": "duplicate-ticket", "case_b": "duplicate-ticket",
                   "full": "duplicate-ticket"},
    "keep_latest": {"case_a": "pass", "case_b": "future-price", "full": "future-price"},
    "by_sale_time": {"case_a": "pass", "case_b": "pass", "full": "pass"},
}
CONTENT = ("sales", "prices", "expected")


def temp_dir(test):
    OUT.mkdir(exist_ok=True)
    path = Path(tempfile.mkdtemp(prefix="test-sales-", dir=OUT))
    test.addCleanup(shutil.rmtree, path)
    return path


def loop_expected(case):
    """For each sale, the newest price of its sku that was already valid."""
    rows = []
    for sale in case["sales"]["rows"]:
        best = None
        for price in case["prices"]["rows"]:
            if price["sku"] == sale["sku"] and price["valid_from"] <= sale["sold_at"]:
                if best is None or price["valid_from"] > best["valid_from"]:
                    best = price
        rows.append({**sale, "valid_from": best["valid_from"], "price": best["price"]})
    return sorted(rows, key=lambda row: row["ticket"])


class Base(unittest.TestCase):
    def assert_refused(self, reason, call, *args, **kwargs):
        with self.assertRaises(Refusal) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.reason, reason)


class DefaultDataTests(Base):
    @classmethod
    def setUpClass(cls):
        cls.source = make_data()._asdict()
        cls.cases, cls.log = sales_demo.repair_loop(cls.source)
        cls.matrix = sales_demo.result_matrix(cls.cases, cls.source)

    def test_two_small_cases_and_matrix(self):
        self.assertEqual([len(self.source["sales"]), len(self.source["prices"])], [100000, 50001])
        self.assertEqual([c["failure"] for c in self.cases], ["duplicate-ticket", "future-price"])
        for case in self.cases:
            self.assertEqual(len(case["sales"]["rows"]), 1)
            self.assertEqual(len(case["prices"]["rows"]), 2)
        self.assertEqual(self.matrix, MATRIX)

    def test_cases_equal_the_stored_examples(self):
        stored = json.loads((ROOT / "examples" / "cases.json").read_text(encoding="utf-8"))
        made = [{**{k: c[k]["rows"] for k in ("sales", "prices")}, "expected": c["expected"]}
                for c in self.cases]
        self.assertEqual(made, stored)

    def test_expected_rows_agree_with_a_plain_loop(self):
        for case in self.cases:
            self.assertEqual(case["expected"], loop_expected(case))

    def test_reversed_rows_give_one_case_that_rejects_keep_latest(self):
        source = {name: frame.iloc[::-1] for name, frame in self.source.items()}
        cases, log = sales_demo.repair_loop(source)
        self.assertEqual(len(cases), 1)
        self.assertEqual(log[1], {"candidate": "keep_latest", "result": "rejected by case_a"})

    def test_existing_destination_is_refused_untouched(self):
        destination = temp_dir(self) / "there"
        destination.mkdir()
        (destination / "sentinel").write_text("keep", encoding="utf-8")
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            code = sales_demo.main(["--out", str(destination)])
        self.assertEqual(code, 1)
        self.assertIn("destination-exists", errors.getvalue())
        self.assertEqual([p.name for p in destination.iterdir()], ["sentinel"])
        self.assertEqual((destination / "sentinel").read_text(encoding="utf-8"), "keep")
        self.assertEqual([p.name for p in destination.parent.iterdir()], ["there"])

    def test_exhausted_budget_writes_nothing(self):
        root = temp_dir(self)
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            with contextlib.redirect_stdout(io.StringIO()):
                code = sales_demo.main(["--out", str(root / "new"), "--max-evaluations", "5"])
        self.assertEqual(code, 1)
        self.assertIn("budget-exhausted", errors.getvalue())
        self.assertEqual(list(root.iterdir()), [])

    def write_export(self):
        destination = temp_dir(self) / "export"
        write_new_directory(destination, sales_demo.export_files(self.cases, self.matrix))
        return destination

    def replay(self, directory, *args):
        return subprocess.run([sys.executable, "-I", "-B", "test_regression.py", *args],
                              cwd=directory, capture_output=True, text=True, timeout=120)

    def test_isolated_replay(self):
        directory = self.write_export()
        tests = self.replay(directory)
        self.assertEqual(tests.returncode, 0, tests.stderr)
        table = self.replay(directory, "--matrix")
        self.assertEqual(table.returncode, 0, table.stderr)
        self.assertEqual(table.stdout.splitlines(), [
            "case_a  plain_join    duplicate-ticket",
            "case_a  keep_latest   pass",
            "case_a  by_sale_time  pass",
            "case_b  plain_join    duplicate-ticket",
            "case_b  keep_latest   future-price",
            "case_b  by_sale_time  pass",
        ])
        tree = ast.parse((directory / "test_regression.py").read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add(node.module)
        self.assertEqual(imported, {"json", "sys", "unittest", "pathlib", "pandas"})

    def test_tampered_outcome_fails_the_replay(self):
        directory = self.write_export()
        path = directory / "cases.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["cases"][0]["outcomes"]["keep_latest"] = "future-price"
        path.write_text(json.dumps(data), encoding="utf-8")
        self.assertNotEqual(self.replay(directory).returncode, 0)


class SmallDataTests(Base):
    def test_fresh_fixture_expected_rows(self):
        cases, _ = sales_demo.repair_loop(make_data(313, [1, 21, 88, 112])._asdict())
        self.assertTrue(cases)
        for case in cases:
            self.assertEqual(case["expected"], loop_expected(case))

    def test_repeated_runs_and_duplicated_index_give_identical_files(self):
        def files(source):
            cases, _ = sales_demo.repair_loop(source)
            return sales_demo.export_files(cases, sales_demo.result_matrix(cases, source))

        source = make_data(200)._asdict()
        first = files(source)
        self.assertEqual(files(source), first)
        duplicated = {name: frame.set_axis([3] * len(frame)) for name, frame in source.items()}
        self.assertEqual(files(duplicated), first)

    def test_substitution_that_removes_the_bug_is_refused(self):
        def depends_on_amount(sales, prices):
            if (prices.price > 20000).any():
                return plain_join(sales, prices)
            return by_sale_time(sales, prices)

        self.assert_refused("failure-changed", sales_demo.repair_loop, make_data(100)._asdict(),
                            {"depends_on_amount": depends_on_amount})

    def test_undeclared_column_is_refused(self):
        source = make_data(100)._asdict()
        source["sales"] = source["sales"].assign(note="PLANTED-NOTE-5150")
        self.assert_refused("missing-rule", sales_demo.repair_loop, source)

    def test_crashing_candidate_is_refused(self):
        def crash(sales, prices):
            raise RuntimeError("boom")

        self.assert_refused("callback-error", sales_demo.repair_loop, make_data(100)._asdict(),
                            {"crash": crash})

    def test_mutating_candidate_is_judged_on_untouched_data(self):
        def zero_prices(sales, prices):
            prices["price"] = 0
            return by_sale_time(sales, prices)

        def destroy_after(sales, prices):
            result = keep_latest(sales, prices)
            sales.drop(sales.index, inplace=True)
            prices.drop(prices.index, inplace=True)
            return result

        source = make_data(100)._asdict()
        before = {name: frame.copy() for name, frame in source.items()}
        for candidate, label in ((zero_prices, "wrong-price"), (destroy_after, "future-price")):
            with self.subTest(candidate=candidate.__name__):
                check = sales_demo.make_check(candidate)
                self.assertEqual(check(source["sales"], source["prices"]), label)
                for name in source:
                    self.assertTrue(source[name].equals(before[name]))
        cases, _ = sales_demo.repair_loop(source, {"destroy_after": destroy_after})
        self.assertEqual([c["failure"] for c in cases], ["future-price"])
        for name in source:
            self.assertTrue(source[name].equals(before[name]))

    def test_export_leaks_no_source_text(self):
        marker = "PLANTED-CUSTOMER-7731"
        source = make_data(100)._asdict()
        skus = set(source["sales"]["sku"]) | {marker}
        special = source["sales"]["sku"].iloc[100 // 3]
        for name, frame in source.items():
            frame = frame.assign(sku=frame["sku"].replace(special, marker))
            frame.index = [f"PLANTED-INDEX-{name}-{i}" for i in range(len(frame))]
            source[name] = frame

        reduction = reduce_tables(source, sales_demo.LINK,
                                  sales_demo.make_check(plain_join), sales_demo.is_valid)
        self.assertEqual(reduction.tables["sales"]["sku"].tolist(), [marker])

        cases, _ = sales_demo.repair_loop(source)
        matrix = sales_demo.result_matrix(cases, source)
        destination = temp_dir(self) / "export"
        write_new_directory(destination, sales_demo.export_files(cases, matrix))
        paths = [ROOT, Path.home()]
        forbidden = {"PLANTED", "Traceback", *skus}
        for path in paths:
            forbidden |= {str(path), path.as_posix(), json.dumps(str(path))[1:-1]}
        written = list(destination.iterdir())
        self.assertEqual(len(written), 3)
        for file in written:
            text = file.read_text(encoding="utf-8")
            self.assertEqual([v for v in forbidden if v in text], [], file.name)


class TemplateTests(unittest.TestCase):
    def test_template_candidates_match_joins(self):
        def functions(path):
            tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
            return {n.name: ast.unparse(n) for n in tree.body if isinstance(n, ast.FunctionDef)}

        template = functions("templates/sales_regression.py")
        joins = functions("joins.py")
        for name in ("plain_join", "keep_latest", "by_sale_time"):
            self.assertEqual(template[name], joins[name])


if __name__ == "__main__":
    unittest.main()
