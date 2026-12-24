"""Replace every cell by an explicit rule. There is no default and no passthrough."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

import pandas as pd

from .reducer import Refusal, is_text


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


Rule = Alias | Rank


def substitute(tables: Mapping[str, pd.DataFrame], rules: Mapping[str, Mapping[str, Rule]],
               *, source: Mapping[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Build new frames with new indexes. ``source`` is only used to refuse text collisions."""
    if set(tables) != set(rules):
        raise Refusal("missing-rule", "tables and rules do not name the same tables")
    columns: dict[Rule, list[pd.Series]] = {}
    for name, frame in tables.items():
        if set(frame.columns) != set(rules[name]):
            raise Refusal("missing-rule", f"columns of {name} do not match its declared rules")
        for column in frame:
            rule, series = rules[name][column], frame[column]
            fits = is_text(series) if isinstance(rule, Alias) else (
                isinstance(rule, Rank) and series.dtype.kind in "iuf" and not series.isna().any())
            if not fits:
                raise Refusal("unsupported-input", f"the rule for {name}.{column} does not fit it")
            columns.setdefault(rule, []).append(series)
    if len({rule.domain for rule in columns}) != len(columns):
        raise Refusal("missing-rule", "rules that share a domain must be identical")

    mappings = {}
    for rule, members in columns.items():
        values = [value for series in members for value in series.tolist()]
        if isinstance(rule, Alias):  # numbered by first appearance
            mappings[rule] = {v: f"{rule.prefix}{i}" for i, v in enumerate(dict.fromkeys(values))}
        else:
            mappings[rule] = {v: i * rule.step for i, v in enumerate(sorted(set(values)), 1)}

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

    made = {v for rule, m in mappings.items() if isinstance(rule, Alias) for v in m.values()}
    for frame in source.values():
        for column in frame:
            if is_text(frame[column]) and not made.isdisjoint(frame[column]):
                raise Refusal("value-collision", "a generated name also occurs in the source")
    return result
