# Entity permutation transfer: one fixed training intervention

**Status: completed once; small gain on one new-name set, broader reasoning goal still unmet.**

## Why this intervention

The earlier audit found the exact `{乙球, 丁球}` pair absent from the direct single-fact training rows, while both characters were represented. The answer-only loss contrast did not repair that anchor. Historical probes also showed that changing entity names while preserving the facts and answer sharply reduced accuracy. This experiment tests one targeted response: each training row keeps its facts and label but receives a consistent bijective renaming of its eight entities. It does not add the anchor, a held-out entity string, new rows, a new loss, or another task.

The original 1,600-row source file and all labels/categories remain intact. The training view has the same 40 `是`, 40 `否`, and 1,520 `无法确定` rows and the existing category-balanced sampler. A deterministic per-row mapping, seed `20261130`, maps the eight source names to one fixed pool of eight same-length names. Mappings are bijections within each row, so repeated mentions still refer to the same entity. All alias characters are in the checkpoint vocabulary. The 24 held-out names are disjoint from the training alias pool and absent as complete strings from the treatment training file.

The new evaluation was frozen before model evaluation/training: eight disjoint three-name groups, six cases per group, with two `是`, two `否`, and two `无法确定` cases per group. Each group tests the four fact/query direction combinations plus two open-world unknown queries. All 48 cases have valid labels under an independent one-fact relation checker; no solver is used in generation. Existing public 乙/丁, size-unknown, and information regression sets are reported separately and are not called blind tests.

## Fixed comparison

The control is the exact replay checkpoint already verified byte-for-byte against the selected original model. The treatment starts from the same pre-course checkpoint and uses fresh Adam. Both use the same binary, 3-layer/64-dimensional/4-head model, embedded 649-character vocabulary, 4096 context, 1600 row count, category marginals and sorted-category sampler, seed 42, learning rate `0.0003`, batch 8, four workers, 500 updates, full direct target, decision loss share `0.5`, persona, greedy decoding, 16-token cap, and strict parser. Since only the input entity strings differ, this is a training-data surface-form intervention, not a loss or optimizer comparison. The random sampler selects the same source row indices under the same seed and category sizes.

Treatment checkpoint: `out/reasoning-expansion/entity-permutation-transfer-v1/entity-permuted-step500.json`, SHA256 `341860a8e23de29b815a34f12b4bf1d8b492eeba68032e70d4db22da3a5403b4`. Control SHA256: `15ac0f199bd142dea5bc8133307482446f6837a72a532ddf2f7f7bb6d560f4eb`.

## Results

| Evaluation set | Control | Entity-permutation treatment |
|---|---:|---:|
| New names, 8 groups × 6 cases | 26/48; 48/48 valid and stopped; 0/8 complete groups | 30/48; 47/48 valid and stopped; 1/8 complete groups |
| New-name `是` | 14/16 | 11/16 |
| New-name `否` | 5/16 | 10/16 |
| New-name `无法确定` | 7/16 | 9/16 |
| Public 乙/丁 four directions | 3/4; format 4/4 | 2/4; format 4/4 |
| Exact 乙/丁 anchor | still wrong: `答案：无法确定。` | still wrong: `答案：无法确定。` |
| Public size unknown regression | 2/2 | 1/2 |
| Public information regression | 2/6; format 5/6; stop 6/6 | 2/6; format 5/6; stop 6/6 |

The treatment changed the class error profile: it improved `否` and unknown recall on the new names but reduced `是` recall, and one output repeated `：` until the token limit. The four 乙/丁 directions show that this was not a reliable repair: the treatment collapsed both questions under the fact `乙球比丁球大` to `无法确定`, including the original anchor and its reverse query. Only one of eight complete new-name groups was entirely correct. The increase from 26/48 to 30/48 is a positive signal on this one frozen set, not evidence that reasoning is learned or that the original 33% multi-fact test is solved.

Post-hoc free-generation fit checks (not used to train, tune, or select a checkpoint) clarify the tradeoff. On the original-name 1,600-row source set, the control scored 1,368/1,600 and the treatment 1,066/1,600; on the treatment's actual permuted 1,600-row training view, the treatment scored 1,276/1,600. All three were 1,600/1,600 valid-format and normal-stop. On original names, treatment `无法确定` recall was 995/1,520 versus control 1,288/1,520. The treatment did learn many renamed examples, but it also lost accuracy on the original source-name view; the new-name gain came with an old-name/unknown regression rather than a clean invariant mapping.

An independent strict-parser recount of all four raw reports matched the evaluator's correct counts. The frozen data audit reported 1,600 training rows, eight disjoint two-rune aliases, 48 holdout cases, exactly 16 cases per label, zero unknown characters, and no held-out full names in treatment training. No second seed, further steps, or parameter tuning was run. The model was not deployed; `out/reasoning-4k.json` remains unchanged.

## Reproduction artifacts

- Preparation: `scripts/prepare_entity_permutation_transfer.py`
- Independent data audit: `scripts/audit_entity_permutation_transfer.py`
- Fixed training/evaluation script: `scripts/train_entity_permutation_transfer.ps1`
- Frozen data/mapping and hashes: `data/reasoning-diagnostics/entity-permutation-transfer-v1/manifest.json`
- Training contract, logs, all case-level outputs, evaluator JSON, and hashes: `out/reasoning-expansion/entity-permutation-transfer-v1/`
- Previous answer-loss contrast and exact-anchor diagnosis: `reasoning-answer-only-loss-contrast.md`

## Decision

Entity permutation is a plausible targeted training direction, with a modest improvement on new aliases and a simultaneous regression on the anchor, true-`是` recall, formatting/stopping, and the old size-unknown regression. The evidence does not meet the required complete-group or regression gates. Keep the checkpoint as an experiment artifact and do not promote it. No inference-time name handling, routing, or answer repair was added. Size comparison, information insufficiency, and the original broader reasoning goal remain incomplete.
