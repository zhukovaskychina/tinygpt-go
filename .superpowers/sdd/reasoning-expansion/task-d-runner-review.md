# Task D diagnostic runner — pre-training review

日期：2026-11-27。

## Verdict

- **Specification: PARTIAL pending the two findings below.** Training arguments, exact continuation, raw train/dev evaluation and the dev ranking are aligned with the intended experiment, but the success gate can describe a different checkpoint from the one selected, and initial/failure status reporting is incomplete.
- **Engineering quality: PARTIAL.** One Important selection/stop bookkeeping defect and one Minor status-reporting gap. No model training, evaluation, source edits, data regeneration or broad tests were performed during this review.

Scope: `scripts/train-reasoning-diagnostics.ps1`, the Task D contract supplied by the root, and the narrow CLI/evaluator interfaces it calls. Task B data/metric correctness remains the separate B review's responsibility.

## Findings

### Important — foundation success checks the current model but exports an unqualified selected model

Location: `scripts/train-reasoning-diagnostics.ps1:106–115`. Confidence: high; independently reproduced in an in-memory PowerShell scenario using the script's actual Score and CountProperty functions.

Ranking correctly keeps the checkpoint with greatest dev correct count, then greatest minimum class recall, then the earliest update. However, foundation_gate at line 110 checks the current snapshot, while summary.selected at line 114 points to best.

Concrete balanced-96 example:

| Checkpoint | Train | Dev correct | Per-class dev correct | Minimum recall |
|---|---:|---:|---|---:|
| Earlier selected model | 96/96 | 94/96 | 30/32, 32/32, 32/32 | 93.75% |
| Current step 1000 model | 96/96 | 93/96 | 31/32, 31/32, 31/32 | 96.875% |

The current model triggers foundation_gate, but loses the primary dev ranking. The script therefore stops as a foundation success and exports the earlier model, which fails the required per-class 95% gate. This can turn an honest dev-only ranking into a misleading success/selected-model handoff.

Smallest remedy preserving the agreed ranking: evaluate the foundation success condition against the selected best model's saved train/dev metrics, after the minimum completed-update budget is reached. Alternatively report current_gate and selected_gate separately and avoid describing an unqualified selected model as having passed. Do not silently change the ranking to use training scores or inspect the sealed set.

Regression: keep the two snapshots above and verify that the earlier checkpoint remains selected according to the agreed ranking while foundation_gate is not reported for that unqualified selection.

### Minor — no initial running summary or explicit failure summary

Location: `scripts/train-reasoning-diagnostics.ps1:74–85,113–123`. Confidence: high from source inspection.

The runner creates configuration.json before training, but creates summary.json only after a complete chunk plus both evaluations. During the entire first chunk there is no JSON status=running summary. If training, either evaluation or report parsing throws, finally only restores the working directory; no failed status is recorded. After later failures, a prior running summary can remain indefinitely without identifying the failure.

Remedy: publish an initial running summary before the first subprocess, and in catch publish failed status/error while preserving completed steps, selected checkpoint and existing snapshots, then rethrow. Reserve completed for an actually satisfied stopping condition or exhausted budget. This does not require any training algorithm change.

## Reviewed behaviors without findings

- Defaults are 3000 updates maximum, 500-update chunks, 3 layers, dimension64, context4096 through train-chat, batch8/workers4, LR0.001 and unit answer weight. CLI options expose bounded alternate budgets/intervals and record them; they should remain identical across a paired comparison unless explicitly declared as an experiment.
- The first chunk is a documented weights-only warm start. Subsequent chunks pass the immediately previous exact companion through -resume-state, retain seed/data/persona/optimizer options, and request additional updates. Every chunk saves a new model/state pair with hashes; global chunk step agrees with the resumed CLI convention.
- Seeds are explicitly described as sampler seeds sharing the same warm-start weights; the runner does not claim independently randomized model initializations for 42/43.
- It evaluates only the task's train/dev files and never selects a sealed path. Evaluation supplies no reference-answer continuation prefix. The current evaluator routes through replyRawStatus; answer-format selects strict direct/proof parsing. Direct/proof input equivalence and 96 balanced rows are dependencies on the separately validated v2 data, not re-proved by this runner.
- Score sums the reported correct/total counts and computes each class recall from the complete gold confusion row, including errors/invalid predictions in the denominator. Absent classes receive zero recall, avoiding an accidental vacuous pass.
- Selection is dev-only: correct count, minimum-class recall tie-break, then earlier checkpoint because an exact tie does not replace best. Plateau counts consecutive non-improvements under that same ranking. The latest training-fit score does not affect ranking.
- Existing trial directories are rejected before normal experiment output, and all paths are resolved against the project directory. Input/model/persona/manifest/executable hashes and hyperparameters are recorded. No old serving checkpoint is overwritten by the runner's output paths.
- Script source has a UTF-8 BOM for Windows PowerShell. LR formatting uses invariant culture, and native nonzero exit status aborts the workflow. The finally block restores the original directory.

## Read-only verification

PowerShell Parser.ParseFile returned zero parser errors. UTF-8 BOM bytes were verified. Only the Score and CountProperty function AST extents were evaluated in memory, then synthetic JSON reports were supplied; the script body and executable were never launched.

Observed scenario output:

```json
{
  "ParserErrors": 0,
  "OldCorrect": 94,
  "OldMinRecall": 0.9375,
  "CurrentCorrect": 93,
  "CurrentMinRecall": 0.96875,
  "ReplacesSelected": false,
  "StopsAsFoundation": true,
  "SelectedPassesDevGate": false
}
```

Task B source/data, source archives, serving weights and the sealed set were not changed or evaluated. This pre-training review does not approve freezing v2 until its separate B review passes.
