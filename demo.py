"""A local research demo. All records and test functions are invented."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import NamedTuple

import pandas as pd

from joins import by_sale_time, keep_latest, plain_join


class Tables(NamedTuple):
    sales: pd.DataFrame
    prices: pd.DataFrame


def make_data(n=50_000, specials=None, earlier_first=False):
    if specials is None:
        specials = [n // 3]
    keys = [f"example-internal-{i + 700000}" for i in range(n)]
    times = (700040, 700200) if earlier_first else (700200, 700040)
    sales = pd.DataFrame({"sku": keys * 2, "sold_at": [times[0]] * n + [times[1]] * n})
    sales.insert(0, "ticket", range(900001, 900001 + len(sales)))
    prices = pd.DataFrame({
        "sku": keys + [keys[i] for i in specials],
        "valid_from": [700000] * n + [700100] * len(specials),
        "price": [12000 + i % 53 for i in range(n)] + [25500] * len(specials)
    })
    return Tables(sales, prices)


def expected(tables):
    # Independent reference for this small history per key. A cross-product
    # within each key is too expensive for long histories.
    possible = tables.sales.merge(tables.prices, on="sku")
    eligible = possible[possible.valid_from <= possible.sold_at]
    return eligible.sort_values("valid_from").drop_duplicates("ticket", keep="last")


def outcome(tables, fn):
    if tables.sales.empty or tables.prices.empty:
        return "invalid-subset"
    reference = expected(tables)
    if len(reference) != len(tables.sales):
        return "invalid-subset"
    result = fn(*tables)
    if result.ticket.duplicated().any():
        return "duplicate-ticket"
    if set(result.ticket) != set(tables.sales.ticket):
        return "lost-or-added-ticket"
    if (result.valid_from > result.sold_at).any():
        return "future-price"
    cols = ["sku", "sold_at", "valid_from", "price"]
    a = result.set_index("ticket")[cols].sort_index()
    b = reference.set_index("ticket")[cols].sort_index()
    return "pass" if a.equals(b) else "wrong-price"


def reduce_rows(df, accepts):
    """Try chunks and their complements, preserving row order."""
    parts = 2
    while len(df) > 1:
        bounds = [i * len(df) // parts for i in range(parts + 1)]
        for keep in ([True, False] if parts > 2 else [True]):
            for lo, hi in zip(bounds, bounds[1:]):
                proposal = df.iloc[lo:hi] if keep else pd.concat([df.iloc[:lo], df.iloc[hi:]])
                if accepts(proposal):
                    df = proposal
                    parts = max(2, parts - 1)
                    break
            else:
                continue
            break
        else:
            if parts >= len(df):
                break
            parts = min(len(df), parts * 2)
    return df


def minimize(tables, fn, target):
    if target in {"pass", "invalid-subset"} or outcome(tables, fn) != target:
        raise ValueError("A reproducible failing input is required")
    evaluations = 0

    def check(sales, prices):
        nonlocal evaluations
        evaluations += 1
        return outcome(Tables(sales, prices), fn) == target

    def linked(sales):
        return tables.prices[tables.prices.sku.isin(sales.sku)]

    sales = reduce_rows(tables.sales, lambda s: check(s, linked(s)))
    prices = reduce_rows(linked(sales), lambda p: check(sales, p))
    if not check(sales, prices):
        raise RuntimeError("Reduction did not preserve the failure")
    return Tables(sales, prices), evaluations


def synthesize(small, fn, target):
    # Shared ranks preserve order and equalities across both time columns.
    # This deliberately discards spacing and absolute scale.
    sales, prices = small
    keys = {x: f"item_{i}" for i, x in enumerate(sales.sku.unique())}
    times = sorted(set(sales.sold_at) | set(prices.valid_from))
    time_ids = {t: i + 1 for i, t in enumerate(times)}
    amounts = {p: 10 * (i + 1) for i, p in enumerate(sorted(set(prices.price)))}
    new = Tables(
        pd.DataFrame({"ticket": range(1, len(sales)+1), "sku": sales.sku.map(keys).tolist(),
                      "sold_at": sales.sold_at.map(time_ids).tolist()}),
        pd.DataFrame({"sku": prices.sku.map(keys).tolist(), "valid_from": prices.valid_from.map(time_ids).tolist(),
                      "price": prices.price.map(amounts).tolist()})
    )
    if outcome(new, fn) != target:
        raise ValueError("Substitution changed the failure. No case exported.")
    return new


def evaluate(tables):
    return {f.__name__: outcome(tables, f) for f in (plain_join, keep_latest, by_sale_time)}


def run(n=50_000):
    data = make_data(n)
    full = evaluate(data)
    cases, measurements = [], []
    for fn in (plain_join, keep_latest):
        target = full[fn.__name__]
        small, evaluations = minimize(data, fn, target)
        new = synthesize(small, fn, target)
        cases.append({
            "sales": new.sales.to_dict("records"), "prices": new.prices.to_dict("records"),
            "expected": expected(new).sort_values("ticket").to_dict("records")
        })
        measurements.append({"failure": target, "reduction_checks": evaluations,
                             "sales": len(new.sales), "prices": len(new.prices),
                             "results": evaluate(new)})
    return {"input": {"sales": len(data.sales), "prices": len(data.prices)},
            "full_results": full, "cases": measurements}, cases


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="New directory for synthetic cases and measurements")
    args = parser.parse_args()
    summary, fixtures = run()
    print(json.dumps(summary, indent=2))
    if args.out:
        args.out.mkdir(exist_ok=False)
        for name, value in [("cases", fixtures), ("measurements", summary)]:
            (args.out / (name + ".json")).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
