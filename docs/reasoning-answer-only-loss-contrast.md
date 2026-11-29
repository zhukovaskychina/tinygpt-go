# Answer-only loss contrast for the 乙球 / 丁球 failure

**Status: completed as one fixed A/B diagnostic; reasoning capability remains unresolved.**

## Why this test was run

The original public score near 33% was caused directly by class collapse: the old size model answered nearly every balanced three-class item with “是”, and the information model nearly every item with “否”. That describes the observed failure, not its internal cause. This contrast tests one specific candidate: whether direct loss on answer formatting competes with learning the answer value.

The frozen regression case is `sf-size-64abad42fb0846e5d2a218e6`:

- Input: `请根据已知信息回答。乙球比丁球大。乙球比丁球大吗？`
- Gold: `是`
- Selected checkpoint output: `答案：无法确定。`
- Stop: normal; unknown input characters: 0; output format: valid.

The original checkpoint is `out/reasoning-expansion/semantic-contrast-v1/size/size-direct-s42/step000500.json`, SHA256 `15ac0f199bd142dea5bc8133307482446f6837a72a532ddf2f7f7bb6d560f4eb`. The frozen single-fact training file is 1,600 rows, SHA256 `a1ff95e6889d8467be6ad99144edde7bd3cd42959338672d33c833d75b221bf6`. The persona is the project's Shanghai third-grade rabbit, SHA256 `8dae5731fdfb71e57ea32a5ef701246f368c3659c3a8d72059a247d678f20888`. The original evaluator binary is SHA256 `c7a13719102ad0cfffd3ee281bbe47bb78b23b5c69d0543cc16050d6fd578cd5`.

The same binary, checkpoint, exact saved case, training file, persona, direct format, greedy decoding and 16-token cap reproduced the saved failure. The new binary also reproduced it before either A/B arm ran.

### Training-set exposure audit

The 1,600-row training file has 1,520 `无法确定`, 40 `是` and 40 `否` rows. This raw row count is highly skewed, but it is **not** the optimizer's class sampling ratio: the training loader groups rows by `category`, and `sampleChatTrainingIndex` first chooses a category uniformly, then a row uniformly within it. There are exactly three size categories (`size-label-是`, `size-label-否`, `size-label-无法确定`), so each label receives equal expected sampling probability. Inverse-frequency loss weighting would therefore double-correct this particular setup and was not added.

The unordered entity pair `{乙球, 丁球}` appears in neither direction as a fact pair or a query pair in this training file; the exact anchor occurs zero times. Both entity tokens do appear elsewhere. Thus the anchor is a genuinely unseen pair composition for this course, while its characters are representable. This makes pair-composition generalization a concrete failure mode consistent with the poor new-pair results; it does not by itself prove that withholding this pair caused every error in the broader, original 33% multi-fact evaluation. It also means the correct next remedy, if training continues, must preserve a held-out pair family and improve systematic relation transfer, rather than add the anchor itself to training.

## What changed between the two arms

Both arms started from the same `single-fact-refinement` checkpoint (SHA256 `c65474ca6d0e8622b267286e6d560a2dcd83bdd49b18738140214e3b74e87198`), with fresh Adam and the same current Go binary, tokenizer, architecture, data/order, seed 42, learning rate 0.0003, batch 8, four workers and 500 updates. Both used the original direct answer sequence, including `答案：`, the answer, punctuation, newline and EOS. No 乙/丁 example was added to training.

The control used the baseline `decision_loss_share=0.5` objective. That objective gives the first class character (`是`, `否` or `无`) 50% of each example's normalized loss. The other 50% is shared among all remaining supervised output positions. For `无法确定`, `无` is the decision token; `确` and `定` keep their original per-token weights. Output markers, punctuation, newline and EOS also receive loss.

The treatment kept those same weights and used the original full-target weight sum as the denominator. It set direct loss active only on the complete answer value: all characters in `是`, `否` or `无法确定`. It set direct loss to zero on `答案：`, punctuation, newline and EOS. The answer-position gradient coefficients therefore stayed exactly the same as in the control, and the Transformer still computed the whole prompt and backpropagated through its context. It did not detach context states or freeze parameters. The answer-only objective cannot save or resume Adam state; the CLI rejects those combinations. Default training behavior is unchanged.

Focused Go checks verified that all four characters of `无法确定` are selected, answer-position gradients match the baseline exactly, non-answer output positions have zero direct gradient, prompt token embeddings still receive gradient, and the new objective rejects Adam save/resume. `go test -run 'TestAnswerOnly|TestDecisionLoss' .` passed. A full `go test ./...` run was started but stopped because the repository-wide suite was taking substantially longer than these targeted checks; it did not produce a full-suite result.

