# Predeclared diagnostic experiments

Declared before any model training or performance inspection on v2. v1 was rejected for structural shortcuts and never trained. v2 engineering audit PASS: manifest SHA256 `cfa8e975a27183edaa8daa49ab17ed6900212956689bf44b267510be627edc9a`.

## Common settings

All runs begin from immutable `out/reasoning-4k.json`, SHA256 `3f1f869504750bdf11b2601f4049ca21ae21dffbc2ac847b6367670715c157dc`. Same647 ordinary characters+BOS/EOS (649), 3layers/dim64/heads4/context4096. First chunk weights-only initialization restarts Adam explicitly; subsequent500-update chunks restore exact Adam/sampling state. LR.001, batch8/workers4, final-answer-weight1, no model architecture/tokenizer change. Monitoring is teacher-forced loss, acceptance is greedy free generation. Direct cap32 and neutral wrapper cap64 tokens, with real stop required. The wrapper is an output-format control, not proof correctness.

Per task96train/96dev, exactly32examples/class in each. Eight independent paired counterfactual cohorts per task/split; sample count is not96independent worlds. All train/dev inputs identical across format arms. Every immutable model/checkpoint/state/data file is hashed by runner. No runtime oracle/keyword routing/fixed answers. Live role/essay/position products remain unmodified.

## Arms and budgets

| Task | Format | Sampler seed | Maximum additional updates |
|---|---|---:|---:|
|size|direct|42|3000|
|information|direct|42|3000|
|size|neutral proof wrapper|42|1000|
|information|neutral proof wrapper|42|1000|
|size|direct|43|3000|
|information|direct|43|3000|

42/43 change the training sampler, not the shared warm-start weights. Run two independent tasks concurrently at most; 16 logical CPUs/31.7GiB machine, each process GOMAXPROCS8/GOGC200 and BelowNormal priority. Report actual competing-load wall time; not a compute-matched capacity benchmark. No scalar size96/128 capacity change in this diagnostic.

Evaluate all train/dev cases every500updates. Per-arm selection: highest dev-correct count, tie highest minimum-class recall, tie earliest update. Never select on sealed accuracy. Early stop only after1000updates if selected checkpoint's train accuracy>=.99 and every selected dev class recall>=.95, or three consecutive dev evaluations without selection improvement, or budget. Retain all raw failures and partial/complete scene metrics. Runner initial running and error states must be validated before launch.

Across arms use dev-correct count, tie minimum-class recall, tie fewer updates, tie direct format, then lower sampler seed. The actual selected checkpoint's gate is reported even if a lower-ranked current checkpoint met a different balance condition. No post-hoc change to ranking to claim success.

After diagnostics, if both tasks meet the foundation gate, design the next true-depth curriculum while preserving all frozen worlds/cohorts; optional larger-data work must not accidentally regenerate holdout worlds into training. If gates fail, analyze train fit vs dev/cohort/generalization and the format control within these budgets before increasing data/capacity or adding other task families. The plan explicitly permits a bounded failure report and forbids unbounded extra updates. A failed weak-task gate does not authorize claiming ten abilities.

Sealed528size/816information and paired variants are opened only after selecting the phase's final candidates and deciding no further tuning on this sealed set. Genuine named depth2/3 quotas are104/104 and100/100, with separate unknown/actual-depth scores. Baseline: majority1/3; endpoint-role-only upper bound40/96 on size train/dev and232/528 sealed (dataset audit, not neural performance). Data family counts are not all same proof depth. Paired no-noise reports distinguish changed inputs and exact controls. Position/role/essay preservation and real CLI/Web regression are recorded separately.

Commands use `scripts/train-reasoning-diagnostics.ps1 -Task <size|information> -Format <direct|proof> -Seed <42|43> -MaxSteps <1000|3000>` after building `out/tinygpt-exp.exe`. Existing trial directories are preserved; explicit Go `-resume-state` remains available for crash recovery. No further run is silently substituted for a failed run.
