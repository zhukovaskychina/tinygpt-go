# Generic stage runner review

**Final scoped verdict: PASS.** The three original findings in `scripts/train-reasoning-stage.ps1` are addressed. The re-review exercised the current preflight code before the point that creates a trial directory.

| Original finding | Verification of correction |
| --- | --- |
| Train/dev/holdout isolation | Rejected identical paths, distinct files sharing a digest, an incompatible declared manifest split and a holdout row with a digest-only manifest. Separate tests rejected train/dev overlap on ID, group, question and fact-world identity. |
| Requested format versus supervised format | Valid synthetic direct and proof rows passed. Incompatible manifest and row formats, proof targets supplied as direct, and duplicate answer markers in proof targets were all rejected. |
| Gold, question and dev coverage | Rejected a missing gold field, a mismatched supervised answer, an inconsistent user question and a dev split missing a training class. |

The scoped fixture executed 18 cases with 18 expected outcomes. I also ran preflight alone on the intended size train/dev files. The bAbI step-1 pair passed with 512/138 rows and two labels. The synthetic v3 small pair passed with 96/384 rows and three labels. These checks read only train/dev data and their manifests.

The mixed-task, empty-file, malformed-label and wrong-digest fixtures were rejected. With complete synthetic reports, perfect binary recall was 1; adding an absent expected third class gave 0. The selected perfect snapshot passed at 1000 completed updates and failed at 500, and a low-training-accuracy selected snapshot failed at 1000. The unchanged selection expression ranks dev correct count, then minimum recall, retaining the earlier snapshot on ties.

An in-memory failure fixture captured `-decision-loss-share 0.5` on the CLI, observed running then failed at zero completed updates, and propagated the injected error. Subsequent chunks pass the preceding checkpoint and matching Adam companion. The checks exercised the script's own PowerShell fragments with synthetic file/hash or command stubs. No real training, model inference, frozen job or held-out predictions were touched.
