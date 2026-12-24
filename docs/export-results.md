# Results: sharing bugs that depend on a value

Run on 2026-12-24 under the rules of the [export plan](export-plan.md). That file is kept exactly as it was
frozen, so its status line still says "plan only".

**The feature met its rule for shipping. It gives no advantage over Hypothesis with the same lists.**

## What was shared

Runs out of 20 that gave a shareable case. The lists of public values came from an author who saw only the
data dictionary. The new bugs came from another author, and were not read before the freeze.

| Bug | RowWitness | H-vocab, same lists | H-expert |
|---|---:|---:|---:|
| *Refused before:* rare status code | 20 | 20 | 20* |
| Messy keys | 20 | 20 | 20* |
| 32-bit overflow | 20 | 20 | 20* |
| *New:* version numbers sorted as text (`devices`) | 20 | 20 | 20 |
| Two numbers packed into one key (`deliveries`) | 20 | 20 | 20 |
| Duration loses whole days (`checkouts`) | 20 | 20 | 20 |
| Prefix removed as a set of letters (`samples`) | **0** | 20 | 20 |
| Heaviest parcels get no price (`parcels`) | **0** | 3 | 20 |

\* From the [first comparison](hypothesis-comparison.md). H-expert was not rerun on these.

The five bugs that could be exported before were still shared in 20 of 20 runs. Both clean controls were
refused as passing. H-vocab shared four of those five bugs, and found nothing for the silent cap at 50 rows.

## Applying the rules

| Rule | Met? | Consequence |
|---|---|---|
| Private values change an export although the structure is the same | No. 40 small datasets gave byte-identical exports. | |
| A bug exported before is no longer exported | No | |
| At least 2 of 3 known and 3 of 5 new bugs are shared | **Yes**, 3 of 3 and exactly 3 of 5 | **Ship it** |
| The repair loop fails on two or more new bugs | No, on one (`deliveries`) | The limit is stated in the README anyway |
| H-vocab shares every bug that RowWitness shares | **Not to the letter.** It missed the silent cap at 50 rows. | See below |

The silent cap does not need public values, and H-expert solved it in the first comparison. On the bugs this
feature was made for, H-vocab shared all six that RowWitness shared and one more. So we follow the
consequence of the last rule anyway: claim convenience and real table links only, and end feature work
aimed at finding or sharing more bugs.

The predictions held: messy keys and overflow shared, three of five new bugs, and H-vocab level or better.

## Why two bugs were not shared

- **`samples`: the reducer ran out of time.** One table writes a site as `LAB-ABC12` and the other as `ABC12`.
  RowWitness links rows by equal keys, so it saw no link, and most deletions broke the validity rule. One
  run with 100 seconds instead of 60 also failed.
- **`parcels`: the search ran out of attempts.** Two columns had to be right together. One extra run with a
  higher limit succeeded at attempt 536, just over the limit of 500. The default was not raised, because
  that would be tuning on the test. Users can pass `max_attempts`.

## When the example misleads

Each new bug had a partial repair that fixes only some triggers.

| Bug | First export accepts the partial repair | A second case then rejects it |
|---|---:|---:|
| `devices` | 20 of 20 | 20 of 20 |
| `checkouts` | 20 of 20 | 20 of 20 |
| `deliveries` | 20 of 20 | **0 of 20** |

**In every run where a new bug was shared, the first export accepted a wrong repair.** Always test a repair
on the full data too. For `deliveries` the search found no second case within its limit, nor in one extra run given
3,000 attempts.

## Cautions

- All bugs are invented, and all authors are AI models of the same family. Three of five is a thin margin.
- The two agents who wrote lists and generators were told not to open the files with the answers. That was
  an instruction, not a technical barrier.
- `deliveries` links its tables on two columns, but RowWitness was told one.
- 18 sampled runs were repeated in new processes and matched the records exactly, apart from timings.
- To repeat the run: `python -B benchmark/value_run.py --set all --processes 7 --out new.json`, about
  28 minutes. Raw records: [value_results.json](../benchmark/value_results.json).
