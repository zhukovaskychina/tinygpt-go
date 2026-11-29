# V3 predeclared coverage experiment

2026-11-28. User requests root-cause diagnosis followed by improvement of size and information only. This declaration precedes model training on v3.

## Evidence before intervention

Real trained checkpoint KV/full-forward logits identical at the tested prefixes; scalar/fused gradient maximum differences 4.94e-17 and1.33e-14. Details out/reasoning-numerics-v3.log. This finds no discrepancy in the tested computation paths, not a proof about every possible model input.

Label-preserving, same-length cyclic entity/location renaming changes old training accuracy size94/96→35/96 and information91/96→43/96. Adding four neutral `请问，` prefixes instead changes them to33/96 and35/96. These operations preserve labels; they expose failure of name-binding and prefix invariance. They do not by themselves prove which internal mechanism or training factor caused that failure. Original dev marginal-matched subsets also fail, so neither long test questions nor missing characters explain all errors.

The coverage hypothesis is that eight training cohorts permit fitting particular bindings without enough varied evidence for new bindings. Test it first before adding model capacity or changing the objective.

## Frozen data and arms

Manifest `data/reasoning-expansion/v3/manifest.json` SHA256 `bf9ea3aa9f2531bdbb48938cd289de010ec0c896e5992d5215b9705c7f9f07fb`. Each task: nested8cohorts/96rows vs64cohorts/768rows; common32cohorts/384row dev, all labels balanced. Basic grammar, semantic depth distribution, fact type pattern, fixed vocabulary, model architecture and optimization remain unchanged; expanded scene sampling naturally changes entity combinations/frequencies. This tests coverage under a fixed update budget, not exact matching of every lexical frequency.

New base and actually exported renamed/reordered test worlds exclude all5965 prior named-world identities across47source files. Normalization keeps actual names, sorts facts/disjuncts, and preserves known sibling lineage; it does not collapse all graph-isomorphic one-step tasks. No-noise new blind exports omitted because already-opened single-fact worlds are finite and heavily reused; do not silently count these as fresh blind questions. Data verification: docs/reasoning-v3-data-review.md. No v3 sealed model predictions before final selection.

|Task|Output format|Training cohorts|Sampler seed|Pilot updates|
|---|---|---:|---:|---:|
|size|direct|8|42|1000|
|size|direct|64|42|1000|
|information|neutral proof wrapper|8|42|1000|
|information|neutral proof wrapper|64|42|1000|

All arms start from the same immutable out/reasoning-4k.json weights SHA3f1f869504750bdf11b2601f4049ca21ae21dffbc2ac847b6367670715c157dc, fresh Adam. Same3L64/4heads/4096/649vocab/493568parameters, LR.001, batch8/workers4, final-answer-weight1. Intermediate500-update chunks preserve exact optimizer/sampler state. Same1000updates=8000sampled rows per arm; unique-world exposure differs by design. Wall time includes different-sized full training evaluations and is not a compute-matched speed benchmark.

Runner scripts/train-reasoning-coverage.ps1, frozen binary out/tinygpt-exp.exe SHA fbaa2cd9af17249ef096a7c032a49229d9b8c1019f0a8ef8d48d729c61b23867. GOMAXPROCS8/GOGC200, maximum2concurrent BelowNormal processes. Preserve every report/checkpoint; train/dev free-generate every500 updates. Common dev selects by correct count, minimum class recall, then earliest checkpoint. Classes, complete groups and matched counterfactual pairs also reported; wrapper correctness is not proof correctness.

After matched pilots, quantify coverage's effect at500/1000 and training fit. A larger training set still underfitting at1000 does not establish coverage is irrelevant. If wider data improves common dev or is still learning with useful class coverage, allow a separately recorded extension to at most3000 under the same objective before a new factor. If it remains near constant-label behavior with adequate fit, test decision supervision or positional augmentation one at a time in a new declaration. Replicate an improvement with a second sampler seed before calling it reliable. First aim for basic learning, then add only these tasks' missing true-depth/elimination combinations. No other reasoning families or role mixing.

Only after final development-based selection open fresh sealed once; do not tune further on that set. User's goal is improvement, not another report that equates engineering success with learned reasoning. Continue independent diagnostics within the two tasks if the first intervention is insufficient.

Resource ruling at01:24local, before any500-update measurement: host GoLand process consumed about6.8CPU-seconds over the sampled interval while training slowed sharply. Changed only task-owned training parents/children fromBelowNormal toNormal; keep maximum2jobs, workers4 and GOMAXPROCS8. UseNormal for both later small controls too. No IDE or unrelated process changed. This changes scheduling/wall time, not the model/data/optimizer or update budget; wall time remains non-benchmark evidence.
