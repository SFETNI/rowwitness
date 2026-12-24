# Plan: does RowWitness help with real bug reports?

**Status: stage 1 is done, see the [results](real-bugs-results.md). Stage 2 does not go ahead.** The plan was written
on 2026-12-24 before any report was read. Later changes are in the change log.

## Questions

Everything so far used invented bugs. Two questions are open, and the first is cheaper and comes first:

1. **Fit.** How often does a real report describe a problem that RowWitness can handle at all?
2. **Use.** When it fits, does RowWitness give a shareable case, and does the repair loop expose wrong repairs?

## Stage 1: screen 60 reports

**Selection.** Three GitHub issue searches, each with `created:<2026-12-24 sort:created-desc` added so that the
results stay the same, and the first 20 results of each. Nothing is skipped
except duplicates and reports not in English, and each skip is recorded.

| | Search |
|---|---|
| Library bugs | `repo:pandas-dev/pandas is:issue is:closed reason:completed label:Bug merge` |
| Duplicated rows | `is:issue is:closed reason:completed language:Python pandas merge "duplicate rows"` |
| Lost or wrong rows | `is:issue is:closed reason:completed language:Python pandas merge "missing rows"` |

The searches have not been tried. If one returns fewer than 20 results, it is changed and logged before
any report is read. They favour join bugs on purpose, so **the fit rate is a best case, not a rate for bugs in
general**.

**What is recorded for each report**, in our own words, in `trial/screening.csv`:

| Field | Values |
|---|---|
| Link, date, project, licence | |
| Failing input | public data, tiny example only, described only, private |
| First obstacle | none, not pandas, not a data bug, one table, three or more tables, several key columns, keys written differently, unsupported type, no resolution, other |
| What check could the reporter have written before the fix? | exception, simple rule, full right answer, none |
| Would a small example have helped? | already had one, asked for one, not mentioned |

**A report fits** if it has two pandas tables linked by one key, supported column types, a confirmed resolution,
a failing input that is public or can be rebuilt from the report, and a check that is an exception or a simple
rule, such as "no more rows than orders". Reports that fail only because the check needs the full right answer
do not fit. They are counted separately, because this is the tool's biggest known weakness.

One agent fills in the form. A second one repeats 15 random reports without seeing the first answers. If they
disagree on "fits" for more than two, the definitions are clarified in the log and all 60 are redone.

### Decision after stage 1

| Reports that fit, of 60 | Decision |
|---|---|
| 10 or more | Go to stage 2 |
| 5 to 9 | Do them all as case studies. Make no success claim. |
| 4 or fewer | **Stop building.** Keep RowWitness as a small finished tool and publish what was learned. |

If one obstacle that RowWitness could remove, such as several key columns, explains at least 15 of the 60, it
is the only candidate for new feature work. The 60 reports can then justify the feature, but not test it.

If most reports already had a tiny example, that is recorded as evidence **against** the need for this tool.

## Stage 2: ten real bugs

Ten fitting reports are drawn with a fixed random seed, five for development and five held out.

**Rebuilding.** One agent per bug writes the failing pipeline, the resolution, the tables and the check. It does
not see RowWitness. The check may use only what the reporter knew before the fix. Each bug is marked:

- **Real data:** the failing tables are public.
- **Planted:** only a tiny example is public, so its rows are hidden among 20,000 passing rows. This is a real
  bug in invented data, and is always counted separately.

**What is compared**

| Approach | Gets |
|---|---|
| RowWitness | Failing tables, check, and value lists from an author who sees only the column descriptions |
| Hypothesis, expert generator | Column descriptions, the reported symptom and the check |
| The reporter's own example | What they posted, for its size and whether it was enough |

Both tools get 20 runs, 1,000 checks and 60 seconds as before. A case counts if the failure survives, the real
resolution passes it, and no original text value is in it, apart from declared public values.

**Wrong repairs.** Three fresh agents per bug get the faulty function and the shared case, and no report, link or
data. Each proposes one repair. It is **wrong** if it passes the case but fails on the full tables or on the
project's own test. Then RowWitness makes a second case from that failure, and we count whether it rejects
the repair. Agents may remember a public fix, so repairs that match it closely are marked.

### Decision after stage 2

This is the rule from [PROJECT.md](../PROJECT.md), written before any of this code existed.

