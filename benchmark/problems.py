"""The nine problems of benchmark/dictionary.md: data, pipelines and two result checks."""

from dataclasses import dataclass
from typing import Callable

import numpy as np
import pandas as pd

N = 20_000


@dataclass(frozen=True)
class Problem:
    name: str
    held_out: bool
    left: str
    right: str
    left_key: str
    right_key: str
    domains: dict
    label: str | None
    make_data: Callable
    pipeline: Callable
    fixed: Callable
    is_valid: Callable
    check: Callable
    judge: Callable


# ---------------------------------------------------------------- shared helpers

def _ids(n):
    return np.arange(1, n + 1, dtype="int64")


def _codes(prefix, n):
    return np.array([f"{prefix}{i:05d}" for i in range(n)], dtype=object)


def _few(rng, pool, low=1, high=5):
    """Between low and high distinct members of pool."""
    return rng.choice(pool, int(rng.integers(low, high + 1)), replace=False)


def _shuffle(rng, frame):
    return frame.iloc[rng.permutation(len(frame))].reset_index(drop=True)


def _table(frame, ints=(), texts=()):
    """Exactly these columns, at least one row, int64 numbers, non-empty ASCII text."""
    if len(frame) < 1 or sorted(frame.columns) != sorted([*ints, *texts]):
        return False
    if any(frame[c].dtype != np.dtype("int64") for c in ints):
        return False
    return all(
        frame[c].dtype == np.dtype(object)
        and all(isinstance(v, str) and v != "" and v.isascii() for v in frame[c])
        for c in texts
    )


def _within(series, low, high):
    return bool(series.between(low, high).all())


def _unique(frame, *columns):
    return not frame.duplicated(list(columns)).any()


def _listed(left, right, key):
    return bool(left[key].isin(right[key]).all())


def _make_check(expected, key, column, lost="row-lost", wrong=None):
    """Vectorised check; `expected` maps the inputs to a Series of values indexed by id."""

    def check(left, right, pipeline):
        out = pipeline(left.copy(), right.copy())
        if key not in out.columns or column not in out.columns:
            return "bad-schema"
        if out[key].duplicated().any():
            return "duplicated"
        want = expected(left, right)
        ids = pd.Index(out[key])
        if not want.index.isin(ids).all():
            return lost
        if not ids.isin(want.index).all():
            return "row-added"
        got = pd.Series(out[column].to_numpy(), index=ids).reindex(want.index)
        bad = ~(got.eq(want) | (got.isna() & want.isna()))
        if not bad.any():
            return "pass"
        return wrong(left, right, want[bad], got[bad]) if wrong else "wrong-value"

    return check


def _make_judge(expected, key, column, lost="row-lost", wrong=None):
    """Loop-based check; `expected` maps lists of records to a dict of id -> value."""

    def judge(left, right, pipeline):
        out = pipeline(left.copy(), right.copy())
        if key not in out.columns or column not in out.columns:
            return "bad-schema"
        got = {}
        for row in out.to_dict("records"):
            if row[key] in got:
                return "duplicated"
            got[row[key]] = row[column]
        lefts, rights = left.to_dict("records"), right.to_dict("records")
        want = expected(lefts, rights)
        for ident in want:
            if ident not in got:
                return lost
        for ident in got:
            if ident not in want:
                return "row-added"
        bad = []
        for ident, value in want.items():
            found = got[ident]
            if value is None:
                same = bool(pd.isna(found))
            else:
                same = not pd.isna(found) and found == value
            if not same:
                bad.append((ident, value, found))
        if not bad:
            return "pass"
        return wrong(lefts, rights, bad) if wrong else "wrong-value"

    return judge


# ---------------------------------------------------------------- shipments

