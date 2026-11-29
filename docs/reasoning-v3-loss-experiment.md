# V3 fixed decision-loss share control

Declared2026-11-28 after allfour8vs64 coverage runs completed and before any new-objective model training. No v3 sealed model predictions have been run.

## Why this factor

At matched1000updates, small→wide dev: size120→126/384, information147→197/384. Counterfactual pairs both-correct actually fell8→3/128 and8→0/64. Wide training also underfits (291/768,420/768), so more scenes under this budget did not establish a robust binding rule. Case/format parsing succeeded; real-weight forward/backward parity passed. Sparse exposure explains some overfit, not the entire failure mechanism.

Legacy token-mean weights first-decision coefficient1/7 versus1/10 in direct,1/19 versus1/22 in neutral proof. Most supervised tokens reconstruct predictable format, while final class choice is only one token. This is an objective property, not yet proof that it causes the errors. Test a semantic decision-focused objective separately.

## Exact contrast

Control is the completed wide64-cohort run, seed42, original out/reasoning-4k.json warmstart and fresh Adam. Experimental arms use IDENTICAL data/questions/targets/format/init/seed/LR.001/batch8/workers4/3L64/649vocab/4096 and1000updates, free generation at500/1000. Size remainsdirect; information remainsneutralproof (no proof correctness claim).

Only objective changes to `L = .5 CE(first class token) + .5 mean CE(other supervised tokens)`; multi-turn first decisions share the first half equally. Unknown label length no longer reduces the first-decision fraction. Targets retain complete formatting, continuation and stops. `-decision-loss-share .5`; legacy control uses0. No constrained generation, label-only decoding or runtime solver.

Data manifest SHA bf9ea3aa9f2531bdbb48938cd289de010ec0c896e5992d5215b9705c7f9f07fb. New experimental binary out/tinygpt-v3-loss.exe SHA c7a13719102ad0cfffd3ee281bbe47bb78b23b5c69d0543cc16050d6fd578cd5, default0 versus actual frozenoldfbaa binary has been checked on a real tiny-fixture4-step trajectory and oldv1→newv2 continuation, model bytes identical. Source changes only add the optional objective/state binding; default equations/sampling are unchanged. New companion format2 explicitly stores the share and reads oldformat1 as0; do not silently resume across changed objectives. New arms restart from the SAME original weights, not wide1000 weights.

Runner scripts/train-reasoning-stage.ps1 accepts explicit manifested input paths, validates train/dev role, format and gold supervision, derives actual expectedlabels and rejects overlap. Independent scoped18fixture review PASS. All rootGo tests/vet and objective gradient/resume tests PASS. Control frozenbinary differs from newbinary because of the new opt-in feature/state metadata; compatibility evidence and both hashes are retained rather than claiming identical executable bytes.

Max2concurrent full-size jobs, Normal priority, GOMAXPROCS8/GOGC200. Selected by commondev correct, minimum class recall, earliest update. Report matched snapshots, confusion, actual train fit and counterfactual pairs; do not infer success from weighted loss or compare weighted-loss magnitudes directly with legacy means. Existing oldmodels/service and v3 training files unchanged. No extra seeds/budgets silently added. A useful development learning signal can justify a separately logged exact continuation, at most3000total under this objective; opening final sealed requires final candidate choice and no more tuning on it.

After this controlled factor, use the separately handed-off bAbI one/two-step course as a separate source/curriculum experiment, preserving one-step replay and actual binary/ternary denominators. Its source/format changes cannot be attributed solely to this objective. BELLE chat remains queued after reasoning work.
