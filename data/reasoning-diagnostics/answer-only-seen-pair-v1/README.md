# Seen entities, unseen pairs: answer-only diagnostic

This is a post-hoc diagnostic for the frozen answer-only A/B experiment. It compares the model on combinations of familiar entity strings that are absent from the answer-only repair file against a separate set whose complete entity strings are new to that repair file.

The source training file uses eight entity strings. Of the 28 possible unordered pairs, 20 occur as both fact and query pairs; eight occur as neither. The public 乙球/丁球 anchor is excluded. The remaining seven pairs form 28 questions: two relation directions crossed with two query directions per pair. Every entity string and character is already present in the source training file, while each selected unordered pair is absent from both its fact-pair and query-pair inventories.

The cases were frozen before evaluation and are **not used for training or checkpoint selection**. This split does not prove those entity pairs were absent from the checkpoint's earlier training history; treat it as a repair-file exposure audit, not a globally held-out generalization benchmark. The generator refuses to replace changed outputs and verifies that it still sees the expected source split:

```powershell
python -B -X utf8 scripts\prepare_answer_only_seen_pair_v1.py
```

The expected case SHA256 is `9ef28f02600cd1cf8351c8a11a3c96b20070c48a3f1146e49f398a8c472330d3`.

This is a small, post-hoc diagnostic, not a globally blind benchmark: historical training files may have included the pairs. It covers only one-fact direct size judgments, not multi-step reasoning or information sufficiency. Report the per-case outputs and complete four-direction groups; do not infer broad reasoning from a single aggregate score.