def _shipments_data(seed=0):
    rng = np.random.default_rng(seed)
    skus = _codes("SKU", 5000)
    sent = rng.choice(skus, N)
    left = pd.DataFrame({"shipment_id": _ids(N), "sku": sent})
    right = pd.DataFrame({
        "sku": skus,
        "supplier": rng.choice(_codes("SUP", 300), len(skus)),
        "priority": rng.integers(1, 9, len(skus)),
    })
    second = right[right.sku.isin(_few(rng, np.unique(sent), 1, 3))].copy()
    second["priority"] += 1
    second["supplier"] = _codes("ALT", len(second))
    right = pd.concat([right, second], ignore_index=True)
    return _shuffle(rng, left), _shuffle(rng, right)


def _shipments_pipeline(shipments, products):
    return shipments.merge(products, on="sku", how="left")


def _shipments_fixed(shipments, products):
    best = products.sort_values("priority").drop_duplicates("sku")
    return shipments.merge(best, on="sku", how="left")


def _shipments_valid(shipments, products):
    return (
        _table(shipments, ["shipment_id"], ["sku"])
        and _table(products, ["priority"], ["sku", "supplier"])
        and _unique(shipments, "shipment_id")
        and _within(products.priority, 1, 9)
        and _unique(products, "sku", "priority")
        and _listed(shipments, products, "sku")
    )


def _shipments_expected(shipments, products):
    lowest = products.priority == products.groupby("sku").priority.transform("min")
    supplier = products[lowest].set_index("sku").supplier
    return pd.Series(shipments.sku.map(supplier).to_numpy(), index=shipments.shipment_id)


def _shipments_loop(shipments, products):
    best = {}
    for p in products:
        if p["sku"] not in best or p["priority"] < best[p["sku"]]["priority"]:
            best[p["sku"]] = p
    return {s["shipment_id"]: best[s["sku"]]["supplier"] for s in shipments}


# ---------------------------------------------------------------- sales

def _sales_data(seed=0):
    rng = np.random.default_rng(seed)
    items = _codes("ITEM", 2000)
    left = pd.DataFrame({
        "ticket": _ids(N),
        "item": rng.choice(items, N),
        "sold_at": rng.integers(1000, 10_000, N),
    })
    rows = []
    for item in items:
        earlier = rng.choice(np.arange(1, 1000), int(rng.integers(1, 4)), replace=False)
        for start in [0, *earlier]:
            rows.append((item, int(start), int(rng.integers(1, 500))))
    early = np.unique(left.item[left.sold_at < 8000].to_numpy())
    for item in _few(rng, early, 1, 3):
        latest = max((r for r in rows if r[0] == item), key=lambda r: r[1])
        rows.append((item, int(rng.integers(8000, 9000)), latest[2] + int(rng.integers(1, 100))))
    right = pd.DataFrame(rows, columns=["item", "valid_from", "price"])
    return _shuffle(rng, left), _shuffle(rng, right)


def _sales_pipeline(sales, prices):
    latest = prices.sort_values("valid_from").drop_duplicates("item", keep="last")
    return sales.merge(latest, on="item", how="left")


def _sales_fixed(sales, prices):
    return pd.merge_asof(
        sales.sort_values("sold_at"), prices.sort_values("valid_from"),
        left_on="sold_at", right_on="valid_from", by="item",
    )


def _sales_valid(sales, prices):
    if not (
        _table(sales, ["ticket", "sold_at"], ["item"])
        and _table(prices, ["valid_from", "price"], ["item"])
        and _unique(sales, "ticket")
        and _unique(prices, "item", "valid_from")
        and bool((prices.price >= 1).all())
    ):
        return False
    first = sales.item.map(prices.groupby("item").valid_from.min())
    return bool((first.notna() & (first <= sales.sold_at)).all())


def _sales_expected(sales, prices):
    pairs = sales.merge(prices, on="item")
    pairs = pairs[pairs.valid_from <= pairs.sold_at].sort_values("valid_from")
    return pairs.drop_duplicates("ticket", keep="last").set_index("ticket").price


