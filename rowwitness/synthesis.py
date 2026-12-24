"""Replace every cell by an explicit rule. There is no default and no passthrough."""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import chain
from typing import Iterator, Mapping

import numpy as np
import pandas as pd

from .reducer import (Check, Refusal, Validity, _call_check, _call_validity, is_text, verify)


@dataclass(frozen=True)
class Alias:
    """Text becomes prefix + number, consistently for every column in the domain."""

    domain: str
    prefix: str


@dataclass(frozen=True)
class Rank:
    """Numbers become 1, 2, 3... times step. Order and equality survive, spacing does not."""

    domain: str
    step: int = 1


@dataclass(frozen=True)
class Choose:
    """Values that the user declares public, all text or all integers, simplest first.

    ``find_substitution`` looks for values from this list that keep the failure. Equal
    values stay equal, different ones stay different, and integers keep their order.
    """

    domain: str
    values: tuple

    def __post_init__(self):
        values = tuple(self.values)
        kinds = {type(v) for v in values}
        if kinds not in ({str}, {int}) or len(set(values)) != len(values):
            raise ValueError("Choose needs distinct values that are all text or all integers")
        object.__setattr__(self, "values", values)


Rule = Alias | Rank | Choose
Tables = Mapping[str, pd.DataFrame]
Rules = Mapping[str, Mapping[str, Rule]]


@dataclass(frozen=True)
class Substitution:
    tables: dict[str, pd.DataFrame]
    public_values: dict[str, list]  # domain -> declared values that now appear in the tables
    attempts: int = field(default=0, repr=False)


def _fits(rule: Rule, series: pd.Series) -> bool:
    if isinstance(rule, Alias) or (isinstance(rule, Choose) and isinstance(rule.values[0], str)):
        return is_text(series)
    if isinstance(rule, Rank):
        return series.dtype.kind in "iuf" and not series.isna().any()
    if not isinstance(rule, Choose) or series.dtype.kind not in "iu":
        return False
    limits = np.iinfo(series.dtype)
    return limits.min <= min(rule.values) and max(rule.values) <= limits.max


def _values_by_rule(tables: Tables, rules: Rules) -> dict[Rule, list]:
    """Distinct values per rule: text by first appearance, numbers in increasing order."""
    if set(tables) != set(rules):
        raise Refusal("missing-rule", "tables and rules do not name the same tables")
    columns: dict[Rule, list[pd.Series]] = {}
    for name, frame in tables.items():
        if set(frame.columns) != set(rules[name]):
            raise Refusal("missing-rule", f"columns of {name} do not match its declared rules")
        for column in frame:
            rule = rules[name][column]
            if not _fits(rule, frame[column]):
                raise Refusal("unsupported-input", f"the rule for {name}.{column} does not fit it")
            columns.setdefault(rule, []).append(frame[column])
    if len({rule.domain for rule in columns}) != len(columns):
        raise Refusal("missing-rule", "rules that share a domain must be identical")
    result = {}
    for rule, members in columns.items():
        values = dict.fromkeys(chain.from_iterable(series.tolist() for series in members))
        result[rule] = list(values) if is_text(members[0]) else sorted(values)
    return result


def _plain_mapping(rule: Rule, values: list) -> dict:
    if isinstance(rule, Rank):
        return {v: i * rule.step for i, v in enumerate(values, 1)}
    return {v: f"{rule.prefix}{i}" for i, v in enumerate(values)}


def _apply(tables: Tables, rules: Rules, mappings: Mapping[Rule, dict]) -> dict[str, pd.DataFrame]:
    result = {}
    for name, frame in tables.items():
        new = {}
        for column in frame:
            mapping = mappings[rules[name][column]]
            values = [mapping[v] for v in frame[column].tolist()]
            try:
                new[column] = pd.Series(values, dtype=frame[column].dtype)
            except (OverflowError, ValueError):
                raise Refusal("unsupported-input", f"{name}.{column} cannot hold ranks") from None
        result[name] = pd.DataFrame(new, columns=frame.columns)
    return result


def _refuse_collisions(mappings: Mapping[Rule, dict], source: Tables) -> None:
    """Generated names must be new. Declared public values may also occur in the source."""
    made = {v for rule, m in mappings.items() if isinstance(rule, Alias) for v in m.values()}
    for frame in source.values():
        for column in frame:
            if is_text(frame[column]) and not made.isdisjoint(frame[column]):
                raise Refusal("value-collision", "a generated name also occurs in the source")


def substitute(tables: Tables, rules: Rules, *, source: Tables) -> dict[str, pd.DataFrame]:
    """Build new frames with new indexes. ``source`` is only used to refuse text collisions."""
    values = _values_by_rule(tables, rules)
    if any(isinstance(rule, Choose) for rule in values):
        raise Refusal("missing-rule", "Choose rules need find_substitution")
    mappings = {rule: _plain_mapping(rule, members) for rule, members in values.items()}
    result = _apply(tables, rules, mappings)
    _refuse_collisions(mappings, source)
    return result


