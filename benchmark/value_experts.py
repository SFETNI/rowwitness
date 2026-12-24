"""Expert Hypothesis generators for the six table pairs described in value_dictionary.md."""

import string

from hypothesis import strategies as st

try:
    from benchmark.experts import NEAR, PICK, WORDS, at, bounded, distinct, frame, left_frame
    from benchmark.experts import pool, rows
except ImportError:
    from experts import NEAR, PICK, WORDS, at, bounded, distinct, frame, left_frame, pool, rows

# Codes made of the prefix's own letters, and near-twins, sit next to ordinary ones.
LETTERS = st.sampled_from(["KRT", "AAA", "LAB", "BAL", "ABC", "BCA", "LLA", "ZZZ", "KRS"]) | (
    st.text("LABK", min_size=3, max_size=3)
    | st.text(string.ascii_uppercase, min_size=3, max_size=3))
DIGITS = st.sampled_from([7, 70, 0, 1, 10, 99]) | st.integers(0, 99)
CODE = st.builds("{}{:02d}".format, LETTERS, DIGITS)


@st.composite
def samples(draw):
    """Bare and prefixed spellings of the same site, codes that resemble the prefix."""
    codes = draw(pool(CODE, max_size=8))
    cities = draw(pool(max_size=5))
    listed = distinct(draw(rows(st.tuples(PICK, PICK))), lambda r: at(codes, r[0]))
    sites = [(at(codes, s), at(cities, c)) for s, c in listed]
    prefix = st.sampled_from(["", "LAB-"])
    made = [(p + at(sites, i)[0],) for i, p in draw(rows(st.tuples(PICK, prefix)))]
    return (left_frame(draw, ["sample_id", "site"], made, {"site"}),
            frame(["site", "city"], sites, {"site", "city"}))


PART = st.sampled_from([0, 1, 2, 9, 10, 11, 3, 19, 20, 90, 99]) | st.integers(0, 99)


@st.composite
def devices(draw):
    """Versions whose text order differs from their number order; devices without installs."""
    names = draw(pool(max_size=8))
    majors = draw(pool(PART, max_size=4))
    found = distinct(draw(rows(st.tuples(PICK, PICK, PART))),
                     lambda r: (at(names, r[0]), at(majors, r[1]), r[2]))
    installs = [(at(names, d), f"{at(majors, a)}.{b}") for d, a, b in found]
    installed = [d for d, _ in installs]
    listed = draw(st.permutations(distinct(installed + names[:draw(st.integers(0, len(names)))])))
    listed = [(d,) for d in listed]
    return (left_frame(draw, ["device_id", "device"], listed, {"device"}, tile=False),
            frame(["device", "version"], installs, {"device", "version"}))


# Pairs that collide when the two numbers are glued, added, swapped or packed with a small base.
FLATS = [(1, 11), (11, 1), (1, 1), (1, 2), (2, 1), (12, 3), (1, 23), (1, 101),
         (1, 999), (2, 999), (5000, 999), (5000, 1), (999, 999), (1000, 1), (257, 1), (1, 257)]
FLAT = st.sampled_from(FLATS) | st.tuples(bounded(1, 5000), bounded(1, 999))


@st.composite
def deliveries(draw):
    """Look-alike (block, flat) pairs, some registered and some not, several deliveries each."""
    flats = draw(pool(FLAT, max_size=9))
    names = draw(pool(max_size=5))
    listed = distinct(draw(rows(st.tuples(PICK, PICK))), lambda r: at(flats, r[0]))
    residents = [(*at(flats, f), at(names, n)) for f, n in listed]
    made = [at(flats, i) for i in draw(rows(PICK))]
    return (left_frame(draw, ["delivery_id", "block", "flat"], made, set()),
            frame(["block", "flat", "resident"], residents, {"resident"}))


HOUR, DAY_S, LONGEST, YEAR = 3600, 86_400, 2_592_000, 31_536_000
DURATION = (
    st.sampled_from([0, 1, 3599, 3600, 3601, 7200, DAY_S - 1, DAY_S, DAY_S + 1, DAY_S + HOUR,
                     LONGEST - HOUR, LONGEST - 1, LONGEST])
    | st.builds(lambda h, d: min(LONGEST, max(0, h * HOUR + d)), st.integers(0, 720), NEAR)
    | st.integers(0, LONGEST))
START = st.sampled_from([0, 1, 3599, 3600, DAY_S - 1, YEAR - LONGEST, YEAR - 1, YEAR]) | (
    st.integers(0, YEAR))


@st.composite
def checkouts(draw):
    """Durations around whole hours and days, up to thirty days, at any point of the year."""
    names = draw(pool(max_size=7))
    listed = distinct(draw(rows(st.tuples(PICK, bounded(1, 500)))), lambda r: at(names, r[0]))
    tools = [(at(names, n), fee) for n, fee in listed]
    made = []
    for i, out, duration in draw(rows(st.tuples(PICK, START, DURATION))):
        out = min(out, YEAR - duration)
        made.append((at(tools, i)[0], out, out + duration))
    return (left_frame(draw, ["checkout_id", "tool", "out_at", "back_at"], made, {"tool"}),
            frame(["tool", "hourly_fee"], tools, {"tool"}))


BANDS = ["small", "medium", "large"]
GRAMS = st.sampled_from([1, 500, 501, 5000, 5001, 30_000, 499, 502, 4999, 5002, 29_999]) | (
    st.integers(1, 30_000))


@st.composite
def parcels(draw):
    """Weights on the band edges, several carriers, fee rows in any order."""
    carriers = draw(pool(max_size=5))
    fee = bounded(1, 10_000)
    fees = [(c, band, draw(fee)) for c in carriers for band in BANDS]
    fees = draw(st.permutations(fees))
    made = [(at(carriers, i), g) for i, g in draw(rows(st.tuples(PICK, GRAMS)))]
    return (left_frame(draw, ["parcel_id", "carrier", "grams"], made, {"carrier"}),
            frame(["carrier", "band", "fee"], fees, {"carrier", "band"}))


CAP = 100_000_000
LIMIT = st.sampled_from([0, 1, 2, 100, CAP - 1, CAP]) | st.integers(0, CAP)


@st.composite
def expenses(draw):
    """Amounts at and around the limit, unlisted employees, staff without expenses."""
    names = draw(pool(max_size=8))
    listed = distinct(draw(rows(st.tuples(PICK, LIMIT))), lambda r: at(names, r[0]))
    staff = [(at(names, n), limit) for n, limit in listed]
    limits = dict(staff)
    made = []
    for i, anchored, delta, free in draw(rows(st.tuples(PICK, st.booleans(), NEAR,
                                                        bounded(1, CAP)))):
        name = at(names, i)
        if anchored:
            free = min(CAP, max(1, limits.get(name, 0) + delta))
        made.append((name, free))
    return (left_frame(draw, ["expense_id", "employee", "cents"], made, {"employee"}),
            frame(["employee", "limit_cents"], staff, {"employee"}))


VALUE_EXPERTS = {
    "samples": samples(),
    "devices": devices(),
    "deliveries": deliveries(),
    "checkouts": checkouts(),
    "parcels": parcels(),
    "expenses": expenses(),
}
