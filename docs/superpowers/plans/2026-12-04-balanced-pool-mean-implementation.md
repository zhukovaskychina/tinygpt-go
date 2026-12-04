# Fixed pool mean implementation plan

> For agentic workers: Execute inline, one task at a time; no delegation or commits in this shared worktree.

**Goal:** Implement the user-approved fixed ability loss weights with inventory-sized finite batches, preserving the historical quota recipe.

**Architecture:** Add explicit fixed-pool-mean-v2 schedule and balanced-course-package-v2 schema. For frozen selected counts and explicit S, compute b_i=ceil(n_i/S), and multiply each existing row objective by w_i/b_i before microbatch accumulation. Keep model math, encoding/aux/EOS, optimizer and complete-update lifecycle intact.

**Tech Stack:** Python stdlib planning/packaging; existing PyTorch GPT CPU numerical tests.

**Spec:** docs/superpowers/specs/2026-12-04-balanced-loss-finite-exposure-amendment-approved.md

## Constraints

No formal S selection, student training, migration, teacher/GPU changes, deployment or frozen source overwrites. Resume unsupported and explicitly refused. Actual migrated student max(40M,2P) semantic-row budget remains. Source replay classifications are frozen by actual source SHA; unknown is reported and cannot pass formal new-mode provenance validation. Neither static coefficients nor replay_ratio metadata prove realized loss/gradient proportions.

## Review focus

Unequal pool sizes and short final first-pass tails; mixed aux/no-aux and unequal sequence lengths/padding; source files shared by pools and unknown/conflicting provenance; signals during a complete optimizer update; legacy default and manifest/CLI mode mismatch.

## Task 1: Schedule and finite accounting

- [x] Add failing tests for fixed batch b_i, valid/invalid S and same-seed queues, including n=1001/S=1000 near-two-pass case.
- [x] Add explicit mode/schema and per-row coefficient helpers; legacy budget remains unchanged.
- [x] Add row/source/doc/fact coefficient-mass accounting and tests separating raw replay from weighted replay. No resume implementation; reject resume requests.

## Task 2: Package and training vertical slice

- [x] Test package v2 with unequal pools and frozen source classifications, source hash/tamper and metadata exclusion.
- [x] Pack source registry plus original row SHA; verify new-mode provenance without making content approval. New manifests always gates_passed=false.
- [x] Use fixed coefficients in the actual train backward path and weighted metrics; preserve save/stop lifecycle, explicit actual batch and weights-only init identity.

## Task 3: Numerical and integration evidence

- [x] Real CPU tinyGPT independent logsumexp row/aux + weighted pool objective, uneven padding and microbatch parameter-gradient equivalence, with a wrong-global-mean negative control.
- [x] Actual CPU Adam stop after one whole B update; compare exported checkpoint and committed row/source coefficient ledgers; deterministic queues and 1–2 visits.
- [x] Run local no-Torch contract/package regression tests, Go build/vet/test, prepare immutable xz code/test bundle with exact SHA for remote CPU-only run (CUDA_VISIBLE_DEVICES empty, OMP_NUM_THREADS=1). Report unavailable numeric verification until fresh remote evidence.
- [x] Review diff and write docs/logs with commands, current hashes, results and remaining gates.

Current status: local 21 runnable checks and Go build/vet/test passed; 8 Torch checks skipped locally. Frozen v2 CPU bundle handed to root, remote result pending. User cancelled further prose/content audits; no per-row content receipt gate is present.

Final verification: remote CPU 2026-12-04T07:02:34.399360+08:00–07:02:39.084721+08:00, 29 tests / 0 failures / 0 errors / 0 skipped; raw log/meta independently read locally, all 12 before/after/snapshot/workspace hashes exact. See implementation log for raw evidence SHA. No formal recipe S or student training selected.
