<h1 align="center">RowWitness</h1>

<p align="center">
  <strong>Share the bug, not the data.</strong><br>
  Turn a failing two-table pandas check into a few synthetic rows,<br>
  then test the fix on your real data, locally.
</p>

<p align="center">
  <a href="#quickstart">Quickstart</a> ·
  <a href="#supply-your-own-check">Your own check</a> ·
  <a href="#how-it-decides">How it decides</a> ·
  <a href="#should-you-just-use-hypothesis">Compared with Hypothesis</a> ·
  <a href="#known-limits">Known limits</a> ·
  <a href="CONTRIBUTING.md">Contributing</a> ·
  <a href="LICENSE">Apache 2.0</a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/story-dark.svg">
    <img src="assets/story-light.svg" width="960" alt="Animation: a failing join over 150,001 rows shrinks to three rows, case A. Keeping the latest price passes case A but uses a future price on the full data. That failure shrinks to three more rows, case B. A time-aware join passes case A, case B and the full data.">
  </picture>
</p>

> **The three-row test passed. The fix still used tomorrow's price.**

A small failing example is the best way to ask for help with a data bug, but building one
by hand is slow, and the real data often can't be shared. A small example can also
mislead: a wrong fix may pass it. RowWitness works on both problems. It

- **deletes rows** while the same failure survives, without breaking the link between tables,
- **replaces every value** using rules you declare, then checks the failure again,
- **turns the next failure into a new case** when a repair passes the first one but fails
  on your full local data.

**Status: early research prototype, version 0.1.0.** All tables in this repository are invented and
every candidate fix is handwritten. RowWitness calls no AI model and sends nothing anywhere.

> [!NOTE]
> **Have you had a data bug you couldn't share?** That is the case this tool is for, and the one we could not
> test. Please open an issue and say how you got help in the end, and what stopped you from sharing. Don't
> include any real data. New features wait until we know the need is real.

## Quickstart

You need Python 3.12 and pandas. From this folder, ideally in a fresh virtual environment:

```sh
python -m pip install -r requirements.txt
python -B sales_demo.py --out out/first_run
python -B out/first_run/test_regression.py --matrix
```

`--out` must name a directory that does not exist yet. The last command replays the exported
cases using only pandas and the exported files:

<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/replay-dark.svg">
    <img src="assets/replay-light.svg" width="560" alt="Terminal output. Case A: plain_join duplicate-ticket, keep_latest pass, by_sale_time pass. Case B: plain_join duplicate-ticket, keep_latest future-price, by_sale_time pass.">
  </picture>
</p>

`python -B orders_demo.py` runs a second example with different names and a different bug:
a join that silently drops orders without a customer profile. 500 orders and 498 profiles
shrink to 2 orders and 1 profile.

## What happened in that demo

100,000 sales each need the price that was valid when the sale happened. One product in the
50,001 price records has a price change.

| Candidate fix | Case A | Case B | Full data |
|---|---|---|---|
| `plain_join`: join on product | ❌ duplicate ticket | ❌ duplicate ticket | ❌ duplicate ticket |
| `keep_latest`: keep the latest price | ✅ pass | ❌ future price | ❌ future price |
| `by_sale_time`: match the sale time | ✅ pass | ✅ pass | ✅ pass |

Case A took 30 attempted deletions and case B took 31. The whole demo took
between 2 and 10 seconds on one laptop, depending on what else was running.

**The story depends on row order.** With `--reverse`, case A keeps the earlier sale and already
rejects `keep_latest`, so there is no case B. The demo shows that a bad fix *can* slip past
one small case, not how often that happens.

## Should you just use Hypothesis?

