# Phase B data and evaluation fixes, round 1

The regenerated candidate is `data/reasoning-expansion/v2`. Its manifest SHA256 is `cfa8e975a27183edaa8daa49ab17ed6900212956689bf44b267510be627edc9a`. Independent review is pending. These measurements describe dataset composition and tests. No model training, model predictions on sealed examples, runtime answer generation changes, commits or service restarts were part of this round.

## Reproduction and verification

From the TinyGPT checkout, using Go 1.27.2 on Windows:

```powershell
$go = 'C:/Users/zx187/go/go1.27.2/bin/go.exe'
& $go run ./cmd/reasoning-diagnostics -out data/reasoning-expansion/v2 -vocabulary-checkpoint out/reasoning-4k.json -seed 20261127
& $go test ./cmd/reasoning-diagnostics -count=1
& $go test . -run 'TestDirectEvalGeneratedWhitespaceAndPartialScenes|TestCompleteAndPartialSceneConsistency|TestParseDirectReasonAnswerStrict|TestStrictReason|TestDecoderReportsRealStopOrLimit|TestGenerateStreamProfileBoundaryStop' -count=1
& $go test ./... -count=1
```

Generation printed `generated data/reasoning-expansion/v2`. Repeating the real-checkpoint generation into a temporary directory and comparing SHA256 verified all 26 files byte-for-byte, including manifest, vocabulary and 24 JSONLs. All 24 v1 JSONL hashes still match the original v1 manifest. The v1 folder gained a status README.

**RED.** Before the implementation changes, `go test ./cmd/reasoning-diagnostics -run TestDiagnosticGroupsBalanceAndReproducibility -count=1` failed (2.831s). Endpoint majority was 96/96, 96/96 and 432/432. All three split checks reported missing same-query counterfactual truth changes. Both named deep families had only 36 corresponding true-depth cases per task. Deep information tests missed both answers at the first display position for length two and the first two positions for length three. The original corpus lacked interior and disconnected opposite-role cases.

`go test . -run TestDirectEvalGeneratedWhitespaceAndPartialScenes -count=1` failed (0.670s). A constructed, saved, reloaded GPT generated a leading tab, the expected answer field and a trailing space, then a real newline stop. Both CLI filters returned `generated="答案：是。" correct=true error="" stop=stop` and `map[correct_groups:1 total_groups:1]` when selecting just one of two rows. This fixture exercises model decoding and report serialization without training any weights.

**GREEN.** The focused generator suite passed in 3.304s. The focused evaluator/decoder suite passed in 0.651s. The complete suite passed for tinygpt (7.432s), bnu-import, corpus, reasoning-data, reasoning-diagnostics, reasoning-fetch and internal/reasoning. The persona and protocol-data commands have no test files. Strict direct scoring retains the exact pre-stop Unicode text, rejects the generated tab/space case, and still requires an actual stop. CLI replies and the default proof evaluator retain the existing trimming. Streaming and stopping code were untouched. Both CLI filter tests now count zero complete groups, one partial group and zero wholly correct groups. The report includes expected/evaluated counts for each partial group. Aggregate tests cover complete-success, complete-failure, partial and unselected scenes of nonstandard length.

## Corpus audit

| Task/split | Rows | Independent cohorts | Distinct fact worlds | Yes/no/unknown | Cohorts with a matched query whose truth changes |
|---|---:|---:|---:|---:|---:|
| Size train / dev (each) | 96 | 8 | 16 | 32/32/32 | 8 |
| Information train / dev (each) | 96 | 8 | 16 | 32/32/32 | 8 |
| Size sealed | 528 | 44 | 88 | 176/176/176 | 44 |
| Information sealed | 816 | 68 | 136 | 272/272/272 | 68 |

Each cohort contains two counterfactual worlds with six distinct questions per world. Canonical fact-world hashes retain named entities while normalizing fact order and exhaustive disjunct order. The split key hashes the sorted pair of world identities before any row assignment. The generator globally excludes both selected fact-world identities from reuse in any other cohort and checks exact base questions for duplication. The independent regression checks each fact world has one owning cohort, paired inputs do not cross splits, parents/labels/splits agree, and direct vs. neutral-wrapper inputs match. Both formats use the same user text, with metadata confined to separate fields. The wrapper is a format control and its neutral phrase supplies no proof.