def _with_total(slots: list[tuple[int, int, bool]], total: int) -> Iterator[list[tuple]]:
    """Every way to pick list positions that add up to ``total``.

    A slot (size, count, ordered) needs ``count`` different positions below ``size``. Integers
    are unordered, because their order already decides which value gets which position.
    """
    if not slots:
        if total == 0:
            yield []
        return
    (size, count, ordered), rest = slots[0], slots[1:]
    later_least = sum(c * (c - 1) // 2 for _, c, _ in rest)
    later_most = sum(c * (2 * n - c - 1) // 2 for n, c, _ in rest)

    def pick(chosen, left):
        missing = count - len(chosen)
        if missing == 0:
            if later_least <= left <= later_most:
                for others in _with_total(rest, left):
                    yield [tuple(chosen), *others]
            return
        start = 0 if ordered or not chosen else chosen[-1] + 1
        free = [p for p in range(start, size) if p not in chosen]
        if (len(free) < missing or sum(free[:missing]) + later_least > left
                or sum(free[-missing:]) + later_most < left):
            return
        for position in free:
            yield from pick([*chosen, position], left - position)

    yield from pick([], total)


def _assignments(choices: Mapping[Choose, list]) -> Iterator[dict[Choose, dict]]:
    """All starts of the lists, then all ends, then everything by total position."""
    slots = [(len(rule.values), len(values), isinstance(rule.values[0], str))
             for rule, values in choices.items()]
    least = sum(c * (c - 1) // 2 for _, c, _ in slots)
    most = sum(c * (2 * n - c - 1) // 2 for n, c, _ in slots)
    first, last = (next(_with_total(slots, total)) for total in (least, most))
    everything = (a for total in range(least, most + 1) for a in _with_total(slots, total))
    for positions in chain([first, last], (a for a in everything if a not in (first, last))):
        mappings = {}
        for (rule, values), picked in zip(choices.items(), positions):
            public = [rule.values[p] for p in picked]
            mappings[rule] = dict(zip(values, public if _is_word(public) else sorted(public)))
        yield mappings


def _is_word(values: list) -> bool:
    return isinstance(values[0], str)


def find_substitution(tables: Tables, rules: Rules, check: Check, is_valid: Validity, label: str,
                      *, source: Tables, max_attempts: int = 500) -> Substitution:
    """Replace every cell, searching the declared public values for ones that keep ``label``.

    The search sees which source values are equal and how numbers are ordered, never the
    values themselves. The failure may have a different trigger than in the source.
    """
    values = _values_by_rule(tables, rules)
    choices = {rule: members for rule, members in values.items() if isinstance(rule, Choose)}
    for rule, members in choices.items():
        if len(members) > len(rule.values):
            raise Refusal("too-few-candidates", f"{rule.domain} needs {len(members)} public values")
    plain = {rule: _plain_mapping(rule, m) for rule, m in values.items() if rule not in choices}
    _refuse_collisions(plain, source)
    attempts = 0
    for chosen in _assignments(choices) if choices else [{}]:
        if attempts >= max_attempts:
            raise Refusal("budget-exhausted", f"stopped after {max_attempts} sets of public values")
        attempts += 1
        result = _apply(tables, rules, plain | chosen)
        try:
            same = (_call_validity(is_valid, *result.values())
                    and _call_check(check, *result.values()) == label)
        except Refusal:
            raise
        except Exception:  # an unrelated error is not the same failure
            same = False
        if same:
            verify(*result.values(), check, is_valid, expected=label)
            used = {rule.domain: list(mapping.values()) for rule, mapping in chosen.items()}
            return Substitution(result, used, attempts)
    if choices:
        raise Refusal("no-candidate-works", "no set of the declared public values keeps the failure")
    raise Refusal("failure-changed", "the original failure label did not survive")


def blocking_columns(tables: Tables, rules: Rules, check: Check, is_valid: Validity,
                     label: str) -> list[str]:
    """Columns whose content matters: the failure is lost when only their domain is replaced.

    For local use on a reduced case. It returns names such as ``orders.status`` and no values.
    An empty list can also mean that only a combination of columns matters.
    """
    blocked = []
    for rule, members in _values_by_rule(tables, rules).items():
        stand_in = Alias(rule.domain, "name_") if _is_word(members) else Rank(rule.domain)
        mapping = _plain_mapping(stand_in, members)
        places = [(t, c) for t, frame in tables.items() for c in frame if rules[t][c] == rule]
        changed = {name: frame.copy() for name, frame in tables.items()}
        for t, c in places:
            changed[t][c] = pd.Series([mapping[v] for v in tables[t][c].tolist()],
                                      index=changed[t].index, dtype=tables[t][c].dtype)
        try:
            verify(*changed.values(), check, is_valid, expected=label)
        except Refusal:
            blocked += [f"{t}.{c}" for t, c in places]
    return blocked
