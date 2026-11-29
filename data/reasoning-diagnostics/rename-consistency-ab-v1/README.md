# Entity-renaming consistency A/B diagnostic data

This package freezes the evaluation cases for `docs/reasoning-rename-consistency-ab-v1.md`.

- `new-name-directions.direct.jsonl`: eight unordered pairs of 16 entity strings, each with four fact/query direction combinations (32 cases, 16 gold 是 and 16 gold 否).
- `public-乙丁-directions.direct.jsonl`: the existing public four-direction family, copied unchanged for regression; it is not a blind set and was never in the new training rows.
- `information-regression.direct.jsonl`: six previously exposed information questions copied unchanged for regression; not a blind set.
- `manifest.json`: hashes and the local entity-name exposure audit.
- `scripts/prepare_rename_consistency_ab_v1.py`: deterministic preparation recipe. It refuses to overwrite the frozen package and checks that all 16 strings are directly representable and absent as full strings from every `data/reasoning*/**/*.jsonl` present at freeze time. The audit concerns exact full entity strings in local JSONL files; it does not establish global absence from any undocumented or external pretraining source.

The training contrast uses only `data/reasoning-single-fact-semantic/v2/size/train.direct.jsonl`. None of the 16 held-out full strings or held-out pair cases is added to the training set or matched-pair index. Different direction variants of each held-out pair stay together in this evaluation package.

Every size question is evaluated as unrestricted greedy model generation with strict direct parsing. There is no solver or answer post-processing in the inference path.
