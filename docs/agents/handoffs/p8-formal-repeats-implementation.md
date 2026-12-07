# P8 formal repeats implementation handoff

2026-12-07. G2 work in progress, not claimed complete; root must assess remaining gaps before G3.

Implemented template expansion, seed-independent frozen hashes, per-severity event reuse, repeat summaries, condition-level input summaries, duplicate/range/drift rejection, method-pair exclusion disclosure, and research repeats=3. E5 converted template and missing base tests are present. No S2 files or Git changed.

Validation: source verification 2026-12-04 PASS. Formal plan-only: E1 2430, E2/E3/E4 7290 each, E5 87480. `uv run --python 3.11 --group dev python -m pytest tests/experiments/test_cases.py tests/experiments/test_repeats.py tests/experiments/test_repeat_reporting.py tests/experiments/test_reporting.py -q`: 12 passed. `ruff check` selected files PASS before last test addition; `mypy` four production modules PASS. An initial pytest command failed because `pytest` entrypoint did not include project root; another briefly failed after malformed appended test and was fixed.

15-attempt offline run: `artifacts/runs/experiment/p8_repeat_validation/20261207-015402_ea9f6da_smoke`, config saved in manifest, completed; E1 3 valid and 3 no_plan, E2 6 valid and 3 no_plan. All attempt rows present, 0/1/2 for each method and frozen hash metadata verified. This is engineering evidence only. Previous validation run dated Dec 4 predates final code.

Outstanding: E5 parameter comparisons do not yet disclose zero pair counts/exclusion reasons; complete requested adversarial tests and independent CSV statistical recomputation not yet done. Full review of report coverage semantics and formatting still required. No claim of full G2 acceptance or formal experiment execution.

## 2026-12-07 continuation

E5 parameter reports now include per-input paired repeat counts including zero, with missing row, ineligible attempt, and physical identity mismatch reasons. Tests cover a zero-pair E5 input, invalid and timeout quality versus elapsed time, missing row, and two independent inputs with three/two paired repeats. Final targeted pytest: 15 passed. Ruff selected files and mypy selected four production modules passed before the final test addition. Independently re-read 15 CSV rows and recomputed all 35 within-input summaries and all available between-input mean/variance entries; matched saved JSON. Run has only one independent input per condition, so between-input variance is null in actual run; the synthetic two-input variance test covers 4.5.

This completes the named continuation items. The full planned adversarial matrix (every deadline/base/event/context/clock mutation and all boundary cases) remains incompletely tested, so independent G3 should assess those directly. The prior 15-row run predated the E5-only reporting change, and does not exercise E5; no further solver run was made.

## 2026-12-07 final continuation

Parameterized five mutation tests now verify deadline, full baseline, event, context, and clock alter frozen identity and cause cross-repeat audit rejection. A baseline's solve_seconds is excluded from frozen identity, as required; a regression test verifies this. Additional tests cover sample variance with n=0/1/2/3, zero variance, time-unit squared scaling, invalid/timeout elapsed, out-of-range repeat, same-seed distinct loads, zero E5 pairing, and two independent paired inputs. Final targeted pytest 23 passed; selected Ruff and production mypy passed.

Fresh 15-attempt run after hash change: `artifacts/runs/experiment/p8_repeat_validation/20261207-015816_3c04da0_smoke`; E1 CP-SAT 3 valid / EDD 3 no_plan; E2 B2 and M each 3 valid / B3 3 no_plan. Independent CSV recalculation verified 35 within-input entries and all available between-input entries. The run exercises E1/E2 only, and the sample is not a research conclusion. Input mutation test recalculates the frozen hash before passing result rows to the audit; saved CSV audit checks recorded hashes, it does not reconstruct full case contents from result CSV alone. G3 must independently assess G1 compliance and evidence.

## G3 coverage rework

Replaced the scalar input-method group count with `repeat_coverage.by_method`: `row_complete_inputs` counts input identities with all expected distinct repeat rows, and `valid_complete_inputs` counts those where every repeat produced an independently valid non-stub plan. Independent input count remains separate. Added one-input two-method all-failure regression; 24 targeted tests passed. Ruff and mypy for modified report files passed.

Fresh 15-attempt run `artifacts/runs/experiment/p8_repeat_validation/20261207-020605_3c04da0_smoke`: independent CSV cross-check confirms each method has one row-complete input; E1 CP-SAT and E2 B2/M have one valid-complete input, E1 EDD and E2 B3 have zero. Requested independent G3 re-review; prior review is not an acceptance of this revision.
