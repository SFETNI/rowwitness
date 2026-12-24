# A first month of experiments

**Target user** · A Python developer, ML engineer or data scientist who can demonstrate a failing pipeline locally and needs help from a maintainer, teammate or coding agent who cannot receive the data.

**First use case** · Two pandas tables, one deterministic transformation and one explicit correctness check. The first users should be able to supply a short assertion, an approved reference implementation or a stable exception signature. The initial result should be a standalone regression test, with a local record of what was removed and what the tool could verify.

## Four proposed weekends

1. **Check the need.** Collect 10 small, redistributable public examples of data bugs and write a separate expected-behavior check for each. Include duplicate keys, missing matches, null handling, categorical levels and time-aware joins. Record the source, license and resolution. Reserve five for final evaluation. Do not collect confidential datasets.
2. **Generalize the reducer.** Support two named tables, a declared relationship and a callback. Preserve dtypes, relationships and input validity. Detect flaky outcomes by repeating the original and the reduced case. Return an explicit unsupported result when a valid reduction cannot be verified.
3. **Separate local and reviewable outputs.** Replace identifiers consistently across tables. Try safe candidate values on declared domains and rerun after each substitution. Never fall back to exporting the original row. Withhold output if the check cannot be repeated. Provide an inspection step for values, paths, metadata and source code before any sharing.
4. **Evaluate repair quality.** Run each repair on a separate local development dataset. If it fails, produce another small case for the newly observed behavior. Keep an untouched final evaluation set that the agent and reducer never see. Offer a plain pytest file as the first integration.

## Research question

Do additional synthetic counterexamples improve the fraction of repairs that work on unseen rows, compared with a traceback or a single small example?

Compare a traceback and schema, a fixed-budget sample, one reduced synthetic example and a sequence of reduced synthetic examples. Give each condition the same model version, code context, time, number of attempts and total token budget. Use only public or invented material in tools that run off the local machine. Score with independent tests on the original failure, clean cases, changed input order and held-out examples. Publish failed attempts and unresolved cases as well as successful repairs. Distinguish application mistakes from library defects.

**Proposed decision rule.** Continue beyond the pilot if at least three of the five held-out bugs yield a runnable synthetic case with no original identifiers and an independently confirmed matching symptom, and if a second case exposes a plausible wrong repair on at least two problems. A ten-problem pilot informs scope. It cannot establish general effectiveness or privacy. If the requirements are too hard, narrow the scope to joins before adding another dataframe engine.

## How to get noticed

Start with a short, downloadable post titled *The three-row test passed. The fix still leaked future prices.* Include the runnable example, the bad repair, the second counterexample and the final fix. Follow with one public pandas or scikit-learn case that has an independently confirmed resolution. For upstream issues, contribute only reproductions that help maintainers make progress and respect each project's contribution rules. Do not post promotional links.

## Prior work and problem evidence

- [Scikit-learn's minimal reproducer guide](https://scikit-learn.org/stable/developers/minimal_reproducer.html) describes reducing data-dependent problems to self-contained examples.
- [DuckDB issue 19366](https://github.com/duckdb/duckdb/issues/19366) and [Polars issue 12788](https://github.com/pola-rs/polars/issues/12788) illustrate the difficulty of providing source data. The demo does not reproduce those storage-engine problems.
- [dfshrink](https://pypi.org/project/dfshrink/) already reduces failing Polars frames. [reprexpy](https://github.com/crew102/reprexpy) formats examples for sharing. Both are useful baselines.
- [Beyond Fail-to-Pass](https://arxiv.org/abs/2607.19843) studies reproduction tests that allow incorrect patches. [DSAgentBench](https://arxiv.org/abs/2608.10366) studies multi-stage work by data science agents.
- [Research on synthetic data and DBMS bug retention](https://projekter.aau.dk/applying-differential-privacy-to-dbms-bug-reporting-a-reproducibility-retention-study-with-synthetic-7556dec1.html) is relevant prior work for the data replacement question.

The proposed contribution combines relationship-aware reduction, synthetic replacement, and testing successive repairs against local data. Existing work makes any first-of-its-kind claim premature.
