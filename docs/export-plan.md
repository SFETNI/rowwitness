# Plan: share bugs that depend on a value

**Status: plan only, written 2026-12-24.** Nothing here is in the package yet. The success and stop
rules are fixed before any result exists. Later changes go in the change log.

## Problem

RowWitness replaces text with `item_0` and numbers with 1, 2, 3. That keeps equality and order, and
erases everything else. In the [comparison with Hypothesis](hypothesis-comparison.md) it reduced all
eight bugs but refused to export three: a rare status code, keys that differ by case or spaces, and a
32-bit overflow.

## Idea: search public values, keep no private ones

| Option | What an export reveals | Decision |
|---|---|---|
| Keep the original value if the user allows it | The private value | No |
| Keep a pattern of the original, such as its case or magnitude | Something about every value in the column | No |
| **Try values the user has declared public, and keep the first set that still fails the same way** | Which public values trigger the failure | **Yes** |

The user adds one rule for a column whose content matters:

```python
"status": Choose("status", ["NEW", "PAID", "SHIPPED", "CANCELLED", "paid", "PAID ", "UNPAID"]),
"units":  Choose("units", [0, 1, 10, 100, 1_000, 10_000, 100_000, 1_000_000]),
```

RowWitness then tries assignments: all columns at the start of their lists, then all at the end, because
size bugs need extremes, then the rest by total position. Equal values stay equal, different values stay
different, and numbers keep their order. It keeps the first assignment that is valid and gives the same
failure label, then runs every existing export check. All other columns are replaced as today.

**Main safety property.** The search sees only which source values are equal and how numbers are ordered.
So two *reduced cases* with the same structure and different private values must give byte-identical
exports. That can be tested directly, and it is stronger than scanning files for known strings. It does
not cover the structure itself: which rows the reducer keeps still depends on the private data.

## What a throwaway probe showed

On the reduced case of each refused bug, with lists written by someone who knew the bugs:

| Bug | Assignments tried | Result |
|---|---:|---|
| Rare status code | 6 of 7 | Fails the same way, using `PAID ` with a trailing space |
| Messy keys | 2 of 30 | Fails the same way, using `a` and `A` |
| 32-bit overflow | 40 of 40 | Fails the same way, only with the largest values |

This shows that the mechanism can work. It says nothing about lists written without knowing the bug.
It also shows the main weakness: the source had `UNPAID`, and the export shows `PAID ` instead.

## Scope

1. `Choose(domain, values)`: text or integer candidates, declared in the order to try.
2. `find_substitution(...)`: the search, with its own limit of 500 checks. New refusals:
   `too-few-candidates`, `no-candidate-works` and the existing `budget-exhausted`.
3. `blocking_columns(...)`: a local report of which columns stop an export, found by replacing one
   domain at a time. It returns column names only, so the user knows where a list is needed.
4. A generated name may not occur in the source, as today. A declared public value may, since the user
   approved it. The export lists every declared value it used, for the human review.
5. Tests, a short README section, and the evaluation below.

**Not in scope:** guessing lists automatically, reading candidates from the source, dates, floats, new
dataframe engines, or changes to the reducer.

## Known risks

- **Same label, different trigger.** An export can fail for a related reason, as with `PAID `. A repair
  made only for that trigger may still fail on the real data. The repair loop then produces a second
  case. The README must say this plainly.
- **A private value typed into a list is exported.** The tool cannot know. The review step must show it.
- **The list needs knowledge.** If no declared value triggers the bug, the export is still refused.
- **It moves closer to Hypothesis.** A user who can write these lists could also pass them to
  Hypothesis. The evaluation tests exactly that.

## Evaluation

The three refused bugs are no longer unseen, so they only count as development problems.

- **New problems.** An independent author invents five bugs that depend on text content or size, plus one
  clean control, in the same format as before. The RowWitness author does not read them before the freeze.
  Automated tests check them.
- **Blind lists.** Another author writes the public lists for all problems from the data dictionary alone,
  without being told the bugs.
- **Approaches.** RowWitness with the lists, **H-vocab** (the generic Hypothesis generator using the *same*
  lists), and H-expert on the new problems. Budgets, 20 runs and judging are as before. Harvesting of
  constants from source files is off for Hypothesis, because of the flaw found last time.
- **Extra measure.** The author of each new problem also supplies one partial repair, which handles some
  triggers of the bug and not others. Counted: how often the first export accepts it although it fails on
  the full data, and how often the repair loop then produces a second case that rejects it.

**Predictions.** RowWitness shares messy keys and overflow, is unsure on the status code, and shares three
of the five new bugs. H-vocab shares at least as many as RowWitness.

### Success and stop rules

"Shares" means at least 16 of 20 runs.

| Result | Decision |
|---|---|
| Any export changes when private values change but the structure does not | Do not ship. Fix first. |
| Any of the five bugs exported today is no longer exported | Do not ship. Fix first. |
| At least 2 of the 3 development bugs and 3 of the 5 new bugs are shared | Ship it |
| Fewer than that | Do not add more rule types. Drop the feature, document the limit, and release without it. |
| The partial repair passes the first export and no second case can be shared, on two or more new bugs | Ship only with that limit stated next to the feature |
| H-vocab shares every bug that RowWitness shares | Even if shipped, claim convenience and real table links only. **End feature work aimed at finding or sharing more bugs.** Move to real, public bug reports. |

The last row is the most likely one to apply.

## Work

| Step | Who |
|---|---|
| 1. `Choose`, the search, the column report and their tests | Main engineer |
| 2. New problems, and blind lists | Two separate agents |
| 3. H-vocab and an extended runner, tuned on development problems, then a checksum freeze | Main engineer |
| 4. Run, audit, report, README | Main engineer |

No new download is needed. The new run is smaller than the last one, which took 25 minutes.

## Change log

**2026-12-24, before any evaluation run:**

- **How RowWitness uses the lists.** As a user would: first the plain rules, then lists for the columns that
  `blocking_columns` names, then every list that is long enough. The 500 attempts are shared by all stages.
- **The repair loop fails on a bug** when, in more than 4 of 20 runs, the first export accepts the partial
  repair and no shareable second case rejects it.
- **The five bugs exported before, and both clean controls, are run again** with the new code.
- **Expert generators for the new problems** come from a third author, who also sees only the dictionary.
- **H-vocab** uses the lists wherever there is one, and the generic values elsewhere.
- One new problem links its tables on two columns. RowWitness supports one link column, so it is told one.
- **Seen before the freeze:** a crash check ran every pairing once and printed crashes only. It showed that
  H-vocab cannot build valid `parcels` tables, because every carrier needs all three weight bands. So the
  last decision rule is read strictly: if H-vocab misses a bug only because it built no valid input, and
  H-expert shares that bug, it does not count in favour of RowWitness.
- Runs use separate processes, because Python's shared process pool crashed twice on Windows.
- `benchmark/frozen.sha256` describes the code of the first comparison. This work changes
  `rowwitness/synthesis.py` and `rowwitness/__init__.py`, so those two no longer match it.
