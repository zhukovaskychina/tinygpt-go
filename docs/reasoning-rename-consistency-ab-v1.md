# Entity-renaming consistency loss: fixed A/B

**Status: implemented, tested and evaluated as one fixed A/B; the improvement hypothesis was not supported at the frozen setting.** The purpose was a single controlled test of whether explicitly aligning answer distributions across isomorphic entity renamings improves new-name relation transfer. It does not establish general reasoning by itself.

## Historical equivalence audit

I inspected the existing training objectives and their frozen contracts before adding this experiment. There is no earlier A/B that explicitly regularizes the answer distribution of two same-structure, same-label examples with different entity names.

| Existing work | What it actually does | Equivalent? | Evidence |
|---|---|---:|---|
| Entity-permutation transfer | Adds renamed supervised rows and trains each row with ordinary token CE | No | `scripts/prepare_entity_permutation_transfer.py`; `docs/reasoning-entity-permutation-transfer.md`; no cross-row distribution term |
| Mixed-name views | Places renamed CE rows in the same training file; objective stays CE | No | `docs/reasoning-mixed-name-views.md`; `chat_cli.go` default path and `batch.go:gradients` |
| Counterfactual pair sampler | Samples identical-query examples whose correct answers differ; sampling alone adds no loss | No | `chat_cli.go:buildChatCounterfactualPairs` / sampler and `batch.go:counterfactualPairBackward` |
| Counterfactual ranking loss | Explicitly ranks two different correct labels for changed facts/questions | No | `counterfactual_loss.go`; targets a different relation and opposite-label objective |
| Counterfactual triplets / group sampler | Controls batch composition/exposure; does not compare model probability distributions | No | `chat_cli.go` samplers and `training_state.go` |
| Answer-only value mask | Removes direct CE from formatting positions, preserving answer-value CE | No | `decision_loss.go`; `docs/reasoning-answer-only-loss-contrast.md` |
| Same-pair direction and minimal-fact-flip tests | Measures generated answer changes/consistency after inference | No | Frozen evaluation artifacts under `data/reasoning-diagnostics/answer-only-values-v2/`; evaluation is not a training regularizer |
| Current experiment | Same-label, structurally isomorphic pairs with disjoint full entity strings; symmetric KL at the answer decision distribution | Yes; new | `rename_consistency.go`, `batch.go:renameConsistencyPairBackward` |

This is not described as an exact R-Drop replication: the paired views are distinct entity-renamed examples, and the objective compares those views rather than two dropout passes of one input.

## Frozen data and evaluation

- Starting weights: `out/reasoning-expansion/single-fact-refinement-v1/size-views/size-direct-s42/step000500.json`, SHA256 `c65474ca6d0e8622b267286e6d560a2dcd83bdd49b18738140214e3b74e87198`.
- Same size training file in both arms: `data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl`, 1,600 rows, SHA256 `a1ff95e6889d8467be6ad99144edde7bd3cd42959338672d33c833d75b221bf6`.
- Same persona in both arms: `data/reasoning-single-fact-semantic/v2/persona.json`, SHA256 `8dae5731fdfb71e57ea32a5ef701246f368c3659c3a8d72059a247d678f20888`.
- Both arms use the existing 3-layer / 64-dimensional / 4-head model, its embedded tokenizer, maximum 4,096 context, seed 42, fresh Adam, LR 0.0003, batch 8, four workers, exactly 500 updates, and no intermediate checkpoint selection. Both use the same deterministic isomorphic pair sampler and pair-index hash. The only intended between-arm change is `lambda=0` versus `lambda=0.1`.
- The sampler selects a category uniformly, then an isomorphic pair uniformly within that category. This means the control and treatment have identical exposure and label-balanced paired examples; the claim is a matched pair-sampler control, not a replay of the older non-paired minibatch sequence. The same target text and default full-target CE are used on every example in both arms.
- The pair index greedily forms deterministic one-to-one pairs within canonical structure and answer, requiring the two pairs' complete entity sets to be disjoint. For the frozen file the expected index has 774 pairs: 20 `是`, 20 `否`, 734 `无法确定`.
- The new-name evaluation was prepared before training by `scripts/prepare_rename_consistency_ab_v1.py`. It contains 8 unordered entity pairs, four fact/query directions per pair (32 outputs total), and no cross-split reuse. The 16 full strings are absent from all 275 JSONL files currently under `data/reasoning*/` and each character is directly present in the starting checkpoint vocabulary. This is a local-data-history audit; it does not prove absence from undocumented/external pretraining or every historical non-JSONL source.
- The exact public 乙球/丁球 anchor and four-direction family are regression cases, never training pairs. Six existing information cases are a previously exposed regression set, not a new blind set.
- All evaluations use complete free generation, direct format, deterministic greedy decoding, the full vocabulary, 16 generated-token limit, normal-stop requirement, and strict parser. No constrained answer alphabet, forced prefix, solver or answer rewrite is used.