def _sales_wrong(sales, prices, want, got):
    pairs = sales[sales.ticket.isin(want.index)].merge(prices, on="item")
    future = pairs[pairs.valid_from > pairs.sold_at]
    hit = future.price.eq(future.ticket.map(got))
    return "future-price" if hit.any() else "wrong-value"


def _history(prices):
    by_item = {}
    for p in prices:
        by_item.setdefault(p["item"], []).append(p)
    return by_item


def _sales_loop(sales, prices):
    history, result = _history(prices), {}
    for s in sales:
        best = None
        for p in history[s["item"]]:
            if p["valid_from"] <= s["sold_at"]:
                if best is None or p["valid_from"] > best["valid_from"]:
                    best = p
        result[s["ticket"]] = best["price"]
    return result


def _sales_loop_wrong(sales, prices, bad):
    history = _history(prices)
    by_ticket = {s["ticket"]: s for s in sales}
    for ticket, _, found in bad:
        sale = by_ticket[ticket]
        for p in history[sale["item"]]:
            if p["valid_from"] > sale["sold_at"] and p["price"] == found:
                return "future-price"
    return "wrong-value"


# ---------------------------------------------------------------- bookings

def _bookings_data(seed=0):
    rng = np.random.default_rng(seed)
    guests = _codes("G", 6000)
    names = rng.choice(guests, N)
    missing = _few(rng, np.arange(N))
    names[missing] = _codes("WALKIN", len(missing))
    left = pd.DataFrame({"booking_id": _ids(N), "guest": names})
    countries = np.array(["FR", "DE", "ES", "IT", "MA", "PT", "NL"], dtype=object)
    right = pd.DataFrame({"guest": guests, "country": rng.choice(countries, len(guests))})
    return _shuffle(rng, left), _shuffle(rng, right)


def _bookings_pipeline(bookings, guests):
    return bookings.merge(guests, on="guest")


def _bookings_fixed(bookings, guests):
    return bookings.merge(guests, on="guest", how="left")


def _bookings_valid(bookings, guests):
    return (
        _table(bookings, ["booking_id"], ["guest"])
        and _table(guests, texts=["guest", "country"])
        and _unique(bookings, "booking_id")
        and _unique(guests, "guest")
    )


def _bookings_expected(bookings, guests):
    country = bookings.guest.map(guests.set_index("guest").country)
    return pd.Series(country.to_numpy(), index=bookings.booking_id)


def _bookings_loop(bookings, guests):
    country = {g["guest"]: g["country"] for g in guests}
    return {b["booking_id"]: country.get(b["guest"]) for b in bookings}


# ---------------------------------------------------------------- trips

def _trips_data(seed=0):
    rng = np.random.default_rng(seed)
    vehicles = _codes("V", 5500)
    start = rng.integers(0, 2500, 5000)
    right = pd.DataFrame({
        "vehicle": vehicles[:5000],
        "valid_from": start,
        "valid_to": start + rng.integers(0, 1100, 5000),
    })
    used = rng.choice(vehicles, N)
    day = rng.integers(0, 3651, N)
    end = pd.Series(used).map(right.set_index("vehicle").valid_to).to_numpy()
    day[day == end] += 1
    edge = _few(rng, np.flatnonzero(~np.isnan(end)))
    day[edge] = end[edge].astype("int64")
    left = pd.DataFrame({"trip_id": _ids(N), "vehicle": used, "day": day})
    return _shuffle(rng, left), _shuffle(rng, right)


def _trips_pipeline(trips, permits):
    out = trips.merge(permits, on="vehicle", how="left")
    out["covered"] = (out.day >= out.valid_from) & (out.day < out.valid_to)
    return out


def _trips_fixed(trips, permits):
    out = trips.merge(permits, on="vehicle", how="left")
    out["covered"] = (out.day >= out.valid_from) & (out.day <= out.valid_to)
    return out


