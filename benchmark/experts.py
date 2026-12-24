"""Expert Hypothesis generators for the nine table pairs described in dictionary.md."""

import string

import numpy as np
import pandas as pd
from hypothesis import strategies as st

INT_MIN, INT_MAX = -(2**63), 2**63 - 1

# Simplest first. Near-duplicates (case, padding, zeros) and strings that parsers mistreat.
TRICKY = ["a", "b", "c", "A", "B", "a ", " a", "a  b", "a b", "ab", "aa", "1", "01", "1.0",
          "10", "2", "-1", "1e3", "nan", "NaN", "NA", "N/A", "None", "null", "True", "a,b",
          "a|b", "a_b", "a-1", "a_x", "a_y", "'", '"', "\\", ".*", "%s", "#", " ",
          "a\t", "a\n", "A-very-long-key-0123456789-abcdefghij", "A-very-long-key-0123456789"]
WORDS = st.sampled_from(TRICKY) | st.text(string.printable, min_size=1, max_size=5)

EDGES = [-1, 100, 127, 128, 255, 256, 32767, 32768, 65536, 2**31 - 1, 2**31, 2**32,
         2**53, 2**53 + 1, 1_700_000_000, 1_700_000_000_000_000_000, INT_MAX - 1, INT_MAX,
         INT_MIN]
ANY_INT = st.integers(0, 12) | st.sampled_from(EDGES) | st.integers(INT_MIN, INT_MAX)
NEAR = st.sampled_from([0, 1, -1, 2, -2, 10, -10, 1000, -1000])
PICK = st.integers(0, 10**6)  # an index, reduced modulo the size of whatever it chooses from


