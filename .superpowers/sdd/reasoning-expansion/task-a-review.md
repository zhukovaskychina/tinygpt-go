# Task A — exact optimizer/sampler continuation review

日期：2026-11-27。

## Verdict

- **Specification: PASS for Task A.** No Critical, Important, or Minor defects found against `task-a-brief.md` and the optimizer-continuation requirement in `docs/reasoning-expansion-plan.md` section 8.
- **Engineering quality: PASS for the reviewed scope.** State persistence is opt-in, checkpoint compatibility is retained, and the implementation distinguishes exact continuation from weights-only initialization. Publication and replay limitations are explicitly documented rather than presented as stronger guarantees.

Reviewed `training_state.go`, its tests, the `train-chat` integration, and the narrow checkpoint/persona byte-parser extractions. No server/frontend changes, production model/data writes, subagents or broad test runs were performed. Only this report was written.

## Findings

No actionable implementation defects found.

## Requirement evidence

| Requirement / risk | Assessment |
|---|---|
| Exact Adam state | The companion stores ordered m/v, global step and LR. Restore requires matching parameter counts, finite moments, nonnegative v and positive finite LR, then initializes the actual optimizer used by the coordinator. Worker models still receive coordinator Data each batch; no worker optimizer state is missing. |
| Exact sampler progression | The same sorted category names and original row order are rebuilt from the bound dataset. Replay performs the actual category Intn and row Intn with their original bounds, preserving rejection-sampling draw consumption. It replays completed updates × batch size, not an assumed fixed number of raw random draws. Initialization and monitoring RNGs remain independent. |
| Raw-byte binding | Dataset digest uses the TeeReader feeding the scanner; persona bytes are hashed and parsed from one read; resume hashes the exact checkpoint bytes subsequently parsed. Thus the hashes correspond to consumed bytes, not a second later read or normalized serialization. Exact checkpoint bytes bind config and ordered tokenizer, including v2 byte fallback; normal architecture checks still apply. |
| Training flags and validation | Dataset/persona hashes, seed, batch, workers, final-answer weight and LR must match. Resume requires init plus tokenizer-from-init and rejects layer growth. State rejects unsupported version, unknown/duplicate/missing/null fields, checksum mismatch, invalid moment values/counts, and invalid/overflowing continuation counters. Monitoring/log intervals may change without changing sampling. |
| Additional/global steps | `-steps` adds updates to restored Adam.step. Logs report resumed/additional/target steps, and progress/snapshot suffixes use global step. The loop avoids incrementing past the final counter. |
| Defaults and weights-only init | Without state flags, sampler calls retain their former order and checkpoint saving follows the existing path. Plain init still starts fresh Adam/sampler state. Resume does not implicitly enable companion saving. Tests compare no-state weights with opt-in weights and verify a plain warm start differs from exact resume. |
| Output/input safety | Opt-in final and snapshot model/companion paths are checked against data, persona, vocabulary, init and resume inputs. Checks include existing hardlinks, Windows case-insensitive paths and symlink/junction ancestors for new outputs. Snapshot outputs are also checked against the final pair. |
| Pair publication | Both files are staged before publication and the model digest references staged checkpoint bytes. A per-pair mkdir lock prevents two participating publishers from interleaving the renames. Staging/locking failures surface rather than claiming continuation was saved. Temporary-file cleanup is deferred. |
| Inference/serving compatibility | SaveCheckpoint retains v1/v2 inference formats and adds no optimizer fields to serving weights. LoadCheckpoint delegates its existing parser to a byte-based helper without changing the validation semantics. Persona parsing is similarly extracted without changing its result. No runtime optimizer or sampler state is shared with the serving process. |

## Fresh verification

Executed only the affected continuation suite:

```powershell
& 'C:/Users/zx187/go/go1.27.2/bin/go.exe' test -count=1 -run '^TestTrainChatState' .
```

Exit 0, `ok tinygpt 3.052s`.

The five tests exercise actual category-balanced training with uneven groups, batch 3/workers 2 and a v2 tokenizer; continuous four updates versus two plus two yield byte-identical checkpoint/state, matching global-step snapshots and the next selected batch/update. Additional cases cover mismatch/corruption, output collisions/hardlinks and publish failure preservation. The task report also records an independently built v1 CLI comparison and its equal hashes; that smoke was read, not repeated here.

## Explicit limits, not findings

- Two renames are not one filesystem transaction. A crash or a failure after publishing the model can leave an absent/stale companion. A changed checkpoint fails the companion SHA binding rather than silently resuming the wrong optimizer. This is detection, not rollback or a power-loss durability guarantee.
- The lock is cooperative, scoped to publication, and can remain after interruption. The documented one-command ownership of a destination still matters; this is not a multi-writer training database.
- Sampler restoration work grows linearly with saved step × batch. Counter overflow is checked, but replay is not a constant-time random-state snapshot.
- Exact continuation across different hardware, Go versions or future training/sampler semantics is not established by the local tests. The state version must change when those semantics change.

No reasoning capability or model-quality conclusion follows from this optimizer/state review.