Size siblings exchange chain suffixes, preserving vertex roles while changing connectivity. The largest per-signature label count, summed over all endpoint signatures, scores **40/96 (41.67%) on train and dev and 232/528 (43.94%) on sealed**. This upper bound lets the shortcut choose the best label separately for each split. Sealed interior/interior queries are 120/120/120. The source/sink subset is 56 yes and 28 unknown, and sink/source is 56 no and 28 unknown. Each cohort has at least one identical ordered query with unchanged endpoint roles and different truth. The endpoint-role guard is at most two thirds. This audit addresses that specific shortcut; other hypotheses still require behavioral tests.

Information foundation siblings move the same known person between locations while retaining a question about the original location. Exhaustive two-/three-place cohorts keep the same ordered candidate list, switch which exclusions apply, and ask about both candidate survivors under both polarities in both worlds. Survivor display position is sampled independently of the list permutation. Across all sealed elimination rows with a genuine proof, the two positions of a two-choice list have 28 yes and 28 no each. The three positions of a three-choice list have 22/22, 14/14, and 18/18 yes/no respectively. The oracle continues to enforce a unique current place, open-world negative-only evidence and exhaustive-clause semantics, and rejects contradictory facts. Finite-world enumeration exercises candidate exclusion subsets, both polarities and queries outside the candidate list.

| Sealed family | Size counts at depths 0 / 1 / 2 / 3 | Information counts at depths 0 / 1 / 2 / 3 |
|---|---:|---:|
| Basic | 36 / 72 / 0 / 0 | 36 / 54 / 18 / 0 |
| Two | 52 / 0 / **104** / 0 | 100 / 100 / **100** / 0 |
| Three | 52 / 0 / 0 / **104** | 100 / 100 / 0 / **100** |
| Variation | 36 / 24 / 24 / 24 | 36 / 44 / 20 / 8 |

The deep counts refer to distinct full questions, including reversed comparisons and negated questions. Each named size depth family contains 13 independent cohorts, each named information depth family contains 25. Positive/negated questions on the same supporting facts are paired observations. Unknown has no proof and depth zero. Removing facts disconnected from both size queries changes 352/528 input strings, with 176 exact controls. Information removal changes all 816. Reorder and rename change every input in each task. Each transformation preserves the original answer and root cohort, carries a parent ID, and now records an explicit `input_changed` flag. The manifest records changed/exact counts for each paired artifact.

## Provenance and limits

The fixed vocabulary source is `out/reasoning-4k.json`, SHA256 `3f1f869504750bdf11b2601f4049ca21ae21dffbc2ac847b6367670715c157dc`. The 647 ordinary characters plus BOS/EOS give 649 IDs. Vocabulary SHA256 is `8588536caeaae5260cab404d7afa1247d5ac08de01f908590646d767bb139e58`. The generator declares the allowed glyphs before sampling. Additional size entities compose existing glyphs into names. Data are original synthetic examples. No external corpus text was used. The v2 manifest records each JSONL digest and source hashes for the generator, aggregate audit, and comparison oracle.

| Scoring source | SHA256 |
|---|---|
| eval_reasoning.go | 6d31f13a31799cba47ba3e4d753030c7a7d0ce2cac7b4942f8eaa65ab9fafb28 |
| dialog.go | a1630c46154f5a27feb5b6714600935d53f19108bab8bf935b3a3bb9ddb5a4f2 |
| reason_answer.go | 34e0beefcaf2ab6051a0b0334925f00349e615665b821612fd6592ee7596ab34 |

Foundation train/dev include eight independent cohorts per task and split. Deep elimination training and larger staged training exports were outside this correction. A future combined curriculum should share a global fact-world registry and exclude frozen holdout cohorts across its stages. The four family accuracy thresholds remain experiment targets. No model accuracy is established here.
