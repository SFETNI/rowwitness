# Is RowWitness needed if you have Hypothesis?

**Status: run on 2026-12-24.** The plan below was written first and its bugs, budgets, predictions
and decision rule were not edited afterwards. The change log at the end lists every deviation.

**Later change:** this describes the first version of RowWitness. The three bugs it refused can now be shared
with [public values](export-results.md). That work changed two files listed in `benchmark/frozen.sha256`.

## Results

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/comparison-dark.svg">
  <img src="../assets/comparison-light.svg" width="960" alt="Shareable cases out of 20 runs for eight bugs. An expert Hypothesis generator succeeds on all eight. A generic one succeeds on four. RowWitness and Hypothesis on the failing rows find all eight but can share only five.">
</picture>

**On these problems, RowWitness does not find or share anything that a good Hypothesis generator
misses.** H-expert produced a shareable case in all 160 runs. RowWitness reduced all eight bugs in
all 160 runs, but its export refused three of the eight.

| | H-schema | H-expert | H-rows | RowWitness |
|---|---:|---:|---:|---:|
| Bugs solved, of 8 | 4 | 8 | 8 | 8 |
| Bugs solved with a shareable case, of 8 | 4 | 8 | 5 | 5 |
| Cases with an invented unmatched row | n/a | n/a | 52 of 160 | 0 of 160 |
| Wrong cases reported | 0 | 0 | 0 | 0 |

On the clean control, no Hypothesis approach found anything and RowWitness refused all 20 runs.

### Applying the decision rule

| Rule | Met? | Consequence |
|---|---|---|
| H-rows matches RowWitness within one row everywhere | No. It matched on six bugs, but kept 5 rows against 3 for messy keys and 71 against 52 for the silent cap. | Keep the reducer for now |
| H-expert shares every bug that RowWitness shares | **Yes** | **Do not claim better bug finding.** Reposition as a tool that explains a failure in existing data, or stop. |
| RowWitness shares at least two bugs that H-expert does not solve | **No**, none | The "continue and lead with these" case is not supported |
| RowWitness reduces problems 5 to 7 but cannot export them | **Yes**, refused in 60 of 60 runs | Next milestone: substitution that can keep declared patterns |
| H-schema or H-expert solves problem 2 | **Yes**, both in 20 of 20 | Say in the README that Hypothesis also catches the headline bug |
| A wrong success, or a finding on the control | No | The comparison stands |

### What the data did buy

- **No generator to write.** H-expert needed about 220 lines for nine problems, by an author asked to
  be adversarial. With only column types, Hypothesis solved four bugs of eight.
- **Real relationships.** H-rows often dropped the only partner of a row, so its case showed an
  unmatched row that the data never had. This happened in all 20 bookings runs. The relationship rule
  prevented it.
- **Smaller large cases.** For the silent cap, RowWitness kept 52 rows, H-rows 71 and H-expert 102.

These are observations on invented problems, and were not part of the decision rule.

### Predictions that were wrong

H-expert was predicted to miss the rare status code and was "unsure" on messy keys and the silent cap.
It solved all three in every run. The predictions for RowWitness all held.

### Cautions

- **A flaw in the setup, found after the run.** Hypothesis collects literals from local source files and
  tries them as inputs. Here it could read `problems.py`, including the text `UNPAID`, which no real
  user would have. With that feature switched off, H-expert still solved all eight bugs and H-schema
  still solved its four, in 20 of 20 runs each ([script](../benchmark/sensitivity.py),
  [records](../benchmark/sensitivity.json)). The verdict does not change. H-schema's few successes on
  the other four bugs were not rerun and may be inflated.
- H-rows was written by the RowWitness author. An expert could probably close its size gap, and could
  add the relationship rule. Its 19 runs that hit the check limit on the silent cap suggest that.
- H-schema often hit the 60-second limit because most of its random inputs were invalid. A slightly
  better generic generator would do better.
- H-expert's author is an AI model that wrote an unusually broad generator, including the exact status
  `UNPAID`. A typical user may write a weaker one.
- 45 sampled runs were repeated in new processes and matched the records exactly. Raw records are in
  [results.json](../benchmark/results.json). To repeat the run:
  `python -m pip install -r benchmark/requirements.txt`, then
  `python -B benchmark/run.py --set all --processes 6 --out new_results.json`, about 25 minutes.

# The plan, as written before the run

## Question