def _trips_valid(trips, permits):
    return (
        _table(trips, ["trip_id", "day"], ["vehicle"])
        and _table(permits, ["valid_from", "valid_to"], ["vehicle"])
        and _unique(trips, "trip_id")
        and _unique(permits, "vehicle")
        and _within(trips.day, 0, 3650)
        and _within(permits.valid_from, 0, 3650)
        and _within(permits.valid_to, 0, 3650)
        and bool((permits.valid_from <= permits.valid_to).all())
    )


def _trips_expected(trips, permits):
    by_vehicle = permits.set_index("vehicle")
    start = trips.vehicle.map(by_vehicle.valid_from)
    end = trips.vehicle.map(by_vehicle.valid_to)
    return pd.Series(trips.day.between(start, end).to_numpy(), index=trips.trip_id)


def _trips_loop(trips, permits):
    span = {p["vehicle"]: (p["valid_from"], p["valid_to"]) for p in permits}
    result = {}
    for t in trips:
        permit = span.get(t["vehicle"])
        result[t["trip_id"]] = permit is not None and permit[0] <= t["day"] <= permit[1]
    return result


def _cover_wrong(*_):
    return "wrong-cover"


# ---------------------------------------------------------------- orders

def _orders_data(seed=0):
    rng = np.random.default_rng(seed)
    customers = _codes("CU", 5000)
    statuses = np.array(["NEW", "PAID", "SHIPPED", "CANCELLED"], dtype=object)
    status = rng.choice(statuses, N, p=[0.2, 0.45, 0.25, 0.1])
    status[_few(rng, np.arange(N))] = "UNPAID"
    left = pd.DataFrame({
        "order_id": _ids(N),
        "customer": rng.choice(customers, N),
        "status": status,
        "amount": rng.integers(1, 10_001, N),
    })
    regions = np.array(["north", "south", "east", "west", "centre"], dtype=object)
    right = pd.DataFrame({"customer": customers, "region": rng.choice(regions, len(customers))})
    return _shuffle(rng, left), _shuffle(rng, right)


def _revenue(paid, customers):
    totals = paid.merge(customers, on="customer").groupby("region").amount.sum()
    out = pd.DataFrame({"region": customers.region.unique()})
    out["revenue"] = out.region.map(totals).fillna(0).astype("int64")
    return out


def _orders_pipeline(orders, customers):
    return _revenue(orders[orders.status.str.contains("PAID")], customers)


def _orders_fixed(orders, customers):
    return _revenue(orders[orders.status == "PAID"], customers)


def _orders_valid(orders, customers):
    return (
        _table(orders, ["order_id", "amount"], ["customer", "status"])
        and _table(customers, texts=["customer", "region"])
        and _unique(orders, "order_id")
        and _within(orders.amount, 1, 10_000)
        and _unique(customers, "customer")
        and _listed(orders, customers, "customer")
    )


def _orders_expected(orders, customers):
    region = orders.customer.map(customers.set_index("customer").region)
    amount = orders.amount.where(orders.status == "PAID", 0)
    totals = amount.groupby(region).sum()
    return totals.reindex(customers.region.unique(), fill_value=0)


def _orders_loop(orders, customers):
    region = {c["customer"]: c["region"] for c in customers}
    result = {c["region"]: 0 for c in customers}
    for o in orders:
        if o["status"] == "PAID":
            result[region[o["customer"]]] += o["amount"]
    return result


def _revenue_wrong(*_):
    return "wrong-revenue"


# ---------------------------------------------------------------- tickets

