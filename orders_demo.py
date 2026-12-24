"""Orders example: a join that silently drops orders with no customer profile.

    python -B orders_demo.py

All data is invented. This adapter owns every order-specific name and rule.
"""
from dataclasses import asdict

import pandas as pd

from rowwitness import Link, reduce_tables, verify

LINK = Link("orders", "profiles", "customer", "customer_id")


def make_orders(n=500, missing=(137, 402)):
    """One customer per order, and a profile for each customer not listed in ``missing``."""
    customers = [f"buyer-{i}" for i in range(n)]
    orders = pd.DataFrame({"order_no": range(5000, 5000 + n), "customer": customers,
                           "amount": [20 + i % 31 for i in range(n)]})
    known = [i for i in range(n) if i not in missing]
    profiles = pd.DataFrame({"customer_id": [customers[i] for i in known],
                             "region": [("north", "south")[i % 2] for i in known]})
    return {"orders": orders, "profiles": profiles}


def inner_join(orders, profiles):
    return orders.merge(profiles, left_on="customer", right_on="customer_id", how="inner")


def left_join(orders, profiles):
    return orders.merge(profiles, left_on="customer", right_on="customer_id", how="left")


def is_valid(orders, profiles):
    """Both tables have rows, and neither repeats its identifier."""
    if orders.empty or profiles.empty:
        return False
    return not (orders["order_no"].duplicated().any()
                or profiles["customer_id"].duplicated().any())


def make_check(candidate):
    """Every order must come out exactly once. The candidate only sees copies."""
    def check(orders, profiles):
        result = candidate(orders.copy(), profiles.copy())
        if result["order_no"].duplicated().any():
            return "duplicate-order"
        if set(result["order_no"]) != set(orders["order_no"]):
            return "order-dropped"
        return "pass"
    return check


def main():
    source = make_orders()
    reduction = reduce_tables(source, LINK, make_check(inner_join), is_valid)
    print(f"inner_join fails: {reduction.label}")
    for name, table in reduction.tables.items():
        print(f"{name}: {len(source[name])} rows reduced to {len(table)}")
    print(f"stats: {asdict(reduction.stats)}")
    for name, table in reduction.tables.items():
        print(f"\n{name} (invented data)\n{table.to_string(index=False)}")
    check = make_check(left_join)
    small = verify(*reduction.tables.values(), check, is_valid)
    full = verify(*source.values(), check, is_valid)
    print(f"\nleft_join on the small input: {small}")
    print(f"left_join on the full input: {full}")


if __name__ == "__main__":
    main()
