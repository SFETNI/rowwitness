"""Four ways to turn one check into a small failing case, under one shared budget."""
from __future__ import annotations

import itertools
import json
import sys
import time
import zlib
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from hypothesis import HealthCheck, Phase, given, reject, seed, settings
from hypothesis import strategies as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from benchmark.experts import EXPERTS  # noqa: E402
from rowwitness import (PASS, Alias, Link, Rank, Refusal, from_payload,  # noqa: E402
                        reduce_tables, substitute, to_payload, verify)

MAX_CHECKS, MAX_SECONDS = 1000, 60
SETTINGS = settings(max_examples=MAX_CHECKS, database=None, deadline=None, report_multiple_bugs=False,
                    phases=[Phase.generate, Phase.target, Phase.shrink],
                    suppress_health_check=list(HealthCheck))


class LimitReached(KeyboardInterrupt):
    """Hypothesis treats ordinary exceptions as failures to shrink, but lets this one through."""


class Failing(Exception):
    """Tells Hypothesis that an input shows the wanted failure."""


def size(tables):
    return sum(map(len, tables))


class Meter:
    """Counts every call and remembers the smallest input that showed the wanted failure."""

    def __init__(self, problem):
        self.problem, self.started = problem, time.perf_counter()
        self.checks = self.validity_calls = 0
        self.first_failure = self.best = None
        self.other_labels = Counter()

    def is_valid(self, left, right):
        if time.perf_counter() - self.started > MAX_SECONDS:
            raise LimitReached("time")
        self.validity_calls += 1
        return bool(self.problem.is_valid(left, right))

    def check(self, left, right):
        if self.checks >= MAX_CHECKS:
            raise LimitReached("checks")
        self.checks += 1
        label = self.problem.check(left, right, self.problem.pipeline)
        if label == self.problem.label or (self.problem.label is None and label != PASS):
            self.first_failure = self.first_failure or self.checks
            if self.best is None or len(left) + len(right) < size(self.best):
                self.best = left.copy(), right.copy()
        elif label != PASS:
            self.other_labels[label] += 1
        return label

    def search(self, strategy, number, remember=False):
        """One Hypothesis run. Its result is ``self.best``.

        With ``remember``, an input made of the same source rows is not checked twice.
        """
        seen = {}

        @seed(number)
        @settings(SETTINGS)
        @given(strategy)
        def attempt(tables):
            key = tuple(t.index.to_numpy().tobytes() for t in tables) if remember else None
            if not remember or key not in seen:
                seen[key] = self.check(*tables) if self.is_valid(*tables) else None
            label = seen[key]
            if label is None:
                reject()
            if label == self.problem.label or (self.problem.label is None and label != PASS):
                raise Failing

        try:
            attempt()
        except Failing:
            pass


def generic_tables(problem, source):
    """Knows column names, dtypes, the key link and that the first left column is a unique id."""
    number = st.integers(0, 10) | st.integers(0, 2**31) | st.integers(-2**63, 2**63 - 1)
    text = st.text(st.characters(min_codepoint=32, max_codepoint=126), min_size=1, max_size=20)

    def build(rows, frame, numbered):
        columns = {c: pd.Series([row[c] for row in rows], dtype=frame[c].dtype) for c in frame}
        table = pd.DataFrame(columns, columns=frame.columns)
        return table.assign(**{frame.columns[0]: np.arange(1, len(rows) + 1)}) if numbered else table

    @st.composite
    def tables(draw):
        keys = draw(st.lists(text, min_size=1, max_size=5, unique=True))
        result = []
        for frame, key in zip(source, (problem.left_key, problem.right_key)):
            numbered = frame is source[0]
            row = {c: number if frame[c].dtype.kind == "i" else text for c in frame}
            row[key] = st.sampled_from(keys)
            if numbered:
                row[frame.columns[0]] = st.just(0)
            result.append(build(draw(st.lists(st.fixed_dictionaries(row), min_size=1, max_size=30)),
                                frame, numbered))
        return tuple(result)

    return tables()


def h_schema(problem, meter, source, number):
    meter.search(generic_tables(problem, source), number)


def h_expert(problem, meter, source, number):
    meter.search(EXPERTS[problem.name], number)


