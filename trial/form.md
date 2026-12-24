# Screening form

One row per report in a UTF-8 CSV with exactly these columns. Judge only from the saved text. If it does not
say, choose the value for "unknown" or "none" instead of guessing. Never copy text or user names from a
report: write `summary` and `note` in your own words, at most 20 words each.

| Column | Values |
|---|---|
| `id` | A01 to C20 |
| `link` | the address in the file |
| `opened` | YYYY-MM-DD |
| `summary` | what went wrong |
| `tables` | how many pandas tables the faulty step takes as input: `1`, `2`, `3+`, `none` (no pandas table) |
| `row_dependent` | `yes` if ordinary rows with the same columns and types can give a right result, and only some rows trigger the failure. `no` if every ordinary input fails, for example because of a column type, an option or an empty table. `unknown` |
| `failing_input` | `public` (real data anyone can get), `tiny` (only a small example), `described` (no data, but enough detail to rebuild), `private`, `none` |
| `check` | the simplest check the reporter could have written BEFORE knowing the fix: `exception`, `rule` (a short general rule, such as "no more rows than orders" or "no missing names"), `answer` (needs the full right result), `none` |
| `resolution` | `yes` if the cause was explained or a fix was made, else `no`. All reports were closed as completed, so if comments are missing or the text is cut, use `yes` |
| `example_need` | `had` (already contains a small runnable example), `asked` (someone asked for one or for data), `none` |
| `obstacle` | the FIRST that applies, in this order: `not-data` (not about wrong results or a crash on tables), `not-pandas`, `one-table`, `three-tables`, `any-rows` (`row_dependent` is not yes), `no-key` (tables not linked by equal keys), `several-keys`, `keys-differ` (the keys that should match are written or rounded differently), `type` (key or needed column is not boolean, integer, float, plain datetime or text), `no-input`, `no-resolution`, `needs-answer` (`check` is `answer` or `none`), `other`, or `none` |
| `fits` | `yes` only if `obstacle` is `none` |
| `note` | why, if it was a close call |

"The faulty step" is the smallest function or calculation where the wrong result appears. If it joins two tables,
`tables` is 2 even when they come from files or a database, as long as they are pandas tables at that point.