def _tickets_data(seed=0):
    rng = np.random.default_rng(seed)
    clients = _codes("CL", 5000)
    raw = rng.choice(clients, N)
    unknown = rng.choice(N, 250, replace=False)
    raw[unknown] = rng.choice(_codes("ZZ", 80), len(unknown))
    known = np.setdiff1d(np.arange(N), unknown)
    for i, row in enumerate(_few(rng, known, 2, 5)):
        raw[row] = raw[row] + " " if i % 2 == 0 else raw[row].lower()
    left = pd.DataFrame({"ticket_id": _ids(N), "client": raw})
    tiers = np.array(["gold", "silver", "bronze"], dtype=object)
    right = pd.DataFrame({"client": clients, "tier": rng.choice(tiers, len(clients))})
    return _shuffle(rng, left), _shuffle(rng, right)


def _tickets_pipeline(tickets, clients):
    return tickets.merge(clients, on="client", how="left")


def _normal(codes):
    return codes.str.strip(" ").str.lower()


def _tickets_fixed(tickets, clients):
    known = clients.assign(code=_normal(clients.client))[["code", "tier"]]
    out = tickets.assign(code=_normal(tickets.client)).merge(known, on="code", how="left")
    return out.drop(columns="code")


def _tickets_valid(tickets, clients):
    if not (
        _table(tickets, ["ticket_id"], ["client"])
        and _table(clients, texts=["client", "tier"])
        and _unique(tickets, "ticket_id")
    ):
        return False
    known = _normal(clients.client)
    return bool((_normal(tickets.client) != "").all() and (known != "").all()
                and not known.duplicated().any())


def _tickets_expected(tickets, clients):
    tier = pd.Series(clients.tier.to_numpy(), index=_normal(clients.client))
    return pd.Series(_normal(tickets.client).map(tier).to_numpy(), index=tickets.ticket_id)


def _tickets_wrong(tickets, clients, want, got):
    return "tier-missing" if (got.isna() & want.notna()).any() else "wrong-value"


def _tickets_loop(tickets, clients):
    tier = {c["client"].strip(" ").lower(): c["tier"] for c in clients}
    return {t["ticket_id"]: tier.get(t["client"].strip(" ").lower()) for t in tickets}


def _tickets_loop_wrong(tickets, clients, bad):
    for _, value, found in bad:
        if value is not None and pd.isna(found):
            return "tier-missing"
    return "wrong-value"


# ---------------------------------------------------------------- usage

def _usage_data(seed=0):
    rng = np.random.default_rng(seed)
    meters = _codes("M", 5000)
    meter = rng.choice(meters, N)
    units = rng.integers(0, 1001, N)
    rate = rng.integers(1, 501, len(meters))
    for row in _few(rng, np.arange(N), 1, 3):
        units[row] = rng.integers(500_000, 1_000_001)
        rate[meters == meter[row]] = rng.integers(5000, 10_001)
    left = pd.DataFrame({"reading_id": _ids(N), "meter": meter, "units": units})
    right = pd.DataFrame({"meter": meters, "rate": rate})
    return _shuffle(rng, left), _shuffle(rng, right)


def _usage_pipeline(usage, meters):
    rows = usage.merge(meters, on="meter")
    cost = rows.units.astype("int32") * rows.rate.astype("int32")
    totals = cost.groupby(rows.meter).sum().astype("int32")
    out = meters[["meter"]].copy()
    out["charge"] = out.meter.map(totals).fillna(0).astype("int64")
    return out


def _usage_fixed(usage, meters):
    rows = usage.merge(meters, on="meter")
    totals = (rows.units * rows.rate).groupby(rows.meter).sum()
    out = meters[["meter"]].copy()
    out["charge"] = out.meter.map(totals).fillna(0).astype("int64")
    return out


def _usage_valid(usage, meters):
    return (
        _table(usage, ["reading_id", "units"], ["meter"])
        and _table(meters, ["rate"], ["meter"])
        and _unique(usage, "reading_id")
        and _within(usage.units, 0, 1_000_000)
        and _within(meters.rate, 1, 10_000)
        and _unique(meters, "meter")
        and _listed(usage, meters, "meter")
    )


def _usage_expected(usage, meters):
    units = usage.groupby("meter").units.sum().reindex(meters.meter, fill_value=0)
    return units * meters.rate.to_numpy()


