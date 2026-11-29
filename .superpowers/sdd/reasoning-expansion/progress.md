# SDD ledger — plan: docs/reasoning-expansion-plan.md

2026-11-27: Web/ASCII phase finished and independently approved before this phase starts. Live role service remains unchanged. Existing project has no Git repository; use scoped files/reports and preserve ledger rather than Git scripts. User explicitly authorized implementation without another approval.

| Task/interface | Preflight |
|---|---|
| A optimizer continuation | train-chat currently resets Adam; new opt-in state must preserve exact parameters/moments/sampling for same-data continuation. Default behavior and inference checkpoints unchanged. |
| B diagnostic data/eval | Offline only, 96 balanced samples/weak task, group split, fixed old tokenizer inventory; direct answer protocol compared with neutral proof wrapper on identical questions. Strict free generation, no teacher-forcing answers. |
| A↔B | Training data hash/persona/seed/batch/weights bind resume; changed dataset is a new experiment unless explicitly specified. No runtime solving. |
| C provenance | Public bAbI and PrOntoQA archives/licenses/version/hash, preserve official test; not automatically mix downloaded raw data into training. ProofWriter omitted until data license established. |
| D experiments | Three layers/dim64/context4096 baseline, bounded planned budgets and independent dev; select on dev, fresh sealed test only after selection. Position and old roles/essays retained. |
| D↔future | Expand task families only after first weak-task gate; failed diagnostics produce bounded failure analysis rather than unbounded extra updates. |

Tasks A/B/C/D pending. No new training started yet.

TaskA complete: independent task-a-review.md spec/quality PASS, five exact state tests and fresh fullsuite pass. TaskC complete: actual public archives pinned/downloaded/inventoried, independent review PASS. TaskB review found five data/metric defects before training; v1 rejected/untrained. Fresh data/evaluator fix implementer owns v2 correction, no training begun. Root runner prepared with bounded500-step eval chunks, exact resume, dev-only selection and no sealed access; pending review. Live server PID85964 unchanged.

B fix1/5 complete: independent task-b-fix1-review.md spec/quality PASS. Data v2 frozen SHA cfa8e975a27183edaa8daa49ab17ed6900212956689bf44b267510be627edc9a. D runner Important/Minor fixed and independently six testsPASS. First actual modeltraining starts AFTER all gates: direct size/information seed42 max3000, chunks500,2processes BelowNormal GOMAXPROCS8 GOGC200 each. Initial proofdev32/96both, direct0format dueoldprotocol. Fresh sealed models not evaluated. Canonical live role server retained PID85964.

Size direct s42 completed2000updates/dev_plateau: train89/96 last, dev26/96 last; selectedstep500 dev32/96. Information direct s42 step2000 train96/96 dev37/96, continues3000budget. Size proof s42 control launched max1000, same questions/init/sampling, still max2parallel processes. No sealed predictions.

All six predeclared diagnostic arms completed with 12000 total additional updates/96000 sampled examples, 24 model/state pairs independently hash checked. No foundation gate passed. Selection and sealed runners reviewed with isolated fixtures (selection-review.md); offline summarizer reviewed including family x actual-depth and exact-input controls (summary-tool-review.md). At 2026-11-27T15:49:23Z, before sealed inference, selection.json froze size-direct-s43/step003000 and information-proof-s42/step001000. No further tuning on this sealed set. Root now runs all eight base/paired evaluations sequentially; final honest failure report pending. Live complete-release role server PID92620, real SDK passed, eight protected model hashes unchanged. No next-family/capacity/mixed-role training after failed gate.

2026-11-27T15:59:24Z: all8selected sealed/paired jobs completed,5376generation rows over1344basequestions/112cohorts. Base size175/528, information270/816,0/44and0/68complete groups. Allrealstops,zeroOOV; failed labels/fields retained. Summary SHAe13e4777dfeef9f99eb959fdf42ef3fa326802a7ef716d84b07646c5810d37d9. Independent final metric/doc review pending. README and result report honestly mark weak goals failed; old models retained and role Web ready. Closing Go test/vet/modverify and all8Node tests passed at2026-11-28local. Bounded diagnostic phase finished; no further training on opened sealed sets.

Final review complete: final-results-review.md independently re-parsed all5376sealed and4608storedtrain/dev rows; selection/metrics/lineage/hash/doc checks PASS with no actionable findings. Reliable reasoning ability remains FAIL. This release closes the authorized bounded engineering/diagnostic phase per plan section1.4; later task families and mixing remain gated, not delivered claims. Source, checkpoints, logs, real failures, review evidence and repeat commands preserved. Local role service remains ready at127.0.0.1:8080.
