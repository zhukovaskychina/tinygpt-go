# Early free-generation diagnosis through update 1000

The direct-answer arms at sampler seed 42 have learned the requested format and fit many of their training questions. On the two independent development sets, accuracy remains close to the balanced majority baseline of 32/96. Both development sets contain eight held-out cohorts. The examples within each cohort share facts, so interpreting 96 questions as 96 independent tests would overstate the evidence.

| Task | Update | Mean training token loss, all 96 examples | Train correct | Dev correct | All 12 questions correct, train / dev cohorts |
| --- | ---: | ---: | ---: | ---: | ---: |
| Size | 500 | 0.050424 | 73/96 | 32/96 | 1/8 · 0/8 |
| Size | 1000 | 0.035855 | 80/96 | 31/96 | 3/8 · 0/8 |
| Information | 500 | 0.061060 | 79/96 | 32/96 | 0/8 · 0/8 |
| Information | 1000 | 0.013170 | 92/96 | 32/96 | 5/8 · 0/8 |

The logged information loss of 0.015398 at step 900 was calculated on that update's sampled batch. The table uses each chunk's final evaluation over all 96 training rows. At step 1000, both tasks had valid format, a real stop, and zero reported unknown characters on all 96 train and 96 dev outputs. At 500, two information training outputs were invalid despite reaching a real stop.

## Does changing the evidence change the answer?

I joined step-1000 results to their train/dev input metadata. Within each cohort I paired identical ordered queries and polarity across the two fact worlds, retaining only pairs whose truth changes. Size got **both answers right in 18/32 training pairs and 1/32 dev pairs**. It gave identical answers on 13/32 training pairs and 26/32 dev pairs. Information got **both right in 12/16 training pairs and 0/16 dev pairs**, with unchanged predictions on 4/16 training pairs and 14/16 dev pairs. This directly tests sensitivity to the altered relation or location in these questions. It does not establish which prompt features drive the model's choice.

Unknown-class recall alone cannot explain the dev results. At 1000 updates the size model got 25/32 training unknowns and 8/32 dev unknowns. The information model got 32/32 and 12/32. On information dev it also labeled 14/32 true no and 17/32 true yes as unknown. On size dev it missed 24/32 true yes.

## Supervision, objective and context

- `encodeDialog` supervises the complete assistant content, newline and EOS. It masks the persona, question and the template's initial 答：. `exampleBackward` shifts IDs, target mask and weights by the same single position. The first class decision immediately after 答案： therefore has explicit supervision. With weight 1 these runs bypass the optional custom weighting code.
- In the direct protocol a yes/no example supervises **7** targets and an unknown example supervises **10**. The targets comprise the three-character answer marker, label, full stop, newline and EOS. The reported 768 supervised targets per corpus agree with 64 short examples × 7 plus 32 long examples × 10. The Go weighted loss normalizes each example by its own total supervised weight. Workers then average example gradients over the eight sampled rows. Thus the explicit coefficient on the first decision token is **1/7 versus 1/10** before the common batch factor. An unknown decision has 70% of the coefficient of a yes/no decision. This states an objective coefficient; actual gradients also depend on probabilities and parameter derivatives. The longer unknown label adds three supervised continuation positions. The wrapper has corresponding counts 19 and 22.
- Low mean token loss can coexist with wrong first decisions. Predictable syntax, stop symbols and label continuation occupy most supervised positions. The run monitors training loss under teacher forcing, whereas acceptance counts exact free-generated answers with a real stop. The coefficient difference is a plausible contributor but by itself cannot account for the observed misses on all three classes. The current evidence does not identify a capacity limit or establish literal memorization.
- Reconstructed direct prompt lengths including BOS, persona and template range from 76–114 tokens for size and 96–97 for information across train/dev. Maximum full direct training-format sequences including EOS were 124 and 107 respectively across those splits. Both fit the 4096-token model and 32-token direct output budget. The training loader rejects oversized examples; the no-history evaluation path rejects a question that cannot fit. There is no observed truncation or missing-character explanation for these results.
- Both arms started with the same 493,568-parameter, three-layer, 64-dimensional warm-start weights and exact 649 IDs. The first chunk intentionally starts fresh Adam moments. Subsequent chunks require the checkpoint-specific saved Adam and sampling state; the new chunk's initial all-row loss matches the preceding chunk's final loss. The original model answers every dev case with a valid proof wrapper but one constant label per task (size yes, information no), scoring 32/96 in each. Under the direct scorer its initial outputs have zero valid direct answers. A sampler-seed repeat shares those initial weights.

## Bounded comparisons already in the plan

1. Compare seeds 42 and 43 within direct format using the predeclared dev ranking. Include training fit, class recalls, completed cohorts and matched-query pair counts. This compares sampling variation under a fixed warm start.
2. Compare the seed-42 wrapper and direct arms at the common 500/1000 updates, using the same questions and strict stopping. The comparison measures the combined effect of target formatting and its different per-token coefficients. Wrapper text carries no checked proof. The current snapshots provide no basis for changing budgets, sampling, capacity or holdout usage mid-run.

Sources used here were the two seed-42 runner logs, their 500/1000 train and dev JSON reports, the initial dev reports, v2 train/dev JSONL, the experiment declaration, and the loss/decoder implementation in `dialog.go`, `batch.go`, `gpt.go` and `chat_cli.go`. This is a fixed interim snapshot. No training or model inference was run for this note.