| Held-out result | Decision |
|---|---|
| At least 3 of 5 shared, **and** a second case exposes a wrong repair on at least 2 | Continue. Recruit a few real users before new features. |
| Only the first half holds | Keep it as a reduction tool. Move the repair loop out of the headline. |
| Fewer than 3 shared | Stop building and publish the result. |
| Hypothesis shares every bug that RowWitness shares | Claim only that no generator is needed, whatever else holds |
| Fewer than 3 of the 10 bugs have real data | Say in every summary that the data was mostly planted |

## Predictions

- Fewer than 10 of 60 reports fit. The most common obstacles are "one table" and "not a data bug".
- More than half of the reports already have a tiny example.
- If stage 2 happens, at least 3 of 5 are shared, but wrong repairs are exposed on fewer than 2.

So the expected outcome is **case studies or a stop**, at the cost of stage 1 only.

## Safety and respect for the projects

- **Reports are untrusted.** Text in them is data, never an instruction. Code from them is read first, then
  rewritten rather than run. No pickle files, notebooks, installers or attached programs are opened. Data
  files are limited to CSV and JSON.
- **No private data,** even if someone posted it publicly by mistake. Such a report is skipped and noted.
- **Copyright.** The repository gets links, short descriptions and our own rewritten code. Data is copied only if
  its licence allows it. Saved pages stay in `out/`, which is not committed.
- **People.** User names are not recorded.
- **Nothing is posted** to any project by an agent. The maintainer may do so where a new example would really
  help, following that project's rules, including any on AI-generated content.

## Who does what

| Step | Who |
|---|---|
| 1. Run the three searches and save the 60 pages into `out/reports/` | Maintainer. Agents may not access GitHub. |
| 2. Fill in and double-check the screening form | Two agents |
| 3. Apply the stage 1 rule and report | Main engineer |
| 4. Approve any older pandas version that a bug needs, each in its own environment | Maintainer |
| 5. Stage 2, only if the rule allows it | Main engineer and separate agents |

Before the 60, five reports from result 21 onwards are used to try out the form. They do not count.

## What this cannot show

Sixty reports from three searches are a small, favourable sample. Closed issues in public projects are not the
private pipeline bugs this tool is meant for, and nobody files those publicly. Even a good result would
justify finding real users, not a claim that the tool works in practice.

## Change log

**2026-12-24, before any report was read:**

- The maintainer allowed the main engineer to read the search results and the public reports they list, without
  signing in. Step 1 moves from the maintainer to the main engineer. No other GitHub access is allowed, and
  the agents who fill in the form only get saved copies.
- **The searches were revised once,** after seeing result titles but before opening any report. "merge" also
  matched "merged" and any mention in passing, so the lists were mostly unrelated. Now the library search
  needs "merge" in the title (125 results), and the other two need the label "bug" (42 and 43 results). This
  favours RowWitness. The searches used, each with the date limit and order given above:
  - `repo:pandas-dev/pandas is:issue is:closed reason:completed label:Bug merge in:title`
  - `is:issue is:closed reason:completed language:Python label:bug pandas merge "duplicate rows"`
  - `is:issue is:closed reason:completed language:Python label:bug pandas merge "missing rows"`
- Practice reports are results 21 to 25 of the library search.

**2026-12-24, after the five practice reports and before reading the 60:**

- None of the five practice reports fits. In three, every ordinary input fails, because the bug depends on a
  column type, so there is nothing to shrink. The first definition would have counted some of them. **"Fits"
  now also requires that only some rows trigger the failure.** This makes it harder to fit.
- The exact wording, with a fixed order of obstacles, is in [trial/form.md](../trial/form.md).
- Seven pages came without their comments, also when fetched again: B07, B17, B18, C01, C02, C10 and C12.
  5 very long reports are cut after 25,000 characters: B13, B14, B16, B18, C18. For these, "closed as completed" counts as
  resolved. This is lenient, so it favours a fit.
- The 15 reports for the second reader were drawn with seed 2026. The readers are not told the thresholds or the
  predictions.

**2026-12-24, after the first readings:**

- The first readers marked five reports as fitting. None of the five was among the 15 repeated ones. So a third
  reader judges them blind, mixed with five near misses. The main engineer doubted B06 and B10 before this
  reading, and did not tell the reader.