[Hypothesis](https://hypothesis.readthedocs.io) generates inputs for a check and shrinks the ones
that fail. It needs no source data. RowWitness needs the same check *and* a dataset that already
fails. So the data must buy something:

> Given the same check and the same number of check calls, on which bugs does starting from failing
> data produce a small, correct, shareable case that Hypothesis does not?

The tools answer different questions. Hypothesis asks whether *any* input fails. RowWitness asks why
*this* input failed. The comparison is about where the second question is worth a separate tool.

## Four approaches

| Approach | Starts from | Stands for |
|---|---|---|
| **H-schema** | Column names, dtypes and the key link. One generic generator for all bugs. | A user who spends five minutes |
| **H-expert** | A generator written per problem that builds valid inputs directly | A user who knows the domain, but not the bug |
| **H-rows** | Row subsets of the failing data, chosen and shrunk by Hypothesis | Using Hypothesis itself as the reducer |
| **RowWitness** | The failing data, then substitution and reload | This project as it is now |

H-rows matters most for the project's design. If it does as well as RowWitness, the custom reducer
is not a contribution.

## Problems

Each has two linked invented tables with about 20,000 rows on the left, one wrong pipeline, one
correct pipeline, a validity rule, a check with fixed labels, and an independent plain-Python
calculation of the expected result.

| # | Bug | Set | Predicted H-schema | Predicted H-expert | Predicted RowWitness |
|---|---|---|---|---|---|
| 1 | Join duplicates rows when a key has two matches | dev | finds | finds | exports |
| 2 | Latest price used for an earlier sale | dev | finds | finds | exports |
| 3 | Inner join drops unmatched orders | dev | finds | finds | exports |
| 4 | `<` used where `<=` is needed at equal times | held out | finds | finds | exports |
| 5 | One rare status code, absent from the documentation, is handled wrongly | held out | misses | misses | reduces, **export refused** |
| 6 | Keys differ only by trailing space or letter case, so the join misses them. Judged against a join on cleaned keys. | held out | misses | unsure | reduces, **export refused** |
| 7 | Total overflows a 32-bit integer | held out | unsure | finds | reduces, **export refused** |
| 8 | Pipeline silently keeps only the first 50 matches of a key | held out | misses | unsure | exports, about 52 rows |
| 9 | Clean control: only a correct pipeline | held out | nothing | nothing | refuses, passing input |

Problems 5 to 7 are included because they should hurt RowWitness. Its substitution erases text
content and magnitudes, so it can find the rows but not share them. If that holds, it is a real
limitation and the report must lead with it.

"Absent from the documentation" in problem 5 means that the H-expert author may use only a written
description of the schema, which does not mention the code.

## Rules for a fair test

- **Same judge.** All approaches use the same validity rule, check and labels. An independent
  calculation confirms every reported case.
- **Same budget.** At most 1,000 check calls per run, counted by a shared wrapper, plus a limit of
  60 seconds. Validity calls are counted separately. If Hypothesis hits a limit while shrinking, its
  smallest confirmed failing case so far still counts, because it would report that case. RowWitness
  refuses at its limit, so it gets nothing.
- **Same target.** Success means the failure label seen in the data. Other failure labels are logged,
  not counted as success or as an error.
- **Same export step.** H-rows ends with source rows, so its result goes through RowWitness's
  substitution before it can count as shareable.
- **Repeats.** 20 random seeds per Hypothesis approach. RowWitness is deterministic, so it gets 20
  shuffles of the row order instead.
- **Hypothesis at its best.** Fixed seed, no example database, no per-example deadline, health checks
  that would stop a slow generator turned off, all shrinking phases on. Exact settings are recorded.
  H-expert is written and tuned on problems 1 to 3 before RowWitness runs on the held-out set.
- **Held-out problems.** Problems 4 to 9 are implemented and checksummed before any approach sees
  them. No approach is changed afterwards. If one must be, both results are reported.
- **No quiet exclusions.** Crashes, timeouts and refusals count as results.

## What is measured

1. **Success:** share of runs that end with a valid case showing the same failure label as the data
2. **Shareable success:** the same, with no text value from the source, after a reload from JSON.
   Hypothesis output without data passes this by design, which is a genuine advantage.
3. **Size:** total rows in the final case
4. **Cost:** check calls, validity calls and seconds
5. **Other findings:** valid failures with a different label, since Hypothesis may find bugs the data
   never showed
6. **Setup effort:** lines written per problem beyond the shared check. A rough guide only.

Report per-problem counts such as 17/20. Do not average across problems, because the mix of problems
is a choice made here and not a sample of real bugs.

## Decision rule

An approach **solves** a problem if at least 16 of 20 runs succeed. Counts below refer to the eight
problems with a bug. These thresholds are judgments, set in advance so they cannot be moved.

| Result | Decision |
|---|---|
| H-rows solves everything RowWitness solves, with cases at most one row larger | Replace the custom reducer with Hypothesis. Keep the relationship rule, substitution and refusals as a thin layer. |
| H-expert has shareable success on every problem where RowWitness does | Do not claim better bug finding. Reposition as a tool that explains a failure in existing data, or stop. |
| RowWitness has shareable success on at least two problems that H-expert does not solve | Continue, and lead the README with those problems |
| RowWitness reduces problems 5 to 7 but cannot export them | The next milestone is substitution that can keep declared patterns, before any new dataframe engine |
| H-schema or H-expert solves problem 2 | Say in the README that Hypothesis also catches the headline bug. A property test rerun on the wrong repair would reject it without a case A or B. |
| Any approach reports a wrong case as success, or anything but a refusal or "nothing found" on problem 9 | Fix the fault first. The comparison is void until it is rerun. |

More than one row can apply. By the predictions above, only problem 8 could favour RowWitness on
shareable success, so **the most likely outcome is that the current version does not justify a claim
of better bug finding.** That is worth knowing before a release.

## What this cannot show

- The bugs are invented by the same people who built RowWitness. They show where each approach *can*
  work, not how often real bugs look like that.
- It says nothing about AI repairs, privacy or user time.
- One machine, one pandas version, one Hypothesis version.

A better held-out set would come from someone else. Ideally a second person or agent writes problems
4 to 9 from the one-line descriptions, without seeing the reducer.

## Work and cost

| Step | Output |
|---|---|
| 1. Install Hypothesis in `.venv` | Needs the maintainer's approval. Pinned in `benchmark/requirements.txt`, never a runtime dependency. |
| 2. Problems 1 to 9 with independent expected results | `benchmark/problems.py` and its tests |
| 3. Shared counter, four approaches, runner | `benchmark/approaches.py`, `benchmark/run.py` |
| 4. Tune on problems 1 to 3, then freeze | Checksums recorded in this file |
| 5. Full run | `benchmark/results.json`, one record per run |
| 6. Report against the decision rule | A results section here, and an updated README |

Measured on this laptop: about 8 ms for a validity and check call on a small case, and about 0.5
seconds for one full RowWitness reduction of 30,001 rows. The three Hypothesis approaches need at
most 540 runs of 1,000 checks, or about 72 minutes of check time, so roughly 20 minutes over four
processes plus Hypothesis's own overhead. Runs that finish early will shorten that.

**Out of scope:** new features in `rowwitness/`, real datasets, AI models, other dataframe engines
and other shrinking tools.

## Change log

All entries below were made on 2026-12-24, before any approach ran on a held-out problem.

- **Authors.** One AI agent wrote `problems.py` from [the data dictionary](../benchmark/dictionary.md)
  and the one-line bug descriptions, without seeing the reducer. Another wrote `experts.py` from the
  dictionary alone, without being told the bugs. Both were told which files not to open, which is an
  instruction and not a technical barrier. The RowWitness author wrote the dictionary, the judge, the
  other approaches and the runner, and reviewed the problems before the freeze.
- **Problem 5.** The dictionary lists the documented statuses, not the rare one. The bug is that a
  search for text containing `PAID` also counts `UNPAID`.
- **H-expert is stronger than predicted.** Its author included `UNPAID` among many status variants, and
  accounts with 101 events. The predictions above were left as they were.
- **H-rows was rewritten during tuning.** The first version left 63 to 675 rows on two development
  problems, which undersold Hypothesis. It now shrinks lists of row blocks in rounds.
- **Smallest case.** Each Hypothesis approach is credited with the smallest failing case it saw, even if
  Hypothesis would have reported another one.
- **Two extra records.** Whether a case contains a left row that lost its only partner, and how many
  check calls passed before the first failure.
- **RowWitness's own budget** also counts rejected deletions, which would be stricter than the shared
  limit. It is set high here, so that the shared limit of 1,000 check calls applies to everyone.
- **Frozen.** Checksums are in `benchmark/frozen.sha256`, written before the first held-out run.
