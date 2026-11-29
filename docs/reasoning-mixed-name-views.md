# Mixed original/renamed training view: one fixed contrast

**Status: one treatment completed; it did not improve reasoning transfer.**

## Hypothesis

The prior all-renamed 500-step treatment improved a new-name holdout slightly, but lost accuracy on the source-name training view and regressed the 乙/丁 directions and size-unknown regression. This experiment tests the specific explanation that replacing every original name caused forgetting: keep exactly half of each class's rows in their original name view and consistently rename the other half.

The same source rows, labels, categories and row count remain. Within each category, exactly half the examples are identity views and half are renamed views (20/20 in each known class; 760/760 in the unknown class). Each renamed row uses one bijection over all eight source names. The held-out aliases are disjoint from both the training alias pool and names used in the prior diagnostic packages. No row is duplicated and no labels are changed.

An independent pretraining audit passed: 1,600 train rows; exactly balanced identity/renamed views within each of three answer categories; eight disjoint held-out groups with six cases each and exactly 16 examples of each answer; 24 held-out names absent from training; all characters in the pinned 649-character tokenizer. The `{乙球, 丁球}` fact/query pair remains absent from the training data.

## Fixed comparison

The control is the replay checkpoint whose SHA matches the selected baseline exactly. The treatment starts from the same 3-layer/64-dimensional/4-head, 4096-context checkpoint and uses fresh Adam. Both use the same 649-token vocabulary, data row count/category sizes, uniform-category-then-row sampling rule, seed 42, LR `0.0003`, batch 8, four workers, 500 updates, full direct target and `decision_loss_share=0.5`, persona, greedy free generation, 16-token cap and strict parser. The single change is the assignment of original versus bijectively renamed surface form within the same training rows.

Treatment checkpoint: `out/reasoning-expansion/mixed-name-views-v1/mixed-views-step500.json`, SHA256 `b7ee8d6ec586a00c7f96295e2c407b26f2a7835fff88cbdee190bc712e04cc5e`.

## Results

| Set | Control | 50/50 mixed-view treatment |
|---|---:|---:|
| New names, 8 × 6 cases | 32/48; valid 47/48; normal stop 48/48; full groups 0/8 | 29/48; valid 46/48; normal stop 48/48; full groups 1/8 |
| New-name “是” | 13/16 | 13/16 |
| New-name “否” | 10/16 | 9/16 |
| New-name “无法确定” | 9/16 | 7/16 |
| 乙/丁 four directions | 3/4 | 1/4 |
| Exact anchor | wrong: `答案：无法确定。` | wrong: `答案：无法确定。` |
| Public size unknown regression | 2/2 | 2/2 |
| Public information regression | 2/6; valid 5/6; stop 6/6 | 1/6; valid 4/6; stop 6/6 |

The mixed view retained the old size-unknown pair but lowered new-name accuracy from the same-run control by 3/48, lowered the 乙/丁 matrix by two cases, and lowered information regression by one case. One of the eight new-name groups became perfect, while the other seven did not. This does not support the hypothesis that a 50/50 identity/renamed mixture fixes the forgetting/generalization tradeoff. The unchanged anchor still gets the wrong “无法确定” class.

Paired per-case comparison on the new holdout found 2 cases changing wrong-to-right, 5 changing right-to-wrong, and 41 unchanged (net `-3`), so the treatment's one complete group did not reflect a broad per-case improvement.

Every raw report was independently rescored with a strict `答案：{是|否|无法确定}。` parser and matched the evaluator's `correct` field. The frozen data audit and focused Go checks passed. Production `out/reasoning-4k.json` is unchanged (SHA256 `3f1f869504750bdf11b2601f4049ca21ae21dffbc2ac847b6367670715c157dc`). This treatment was not deployed. No second seed, step extension, or ratio sweep was performed.

## Artifacts

- Frozen data and mapping: `data/reasoning-diagnostics/mixed-name-views-v1/`
- Preparation and independent audit: `scripts/prepare_mixed_name_views.py`, `scripts/audit_mixed_name_views.py`
- One-run training/evaluation entrypoint: `scripts/train_mixed_name_views.ps1`
- Contract, logs, raw outputs, evaluation hashes: `out/reasoning-expansion/mixed-name-views-v1/`
- Prior all-renamed result: `reasoning-entity-permutation-transfer.md`

The simple size/unknown capability and original multi-fact reasoning objective remain incomplete. This one negative follow-up closes the predeclared 50/50-retention hypothesis; it is not a reason to keep trying more name ratios on the same opened test families.