**Often, yes.** [Hypothesis](https://hypothesis.readthedocs.io) generates failing inputs without any
data. We compared it with the first version of RowWitness on eight invented bugs, with the rules fixed
before the run:

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/comparison-dark.svg">
    <img src="assets/comparison-light.svg" width="960" alt="Shareable cases out of 20 runs for eight bugs. An expert Hypothesis generator succeeds on all eight. A generic one succeeds on four. RowWitness and Hypothesis on the failing rows find all eight but can share only five.">
  </picture>
</p>

- **Use Hypothesis** if you can write a good generator for your tables. It solved every bug here,
  including the headline one above, and its cases contain no source data.
- **Consider RowWitness** if you already have data that fails, want to know why *that data* fails, and
  don't have a generator. It keeps the links between your tables as they were.
- **Since then,** RowWitness can share the other three bugs too, if you give it a
  [list of public values](#bugs-that-depend-on-a-value). On five new bugs of that kind it shared three.
  Hypothesis with the same lists shared four, and an expert generator all five.

Details, wrong predictions and cautions: [first comparison](docs/hypothesis-comparison.md),
[public values](docs/export-results.md).

## Supply your own check

To use RowWitness in your own project, install it from this folder with `python -m pip install .`

You need two DataFrames, the key that links them, a function that says whether an input is
meaningful, and a function that returns `"pass"` or a fixed failure label.

```python
import pandas as pd
from rowwitness import Link, reduce_tables

orders = pd.DataFrame({"order_no": [1, 2, 3], "customer": ["a", "b", "c"]})
profiles = pd.DataFrame({"customer_id": ["a", "b"], "region": ["north", "south"]})

def is_valid(orders, profiles):
    return len(orders) > 0 and profiles["customer_id"].is_unique

def check(orders, profiles):
    joined = orders.merge(profiles, left_on="customer", right_on="customer_id")
    return "pass" if len(joined) == len(orders) else "order-dropped"

small = reduce_tables({"orders": orders, "profiles": profiles},
                      Link("orders", "profiles", "customer", "customer_id"),
                      check, is_valid)
print(small.label, small.tables, small.stats)
```

> [!WARNING]
> `small.tables` still holds **your original rows**. Do not share it. Before sharing you need
> `substitute`, with a rule for every column, and then `verify`. `build_case` in
> [sales_demo.py](sales_demo.py) shows the full sequence.

### Bugs that depend on a value

Plain rules turn `UNPAID` into `status_0`, which can erase the bug. For such a column, declare values that
are safe to publish. RowWitness tries them until the small case fails the same way:

```python
from rowwitness import Alias, Choose, Rank, find_substitution

orders["status"] = ["PAID", "NEW", "UNPAID"]

def check(orders, profiles):
    treated_as_paid = orders["status"].str.contains("PAID")
    return "pass" if (treated_as_paid == (orders["status"] == "PAID")).all() else "wrong-status"

source = {"orders": orders, "profiles": profiles}
small = reduce_tables(source, Link("orders", "profiles", "customer", "customer_id"), check, is_valid)
customer = Alias("customer", "customer_")
rules = {
    "orders": {"order_no": Rank("order"), "customer": customer,
               "status": Choose("status", ["NEW", "PAID", "paid", "PAID ", "PREPAID"])},
    "profiles": {"customer_id": customer, "region": Alias("region", "region_")},
}
shared = find_substitution(small.tables, rules, check, is_valid, small.label, source=source)
print(shared.tables["orders"], shared.public_values)
```

- **Start with ordinary values, then add edge cases.** `blocking_columns` names the columns that need a list.
- **Never put a private value in a list.** Anything in it can be exported. Review `public_values`.
- **The trigger can differ from yours.** Here the data had `UNPAID` and the export has `PREPAID`.
  In our tests, a wrong repair often passed the first case, so always test repairs on your full data.

To investigate a crash, catch the exception type you expect inside `check` and return a fixed
label for it. An exception that escapes is never counted as a success.

## How it decides

```mermaid
flowchart LR
    A[Failing tables] --> B[Check twice]
    B --> C[Delete rows]
    C --> D{Valid, linked,<br>same failure?}
    D -- "yes: keep it, no: undo it" --> C
    D -- nothing left to delete --> E[Replace values]
    E --> F{Same failure?}
    F -- no --> G[Refuse, write nothing]
    F -- yes --> H[Synthetic case]
    H --> I[Try a repair on<br>cases and full data]
    I -- new failure --> B
```

- **Deletion.** Chunks of rows are tried first, then their complements, one table at a time until
  neither shrinks. A deletion counts only if the input stays valid and the exact failure label
  survives.
- **Relationships.** A deletion may not remove the last partner of a row that had one. Otherwise
  the reducer could invent an unmatched order that your data never had. Rows that were already
  unmatched can stay.
- **Repetition.** The check runs twice on the original, on the reduced case, after substitution and
  after reloading from JSON, always on fresh copies.
- **Refusal.** Passing or invalid input, unstable labels, callback errors, unsupported dtypes,
  missing rules, a changed failure, an exhausted budget and an existing destination each raise
  `Refusal` with a reason. None of them writes a case.

## What stays local

The source tables, reduced rows, index labels and replacement maps stay in memory. The demo writes
one directory with three files: `cases.json` (synthetic rows, dtypes, expected results, labels), a
fixed `test_regression.py`, and a short README.

> [!IMPORTANT]
> **Review every export before sharing it.** Column names, orderings, equalities, row counts and
> which rows match all survive, and can be sensitive. Replacing values is not anonymization, and
> RowWitness offers no privacy guarantee.

## Known limits

- **You must be able to state what correct means.** RowWitness does not infer it. The sales check
  relies on a known-correct reference calculation.
- Two tables, one single-column key, and boolean, integer, float, timezone-free datetime or text
  columns. Missing text values and categoricals are refused.
- Substitution handles text and numbers only. It keeps order and equality but not spacing. Bugs that depend
  on magnitudes, formats or gaps need public values, and are refused if no declared value triggers them.
- Keys must be equal in both tables. If one writes `LAB-ABC12` and the other `ABC12`, reduction can fail.
- No further single deletion of the kind the search tries will work on a result. It may still not be
  the smallest possible case, and the same label does not prove the same cause.
- Two repeated runs catch some unstable checks, not all of them.
- Cases found on invented data are not evidence about real bugs or real AI repairs.
- **Few public bug reports fit.** We screened 60 reports about pandas merges, and [5 fit](docs/real-bugs-results.md).
  Most of the others involve one table or no pandas at all, and 46 of the 60 already had a small example.
- Callbacks run as ordinary Python in your process. There is no sandbox.

<details>
<summary><strong>Repository layout</strong></summary>

| Path | Purpose |
|---|---|
| `rowwitness/` | Reducer, substitution and export. Contains no example-specific names. |
| `sales_demo.py`, `orders_demo.py` | The two examples and their rules |
| `templates/sales_regression.py` | The fixed test copied into a sales export |
| `tests/` | Tests for the code, the benchmark problems and this page |
| `benchmark/`, `docs/` | The comparisons with Hypothesis: problems, raw records, plans and reports |
| `trial/` | The screening of 60 real bug reports |
| `tools/make_assets.py`, `assets/` | Draws the animations and the comparison from real runs |
| `demo.py`, `joins.py`, `replay.py`, `test_reprotable.py`, `examples/` | The original ReproTable prototype, unchanged. The sales example reuses its generator, reference check and joins. |

</details>

<details>
<summary><strong>Tested environment</strong></summary>

Windows 11 with Python 3.12.14, pandas 2.2.3 and NumPy 2.3.5. Other systems and versions, including
pandas 3, are untested. Run the tests with `python -B -m unittest`. What changed in each version is in the
[changelog](CHANGELOG.md).

</details>

## Background

[PROJECT.md](PROJECT.md) holds the original research plan and prior work, including delta debugging
tools and synthetic data generators this project builds on or should be compared with.
Much of this code was written by AI coding agents under the direction of a human maintainer.

## License

[Apache License 2.0](LICENSE)