def _usage_loop(usage, meters):
    rate = {m["meter"]: m["rate"] for m in meters}
    result = {m["meter"]: 0 for m in meters}
    for u in usage:
        result[u["meter"]] += u["units"] * rate[u["meter"]]
    return result


def _charge_wrong(*_):
    return "wrong-charge"


# ---------------------------------------------------------------- accounts

def _accounts_data(seed=0):
    rng = np.random.default_rng(seed)
    names = _codes("AC", N)
    counts = rng.choice(6, N, p=[0.1, 0.45, 0.3, 0.07, 0.04, 0.04])
    for row in _few(rng, np.arange(N), 1, 2):
        counts[row] = rng.integers(55, 71)
    left = pd.DataFrame({"account_id": _ids(N), "account": names})
    right = pd.DataFrame({
        "account": np.repeat(names, counts),
        "event_no": np.concatenate([_ids(c) for c in counts]),
    })
    return _shuffle(rng, left), _shuffle(rng, right)


def _event_counts(accounts, events):
    out = accounts.copy()
    out["events"] = out.account.map(events.groupby("account").size()).fillna(0).astype("int64")
    return out


def _accounts_pipeline(accounts, events):
    return _event_counts(accounts, events.groupby("account").head(50))


def _accounts_fixed(accounts, events):
    return _event_counts(accounts, events)


def _accounts_valid(accounts, events):
    return (
        _table(accounts, ["account_id"], ["account"])
        and _table(events, ["event_no"], ["account"])
        and _unique(accounts, "account_id")
        and _unique(accounts, "account")
        and _unique(events, "account", "event_no")
    )


def _accounts_expected(accounts, events):
    counts = accounts.account.map(events.account.value_counts()).fillna(0)
    return pd.Series(counts.to_numpy("int64"), index=accounts.account_id)


def _accounts_wrong(accounts, events, want, got):
    return "events-lost" if (got < want).any() else "wrong-value"


def _accounts_loop(accounts, events):
    counts = {}
    for e in events:
        counts[e["account"]] = counts.get(e["account"], 0) + 1
    return {a["account_id"]: counts.get(a["account"], 0) for a in accounts}


def _accounts_loop_wrong(accounts, events, bad):
    for _, value, found in bad:
        if found < value:
            return "events-lost"
    return "wrong-value"


# ---------------------------------------------------------------- loans

def _loans_data(seed=0):
    rng = np.random.default_rng(seed)
    members = _codes("MB", 6000)
    left = pd.DataFrame({
        "loan_id": _ids(N),
        "member": rng.choice(np.concatenate([members, _codes("GUEST", 100)]), N),
        "day": rng.integers(0, 3651, N),
    })
    right = pd.DataFrame({"member": members, "joined": rng.integers(0, 3651, len(members))})
    return _shuffle(rng, left), _shuffle(rng, right)


def _loans_pipeline(loans, members):
    out = loans.merge(members, on="member", how="left")
    out["early"] = out.day < out.joined
    return out


def _loans_valid(loans, members):
    return (
        _table(loans, ["loan_id", "day"], ["member"])
        and _table(members, ["joined"], ["member"])
        and _unique(loans, "loan_id")
        and _within(loans.day, 0, 3650)
        and _within(members.joined, 0, 3650)
        and _unique(members, "member")
    )


def _loans_expected(loans, members):
    joined = loans.member.map(members.set_index("member").joined)
    return pd.Series((loans.day < joined).to_numpy(), index=loans.loan_id)


def _loans_loop(loans, members):
    joined = {m["member"]: m["joined"] for m in members}
    return {
        row["loan_id"]: row["member"] in joined and row["day"] < joined[row["member"]]
        for row in loans
    }


# ---------------------------------------------------------------- registry

