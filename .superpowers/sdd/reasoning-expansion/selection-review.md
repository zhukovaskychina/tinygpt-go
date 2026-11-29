# Diagnostic selection and sealed-evaluation runner review

日期：2026-11-27。

## Final verdict

- **Specification: PASS for the final reviewed scripts.** Cross-arm ordering, selected-model foundation reporting, pre-test selection and frozen-input checks match `experiments.md`.
- **Engineering quality: PASS for the scoped orchestration.** No remaining Critical, Important or Minor implementation findings. Three validation gaps identified during review were corrected by the root and rechecked below.

Scope: `scripts/select-reasoning-diagnostics.ps1`, `scripts/eval-reasoning-diagnostics.ps1`, the predeclared experiment contract, and the producer runner's configuration/summary field definitions. Existing training and its monitor were not interrupted. No real selection, training, model execution, sealed-case evaluation or sealed prediction reading occurred in this review.

## Feedback resolved during review

1. **Persona binding:** candidate now retains the actual persona path and the training configuration's persona SHA. Evaluation checks it before creating the result directory, uses that path in the command, and rechecks its SHA around every job.
2. **Predeclared-arm identity/settings:** selection now validates each directory's task/format/seed tuple, direct/proof budget, 500-update interval, minimum budget and all common numeric settings. It enforces the exact predeclared v2 manifest and warm-start hashes, shared executable/persona metadata, current train/dev bytes against the manifest, and selected/completed step bounds. Mislabeled or differently configured runs are rejected before selection.json is written.
3. **Per-job freeze checks:** AssertFrozenJob checks selection, manifest, executable, training-baseline file, cases, model and persona immediately before and after each evaluation. Changes are recorded as failed and rethrown, rather than leaving a completed report with a stale binary/input identity.

## Selection and field mapping

The six required arms are the exact three size and three information runs in `experiments.md`. All must have completed summaries with a selected checkpoint; running/failed/missing arms are rejected. The manifest pin and warm-start pin in production source match the values declared before training.

Cross-arm ranking is correctly ordered as:

1. greater selected dev correct count;
2. greater selected minimum class recall;
3. fewer selected checkpoint updates;
4. direct format;
5. lower sampler seed.

The foundation flag uses that actual winner's train accuracy and dev minimum recall, with at least 1000 completed arm updates. It does not substitute another better-balanced but lower-ranked checkpoint, and it does not change ranking to claim success. A selected model with 95/96 training correct fails the 99% gate.

Field accesses match the producer: configuration.task/answer_format/seed/data/dev and their hashes; summary.completed_steps/seconds/stop_reason; selected.step/model/state/train/dev and model/state hashes. Model and companion files are independently hashed before selection is published. Existing selection.json is rejected and preserved.

Selection reads train/dev inputs, the manifest and model/state artifacts; it does not inspect sealed predictions. Its report records that selection precedes sealed evaluation. The evaluation runner requires selection.json, verifies both selected tasks and the immutable inputs, then retains selection-before-test.json and its hash before launching its jobs. A false foundation flag remains an honest outcome; final sealed reporting is permitted only as the declared end of selection/tuning, not as a new tuning loop.

## Evaluation behavior

- Eight jobs cover both selected tasks and base/reordered/no-noise/renamed variants. Filenames are derived from each selected format and resolved through the frozen manifest. It does not silently switch formats, models, cases or executable.
- The CLI receives the full case file and no limit/per-group filter, so all cases are requested. Each raw JSON report and log is retained, its result count must match the manifest, and the report hash is recorded. Actual per-case generation/strict scoring remains the separately reviewed Go evaluator's responsibility.
- Preflight errors occur before result-directory creation. A successful preflight creates a new sealed directory, writes running state before the first subprocess, and preserves the selected artifact. Job failure or changed inputs sets failed/error, retains completed-job records, and rethrows. Existing sealed directories are never overwritten by a new run.
- Per-job command arguments and output caps remain direct32/proof64. Completion does not imply that the model passed either foundation gate or deeper accuracy targets.

## Isolated verification

Independent fixtures ran only in a dedicated temporary project at:

`C:/Users/zx187/AppData/Local/Temp/tinygpt-selection-review-1795793444910`

Copies of the scripts computed project-relative paths under that temporary project. The selector copy substituted **only its two immutable hash constants** with the synthetic manifest/initial-fixture hashes so real frozen source data did not need to be accessed. Production constants were independently compared to `experiments.md`; no production script was changed. The evaluator copy was unmodified. Its executable was a temporary stand-in writing synthetic reports, never a model program.

The final fixture command exited 0:

```powershell
pwsh -NoProfile -File 'C:/Users/zx187/AppData/Local/Temp/tinygpt-selection-review-1795793444910/fixture.ps1'
```

Verified PASS:

- fewer-updates/direct/seed tie-breaking and correct nested field extraction;
- selected training-fit gate, including an unqualified winning model;
- existing selection preservation;
- wrong tuple, wrong proof budget, running arm, corrupt model and corrupt state rejected before selection output;
- changed persona rejected before evaluation output;
- evaluator failure recorded as failed and rethrown;
- a training-baseline file changed during a synthetic job rejected after that job, with failed status and no completed-job credit;
- all eight synthetic jobs completed and were recorded;
- existing synthetic evaluation results preserved on a second invocation.

Two additional in-memory fixture invocations passed the remaining priority comparisons: correct count outranks better recall/fewer updates, and minimum recall outranks format/seed on equal correct count. No broad tests or live model commands were run.

Temporary fixtures were retained rather than recursively deleted. An earlier combined fixture command was rejected before execution; the safer standalone temporary harness above completed successfully. Repository writes by this review were limited to this report.

## Limits

The pre-test/no-further-tuning fields are procedural audit records, not proof that no external human or program ever inspected a test. The agreed single-owner frozen-artifact workflow still applies. Hashes detect changed files around each job; they are not a filesystem transaction or cryptographic signature. These limits do not change the PASS for the reviewed experiment procedure.
