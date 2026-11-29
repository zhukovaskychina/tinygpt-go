# Task D runner fix — scoped re-review

日期：2026-11-27。

## Revised verdict

- **Specification: PASS for the Task D runner.** The Important selection/gate mismatch and Minor initial/failure-status gap in `task-d-runner-review.md` are resolved.
- **Engineering quality: PASS for this fix and its affected paths.** No new Critical, Important or Minor findings.

This verdict concerns experiment orchestration only. It does not approve an unfinished data freeze, assert a model accuracy result, or authorize opening sealed evaluation data ahead of the agreed selection procedure.

## Original findings closed

1. `Test-FoundationGate` now receives `$best` and `$completed`. It checks the selected checkpoint's saved training accuracy and minimum dev-class recall after the minimum 1000 completed updates. The dev-only ranking remains correct-count first, minimum recall on ties, then earliest update. The old 94/96-versus-93/96 counterexample no longer produces a false foundation success. A selected model with 95/96 training correct also correctly fails the 99% gate.
2. `StoreSummary 'running'` executes before the first training subprocess, with zero completed steps, no selection and no snapshots. The catch path publishes failed status and the exception text, preserves previously completed/evaluated snapshots and selection, and rethrows. The finally block still restores the original directory. A failure after a new training chunk but before both evaluations does not claim that chunk as fully evaluated.

Configuration wording now states that foundation qualification belongs to the selected checkpoint. Model selection, continuation arguments, generation/evaluation inputs, plateau behavior and sealed-set exclusion were not changed by the fix.

## Fresh verification

Executed only the isolated runner regression harness:

```powershell
pwsh -NoProfile -File .superpowers/sdd/reasoning-expansion/task-d-runner-test.ps1
```

Exit 0; all six checks passed:

- minimum completed-update budget and selected train/dev qualification;
- a lower-ranked current model cannot qualify a different selected checkpoint;
- a qualified earlier selected model stops after the minimum completed budget;
- the first chunk sees running/0/0;
- first-chunk failure writes failed status and propagates failure;
- later evaluation failure preserves the prior selection/snapshot and propagates failure.

The harness extracts the gate AST and runs the real script with a temporary stand-in executable that writes synthetic fixture outputs. It does not invoke TinyGPT training or model evaluation, and its temporary files are isolated from the frozen dataset, real checkpoints and live server. The implementer also records the expected RED behavior on the original script and clean parser/BOM checks; these were read as existing evidence.

No production source, training data, source archives, models, server files or sealed evaluation files were changed in this re-review. Only this report was written.
