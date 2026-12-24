"""Delete rows from two linked tables while one explicit failure label survives.

Nothing here knows about any particular domain. The caller supplies

* ``check(left, right) -> str``: ``"pass"`` or a stable failure label
* ``is_valid(left, right) -> bool``: whether the check is meaningful on this input

Every call receives fresh copies. Anything inconclusive raises ``Refusal``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Mapping

import numpy as np
import pandas as pd

PASS = "pass"
Check = Callable[[pd.DataFrame, pd.DataFrame], str]
Validity = Callable[[pd.DataFrame, pd.DataFrame], bool]


class Refusal(Exception):
    """No trustworthy result. ``reason`` is a stable code, the message is for people."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason


@dataclass(frozen=True)
class Link:
    """The one declared relationship: left.left_key refers to right.right_key."""

    left: str
    right: str
    left_key: str
    right_key: str


@dataclass
class Stats:
    trials: int = 0  # candidate deletions considered, including rejected ones
    reduction_checks: int = 0  # check calls made for those trials
    verification_checks: int = 0  # repeated check calls on the first and final input
    rejected_relationship: int = 0
    rejected_invalid: int = 0
    rejected_error: int = 0


@dataclass(frozen=True)
class Reduction:
    tables: dict[str, pd.DataFrame]
    label: str
    stats: Stats = field(repr=False)


def is_text(series: pd.Series) -> bool:
    if isinstance(series.dtype, pd.StringDtype):
        return not series.isna().any()
    return series.dtype == object and all(isinstance(v, str) for v in series)


def _require_supported(tables: Mapping[str, pd.DataFrame], link: Link) -> None:
    if link.left == link.right or set(tables) != {link.left, link.right}:
        raise Refusal("unsupported-input", "exactly the two linked tables are required")
    for name, frame in tables.items():
        if not isinstance(frame, pd.DataFrame):
            raise Refusal("unsupported-input", f"{name} is not a DataFrame")
        if not frame.columns.is_unique or not all(isinstance(c, str) for c in frame.columns):
            raise Refusal("unsupported-input", f"{name} needs unique string column names")
        for column in frame:
            series = frame[column]
            simple = isinstance(series.dtype, np.dtype) and series.dtype.kind in "biufM"
            if not simple and not is_text(series):
                raise Refusal("unsupported-input", f"dtype of {name}.{column} is not supported")
    keys = []
    for name, key in ((link.left, link.left_key), (link.right, link.right_key)):
        if key not in tables[name]:
            raise Refusal("unsupported-input", f"{name} has no key column {key}")
        keys.append(tables[name][key])
        if keys[-1].dtype.kind not in "iu" and not is_text(keys[-1]):
            raise Refusal("unsupported-input", "keys must be integers or text without nulls")
    if keys[0].dtype != keys[1].dtype:
        raise Refusal("unsupported-input", "both key columns need the same dtype")


def _call_validity(is_valid: Validity, left: pd.DataFrame, right: pd.DataFrame) -> bool:
    answer = is_valid(left.copy(), right.copy())
    if not isinstance(answer, (bool, np.bool_)):
        raise Refusal("callback-error", "is_valid must return True or False")
    return bool(answer)


def _call_check(check: Check, left: pd.DataFrame, right: pd.DataFrame) -> str:
    label = check(left.copy(), right.copy())
    if not isinstance(label, str) or not label:
        raise Refusal("callback-error", "check must return a non-empty string")
    return label


def verify(left, right, check: Check, is_valid: Validity, *, expected: str | None = None,
           runs: int = 2, before_check: Callable[[], None] = lambda: None) -> str:
    """Repeat the check on fresh copies and return its one stable label."""
    if runs < 2:
        raise ValueError("At least two runs are needed to look for instability")
    labels = []
    for _ in range(runs):
        before_check()
        try:
            if not _call_validity(is_valid, left, right):
                raise Refusal("invalid-input", "is_valid rejected the input")
            labels.append(_call_check(check, left, right))
        except Refusal:
            raise
        except Exception as error:
            # The type alone: exception messages often quote data.
            raise Refusal("callback-error", f"callback raised {type(error).__name__}") from error
    if len(set(labels)) != 1:
        raise Refusal("unstable", "repeated runs on equal inputs returned different labels")
    if expected is not None and labels[0] != expected:
        raise Refusal("failure-changed", "the original failure label did not survive")
    return labels[0]


