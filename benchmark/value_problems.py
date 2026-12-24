"""The six problems of benchmark/value_dictionary.md: data, pipelines and two result checks."""

from typing import Callable

import numpy as np
import pandas as pd

from benchmark.problems import (
    N, Problem, _codes, _few, _ids, _listed, _problem, _same, _shuffle, _table, _unique, _within,
)

SITE = r"[A-Z]{3}[0-9]{2}"
VERSION = r"(0|[1-9][0-9]?)\.(0|[1-9][0-9]?)"
BANDS = ["small", "medium", "large"]
DAY = 86_400


def _label(label):
    return lambda *_: label


def _make(name, right, key, domains, label, data, pipeline, fixed, valid, expected, loop,
          ident, column):
    wrong = _label(label) if label else None
    return _problem(name, True, right, key, domains, label, data, pipeline, fixed, valid,
                    expected, loop, ident, column, wrong=wrong, loop_wrong=wrong)


# ---------------------------------------------------------------- samples

def _site_codes(rng, first, n):
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    codes = set()
    while len(codes) < n:
        a = first[rng.integers(len(first))]
        b, c = (letters[i] for i in rng.integers(26, size=2))
        codes.add(f"{a}{b}{c}{rng.integers(100):02d}")
    return np.array(sorted(codes), dtype=object)


def _samples_data(seed=0):
    rng = np.random.default_rng(seed)
    common = _site_codes(rng, "CDEFGHIJKMNOPQRSTUVWXYZ", 4900)
    rare = _site_codes(rng, "ABL", 100)
    sent = rng.choice(common, N)
    sent = np.where(rng.random(N) < 0.5, "LAB-" + sent, sent).astype(object)
    rows = rng.choice(N, int(rng.integers(2, 6)), replace=False)
    for i, row in enumerate(rows):
        sent[row] = ("" if i % 2 == 0 else "LAB-") + rng.choice(rare)
    left = pd.DataFrame({"sample_id": _ids(N), "site": sent})
    sites = np.concatenate([common, rare])
    cities = np.array(["Lyon", "Porto", "Graz", "Turin", "Ghent", "Malmo"], dtype=object)
    right = pd.DataFrame({"site": sites, "city": rng.choice(cities, len(sites))})
    return _shuffle(rng, left), _shuffle(rng, right)


def _cities(samples, sites, code):
    out = samples.assign(code=code)
    return out.merge(sites.rename(columns={"site": "code"}), on="code", how="left")


def _samples_pipeline(samples, sites):
    return _cities(samples, sites, samples.site.str.lstrip("LAB-"))


def _samples_partial(samples, sites):
    return _cities(samples, sites, samples.site.str.lstrip("LAB").str.lstrip("-"))


def _samples_fixed(samples, sites):
    return _cities(samples, sites, samples.site.str.removeprefix("LAB-"))


def _samples_valid(samples, sites):
    return bool(
        _table(samples, ["sample_id"], ["site"])
        and _table(sites, texts=["site", "city"])
        and _unique(samples, "sample_id")
        and _unique(sites, "site")
        and sites.site.str.fullmatch(SITE).all()
        and samples.site.str.fullmatch(f"(LAB-)?{SITE}").all()
        and samples.site.str[-5:].isin(sites.site).all()
    )


def _samples_expected(samples, sites):
    city = samples.site.str[-5:].map(sites.set_index("site").city)
    return pd.Series(city.to_numpy(), index=samples.sample_id)


def _samples_loop(samples, sites):
    city = {s["site"]: s["city"] for s in sites}
    return {s["sample_id"]: city[s["site"].split("-")[-1]] for s in samples}


# ---------------------------------------------------------------- devices

def _devices_data(seed=0):
    rng = np.random.default_rng(seed)
    names = _codes("DV", N)
    left = pd.DataFrame({"device_id": _ids(N), "device": names})
    usual = [f"{a}.{b}" for a in range(1, 9) for b in range(10)]
    picked = rng.choice(N, 6000, replace=False)
    special = picked[:int(rng.integers(2, 6))]
    rows = []
    for row in picked[len(special):]:
        for i in rng.choice(len(usual), int(rng.integers(1, 4)), replace=False):
            rows.append((names[row], usual[i]))
    for i, row in enumerate(special):
        if i % 2 == 0:
            pair = f"9.{rng.integers(10)}", f"10.{rng.integers(10)}"
        else:
            major = rng.integers(1, 9)
            pair = f"{major}.{rng.integers(2, 10)}", f"{major}.{rng.integers(10, 20)}"
        rows.extend((names[row], version) for version in pair)
    right = pd.DataFrame(rows, columns=["device", "version"])
    return _shuffle(rng, left), _shuffle(rng, right)


def _latest(devices, installs, order):
    latest = installs.iloc[order].drop_duplicates("device", keep="last")
    return devices.merge(latest, on="device", how="left")


