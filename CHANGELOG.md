# Changelog

## 0.1.0

First release. An early research prototype, tested on one system.

**What it does**

- Shrinks two linked pandas tables while the same check keeps failing, without breaking the links between them.
- Replaces every value by rules you declare, and refuses to export if the failure is lost.
- Shares bugs that depend on a value by trying values you declare public (`Choose`, `find_substitution`).
- Turns a wrong repair that passes the first case into a second case.

**What we found when testing it**

- An expert Hypothesis generator found and shared every bug that RowWitness did, and more
  ([first comparison](docs/hypothesis-comparison.md), [second comparison](docs/export-results.md)).
- Of 60 public bug reports about pandas merges, 5 fit the tool ([screening](docs/real-bugs-results.md)).
- Whether it helps people whose data is private is untested.

**Limits**

- Two tables, one key column with equal values in both, on Windows 11, Python 3.12 and pandas 2.2.3.
- Exports are not anonymous. Column names, order, equal values and matching rows survive.