## Objective and normalization

For each matched pair, each example keeps its ordinary full-target token cross-entropy `CE(x,y)` with the existing default token weighting and normalizer. The control objective after averaging the batch is:

```text
L_control = mean_examples CE(x, y)
```

At the position immediately preceding the first answer-value token after the generated prefix `答案：`, let `p` and `q` be full-vocabulary next-token softmax distributions for the two renamed inputs. The treatment adds the symmetric Jeffreys divergence:

```text
J(p,q) = 0.5 * KL(p || q) + 0.5 * KL(q || p)
        = 0.5 * sum_i (p_i - q_i) * (log(p_i) - log(q_i))
L_treatment = mean_examples CE(x,y) + 0.1 * mean_pairs J(p,q)
```

There is no stop-gradient: both distributions and both input contexts receive gradients. Two labels must match before a pair is accepted; ordinary CE remains active on both rows, so a constant distribution cannot minimize the complete objective. The batch implementation sums the two CE terms and adds `2*lambda*J`, then divides by the number of examples; this yields the formula above. At `lambda=0`, a unit test asserts exact loss and gradient equality with ordinary mean CE.

The fixed `lambda=0.1` is a single predeclared diagnostic strength, not a tuned optimum. No lambda sweep, extra data, changed target, answer mask, direction regularizer, architecture change or learning-rate change is included. Scalar CE monitors are labeled separately from the treatment's total optimization objective.

## Pre-training validation

Before either arm runs, tests must establish: symmetric KL is swap-invariant and zero for equal distributions; analytical gradients match central finite differences; the data builder rejects non-isomorphic, overlapping-name, wrong-target, extra-turn and duplicate-ID rows; lambda zero matches ordinary CE exactly; positive lambda changes gradients through both model views; and invalid CLI/objective/Adam-state combinations fail closed.

After training, compare the two arms at the same endpoints on (1) the exact public anchor, (2) all four 乙/丁 fact/query directions, (3) all 32 frozen new-name cases with 8/8 complete family scores, and (4) all six frozen information regressions. Report each raw generated string, expected answer, parsed answer, error, stop reason, unknown-character count, per-label score, and complete direction-family score. The evaluator and data-audit results are part of the report; code/test success is not reasoning success.

## Interpretation boundary

An improvement supports only the narrow hypothesis that this explicit same-label renamed-view distribution penalty helps transfer on the frozen entity pairs under this budget. No gain or a regression is evidence against usefulness at this fixed setting, not a reason to start an unbounded sweep. Because the control and treatment start from the same checkpoint and share sample sequence, data, CE, optimizer initialization rule and all stated hyperparameters, the difference is attributable to adding this loss within this paired-sampling setup, subject to numerical/training nondeterminism. Results must distinguish this checkpoint's outcomes from the older `15ac0f...` checkpoint that produced the original anchor error.

## Actual training and evaluation results

The source contract, logs, checkpoints and evaluator outputs are preserved under `out/reasoning-expansion/rename-consistency-ab-v1/`.

| Item | Actual result |
|---|---|
| Matched A/B | Both arms completed 500 updates; both began at the same checkpoint and fresh-Adam rule |
| Pair index | 774 pairs, category counts `是=20`, `否=20`, `无法确定=734`, SHA256 `be66b4d41a7ee90118fda04506a698948c2bc552896c5db68e772aa05f6195ad` |
| Sample sequence | Exact same SHA256 in both arms: `ad8e962d41a471a4db29a48d898ae151d0caf1f03001e24833243501bfeb656b` |
| Starting checkpoint | `c65474ca...e87198` |
| Control checkpoint | `3e66088f2672da5831b35bcaea8681b4ca0413c16977f186d588f5838a5a8a71` |
| Treatment checkpoint | `e4c43e1eeb1f3f3ec9abed266ef05bc84534ffde90a071e2c1abd3e48accb9b8` |
| Supervised CE monitor | Same initial value `0.242231`; final control `0.059280`, treatment `0.052632`. These are CE-only diagnostics, not comparable total objectives and not generation success. |