def _devices_pipeline(devices, installs):
    order = np.argsort(installs.version.to_numpy(str), kind="stable")
    return _latest(devices, installs, order)


def _devices_partial(devices, installs):
    order = np.argsort(installs.version.to_numpy(str).astype(float), kind="stable")
    return _latest(devices, installs, order)


def _rank(versions):
    parts = versions.str.split(".", expand=True).astype("int64")
    return parts[0] * 100 + parts[1]


def _devices_fixed(devices, installs):
    order = np.argsort(_rank(installs.version).to_numpy(), kind="stable")
    return _latest(devices, installs, order)


def _devices_valid(devices, installs):
    return bool(
        _table(devices, ["device_id"], ["device"])
        and _table(installs, texts=["device", "version"])
        and _unique(devices, "device_id")
        and _unique(devices, "device")
        and _unique(installs, "device", "version")
        and installs.version.str.fullmatch(VERSION).all()
        and _listed(installs, devices, "device")
    )


def _devices_expected(devices, installs):
    table = installs.reset_index(drop=True)
    best = table.loc[_rank(table.version).groupby(table.device).idxmax()]
    version = devices.device.map(best.set_index("device").version)
    return pd.Series(version.to_numpy(), index=devices.device_id)


def _devices_loop(devices, installs):
    best = {}
    for row in installs:
        number = tuple(int(part) for part in row["version"].split("."))
        if row["device"] not in best or number > best[row["device"]][0]:
            best[row["device"]] = (number, row["version"])
    return {d["device_id"]: best.get(d["device"], (None, None))[1] for d in devices}


# ---------------------------------------------------------------- deliveries

def _deliveries_data(seed=0):
    rng = np.random.default_rng(seed)
    cells = rng.choice(5000 * 40, 8000, replace=False)
    block, flat = cells // 40 + 1, cells % 40 + 1
    base = rng.choice(np.flatnonzero(block > 1), int(rng.integers(2, 6)), replace=False)
    step = np.where(np.arange(len(base)) % 2 == 0, 100, 500)
    homes = pd.DataFrame({
        "block": np.concatenate([block, block[base] - 1]),
        "flat": np.concatenate([flat, flat[base] + step]),
    })
    shared = ((homes.block * 100 + homes.flat).duplicated(keep=False)
              | (homes.block * 500 + homes.flat).duplicated(keep=False))
    pool = np.flatnonzero(~shared.to_numpy()[:len(cells)])
    rows = rng.choice(pool, N)
    to_block, to_flat = block[rows], flat[rows]
    empty = rng.choice(N, 400, replace=False)
    to_flat[empty] = rng.integers(41, 100, len(empty))
    spots = rng.choice(N, len(base), replace=False)
    to_block[spots], to_flat[spots] = block[base], flat[base]
    left = pd.DataFrame({"delivery_id": _ids(N), "block": to_block, "flat": to_flat})
    right = homes.assign(resident=_codes("R", len(homes)))
    return _shuffle(rng, left), _shuffle(rng, right)


def _by_door(deliveries, residents, factor):
    door = residents.block * factor + residents.flat
    known = pd.DataFrame({"door": door, "resident": residents.resident})
    out = deliveries.assign(door=deliveries.block * factor + deliveries.flat)
    return out.merge(known, on="door", how="left")


def _deliveries_pipeline(deliveries, residents):
    return _by_door(deliveries, residents, 100)


def _deliveries_partial(deliveries, residents):
    return _by_door(deliveries, residents, 500)


def _deliveries_fixed(deliveries, residents):
    return deliveries.merge(residents, on=["block", "flat"], how="left")


def _deliveries_valid(deliveries, residents):
    return (
        _table(deliveries, ["delivery_id", "block", "flat"])
        and _table(residents, ["block", "flat"], ["resident"])
        and _unique(deliveries, "delivery_id")
        and _unique(residents, "block", "flat")
        and all(_within(t.block, 1, 5000) and _within(t.flat, 1, 999)
                for t in (deliveries, residents))
    )


def _deliveries_expected(deliveries, residents):
    names = residents.set_index(["block", "flat"]).resident
    found = names.reindex(pd.MultiIndex.from_frame(deliveries[["block", "flat"]]))
    return pd.Series(found.to_numpy(), index=deliveries.delivery_id)


def _deliveries_loop(deliveries, residents):
    names = {(r["block"], r["flat"]): r["resident"] for r in residents}
    return {d["delivery_id"]: names.get((d["block"], d["flat"])) for d in deliveries}


# ---------------------------------------------------------------- checkouts

