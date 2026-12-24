# Contributing

Bug reports, small fixes and hard questions about the method are welcome.

**Never post real or confidential data**, including reduced rows. `reduce_tables` returns
original values. Use invented data that shows the same problem.

## Telling us about a bug you couldn't share

This helps most right now. Without any real data, names or screenshots, tell us:

- what kind of tables were involved, and what went wrong,
- why you could not share the data,
- how you got help in the end, and roughly how long it took.

## Reporting a problem

Please include your Python and pandas versions, a small runnable example with invented data,
what you expected, and what happened. If you got a `Refusal`, include its reason code.

Especially useful reports:

- a result whose failure differs from the original one
- a reduced case with a relationship that the source did not have
- an unstable check that was accepted
- a source value that reached an exported file

## Changing the code

```sh
python -m pip install -r requirements.txt
python -B -m unittest
```

- Keep `rowwitness/` free of example-specific names. Domain rules belong in the example files.
- pandas is the only direct runtime dependency.
- Add a test that fails without your change.
- When a result is inconclusive, refuse with a clear reason. Do not guess.
- If you change the sales demo or the drawings, run `python -B tools/make_assets.py`. A test checks
  that the animations match the code.
- Keep claims in the documentation to what the tests or a recorded run show.

Contributions are accepted under the [Apache License 2.0](LICENSE), as its section 5 describes.