Strict complete generation used the same 42 frozen questions on the starting checkpoint and both 500-step outputs:

| Checkpoint | Public 乙/丁 directions | New names, 32 directions | Fully correct new-name pairs | New-name 是 | New-name 否 | Information regression | Valid direct format | Normal stop |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Starting checkpoint | 2/4 | 18/32 | 2/8 | 10/16 | 8/16 | 2/6 | 41/42 | 42/42 |
| Matched control, λ=0 | 3/4 | 19/32 | 3/8 | 11/16 | 8/16 | 2/6 | 41/42 | 42/42 |
| Consistency treatment, λ=0.1 | 3/4 | 17/32 | 1/8 | 12/16 | 5/16 | 2/6 | 41/42 | 42/42 |

The treatment left the public 乙/丁 four-direction score tied with the control at 3/4; the exact original anchor still generated `答案：无法确定。` instead of `答案：是。` in both arms. On the fresh 32-question set, treatment lost two correct answers net versus control and fell from 3/8 to 1/8 fully correct direction families. Its extra correct `是` outputs came with more errors on `否`; this is consistent with the distribution penalty shifting class behavior, not reliable relation transfer. Both arms remained tied at 2/6 on the small information regression, with case-level answer changes in both directions. The one invalid direct-format output occurred in this same exposed information regression for all three checkpoints; every case stopped normally, and no input character used byte fallback.

For illustration, on `甲雨比乙雪大。乙雪比甲雨大吗？` (gold `否`), control generated `答案：否。` and treatment generated `答案：无法确定。`. On the anchor `乙球比丁球大。乙球比丁球大吗？` (gold `是`), both generated `答案：无法确定。`. Full text for every question, all three outputs, parsed labels, stop reason, token count, format and correctness is in `eval/comparison.md` and `eval/comparison.json`; the unchanged raw evaluator reports are `eval/start.json`, `eval/control.json`, `eval/treatment.json`.

### Verification result

- Focused numerical/loss/sampler tests passed: `go test -count=1 -run 'TestBuildRenameConsistency|TestTrainChatRenameConsistency|TestSymmetricRenameConsistencyKL|TestRenameConsistencyPairKeepsBaseCE' .`.
- `go vet ./...` passed.
- The new isolated application binary built successfully as `out/tinygpt-renameconsistency.exe`; the existing `out/tinygpt.exe` and running local server were not replaced or stopped.
- The repository-wide `go test -count=1 ./...` was **not completed successfully**. The initial run in the source workspace failed because old root integration probes intentionally refused to replace existing fixed reports, then hit Go's default 10-minute timeout in `TestV4RationalePrefixProbe`; source reports were preserved. I retried in a separate full workspace copy that excluded the named probe output files at copy time and set a 30-minute test timeout. It progressed past those report collisions, all command subpackages passed, but the root package then hit the 30-minute timeout in `TestV4SupportOnlyPrefixProbe`. The suite contains expensive historical model-generation probes and did not finish within the limit. No claim that the full repository suite passed is made. The new-feature tests passed independently, as did `go vet ./...`.

### Conclusion

This fixed A/B does **not** support adding λ=0.1 same-label entity-renaming KL as a repair for the current size reasoning failure. The exact 乙/丁 anchor remained wrong, new-name overall accuracy and complete-pair consistency were worse than the matched CE control, and the `否` class regressed. The consistency term did change some outputs, but not in a way that reliably follows the fact/query direction. The result argues against adopting this loss at this fixed strength and budget; it does not prove every possible consistency objective is ineffective. No follow-up weight sweep or extra data run was started. The model's reasoning goal remains unresolved.

### 2026-11-29 test-suite follow-up

The initial repository-wide invocation described above did not complete because legacy model probes ran by default. Those long historical probes are now explicit opt-in tests; after adding the bounded answer-marker diagnostic and atomic run-scoped output paths, default `go test -json -count=1 -timeout=30m ./...` completed with exit code 0: 292 test cases passed, 26 opt-in/conditional tests skipped, 0 failed. The root package took 11.19 seconds. `go vet ./...` also exited 0. The skips are not passes and do not change the A/B generation scores above. Per-test events are preserved in [`regular-tests-final-20261129.jsonl`](../out/test-results/regular-tests-final-20261129.jsonl); the test organization is documented in [`regular-and-historical-probes.md`](testing/regular-and-historical-probes.md).
