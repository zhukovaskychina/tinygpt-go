# Complete Course Batch128 One-Pass Implementation Plan

> **For agentic workers:** Execute inline with superpowers:executing-plans; no parallel implementer required.

**Goal:** Change actual Adam update batch to128, cover all546544 fixed rows exactly once, preserve all18 component weights/init/persona/loss, run GPU3 and jointly evaluate six capabilities plus memory/generalization.
**Architecture:** New private snapshot derived from frozen8K; add complete-pass mode using finite global shuffled128-row updates. Per-row coefficient=S*w_source/n_source so averaging update losses gives the unchanged full weighted source-mean objective; final partial batch uses same coefficient, never resamples. Device chunks remain length-bounded and do not alter update count. Keep old modes for historical reproduction.
**Tech Stack:** Existing Python/PyTorch and Go checkpoint interface.
**Spec:** User current instruction; docs/superpowers/specs/2026-12-04-comprehensive-recovery-after-512-proposal.md, restricted to one pass.

## Global Constraints
- New experiment only; frozen old inputs/production out remain immutable; deployment=false.
- Same8K init SHA ed807ffb7b7718860abc071544f16419823d198bdef2646793cbebc2611aa6ce; all546544 rows and component weights unchanged.
- Exact one visit per row this run; prior2K counts remain provenance, cumulative<=2, not inherited failed512 candidate.
- No task labels, no runtime solver, no single-capability training.
- One-pass authorized only. No2/4 epoch extension or deployment.

## Review Focus
- Rare source missing from individual updates is intentional; exact epoch coefficient mass must equalS*w_i.
- Last partial update must not duplicate rows or renormalize just that batch.
- Device microbatch and attention budget must not change effective update128.
- Signal interruption exports only last fully committed Adam update/ledger.
- Fixed matrices, trained-row fit, recitation memory and novel rule cases must have truthful provenance; no warmed historical annotation reused.

## Tasks
- [x] Write focused tests: full coverage/no duplicates, deterministicshuffle/tail, per-source coefficient accounting, explicit tinyGPT gradient vs independent weighted full-data objective including variable lengths/EOS/aux and microbatch splits. Watch missing feature fail.
- [x] Implement finite pass scheduler + snapshot entry/core adaptation; preserve token/model/Adam mathematics; freeze plan/source hashes and same-input comparison.
- [x] Run CPU numerical tests on existing remote environment, existing relevant checks and Go build/vet/test; inspect diff/snapshot hashes.
- [x] GPU3 read-only process/memory probe; launch one new background student with python-u/fixed logs, save-every1024/log-every50; verify first update within30sec after reader and runtime status.
- [x] Follow to finish. Audit4270 updates, exact546544 one-visits, cumulative exposure, coefficient shares, timestamps; download compressed candidate SHA/meta.
- [x] Joint evaluate frozen six-capability matrix and real tool loop; compare frozen warm init and512 candidate. Run trained-row fits, poem memory (knownworks newquestions), arithmetic/rule newvalues/templates/names and long context. Preserve raw/score limitations. No aggregate score as acceptance.
- [x] Save final docs/logs evidence and report actual gains/regressions/failures. Do not claim guaranteed rule acquisition.