def _checkouts_data(seed=0):
    rng = np.random.default_rng(seed)
    tools = _codes("TL", 5000)
    out_at = rng.integers(0, 31_536_000 - 2_592_000, N)
    held = rng.integers(60, 72_000, N)
    for i, row in enumerate(rng.choice(N, int(rng.integers(2, 6)), replace=False)):
        low, high = (DAY + 3600, 2 * DAY) if i % 2 == 0 else (2 * DAY + 3600, 30 * DAY)
        held[row] = rng.integers(low, high)
    left = pd.DataFrame({
        "checkout_id": _ids(N), "tool": rng.choice(tools, N),
        "out_at": out_at, "back_at": out_at + held,
    })
    right = pd.DataFrame({"tool": tools, "hourly_fee": rng.integers(1, 501, len(tools))})
    return _shuffle(rng, left), _shuffle(rng, right)


def _held(checkouts):
    back = pd.to_datetime(checkouts.back_at, unit="s")
    return back - pd.to_datetime(checkouts.out_at, unit="s")


def _charged(checkouts, tools, seconds):
    out = checkouts.assign(seconds=seconds).merge(tools, on="tool", how="left")
    out["fee"] = np.ceil(out.seconds / 3600).astype("int64") * out.hourly_fee
    return out


def _checkouts_pipeline(checkouts, tools):
    return _charged(checkouts, tools, _held(checkouts).dt.seconds)


def _checkouts_partial(checkouts, tools):
    held = _held(checkouts)
    return _charged(checkouts, tools, held.dt.seconds + DAY * (held.dt.days > 0))


def _checkouts_fixed(checkouts, tools):
    return _charged(checkouts, tools, _held(checkouts).dt.total_seconds())


def _checkouts_valid(checkouts, tools):
    return (
        _table(checkouts, ["checkout_id", "out_at", "back_at"], ["tool"])
        and _table(tools, ["hourly_fee"], ["tool"])
        and _unique(checkouts, "checkout_id")
        and _unique(tools, "tool")
        and _listed(checkouts, tools, "tool")
        and _within(tools.hourly_fee, 1, 500)
        and _within(checkouts.out_at, 0, 31_536_000)
        and _within(checkouts.back_at, 0, 31_536_000)
        and _within(checkouts.back_at - checkouts.out_at, 0, 30 * DAY)
    )


def _checkouts_expected(checkouts, tools):
    hours = (checkouts.back_at - checkouts.out_at + 3599) // 3600
    fee = hours * checkouts.tool.map(tools.set_index("tool").hourly_fee)
    return pd.Series(fee.to_numpy(), index=checkouts.checkout_id)


def _checkouts_loop(checkouts, tools):
    rate = {t["tool"]: t["hourly_fee"] for t in tools}
    result = {}
    for c in checkouts:
        hours, rest = divmod(c["back_at"] - c["out_at"], 3600)
        result[c["checkout_id"]] = (hours + (rest > 0)) * rate[c["tool"]]
    return result


# ---------------------------------------------------------------- parcels

def _parcels_data(seed=0):
    rng = np.random.default_rng(seed)
    carriers = _codes("CR", 2000)
    grams = rng.integers(1, 20_001, N)
    for i, row in enumerate(_few(rng, np.arange(N), 2, 5)):
        low, high = (20_001, 25_001) if i % 2 == 0 else (25_001, 30_001)
        grams[row] = rng.integers(low, high)
    left = pd.DataFrame({"parcel_id": _ids(N), "carrier": rng.choice(carriers, N),
                         "grams": grams})
    right = pd.DataFrame({
        "carrier": np.repeat(carriers, 3),
        "band": np.array(BANDS * len(carriers), dtype=object),
        "fee": rng.integers(1, 10_001, 3 * len(carriers)),
    })
    return _shuffle(rng, left), _shuffle(rng, right)


def _priced(parcels, fees, top):
    band = pd.cut(parcels.grams, [0, 500, 5000, top], labels=BANDS).astype(object)
    return parcels.assign(band=band).merge(fees, on=["carrier", "band"], how="left")


def _parcels_pipeline(parcels, fees):
    return _priced(parcels, fees, 20_000)


def _parcels_partial(parcels, fees):
    return _priced(parcels, fees, 25_000)


def _parcels_fixed(parcels, fees):
    return _priced(parcels, fees, 30_000)


def _parcels_valid(parcels, fees):
    return bool(
        _table(parcels, ["parcel_id", "grams"], ["carrier"])
        and _table(fees, ["fee"], ["carrier", "band"])
        and _unique(parcels, "parcel_id")
        and _within(parcels.grams, 1, 30_000)
        and _within(fees.fee, 1, 10_000)
        and fees.band.isin(BANDS).all()
        and _unique(fees, "carrier", "band")
        and (fees.carrier.value_counts() == 3).all()
        and _listed(parcels, fees, "carrier")
    )