def shrink(items: np.ndarray, accepts: Callable[[np.ndarray], bool]) -> np.ndarray:
    """Delta debugging over row positions: try chunks, then their complements."""
    parts = 2
    while len(items) > 1:
        chunks = np.array_split(items, parts)
        proposals = [(chunk, 2) for chunk in chunks]
        if parts > 2:  # with two chunks, each complement is the other chunk
            proposals += [(None, parts - 1)] * parts
        for i, (proposal, next_parts) in enumerate(proposals):
            if proposal is None:
                skip = i - parts
                proposal = np.concatenate(chunks[:skip] + chunks[skip + 1:])
            if accepts(proposal):
                items, parts = proposal, next_parts
                break
        else:
            if parts == len(items):
                break
            parts = min(len(items), parts * 2)
    if len(items) == 1 and accepts(items[:0]):
        items = items[:0]
    return items


class _Search:
    """Current row positions in both tables, plus the bookkeeping for one reduction."""

    def __init__(self, left, right, link, check, is_valid, budget):
        self.source = left, right
        self.check, self.is_valid, self.budget = check, is_valid, budget
        self.stats = Stats()
        self.rows = [np.arange(len(left)), np.arange(len(right))]
        keys = pd.concat([left[link.left_key], right[link.right_key]], ignore_index=True)
        codes, unique = pd.factorize(keys)
        self.size = len(unique)
        self.codes = codes[:len(left)], codes[len(left):]
        self.matched = (self._present(1, self.rows[1])[self.codes[0]],
                        self._present(0, self.rows[0])[self.codes[1]])

    def _present(self, side, rows):
        """Boolean lookup by key code: does this key occur in these rows?"""
        present = np.zeros(self.size, dtype=bool)
        present[self.codes[side][rows]] = True
        return present

    def spend(self):
        if self.stats.trials + self.stats.verification_checks >= self.budget:
            raise Refusal("budget-exhausted", f"stopped after {self.budget} evaluations")

    def frames(self, rows=None):
        return [frame.iloc[r] for frame, r in zip(self.source, rows or self.rows)]

    def verify(self, runs, expected=None):
        def count():
            self.spend()
            self.stats.verification_checks += 1
        return verify(*self.frames(), self.check, self.is_valid,
                      expected=expected, runs=runs, before_check=count)

    def accepts(self, rows, target):
        self.spend()
        self.stats.trials += 1
        # Deleting the only partner of a row would invent an unmatched row that
        # the source never had, and with it a different bug.
        left_rows, right_rows = rows
        lost = self.matched[0][left_rows] & ~self._present(1, right_rows)[self.codes[0][left_rows]]
        if lost.any():
            self.stats.rejected_relationship += 1
            return False
        frames = self.frames(rows)
        try:
            if not _call_validity(self.is_valid, *frames):
                self.stats.rejected_invalid += 1
                return False
            self.stats.reduction_checks += 1
            survived = _call_check(self.check, *frames) == target
        except Refusal:
            raise
        except Exception:
            self.stats.rejected_error += 1
            return False
        if survived:
            self.rows = list(rows)
        return survived

    def try_left(self, proposal, target):
        # Right rows leave with their last left partner. Right rows that were
        # unmatched in the source stay for the right-hand pass to judge.
        right_rows = self.rows[1]
        codes = self.codes[1][right_rows]
        keep = ~self.matched[1][right_rows] | self._present(0, proposal)[codes]
        return self.accepts([proposal, right_rows[keep]], target)

    def try_right(self, proposal, target):
        return self.accepts([self.rows[0], proposal], target)


def reduce_tables(tables: Mapping[str, pd.DataFrame], link: Link, check: Check,
                  is_valid: Validity, *, max_evaluations: int = 1000,
                  verify_runs: int = 2) -> Reduction:
    """Return a smaller valid input with the same stable failure label, or refuse.

    ``max_evaluations`` limits trials plus verification checks. The result keeps
    row order, dtypes and index labels, so it is still private source data. No
    single further deletion the search can make is accepted. That does not make
    it the smallest possible case or show a shared root cause.
    """
    _require_supported(tables, link)
    if verify_runs < 2:
        raise ValueError("verify_runs must be at least 2")
    # Private snapshots, in case a callback holds a reference to the originals.
    left, right = (tables[name].copy() for name in (link.left, link.right))
    search = _Search(left, right, link, check, is_valid, max_evaluations)
    label = search.verify(verify_runs)
    if label == PASS:
        raise Refusal("passing-input", "the original input does not fail the check")
    while True:
        before = [len(rows) for rows in search.rows]
        shrink(search.rows[0], lambda rows: search.try_left(rows, label))
        shrink(search.rows[1], lambda rows: search.try_right(rows, label))
        if [len(rows) for rows in search.rows] == before:
            break
    try:
        search.verify(verify_runs, expected=label)
    except Refusal as refusal:
        if refusal.reason in {"failure-changed", "invalid-input"}:
            raise Refusal("unstable", "an accepted input no longer gives the same result") from None
        raise
    small = [frame.copy() for frame in search.frames()]
    return Reduction(dict(zip((link.left, link.right), small)), label, search.stats)