def bounded(low, high):
    """Integers in [low, high], favouring the ends and small collisions."""
    edges = [low, low + 1, high - 1, high, (low + high) // 2]
    return st.integers(low, min(high, low + 5)) | st.sampled_from(edges) | st.integers(low, high)


DAY = bounded(0, 3650)


def rows(elem):
    """Mostly a handful of rows, sometimes a few dozen. Never empty."""
    return st.one_of(st.lists(elem, min_size=1, max_size=6),
                     st.lists(elem, min_size=1, max_size=6),
                     st.lists(elem, min_size=1, max_size=6),
                     st.lists(elem, min_size=8, max_size=30))


def distinct(seq, key=lambda x: x):
    """Keep the first of each key: cheaper than a unique list, and shrinks as well."""
    found = {}
    for item in seq:
        found.setdefault(key(item), item)
    return list(found.values())


def pool(elem=WORDS, max_size=7, key=lambda x: x):
    """A small set of distinct values, so that rows share keys."""
    return st.lists(elem, min_size=1, max_size=max_size).map(lambda v: distinct(v, key))


def at(seq, index):
    return seq[index % len(seq)]


def frame(columns, data, text):
    """Build a DataFrame with int64 numbers and object-dtype text."""
    values = list(zip(*data)) if data else [[] for _ in columns]
    return pd.DataFrame({
        name: np.array(col, dtype=object if name in text else "int64")
        for name, col in zip(columns, values)
    })


def left_frame(draw, columns, payloads, text, tile=True):
    """Prefix unique ids; occasionally tile the rows into a table of hundreds of rows or more."""
    times = draw(st.sampled_from([1] * 80 + [15, 40])) if tile else 1
    if times > 1:
        payloads = payloads * times
    if len(payloads) <= 40 and draw(st.sampled_from([False, False, False, True])):
        n = len(payloads)
        ids = draw(st.lists(ANY_INT, min_size=n, max_size=n, unique=True))
    else:
        start = draw(st.sampled_from([0, 1, -3, 1000, 2**31 - 2, 2**53, INT_MAX - 10**5]))
        step = draw(st.sampled_from([1, 1, 2, -1]))
        ids = [start + step * i for i in range(len(payloads))]
    return frame(columns, [(i, *p) for i, p in zip(ids, payloads)], text)


@st.composite
def shipments(draw):
    """Competing suppliers per sku, shuffled priorities, repeated shipments."""
    skus = draw(pool())
    suppliers = draw(pool(max_size=5))
    offers = distinct(draw(rows(st.tuples(PICK, PICK, bounded(1, 9)))),
                      lambda r: (at(skus, r[0]), r[2]))
    products = [(at(skus, s), at(suppliers, v), p) for s, v, p in offers]
    shipped = [(at(products, i)[0],) for i in draw(rows(PICK))]
    return (left_frame(draw, ["shipment_id", "sku"], shipped, {"sku"}),
            frame(["sku", "supplier", "priority"], products, {"sku", "supplier"}))


@st.composite
def sales(draw):
    """Sales exactly at, just before and just after price changes, at any time scale."""
    items = draw(pool(max_size=5))
    base = draw(st.sampled_from([0, 0, 0, -5, 2**31 - 3, 2**53 - 2, 1_700_000_000_000_000_000,
                                 INT_MAX - 20, INT_MIN]))
    when = st.integers(0, 8).map(lambda d: base + d) | ANY_INT
    price = st.integers(1, 9) | ANY_INT.map(lambda v: max(1, v))
    history = distinct(draw(rows(st.tuples(PICK, when, price))),
                       lambda r: (at(items, r[0]), r[1]))
    prices = [(at(items, i), t, p) for i, t, p in history]
    first = {}
    for item, t, _ in prices:
        first[item] = min(t, first.get(item, t))
    sold = []
    for i, delta in draw(rows(st.tuples(PICK, NEAR | st.integers(0, INT_MAX)))):
        item, t, _ = at(prices, i)
        sold.append((item, min(INT_MAX, max(first[item], t + delta))))
    return (left_frame(draw, ["ticket", "item", "sold_at"], sold, {"item"}),
            frame(["item", "valid_from", "price"], prices, {"item"}))


@st.composite
def bookings(draw):
    """Listed and unlisted guests, look-alike names, unused guest entries."""
    names = draw(pool(max_size=9))
    countries = draw(pool(max_size=5))
    listed = distinct(draw(rows(st.tuples(PICK, PICK))), lambda r: at(names, r[0]))
    guests = [(at(names, g), at(countries, c)) for g, c in listed]
    booked = [(at(names, i),) for i in draw(rows(PICK))]
    return (left_frame(draw, ["booking_id", "guest"], booked, {"guest"}),
            frame(["guest", "country"], guests, {"guest", "country"}))


@st.composite
def trips(draw):
    """Trip days on and around permit boundaries, one-day permits, vehicles without permit."""
    vehicles = draw(pool())
    spans = distinct(draw(rows(st.tuples(PICK, DAY, DAY | st.sampled_from([0, 1, 2])))),
                     lambda r: at(vehicles, r[0]))
    permits = []
    for v, a, b in spans:
        end = min(3650, a + b) if b <= 2 else b
        permits.append((at(vehicles, v), min(a, end), max(a, end)))
    days = {v: (lo, hi) for v, lo, hi in permits}
    made = []
    for v, side, delta, free in draw(rows(st.tuples(PICK, st.integers(0, 2), NEAR, DAY))):
        name = at(vehicles, v)
        if side < 2:
            anchor = days.get(name, at(permits, v)[1:])[side]
            free = min(3650, max(0, anchor + delta))
        made.append((name, free))
    return (left_frame(draw, ["trip_id", "vehicle", "day"], made, {"vehicle"}),
            frame(["vehicle", "valid_from", "valid_to"], permits, {"vehicle"}))


STATUSES = ["PAID", "NEW", "SHIPPED", "CANCELLED", "paid", "Paid", "PAID ", " PAID", "UNPAID",
            "PAID_OUT", "PARTIALLY PAID", "REFUNDED", "nan", "P"]


@st.composite
def orders(draw):
    """Shared and unsold regions, many status spellings, repeated equal amounts."""
    names = draw(pool(max_size=9))
    regions = draw(pool(max_size=5))
    listed = distinct(draw(rows(st.tuples(PICK, PICK))), lambda r: at(names, r[0]))
    customers = [(at(names, n), at(regions, g)) for n, g in listed]
    status = st.just("PAID") | st.sampled_from(STATUSES) | WORDS
    made = [(at(customers, i)[0], s, a)
            for i, s, a in draw(rows(st.tuples(PICK, status, bounded(1, 10_000))))]
    return (left_frame(draw, ["order_id", "customer", "status", "amount"], made,
                       {"customer", "status"}),
            frame(["customer", "region"], customers, {"customer", "region"}))


# Only the ordinary space is used as whitespace, so "trimming spaces" is unambiguous.
CORES = st.sampled_from(["a", "b", "ab", "a b", "a  b", "a1", "1", "01", "1.0", "nan", "NA",
                         "None", "null", "i", "ss", "a-b", "a_b", "ab.", ".*", "-"]) | st.text(
    string.ascii_letters + string.digits + string.punctuation + " ", min_size=1, max_size=5
).map(lambda s: s.strip(" ") or "z")
PADS = st.sampled_from(["", "", " ", "  ", "     "])
CASES = st.sampled_from([str, str.upper, str.lower, str.title, str.swapcase])
SPELLING = st.tuples(PADS, CASES, PADS)


def spell(core, spelling):
    lead, case, trail = spelling
    return lead + case(core) + trail


@st.composite
def tickets(draw):
    """The same client typed differently on each side, plus unknown look-alike codes."""
    cores = draw(pool(CORES, max_size=8, key=lambda s: s.strip(" ").lower()))
    tiers = draw(pool(max_size=4))
    listed = distinct(draw(rows(st.tuples(PICK, SPELLING, PICK))),
                      lambda r: at(cores, r[0]).lower())
    clients = [(spell(at(cores, c), s), at(tiers, t)) for c, s, t in listed]
    made = [(spell(at(cores, c), s),) for c, s in draw(rows(st.tuples(PICK, SPELLING)))]
    return (left_frame(draw, ["ticket_id", "client"], made, {"client"}),
            frame(["client", "tier"], clients, {"client", "tier"}))


@st.composite
def usage(draw):
    """Idle meters, zero units, equal readings and totals beyond 32 bits."""
    names = draw(pool(max_size=8))
    listed = distinct(draw(rows(st.tuples(PICK, bounded(1, 10_000)))),
                      lambda r: at(names, r[0]))
    meters = [(at(names, n), rate) for n, rate in listed]
    made = [(at(meters, i)[0], u)
            for i, u in draw(rows(st.tuples(PICK, bounded(0, 1_000_000))))]
    return (left_frame(draw, ["reading_id", "meter", "units"], made, {"meter"}),
            frame(["meter", "rate"], meters, {"meter"}))


@st.composite
def accounts(draw):
    """Accounts with zero, a few or many events, in any order, plus events of unknown accounts."""
    names = draw(pool(max_size=9))
    listed = distinct(draw(rows(PICK)), lambda i: at(names, i))
    account_rows = [(at(names, i),) for i in listed]
    size = st.sampled_from([1, 2, 1, 2, 0, 1, 2, 0, 1, 2, 3, 4, 5, 6, 10, 11, 12, 21, 33, 101])
    start = st.sampled_from([0, 1, 1, -1, 5, 1000, 2**31, 2**53, INT_MAX - 10**5, INT_MIN])
    step = st.sampled_from([1, 1, 2, 100])
    events = []
    for name in names:
        count, first, gap = draw(st.tuples(size, start, step))
        events += [(name, first + gap * k) for k in range(count)]
    if not events:
        events = [(names[0], draw(ANY_INT))]
    extra = draw(st.lists(st.tuples(PICK, ANY_INT), max_size=6))
    events += [(at(names, i), n) for i, n in extra]
    events = list(dict.fromkeys(events))
    order = draw(st.sampled_from(["grouped", "reversed", "by_number", "random"]))
    if order == "reversed":
        events.reverse()
    elif order == "by_number":
        events.sort(key=lambda e: e[1])
    elif order == "random":
        draw(st.randoms(use_true_random=False)).shuffle(events)
    return (left_frame(draw, ["account_id", "account"], account_rows, {"account"}, tile=False),
            frame(["account", "event_no"], events, {"account"}))


@st.composite
def loans(draw):
    """Loans on and around the join day, unlisted members, members joined at the range ends."""
    names = draw(pool(max_size=9))
    listed = distinct(draw(rows(st.tuples(PICK, DAY))), lambda r: at(names, r[0]))
    members = [(at(names, n), day) for n, day in listed]
    joined = dict(members)
    made = []
    for n, anchored, delta, free in draw(rows(st.tuples(PICK, st.booleans(), NEAR, DAY))):
        name = at(names, n)
        if anchored:
            free = min(3650, max(0, joined.get(name, at(members, n)[1]) + delta))
        made.append((name, free))
    return (left_frame(draw, ["loan_id", "member", "day"], made, {"member"}),
            frame(["member", "joined"], members, {"member"}))


EXPERTS = {
    "shipments": shipments(),
    "sales": sales(),
    "bookings": bookings(),
    "trips": trips(),
    "orders": orders(),
    "tickets": tickets(),
    "usage": usage(),
    "accounts": accounts(),
    "loans": loans(),
}