def _problem(name, held_out, right, key, domains, label, data, pipeline, fixed, valid,
             expected, loop, ident, column, lost="row-lost", wrong=None, loop_wrong=None):
    return Problem(
        name, held_out, name, right, key, key,
        {name: domains[0], right: domains[1]},
        label, data, pipeline, fixed, valid,
        _make_check(expected, ident, column, lost, wrong),
        _make_judge(loop, ident, column, lost, loop_wrong),
    )


def _same(*columns):
    return {c: c for c in columns}


PROBLEMS: dict[str, Problem] = {p.name: p for p in [
    _problem(
        "shipments", False, "products", "sku",
        (_same("shipment_id", "sku"), _same("sku", "supplier", "priority")),
        "duplicated", _shipments_data, _shipments_pipeline, _shipments_fixed, _shipments_valid,
        _shipments_expected, _shipments_loop, "shipment_id", "supplier",
    ),
    _problem(
        "sales", False, "prices", "item",
        ({**_same("ticket", "item"), "sold_at": "time"},
         {**_same("item", "price"), "valid_from": "time"}),
        "future-price", _sales_data, _sales_pipeline, _sales_fixed, _sales_valid,
        _sales_expected, _sales_loop, "ticket", "price",
        wrong=_sales_wrong, loop_wrong=_sales_loop_wrong,
    ),
    _problem(
        "bookings", False, "guests", "guest",
        (_same("booking_id", "guest"), _same("guest", "country")),
        "booking-lost", _bookings_data, _bookings_pipeline, _bookings_fixed, _bookings_valid,
        _bookings_expected, _bookings_loop, "booking_id", "country", lost="booking-lost",
    ),
    _problem(
        "trips", True, "permits", "vehicle",
        (_same("trip_id", "vehicle", "day"),
         {"vehicle": "vehicle", "valid_from": "day", "valid_to": "day"}),
        "wrong-cover", _trips_data, _trips_pipeline, _trips_fixed, _trips_valid,
        _trips_expected, _trips_loop, "trip_id", "covered",
        wrong=_cover_wrong, loop_wrong=_cover_wrong,
    ),
    _problem(
        "orders", True, "customers", "customer",
        (_same("order_id", "customer", "status", "amount"), _same("customer", "region")),
        "wrong-revenue", _orders_data, _orders_pipeline, _orders_fixed, _orders_valid,
        _orders_expected, _orders_loop, "region", "revenue",
        wrong=_revenue_wrong, loop_wrong=_revenue_wrong,
    ),
    _problem(
        "tickets", True, "clients", "client",
        (_same("ticket_id", "client"), _same("client", "tier")),
        "tier-missing", _tickets_data, _tickets_pipeline, _tickets_fixed, _tickets_valid,
        _tickets_expected, _tickets_loop, "ticket_id", "tier",
        wrong=_tickets_wrong, loop_wrong=_tickets_loop_wrong,
    ),
    _problem(
        "usage", True, "meters", "meter",
        (_same("reading_id", "meter", "units"), _same("meter", "rate")),
        "wrong-charge", _usage_data, _usage_pipeline, _usage_fixed, _usage_valid,
        _usage_expected, _usage_loop, "meter", "charge",
        wrong=_charge_wrong, loop_wrong=_charge_wrong,
    ),
    _problem(
        "accounts", True, "events", "account",
        (_same("account_id", "account"), _same("account", "event_no")),
        "events-lost", _accounts_data, _accounts_pipeline, _accounts_fixed, _accounts_valid,
        _accounts_expected, _accounts_loop, "account_id", "events",
        wrong=_accounts_wrong, loop_wrong=_accounts_loop_wrong,
    ),
    _problem(
        "loans", True, "members", "member",
        ({"loan_id": "loan_id", "member": "member", "day": "day"},
         {"member": "member", "joined": "day"}),
        None, _loans_data, _loans_pipeline, _loans_pipeline, _loans_valid,
        _loans_expected, _loans_loop, "loan_id", "early",
    ),
]}
