# P8 formal repeats independent G3 review

2026-12-07. Reviewer: independent Codex subagent; no implementation or Git changes. Initial decision: **REWORK**; superseded by the re-review below.

## Initial blocking finding (resolved)

`experiments/reporting.py:137` reports `complete_inputs_by_method` as one scalar count of distinct (condition, case, seed, method) tuples. In the actual E2 coverage this is 3 while `independent_inputs` is 1. It counts input-method groups, not independent inputs, and does not provide counts per method. Further, completeness is based solely on repeat IDs, including failed attempts: in this run B3 has three no_plan rows yet is included. This does not unambiguously report the requested number of complete three-repeat inputs and can be mistaken for three independent inputs or three valid repeats. Report counts per method with explicitly named row-complete and valid-complete semantics, and/or an explicitly defined independent-input count; preserve failed attempts. Add a test with one input, multiple methods, and an all-failure method.

## Evidence checked

- Source verification PASS. `uv run --python 3.11 --group dev python -m pytest tests/experiments/test_cases.py tests/experiments/test_repeats.py tests/experiments/test_repeat_reporting.py tests/experiments/test_reporting.py -q`: 23 passed.
- Actual run `artifacts/runs/experiment/p8_repeat_validation/20261207-015816_3c04da0_smoke`: manifest completed, dirty tree recorded, all listed output paths exist. CSV has 15 rows: E1 CP-SAT 3 ok and EDD 3 no_plan; E2 B2 and M each 3 ok and B3 3 no_plan. Each method has repeat IDs 0/1/2.
- Independently loaded all six saved Case inputs in a fresh Python process with `PYTHONHASHSEED=1`; recomputed frozen hash matched its saved metadata in all six. `content_hash` normalizes model sets canonically. This checks saved inputs, not reproducibility of the unarchived original template construction or independent solver replay.
- Independently recalculated means, sample variances and eligible sample counts from CSV for all 35 within-input metric summaries; all match. Actual run has only one independent input per condition, so it cannot establish a non-null between-input variance. Synthetic tests include two-input 4.5 variance, missing/invalid/timeout cases, drift, duplicate and range rejection.
- Inspected E2 pair reporting: B2/B3 has zero pairs with three ineligible reasons, B2/M has one independent input pair after folding repetitions. Implementation requires same repeat input and event hashes and valid plans before folding. Synthetic tests cover two inputs and partial pairing. E5 is not exercised by this real run.

This review does not certify the full formal matrix or research findings. After coverage correction, re-run the targeted tests and update/recompute the coverage evidence from archived CSV without rerunning the solver where feasible; obtain independent re-review.

## Re-review of coverage correction — ACCEPT

The prior blocker is resolved. `repeat_coverage` separates the independent-input total from per-method `row_complete_inputs` and `valid_complete_inputs`. It requires exactly the expected repeat IDs for row completeness and all valid non-stub plans for valid completeness. A regression test covers one input and a fully failed method.

Independently recalculated the latest `artifacts/runs/experiment/p8_repeat_validation/20261207-020605_3c04da0_smoke/raw/results.csv` against its saved reports: 15 rows; E1 has 1 independent input and 6 rows, E2 has 1 input and 9 rows. Every method has 1 row-complete input. E1 CP-SAT and E2 B2/M have 1 valid-complete input each; E1 EDD and E2 B3 have 0. Both coverage reports match these counts. Independently recalculated all 35 within-input metric mean/variance/count entries; all match. Six saved case hashes recomputed successfully in a fresh process with `PYTHONHASHSEED=2`. Manifest status completed and all 37 listed output paths exist. Targeted pytest: 24 passed.

Final G3 decision: **ACCEPT for this engineering package**, subject to the stated scope: this tiny E1/E2 offline run does not demonstrate E5 execution, multiple-input empirical variance, the full formal matrix, or research conclusions. Synthetic tests cover selected reporting cases. The latest manifest records a dirty working tree; the archive alone does not identify a clean committed source snapshot.