## Frozen evaluation results

The control replay checkpoint matches the original selected checkpoint **byte-for-byte**: SHA256 `15ac0f199bd142dea5bc8133307482446f6837a72a532ddf2f7f7bb6d560f4eb`. Its outputs and scores on every frozen set also match the selected reference. This confirms that the control reproduces the original training path.

| Frozen evaluation set | Selected / replay control | Answer-only treatment |
|---|---:|---:|
| Exact original 乙球/丁球 failure | 0/1; valid format 1/1; normal stop 1/1 | 0/1; valid format 1/1; normal stop 1/1 |
| Same 乙/丁 pair, four fact/query directions | 3/4; valid format 4/4; complete 4-case family 0/1 | 2/4; valid format 3/4; complete family 0/1 |
| Eight held-out name pairs, four directions each | 13/32; complete pair families 2/8; valid format and stop 32/32 | 12/32; complete pair families 1/8; valid format 27/32; normal stop 32/32 |
| Two existing size “unknown” regressions | 2/2 | 2/2 |
| Six existing information regressions | 2/6; valid format 5/6; normal stop 6/6 | 0/6; valid format 3/6; normal stop 6/6 |

The full per-case generated text, expected label, strict parse, stop status and input hashes are in `out/reasoning-expansion/answer-only-values-ab-v2/`. The eight new-name families were frozen before training. Their 16 complete entity strings do not appear in this fine-tuning file; their component characters are known, and they are not claimed globally unseen to every historical checkpoint.

## Conclusion and remaining uncertainty

### Answer-decision logit probe (diagnostic only)

After the A/B scores were frozen, a teacher-forced probe used the exact frozen persona and questions, forcing the canonical `答案：` prefix and then comparing only the initial class-token logits for `是` / `否` / `无` (the start of `无法确定`). This probe is not free-generation accuracy and does not change the A/B result.

- Across the 36 cases (the four 乙/丁 directions and 32 held-out-name directions), the original checkpoint chose the gold initial class token by logit argmax on 16/36; the answer-only checkpoint did so on 15/36.
- On the exact anchor, both checkpoints still ranked `无法确定` highest. The original checkpoint's logits were `是=2.223`, `否=5.441`, `无法确定=12.709`; its gold-vs-best-other margin was `-10.486`. The treatment's were `是=2.497`, `否=5.903`, `无法确定=13.319`; margin `-10.821`.
- The decoded prompt exactly contains the expected persona and question. The anchor's fact spans tokens `[51,58)`, its query spans `[41,66)`, and the forced `答案：` prefix ends at token 72; the next answer-value logits are read at position 71. The earlier generation record also has zero unknown input characters.
- For all 72 checkpoint/case probe rows, the full-forward versus KV-cached final-logit maximum absolute difference was exactly `0`.

This narrows the observed failure: on the anchor, even after the answer prefix is supplied, the learned next-token distribution strongly selects the wrong semantic class. The available evidence does not identify why that class representation is wrong (for example, relation binding versus the training target distribution), so it is not a unique internal-mechanism diagnosis. Exact prompt decoding and cached/full parity make tokenizer loss and this KV path unlikely causes for these cases.

The raw probe is `out/reasoning-expansion/answer-only-values-ab-v2/answer-decision-probe.json`; it records per-case prompt token IDs, spans, all three logits and parity values. It was generated only after the A/B checkpoint and evaluation sets had been fixed.

This single-variable result does **not** support the hypothesis that full-template direct loss is the main reason this model answers “无法确定” for the clear `乙球比丁球大` fact. Removing direct template loss while preserving the exact answer-token gradient scale did not fix the original answer, did not improve new-name direction generalization, and reduced strict output-format validity. It also regressed the small information subset. The treatment's answer-only scalar loss is not comparable to the control's scalar loss because the numerator intentionally omits non-answer tokens while retaining the original denominator.

The experiment shows a practical tradeoff: the model still needs to emit a usable answer field, so completely removing direct supervision on the format damages free generation. It does not prove that formatting loss never interacts with reasoning under other checkpoints or budgets. More importantly, the 乙/丁 result and only 1/8 new pair families fully correct show that the model still does not reliably bind a fact to the requested direction. The mechanism—entity/relation binding, the decision representation, or another part of the learned mapping—has not been uniquely located.

### Post-hoc training-set free-generation check