def h_rows(problem, meter, source, number, blocks=48):
    """Choose blocks of left rows, then flag right rows, and repeat on the result.

    Right rows leave with their last left partner. Each round cuts the current tables into at most
    48 blocks per table, so blocks end up as single rows.
    """
    def pick(frame, chosen, count):
        owner = np.arange(len(frame)) * count // max(len(frame), 1)
        return frame[np.isin(owner, sorted(chosen))]

    def left_round(left, right):
        # A list of blocks lets Hypothesis delete many at once, its strongest way to shrink.
        count = min(blocks, len(left))
        partnered = right[problem.right_key].isin(left[problem.left_key])

        def build(chosen):
            kept = pick(left, chosen, count)
            return kept, right[~partnered | right[problem.right_key].isin(kept[problem.left_key])]
        return st.lists(st.integers(0, count - 1), min_size=1, max_size=count, unique=True).map(build)

    def right_round(left, right):
        # Some bugs need nearly every row, so start from "keep most". Zero drops a block.
        count = min(blocks, len(right))
        flags = st.lists(st.integers(0, 127), min_size=count, max_size=count)
        return flags.map(lambda f: (left, pick(right, np.flatnonzero(f), count)))

    tables, unchanged = source, 0
    for step in itertools.count():
        make = (left_round, right_round)[step % 2]
        meter.search(make(*tables), number + step, remember=True)
        smaller = meter.best is not None and size(meter.best) < size(tables)
        unchanged = 0 if smaller else unchanged + 1
        if unchanged == 2:
            return
        tables = meter.best if smaller else tables


def rowwitness(problem, meter, source, number):
    random = np.random.default_rng(number)
    tables = [t.iloc[random.permutation(len(t))] for t in source]
    link = Link(problem.left, problem.right, problem.left_key, problem.right_key)
    # The meter enforces the shared limit, so the reducer's own stricter count is set high.
    small = reduce_tables(dict(zip((link.left, link.right), tables)), link, meter.check,
                          meter.is_valid, max_evaluations=10**6)
    meter.best = tuple(small.tables.values())


APPROACHES = {"H-schema": h_schema, "H-expert": h_expert, "H-rows": h_rows, "RowWitness": rowwitness}
USES_SOURCE_ROWS = {"H-rows", "RowWitness"}


def export_problem(problem, case, source, has_source_rows):
    """Reason why the case cannot be shared as JSON with the failure intact, or None."""
    names = problem.left, problem.right
    tables = dict(zip(names, case))
    check = lambda a, b: problem.check(a, b, problem.pipeline)  # noqa: E731
    try:
        if has_source_rows:
            rules = {n: {c: Alias(d, f"new_{d}_") if t[c].dtype == object else Rank(d)
                         for c, d in problem.domains[n].items()} for n, t in tables.items()}
            tables = substitute(tables, rules, source=dict(zip(names, source)))
        payload = json.loads(json.dumps([to_payload(t) for t in tables.values()]))
        verify(*map(from_payload, payload), check, problem.is_valid, expected=problem.label)
    except Refusal as refusal:
        return refusal.reason
    return None


def invented_orphan(problem, case, source):
    """Does a kept left row lack a partner that it had in the source?"""
    had, has = (case[0][problem.left_key].isin(t[1][problem.right_key]) for t in (source, case))
    return bool((had & ~has).any())


def run_one(problem, name, number, source):
    meter, stopped = Meter(problem), None
    try:
        APPROACHES[name](problem, meter, source, number)
    except LimitReached as limit:
        stopped = f"limit: {limit}"
        if name == "RowWitness":  # it refuses at a limit, so partial progress does not count
            meter.best = None
    except Refusal as refusal:
        stopped, meter.best = f"refused: {refusal.reason}", None
    except Exception as error:
        stopped, meter.best = f"crashed: {type(error).__name__}: {error}", None
    record = {"problem": problem.name, "approach": name, "run": number, "stopped": stopped,
              "seconds": round(time.perf_counter() - meter.started, 3), "checks": meter.checks,
              "validity_calls": meter.validity_calls, "checks_to_first_failure": meter.first_failure,
              "other_labels": dict(meter.other_labels), "success": False, "shareable": False}
    if meter.best is None:
        return record
    case = meter.best
    labels = {f(*case, problem.pipeline) for f in (problem.check, problem.check, problem.judge)}
    confirmed = (labels == {problem.label} and problem.is_valid(*case)
                 and problem.judge(*case, problem.fixed) == PASS)
    uses_rows = name in USES_SOURCE_ROWS
    refused = export_problem(problem, case, source, uses_rows) if confirmed else "not confirmed"
    record |= {"success": confirmed, "wrong": not confirmed, "shareable": refused is None,
               "export_refused": refused, "rows": [len(t) for t in case],
               "invented_orphan": uses_rows and invented_orphan(problem, case, source)}
    if not uses_rows or refused is None:
        record["case_crc"] = zlib.crc32(b"".join(t.to_csv(index=False).encode() for t in case))
    return record
