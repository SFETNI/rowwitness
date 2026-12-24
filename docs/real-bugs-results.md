# Results: do real bug reports fit RowWitness?

Stage 1 of the [plan](real-bugs-plan.md), done on 2026-12-24. Every report is one row in
[screening.csv](../trial/screening.csv), filled in with [this form](../trial/form.md).

**5 of 60 reports fit. By the rule set in advance, that means five case studies and no success claim.** Stage 2 does
not go ahead.

## What stopped the others

| First obstacle | Library bugs | Duplicated rows | Lost rows | All |
|---|---:|---:|---:|---:|
| Only one table involved | 1 | 7 | 11 | **19** |
| Not a pandas problem | 0 | 8 | 6 | **14** |
| Any ordinary rows fail, so nothing to shrink | 9 | 0 | 0 | 9 |
| Not a data bug | 1 | 2 | 2 | 5 |
| Several key columns | 3 | 1 | 0 | 4 |
| Unsupported type, no equal key, or cause unknown | 4 | 0 | 0 | 4 |
| **None, it fits** | **2** | **2** | **1** | **5** |

The searches were chosen to favour join bugs, so 5 of 60 is closer to a best case than to a typical rate.

## The five that fit

| | Bug | Already had a small example? |
|---|---|---|
| [A09](https://github.com/pandas-dev/pandas/issues/60091) | Merging unsorted keys of one Windows integer type crashes | Yes |
| [A18](https://github.com/pandas-dev/pandas/issues/55992) | An outer merge is not sorted when both indexes are equal | Yes |
| [B06](https://github.com/78tacos/portfolio-tracker/issues/2) | Two lots of the same share crash a portfolio valuation | No, but the cause was already found |
| [B10](https://github.com/OasisLMF/OasisLMF/issues/2261) | Overlapping risk groups give duplicate rows | Yes |
| [C03](https://github.com/skforecast/skforecast/issues/1570) | One missing value turns a whole series into missing | Yes |

## Is the tool needed?

- **46 of 60 reports already had a small example.** The plan said in advance that this counts against the need for
  RowWitness.
- **No reader found a report where someone was asked for data or an example.** But this trial could hardly show
  such a case. It only took reports closed as *completed*, and reports that die because the data cannot be
  shared are usually closed another way or never written. **So the need among people with private data is still
  untested.**

## What it says about features

One obstacle passed the bar of 15 reports: **only one table**, with 19. Of those, 15 would otherwise fit, and 5 of the
15 had no small example. By the plan, support for a single table is the only candidate for new feature work.
Several key columns, which seemed the obvious next feature, stopped only 4.

## How reliable the screening is

- A second reader repeated 15 random reports and agreed on every fit and every obstacle. None of the five
  fitting reports was among them, so a third reader judged those five blind, mixed with five near misses. It agreed
  on every fit, and gave a different obstacle for one near miss.
- The main engineer doubted B06, where shares are column headings, and B10, where one cell holds several
  keys. If those were left out, 3 would fit and the rule would say "stop building". The blind readings count.
- All readers are AI models of the same family, and may share the same mistakes.
- The predictions held: fewer than 10 fit, one table was the most common obstacle, and more than half already had
  an example. "Not a data bug" was predicted to be common, and was not.
- The changes made to searches and form along the way are in the plan's change log.
