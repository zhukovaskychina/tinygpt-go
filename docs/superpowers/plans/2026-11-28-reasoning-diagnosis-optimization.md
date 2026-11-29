# Two-task reasoning diagnosis and optimization plan

> **For agentic workers:** use systematic-debugging and executing-plans for ordered implementation; independent read-only verification may run concurrently.

**Goal:** Explain the near-constant-baseline results with controlled evidence, then improve size and information only.
**Architecture:** Keep the pure Go decoder, 3 layers / 64 dimensions, fixed 649-ID vocabulary and maximum 4096 context initially. Diagnose numerical parity and semantics-preserving perturbations before changing training data. Preserve all models and the live role service.
**Tech Stack:** Go model/data/measurement; optional Python standard-library report analysis.
**Spec:** User 2026-11-28 request, plus docs/reasoning-expansion-plan.md sections 1,5,7–10; user has authorized diagnosis followed by optimization without another design approval.

## Constraints and choices

- Only size and information; no other reasoning tasks, Web redesign or MCP execution.
- No runtime solver, keyword routing, constrained answer selection or canned fallback.
- v2 tests are now diagnostic material, never a fresh blind benchmark. Exclude all prior base and derived fact worlds from new training/development/sealed sets, and keep counterfactual/rename/reorder siblings together.
- Data coverage is tested first; adding steps to the same eight cohorts already failed. A larger model would confound coverage with capacity and is deferred unless controlled evidence requires it.
- Distinguish observed correlations, tested mechanisms and unresolved hypotheses. No guarantee of a target score.

## Ordered tasks

1. **Reproduce and instrument:** Read current code and old artifacts; quantify marginal-matched failures. Add an opt-in real-checkpoint full-forward/KV logit and scalar/fused gradient parity check. Generate semantics-preserving same-length renaming and prefix-shift train/dev probes with unchanged labels; run actual greedy evaluation and record hashes. These are diagnostic, not blind tests.
2. **Data intervention:** Only after task1, build a new versioned Go curriculum generator in a new command, preserving v2 source and artifacts. Expand independent worlds and evidence patterns for these two tasks, vary fact order/name binding/prompt lengths, maintain true/false/unknown balance and offline oracle validation. Unit checks cover contradictions, single-negative-not-positive, canonical world exclusion, sibling grouping, determinism and no silent OOV. Keep output protocol/weights/init/architecture fixed for the first comparison.
3. **Controlled training:** Predeclare matched model/update budgets, compare prior sparse input condition against coverage intervention on common new development groups; record free generation, class recalls, groups, format and decision loss. Preserve exact Adam within unchanged-data chunks. New dataset means weights-only initialization with fresh Adam, explicitly recorded. Start with bounded 500–1500-update pilot per task, extend only on development evidence; change one factor per subsequent comparison.
4. **Finish optimization:** If coverage alone fails, return to the recorded hypothesis and test objective or position effects separately; do not bundle loss/architecture/data changes. After development-based candidate selection, open a new frozen test once, including true-depth and paired variants. Retain failures and old functions, run affected Go checks, and report actual improvements and remaining gaps.

## Review focus

- Same names and lengths can still conceal unseen entity bindings: report combination coverage, not just character coverage.
- A preserved label must survive a bijective rename or neutral prefix; generated probes must not alter premises or polarity.
- Full-forward and KV scores at the same prefix must agree on real trained weights, not only tiny random fixtures.
- Exclusion includes previously renamed/no-noise worlds; comparing parent IDs alone is insufficient.
- Development selection and final test are separate; no changing parser to turn malformed answers into success.