To distinguish failure to fit the supervised examples from transfer failure, the frozen control and treatment checkpoints were run with the same greedy direct evaluator on all 1,600 rows of the exact training file. This is an in-sample diagnostic, not a generalization score. The input, persona, evaluator binary, checkpoint and raw output hashes are recorded in [`train-fit-eval-v1/summary.json`](../out/reasoning-expansion/answer-only-values-ab-v2/train-fit-eval-v1/summary.json); raw per-row generations are preserved beside it.

| Arm | Total | “是” (40) | “否” (40) | “无法确定” (1,520) | Valid format | Normal stop |
|---|---:|---:|---:|---:|---:|---:|
| Matched control | 1,368/1,600 | 40/40 | 40/40 | 1,288/1,520 | 1,600/1,600 | 1,600/1,600 |
| Answer-only mask | 1,295/1,600 | 36/40 | 39/40 | 1,220/1,520 | 1,565/1,600 | 1,600/1,600 |

The training file itself is highly skewed by row count: 1,520 unknown-answer rows and only 40 each for “是” and “否”. The training sampler balances its three metadata categories, so the raw count must not be mistaken for the optimizer's category sampling probability. Still, the control's 40/40 known-label training fit does not transfer to the frozen unseen entity-pair anchor, where it answers “无法确定”; the answer-only arm is worse on the same training examples and on the new-name families. This is evidence for a gap between fitting the seen task instances and applying the relation to a held-out entity-pair composition, but it does not isolate pair novelty from every other train/evaluation distribution difference or identify the internal mechanism. It also does not justify treating the skewed 1,600-row overall score as a balanced task score.

### Familiar-entity / unseen-repair-pair diagnostic

The training file contains eight familiar entity strings and 20 of their 28 possible unordered pairs. Eight pairs occur neither as a fact pair nor as a query pair; the public 乙球/丁球 pair is one of these. I froze the other seven pairs as a diagnostic set, with four fact/query directions per pair, and ran all 28 questions through three checkpoints. The cases are new to this specific repair file, but this is **not** a global blind set: the checkpoints have earlier training history, so some of these pairs may have been seen before. The data generator, audit conditions and case hashes are in [`answer-only-seen-pair-v1`](../data/reasoning-diagnostics/answer-only-seen-pair-v1/).

| Checkpoint | Familiar names, pairs absent from repair file | Fully correct 4-direction pairs | New entity strings (8 pairs / 32 questions) | Fully correct pairs there |
|---|---:|---:|---:|---:|
| A/B starting checkpoint, before the 500-step repair run | 27/28 | 6/7 | 17/32 | 3/8 |
| Matched control / selected reference | 26/28 | 5/7 | 13/32 | 2/8 |
| Answer-only loss mask | 25/28 | 5/7 | 12/32 | 1/8 |

All 28 familiar-name cases stopped normally; format validity was 28/28, 28/28 and 27/28 respectively. In the new-name cohort, format validity was 31/32, 32/32 and 27/32; all three checkpoints stopped normally. The answer-only treatment produced no wrong-to-right changes on the seven familiar-name groups and one right-to-wrong change. The exact 乙/丁 anchor remained wrong.

This contrast is consistent with a stronger difficulty on unfamiliar entity strings than on pairings absent from the *repair* file, but it cannot prove lexical novelty is the cause: the current model's earlier training may have exposed it to the seven pairs, and the new-name cohort also changes the entity strings' character combinations and lengths. It narrows what a future controlled split must track: entity-string exposure and unordered-pair exposure need separate provenance across the full checkpoint lineage. It does not change the negative conclusion about answer-only loss or establish transferable reasoning.

No treatment checkpoint was installed into CLI/Web or production. The existing production `out/reasoning-4k.json` remains unchanged (SHA256 `3f1f869504750bdf11b2601f4049ca21ae21dffbc2ac847b6367670715c157dc`).

Reproduction and source artifacts:

- Diagnostic data and hashes: `data/reasoning-diagnostics/answer-only-values-v2/manifest.json` and `audit.json`.
- Training/evaluation contract: `out/reasoning-expansion/answer-only-values-ab-v2/contract.json`.
- Training entrypoint: `scripts/train-answer-only-values-contrast.ps1`.
- Mask implementation and focused tests: `decision_loss.go`, `gpt.go`, `chat_cli.go`, `batch.go`, and `answer_only_loss_test.go`.
- The prior matched-minimal-flip intervention was closed after its fixed development evaluation when the user redirected priority to this exact counterexample; its holdout was not opened. Its checkpoints/logs remain under `out/reasoning-expansion/v4-matched-minimal-flips-training-v2/` and `...-v3/`.