def _parcels_expected(parcels, fees):
    band = np.select([parcels.grams <= 500, parcels.grams <= 5000], BANDS[:2], BANDS[2])
    wanted = pd.MultiIndex.from_arrays([parcels.carrier, band])
    found = fees.set_index(["carrier", "band"]).fee.reindex(wanted)
    return pd.Series(found.to_numpy(), index=parcels.parcel_id)


def _parcels_loop(parcels, fees):
    fee = {(f["carrier"], f["band"]): f["fee"] for f in fees}
    result = {}
    for p in parcels:
        grams = p["grams"]
        band = "small" if grams <= 500 else "medium" if grams <= 5000 else "large"
        result[p["parcel_id"]] = fee[p["carrier"], band]
    return result


# ---------------------------------------------------------------- expenses

def _expenses_data(seed=0):
    rng = np.random.default_rng(seed)
    people = _codes("EM", 6000)
    cents = rng.integers(1, 200_000, N)
    cents[_few(rng, np.arange(N))] = rng.integers(50_000_000, 100_000_001)
    left = pd.DataFrame({
        "expense_id": _ids(N),
        "employee": rng.choice(np.concatenate([people, _codes("TEMP", 100)]), N),
        "cents": cents,
    })
    right = pd.DataFrame({"employee": people,
                          "limit_cents": rng.integers(0, 150_000, len(people))})
    return _shuffle(rng, left), _shuffle(rng, right)


def _expenses_pipeline(expenses, staff):
    out = expenses.merge(staff, on="employee", how="left")
    limit = out.limit_cents.fillna(0).astype("int64")
    out["excess"] = (out.cents - limit).clip(lower=0)
    return out


def _expenses_valid(expenses, staff):
    return (
        _table(expenses, ["expense_id", "cents"], ["employee"])
        and _table(staff, ["limit_cents"], ["employee"])
        and _unique(expenses, "expense_id")
        and _unique(staff, "employee")
        and _within(expenses.cents, 1, 100_000_000)
        and _within(staff.limit_cents, 0, 100_000_000)
    )


def _expenses_expected(expenses, staff):
    limits = dict(zip(staff.employee, staff.limit_cents))
    limit = np.array([limits.get(e, 0) for e in expenses.employee], dtype="int64")
    excess = np.maximum(expenses.cents.to_numpy() - limit, 0)
    return pd.Series(excess, index=expenses.expense_id)


def _expenses_loop(expenses, staff):
    limit = {s["employee"]: s["limit_cents"] for s in staff}
    result = {}
    for e in expenses:
        over = e["cents"] - limit.get(e["employee"], 0)
        result[e["expense_id"]] = over if over > 0 else 0
    return result


# ---------------------------------------------------------------- registry

VALUE_PROBLEMS: dict[str, Problem] = {p.name: p for p in [
    _make("samples", "sites", "site",
          (_same("sample_id", "site"), _same("site", "city")),
          "city-missing", _samples_data, _samples_pipeline, _samples_fixed, _samples_valid,
          _samples_expected, _samples_loop, "sample_id", "city"),
    _make("devices", "installs", "device",
          (_same("device_id", "device"), _same("device", "version")),
          "stale-version", _devices_data, _devices_pipeline, _devices_fixed, _devices_valid,
          _devices_expected, _devices_loop, "device_id", "version"),
    _make("deliveries", "residents", "block",
          (_same("delivery_id", "block", "flat"), _same("block", "flat", "resident")),
          "duplicated", _deliveries_data, _deliveries_pipeline, _deliveries_fixed,
          _deliveries_valid, _deliveries_expected, _deliveries_loop, "delivery_id", "resident"),
    _make("checkouts", "tools", "tool",
          ({**_same("checkout_id", "tool"), "out_at": "time", "back_at": "time"},
           _same("tool", "hourly_fee")),
          "wrong-fee", _checkouts_data, _checkouts_pipeline, _checkouts_fixed, _checkouts_valid,
          _checkouts_expected, _checkouts_loop, "checkout_id", "fee"),
    _make("parcels", "fees", "carrier",
          (_same("parcel_id", "carrier", "grams"), _same("carrier", "band", "fee")),
          "fee-missing", _parcels_data, _parcels_pipeline, _parcels_fixed, _parcels_valid,
          _parcels_expected, _parcels_loop, "parcel_id", "fee"),
    _make("expenses", "staff", "employee",
          ({**_same("expense_id", "employee"), "cents": "cents"},
           {"employee": "employee", "limit_cents": "cents"}),
          None, _expenses_data, _expenses_pipeline, _expenses_pipeline, _expenses_valid,
          _expenses_expected, _expenses_loop, "expense_id", "excess"),
]}

PARTIAL: dict[str, Callable] = {
    "samples": _samples_partial,
    "devices": _devices_partial,
    "deliveries": _deliveries_partial,
    "checkouts": _checkouts_partial,
    "parcels": _parcels_partial,
}
