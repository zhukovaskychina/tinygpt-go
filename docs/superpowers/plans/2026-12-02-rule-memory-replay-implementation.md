# Rule, Memory and Replay Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Establish controlled evidence that one checkpoint can memorize verified facts, transfer learned rules to unseen numbers/combinations, compose facts with rules, and preserve the six existing capabilities.

**Architecture:** Fix the evaluation and verification instruments first; then freeze a valid baseline and thresholds; derive group-aware training files; expand one course (units) with semantic dedup and holdout isolation; add coverage and loss accounting to the exact 60/40 trainer; run a coverage-aware probe with fixed logs and save points; decide on 10k only after layered evaluation.

**Tech Stack:** JSONL data, Python scripts with `unittest`, PyTorch GPU trainer (`scripts/train_binding_course.py`), existing Go/Python evaluators, GPU remote logs under `/root/runs/`.

**Spec:** `docs/rule-memory-replay-training-plan.md`, `docs/logs/2026-12-02-claude-training-plan-review.md`, `docs/logs/2026-12-02-rule-memory-replay-implementation-review.md`, `docs/logs/2026-12-02-paraphrase-rule-memory-readiness-review.md`.

## Global Constraints

- Final delivery is one checkpoint; six-capability replay is mandatory; any capability drop >5 points blocks the candidate.
- New experiments write new directories; never overwrite frozen data or `out/*.json` production artifacts.
- Every training run writes `deployment=false`, SHA256s, start/finish timestamps, and a `docs/logs/` record.
- Exact 60/40: batch 60 = 36 new + 24 replay (4 per capability). Nominal new exposure = `steps * 36 / unique_new`.
- With-replacement sampling is not true traversal. Record unique IDs, coverage, repeat counts, and unseen ratio; do not call nominal passes “true epochs”.
- Numeric normalization has two separate keys: `unit_scale` is the exact from→to ratio; `normalized_quantity` is the **exact Fraction** quantity expressed in the larger unit. `3千米→米`: scale 1000, quantity 3. `7000克→千克`: scale 1/1000, quantity 7. Mixed units normalize first: `2米30厘米 = 23/10 米`, `5米99厘米 = 599/100 米`, `5米100厘米 = 6 米`. Train quantities satisfy `2 ≤ q < 6`; transfer quantities satisfy `6 ≤ q ≤ 15`; never truncate to int.
- A holdout is “unseen” only relative to the initialization’s ancestor training/replay sources. Audit convergence with `mixed-7m/v1`, mixed-replay, replay v1 and other init sources; otherwise label it dev or unknown exposure.
- Rule courses are planned at 1–2 nominal passes; facts may repeat intentionally but do not count as unique rule rows.
- Six-capability acceptance uses ≥100 items per capability; essay is 100, not 50.
- Tools are evaluated as full multi-turn trajectories; the candidate gate uses **rolling-prediction full-trajectory** correctness, with gold-history as a diagnostic. Do not feed gold tool results to a trajectory whose calls/arguments differ.
- Before training, freeze the essay/chat rubric (dimensions, 0–4 or 0–2 levels, weights, 0–100 aggregation) and the review procedure; automated scoring plus a documented manual spot-check.
- Coverage is not fixed by adding data. With replacement, 1,980 draws over 1,000 rows covers ≈86.2%; the same 1,980 draws over 10,000 rows covers ≈18.0%. True traversal needs a no-replacement/unseen-first scheduler or a stated coverage gate; 1k/55 steps stays a coverage-limited signal probe.
- Coverage repair stays within the frozen exposure budget. If the coverage gate cannot be met within budget, switch scheduler or keep the coverage-limited conclusion; never silently raise rule repetition. A separate diagnostic that exceeds the budget must be authorized and labeled separately.
- Price/distance `pair_id` is mapped to `counterfactual_group` in derived files; never edit frozen originals.
- Unit mixed forms must validate both components and the target dimension; `1米10克→厘米` must be rejected.
- Answer-position auxiliary loss is only for the specified three-class tasks; never global.
- Tests must be real `unittest.TestCase` methods and collect >0; import paths must be fixed before use.
- Do not commit unless the user explicitly authorizes commits in the execution session.
- Any Go path change also runs `go build ./...`, `go vet ./...`, `go test ./...`.

## Review Focus

- Multi-turn tool trajectories are not single-turn next-token checks.
- Essay targets exceed 256 characters; exact match at 256 tokens is not an ability measure.
- Duplicate questions with new IDs are not unique data.
- Normalized conversion factors leak even when the first number looks new.
- Mixed-unit supervision misses a wrong second-component dimension.
- Unittest tests that collect 0 tests are not evidence.
- Absolute floors and coverage gates must be frozen before training.
- A 55-step, 1k-row probe with replacement covers about 86% unique; it is not 1–2 true passes.
- `3千米→米` quantity 3 vs scale 1000; `7000克→千克` quantity 7 vs scale 1/1000; never mix them.
- Historical `mixed-7m` already contains `6千克有多少克`, `12千米有多少米`, `9米有多少毫米`; a current “new number” pool can overlap in normalized quantity/structure and is not unseen by the initialization.
- Essay/chat rubric needs levels, weights and review; tools gate must name rolling vs gold-history mode.
- PowerShell cannot run `PYTHONPATH=scripts python ...`; use `$env:PYTHONPATH="scripts"` or a direct script entry.
- Fixed steps plus more data lowers coverage (1k→10k at 1,980 draws: 86.2%→18.0%); increasing data alone does not create traversal.
- Mixed-unit quantities are exact Fractions: `2米30厘米 = 23/10`, `5米99厘米 = 599/100`, `5米100厘米 = 6`; int truncation breaks dedup and bands.
- `signal_probe_pass` and `generalization_pass` are different claims; a dev-transfer pass cannot substitute for unseen_in_init new questions.
- Coverage repair cannot exceed the frozen exposure budget; if the gate is unreachable, change scheduler or keep coverage-limited.

---

### Task 1: Full Six-Ability Evaluator

**Files:**
- Create: `scripts/eval_six_abilities.py`
- Test: `scripts/test_eval_six_abilities.py`

**Interfaces:**
- Consumes: `out/reasoning-expansion/speedtest/eval_abilities.py`, `tools/torch_gpt.py`.
- Produces:
  - `SETS: dict[str, tuple[str, int, int]]` with every limit ≥100; `essay` limit 100.
  - `score_tools(rows, outputs, mode="rolling") -> dict`, `score_essay(rows, outputs) -> dict`, `score_chat(rows, outputs) -> dict`.
  - `ESSAY_RUBRIC` and `CHAT_RUBRIC`: fixed dimensions, levels, weights, 0–100 aggregation.
  - `main(argv=None) -> None`; import must not parse argv or load a model.

- [ ] **Step 1: Write real failing tests**

```python
# scripts/test_eval_six_abilities.py
import unittest
import eval_six_abilities as e

class TestEvaluator(unittest.TestCase):
    def test_every_capability_has_100_items(self):
        self.assertEqual(set(e.SETS), {"math","reasoning","chat","essay","tools","cot"})
        for name, (path, limit, tokens) in e.SETS.items():
            self.assertGreaterEqual(limit, 100, name)

    def test_essay_budget_exceeds_longest_target(self):
        self.assertGreaterEqual(e.SETS["essay"][2], 1024)

    def test_tool_multi_turn_scores_later_turns(self):
        rows = [{"messages": [
            {"role":"user","content":"查天气"},
            {"role":"assistant","content":'调用：{"name":"get_weather","arguments":{"city":"上海"}}'},
            {"role":"user","content":"结果：晴"},
            {"role":"assistant","content":"上海晴。"}]}]
        outputs = [["调用：{\"name\":\"get_weather\",\"arguments\":{\"city\":\"上海\"}}", "上海晴。"]]
        report = e.score_tools(rows, outputs, mode="gold-history")
        self.assertEqual(report["final_correct"], 1)
        self.assertEqual(report["turns_checked"], 2)

    def test_rubric_weights_sum_to_100(self):
        self.assertEqual(sum(e.ESSAY_RUBRIC.values()), 100)
        self.assertEqual(sum(e.CHAT_RUBRIC.values()), 100)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `$env:PYTHONPATH="scripts"; python -m unittest scripts.test_eval_six_abilities -v`
Expected: FAIL because the module is missing. Confirm collected count >0.

- [ ] **Step 3: Implement the evaluator without module-level argparse**

Implement:
- `score_tools`: parse each assistant tool call as JSON, verify function name/arguments, verify the final answer uses the tool result; support gold-history and rolling-prediction modes.
- `score_essay`: generate with a budget ≥1024 tokens; score content with a fixed rubric (task completion, coherence, length) plus exact match as a supplementary field; record stop reason.
- `score_chat`: score task completion/content; exact match supplementary.
- Freeze the rubric in code:
  - Essay: task/relevance 40, coherence 25, language 20, length/format/stop 15; each dimension 0–4; aggregate to 0–100; automated scoring plus a 20% manual spot-check and recorded disagreements.
  - Chat: task completion 50, content correctness 30, format/stop 20; each dimension 0–2; aggregate to 0–100.
  - Tools: report per-turn and full-trajectory; the candidate gate uses `mode="rolling"` full-trajectory correctness (all calls, arguments, result use and final answer); `mode="gold-history"` is diagnostic only.
- `main(argv=None)`: parse only inside `main`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `$env:PYTHONPATH="scripts"; python -m unittest scripts.test_eval_six_abilities -v`
Expected: PASS, collected >0.

- [ ] **Step 5: Commit (only if authorized)**

```bash
git add scripts/eval_six_abilities.py scripts/test_eval_six_abilities.py
git commit -m "feat: full multi-turn six-ability evaluator"
```

### Task 2: Mixed-Unit Dimension Verifier

**Files:**
- Modify: `scripts/build_units_prototype.py` (mixed branch)
- Test: `scripts/test_units_verifier.py`

**Interfaces:**
- Consumes: `UNITS`, `convert`, existing `verify(rows)`.
- Produces: `verify` rejects a mixed row unless both components and target share a family and each component converts exactly.

- [ ] **Step 1: Write real failing tests**

```python
class TestMixedUnitVerifier(unittest.TestCase):
    def test_rejects_wrong_second_dimension(self):
        bad = row("mixed","mixed","length:米-厘米","1米10克等于多少厘米？",
                  "1米=100厘米，100+10=110厘米；答案：110厘米。",110,"米","厘米")
        with self.assertRaises(SystemExit):
            verify([bad])

    def test_accepts_valid_mixed(self):
        good = row("mixed","mixed","length:米-厘米","1米10厘米等于多少厘米？",
                   "1米=100厘米，100+10=110厘米；答案：110厘米。",110,"米","厘米")
        verify([good])
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `$env:PYTHONPATH="scripts"; python -m unittest scripts.test_units_verifier -v`
Expected: FAIL because the bad row is accepted.

- [ ] **Step 3: Implement the two-component check**

In the mixed branch, assert `UNITS[whole][0] == UNITS[part][0] == UNITS[target][0]`; compute `a * UNITS[whole][1] / UNITS[target][1] + b * UNITS[part][1] / UNITS[target][1]`; require exact division. Use independent known constants in tests (`1米=100厘米`, `1千克=1000克`) in addition to `UNITS`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `$env:PYTHONPATH="scripts"; python -m unittest scripts.test_units_verifier -v`
Expected: PASS.

- [ ] **Step 5: Commit (only if authorized)**

```bash
git add scripts/build_units_prototype.py scripts/test_units_verifier.py
git commit -m "fix: validate both components in mixed-unit rows"
```

### Task 3: Targeted Tests and Shell Entry

**Files:**
- Modify: `scripts/test_train_binding_course.py` only for metadata type/path assertions
- Test: `scripts/test_test_harness.py`

**Interfaces:**
- Produces: direct script entry `python scripts/test_train_binding_course.py BatchContract -v` exits 0 with 1 test; `train_binding_course` imports without module-level work.

- [ ] **Step 1: Write the import-safe check**

```python
# scripts/test_test_harness.py
import unittest
import train_binding_course as t

class TestHarness(unittest.TestCase):
    def test_module_is_import_safe(self):
        self.assertTrue(hasattr(t, "sample_update"))
```

- [ ] **Step 2: Run the existing targeted test**

Run on this machine (PowerShell):
`python scripts/test_train_binding_course.py BatchContract -v`
Expected: PASS, 1 test, six-capability quota and microbatch conservation.

- [ ] **Step 3: Fix only test types and paths**

Do not modify the already-safe trainer entry. Use `candidate.json.meta.json`; treat `new_rows_consumed` as a list; run module tests with `$env:PYTHONPATH="scripts"; python -m unittest ...` or direct script entry. POSIX `PYTHONPATH=scripts python ...` is only for the GPU/Linux host.

- [ ] **Step 4: Run targeted tests**

Run the group-mapping and unit-verifier tests directly; do not require full-directory discovery in this small task. Record any unrelated collection failures separately.

- [ ] **Step 5: Commit (only if authorized)**

```bash
git add scripts/test_train_binding_course.py scripts/test_test_harness.py
git commit -m "test: target script tests without changing trainer entry"
```

### Task 4: Baseline Audit and Frozen Thresholds

**Files:**
- Create: `scripts/eval_jsonl_exact.py`
- Test: `scripts/test_eval_jsonl_exact.py`
- Output: `out/baseline-audit-<timestamp>/{summary.json,thresholds.json,raw/}`

**Interfaces:**
- Consumes: Task 1 evaluator, official two/three-hop evaluator, composition/unit/price/distance probes, `run1`.
- Produces: `exact_match(rows, outputs) -> dict`; `thresholds.json` frozen before training.

- [ ] **Step 1: Write a real test**

```python
class TestExactMatch(unittest.TestCase):
    def test_counts(self):
        rows=[{"messages":[{"role":"user","content":"1米=？厘米"},{"role":"assistant","content":"100厘米。"}]}]
        self.assertEqual(exact_match(rows,["100厘米。"])["correct"],1)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `$env:PYTHONPATH="scripts"; python -m unittest scripts.test_eval_jsonl_exact -v`
Expected: FAIL because the module is missing.

- [ ] **Step 3: Implement the probe runner and thresholds**

Run six abilities (100 each, essay 100 with Task 1 scoring), official two/three-hop, and all probe files. Write `thresholds.json` with fixed floors before any training:
- fact recall ≥90%; in-band apply ≥80%; mixed ≥70%; number transfer ≥60%;
- composition canonical ≥50%; paraphrase ≥40%;
- each six capability ≥ max(10%, baseline − 5 points); tools **rolling full-trajectory** ≥50/100 (gold-history is diagnostic); chat rubric ≥50/100; essay rubric ≥50/100.
- Freeze the Task 1 rubric, tools mode, denominators, and the manual spot-check procedure in `thresholds.json`; do not change them after seeing candidate results.
- Record each evaluation pool’s initialization exposure status (`seen_in_init`, `unknown_exposure`, `unseen_in_init`). Only `unseen_in_init` pools support unseen-generalization claims; the rest are dev/迁移 measurements.

- [ ] **Step 4: Record baseline gate**

Write `docs/logs/2026-12-02-baseline-audit.md` with init SHA, data SHAs, per-capability counts, thresholds, and whether `run1` is a valid multi-capability baseline. If not, label the first run “basic joint training”.

- [ ] **Step 5: Commit (only if authorized)**

```bash
git add scripts/eval_jsonl_exact.py scripts/test_eval_jsonl_exact.py docs/logs/2026-12-02-baseline-audit.md
git commit -m "feat: baseline audit and frozen thresholds"
```

### Task 5: Pair-Aware Derived Training Files

**Files:**
- Create: `scripts/group_pair_training.py`
- Test: `scripts/test_group_pair_training.py`

**Interfaces:**
- Consumes: price v4 and distance v3 `train.jsonl`.
- Produces: `group_rows(rows) -> list[dict]`; non-empty `pair_id` becomes `counterfactual_group`; singletons stay ungrouped.

- [ ] **Step 1: Write a real test**

```python
class TestGroupRows(unittest.TestCase):
    def test_mapping(self):
        rows=[{"pair_id":"p1"},{"pair_id":"p1"},{}]
        out=group_rows(rows)
        self.assertEqual([r.get("counterfactual_group") for r in out],["p1","p1",None])
```

- [ ] **Step 2: Run test to verify it fails**

Run: `$env:PYTHONPATH="scripts"; python -m unittest scripts.test_group_pair_training -v`
Expected: FAIL because the module is missing.

- [ ] **Step 3: Implement mapper and sidecar manifest**

CLI refuses overwrite; writes source rows, source SHA, pair groups, output SHA. Generate `state-price-proto-v4-grouped/train.jsonl` and `state-distance-proto-v3-grouped/train.jsonl`.

- [ ] **Step 4: Verify with the trainer**

Load each derived file with `train_binding_course.Corpus`; assert both pair groups are present; run one `sample_update` and check both arms appear in the same update.

- [ ] **Step 5: Commit (only if authorized)**

```bash
git add scripts/group_pair_training.py scripts/test_group_pair_training.py data/state-price-proto-v4-grouped data/state-distance-proto-v3-grouped
git commit -m "feat: preserve pair groups for 60/40 trainer"
```

### Task 6: Unit Course Expansion to 1k with Semantic Dedup

**Files:**
- Create: `scripts/build_units_1k.py`
- Test: `scripts/test_build_units_1k.py`
- Output: `data/units-elementary-1k-v1/`

**Interfaces:**
- Consumes: `UNITS`, `convert`, Task 2 verifier.
- Produces: `unit_scale(question) -> Fraction` (exact from→to ratio), `normalized_quantity(question) -> Fraction` (exact quantity in the larger unit, including mixed forms), `semantic_key(question) -> tuple`, `build_rows(target=1000)`, `verify(rows)`, `manifest.json`, `exposure-audit.json` (seen_in_init / unknown_exposure / unseen_in_init per pool).

- [ ] **Step 1: Write real failing tests**

```python
from fractions import Fraction

class TestUniqueness(unittest.TestCase):
    def test_duplicate_question_with_new_id_is_rejected(self):
        rows=[{"id":"a","messages":[{"role":"user","content":"3千米等于多少米？"}]},
              {"id":"b","messages":[{"role":"user","content":"3千米等于多少米？"}]}]
        with self.assertRaises(SystemExit):
            verify(rows)

    def test_scale_and_quantity_are_separate(self):
        self.assertEqual(unit_scale("3千米等于多少米？"), Fraction(1000))
        self.assertEqual(unit_scale("7000克等于多少千克？"), Fraction(1, 1000))
        self.assertEqual(normalized_quantity("3千米等于多少米？"), 3)
        self.assertEqual(normalized_quantity("7000克等于多少千克？"), 7)

    def test_mixed_quantity_is_exact_fraction(self):
        self.assertEqual(normalized_quantity("2米30厘米等于多少米？"), Fraction(23, 10))
        self.assertEqual(normalized_quantity("5米99厘米等于多少米？"), Fraction(599, 100))
        self.assertEqual(normalized_quantity("5米100厘米等于多少米？"), Fraction(6))

    def test_train_and_transfer_quantity_bands(self):
        self.assertLess(normalized_quantity("5米99厘米等于多少米？"), 6)
        self.assertGreaterEqual(normalized_quantity("5米100厘米等于多少米？"), 6)
        self.assertTrue(6 <= normalized_quantity("7000克等于多少千克？") <= 15)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `$env:PYTHONPATH="scripts"; python -m unittest scripts.test_build_units_1k -v`
Expected: FAIL because the module is missing.

- [ ] **Step 3: Implement semantic keys and expansion**

Key fields: family, from_unit, to_unit, direction, `unit_scale`, `normalized_quantity` (Fraction), whole/part components, structure. Dedup by key, not ID. Mixed units normalize as `whole + part / scale(part→whole)` in the larger unit; carry forms are normalized before classification (`5米100厘米 = 6米`). Train applies satisfy `2 ≤ q < 6`; number-transfer satisfies `6 ≤ q ≤ 15`; equivalent forms (`2米30厘米`, `230厘米`, `2.3米`) share one semantic key. Check normalized overlap against dev, canonical, paraphrase, number-transfer, composition, replay, and historical mixed pools.

Add an initialization-exposure audit: scan the initialization’s ancestor training/replay sources (`mixed-7m/v1`, mixed-replay, replay v1, and any logged run1 data) with the same normalized/structural keys. Label each evaluation row `seen_in_init`, `unknown_exposure`, or `unseen_in_init`; only `unseen_in_init` supports a “model never saw this” claim. Existing `mixed-7m` examples such as `6千克有多少克` and `12千米有多少米` mean the current number pool can be used for dev/迁移 measurement, not for unseen-generalization claims. Facts may be intentionally taught; do not require all facts to be unseen. Generate 1,000 unique rule rows by varying unit pairs, values and mixed structures; do not duplicate facts to fill the quota. Validate with Task 2.

- [ ] **Step 4: Run tests and freeze**

Run tests; build; verify OOV 0, labels recomputed, normalized overlap 0, and write `exposure-audit.json` with each evaluation pool’s initialization exposure status. Manifest SHA/composition. Write `docs/logs/` record.

- [ ] **Step 5: Commit (only if authorized)**

```bash
git add scripts/build_units_1k.py scripts/test_build_units_1k.py data/units-elementary-1k-v1
git commit -m "data: expand unit course with semantic dedup"
```

### Task 7: Replay v1 Audit

**Files:**
- Create: `scripts/audit_replay_v1.py`
- Test: `scripts/test_audit_replay_v1.py`

**Interfaces:**
- Consumes: `data/multihop-six-replay/v1/replay.jsonl`, checkpoint vocabulary/persona.
- Produces: `audit(path, vocab, persona, max_seq) -> dict` with six × 4,000, OOV, max length, role errors.

- [ ] **Step 1: Write a real fixture test**

```python
class TestReplayAudit(unittest.TestCase):
    def test_six_capabilities(self):
        report = audit(FIXTURE, VOCAB, PERSONA, 1024)
        self.assertEqual(set(report["per_capability"]), set(CAPS))
```

- [ ] **Step 2: Run test to verify it fails**

Run: `$env:PYTHONPATH="scripts"; python -m unittest scripts.test_audit_replay_v1 -v`
Expected: FAIL because the module is missing.

- [ ] **Step 3: Implement and run**

Validate `capability`, roles, vocabulary, persona-prefixed length, SHA; run on v1; record in `docs/logs/`.

- [ ] **Step 4: Commit (only if authorized)**

```bash
git add scripts/audit_replay_v1.py scripts/test_audit_replay_v1.py docs/logs/*replay-audit*.md
git commit -m "test: audit replay v1"
```

### Task 8: Coverage and Loss Accounting

**Files:**
- Modify: `scripts/train_binding_course.py`
- Modify: `scripts/test_train_binding_course.py`

**Interfaces:**
- Produces meta fields: `new_unique_ids`, `new_seen_counts`, `new_unseen_ratio`, `loss_by_source`, `loss_by_capability`; meta path `<checkpoint>.meta.json`, `new_rows_consumed` remains a list.

- [ ] **Step 1: Write real failing tests**

```python
class TestMeta(unittest.TestCase):
    def test_unique_and_repeat_counts(self):
        meta = json.loads((out_dir/"candidate.json.meta.json").read_text())
        self.assertIn("new_unique_ids", meta)
        self.assertEqual(len(meta["new_rows_consumed"]), meta["source_count"])
        self.assertEqual(sum(meta["new_seen_counts"].values()), sum(meta["new_rows_consumed"]))
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `$env:PYTHONPATH="scripts"; python -m unittest scripts.test_train_binding_course -v`
Expected: FAIL on missing fields.

- [ ] **Step 3: Implement counters**

Track unique IDs and content keys per source; record repeat histogram, unseen ratio, per-source/per-capability loss; keep microbatch sample conservation and overlong rejection. Do not add a `--deployment` flag; meta stays `deployment=false`.

- [ ] **Step 4: Run tests and gradient parity**

Run tests; run the existing gradient-parity test; expected PASS.

- [ ] **Step 5: Commit (only if authorized)**

```bash
git add scripts/train_binding_course.py scripts/test_train_binding_course.py
git commit -m "feat: coverage and loss accounting"
```

### Task 9: Coverage-Aware 60/40 Probe with Fixed Logs

**Files:**
- Create: `scripts/run_course_probe.ps1` (template; values must be filled before launch)
- Output: `out/unit-course-probe-<timestamp>/`

**Interfaces:**
- Consumes: Task 6 unit 1k, replay v1, Task 5 grouped files, `run1`.
- Produces: checkpoint + `<checkpoint>.meta.json` + `/root/runs/<name>.log`.

- [ ] **Step 1: Compute and record the budget**

`steps = min(target, floor(P * U / 36))`. For U=1000, P=2 → 55 steps; expected unique coverage under uniform replacement is `1-(1-1/1000)^1980 ≈ 86.2%`. The same 1,980 draws over 10,000 rows covers only ≈18.0%; scaling steps to `2U/36` gives ≈86.5%, never ~100%. Label the 1k/55-step run `coverage-limited signal probe`; do not call it 1–2 true passes.

Separate two claims:
- **Learning opportunity:** more independent data lets the model see more structures; this is not coverage.
- **Fixed-pool coverage:** for true traversal, use a no-replacement/unseen-first scheduler or state a coverage gate. If coverage is below the gate, increase steps **only within the frozen exposure budget**; if the gate is unreachable within budget, change the scheduler or keep the coverage-limited conclusion. Adding data at fixed steps lowers coverage; never silently raise rule repetition.

- [ ] **Step 2: Fill the run template**

Set `--steps 55`, `--log-every 10`, `--save-every 10` (at least three snapshots), `--batch 60`, `--lr 0.0001`, `--replay data/multihop-six-replay/v1/replay.jsonl`, `--new data/units-elementary-1k-v1/train.jsonl`.

- [ ] **Step 3: Launch with fixed log and recover path**

On the GPU host:

```bash
mkdir -p /root/runs/unit-course-probe
nohup python -u scripts/train_binding_course.py \
  --init /root/autodl-tmp/run1.json \
  --tools tools --persona data/persona/rabbit.json \
  --new /root/autodl-tmp/units-elementary-1k-v1/train.jsonl \
  --replay /root/autodl-tmp/multihop-six-replay/v1/replay.jsonl \
  --out-dir /root/autodl-tmp/unit-course-probe \
  --batch 60 --steps 55 --lr 0.0001 --amp \
  --log-every 10 --save-every 10 \
  > /root/runs/unit-course-probe/train.log 2>&1 &
```

Confirm the first log line within 30 seconds; on interrupt, record `stopped_at` and the latest snapshot.

- [ ] **Step 4: Evaluate at each snapshot**

Run Task 1 six abilities (essay 100), Task 4 probe runner on dev/canonical/paraphrase/number-transfer/composition, and a fixed dev protection set at each saved snapshot. Record per-source exposure and loss.

- [ ] **Step 5: Commit (only if authorized)**

```bash
git add scripts/run_course_probe.ps1 docs/logs/2026-12-02-unit-course-probe.md
git commit -m "docs: record coverage-aware unit probe"
```

### Task 10: Layer Evaluation, Failure Classification, Expansion

**Files:**
- Modify: this plan (progress)
- Create: `docs/logs/` decision record.

- [ ] **Step 1: Classify**

Use train-fit, coverage, per-task loss, new-scene, paraphrase, composition, and six-capability results together. Do not label “underfit” solely because the run used tens of steps; a high train-fit with low new-scene is a generalization/leakage question.

- [ ] **Step 2: Apply gates**

Define two separate results:
- **`signal_probe_pass`**: software/data gates, the fixed dev learning signal, and old-capability protection pass. This permits continuing to the next stage; it does **not** claim rules are learned.
- **`generalization_pass`**: a pre-frozen `unseen_in_init` new-question pool (or new composition pool) meets the agreed sample sizes and stratified thresholds; necessary facts were taught, while the transfer cases/compositions were not. Only this supports “rule learned” or “unseen combination passed”.

If no qualified `unseen_in_init` pool exists, the result is **“generalization evidence insufficient”**; dev-transfer scores cannot substitute. If a set was used for tuning, relabel it dev and create a new sealed set. If a capability baseline was 0, it must meet its absolute floor, not merely “no drop”.

- [ ] **Step 3: Choose one branch**

- `signal_probe_pass` → may expand units to 10k with true traversal/no-replacement or a documented coverage gate; file only dev-transfer evidence until an unseen pool passes.
- `generalization_pass` → rule/unseen claim allowed; expand units, then price, then distance.
- Coverage-limited → increase steps only within the frozen exposure budget, or switch to a no-replacement/unseen-first scheduler; adding unique data at fixed steps lowers coverage. More independent data is for learning opportunity, not fixed-pool coverage.
- Capability regression → adjust replay/exposure/lr; retrain one weight.
- Paraphrase gap → add unseen variants; do not claim rule failure.
- Composition gap → add intermediate supervision/composition data.

- [ ] **Step 4: Freeze the next course**

One course at a time; keep six-capability replay; add newly learned tasks to the protection pool.

- [ ] **Step 5: Commit (only if authorized)**

```bash
git add docs/logs/ docs/superpowers/plans/2026-12-02-rule-memory-replay-implementation.md
git commit -m "docs: record probe decision and next course"
```

## Self-Review

- **Spec coverage:** multi-turn tools, essay budget/content, semantic dedup/factor bands, mixed-component dimension, real unittest discovery, coverage-aware budget, fixed logs/save points, absolute thresholds, failure classification, pair mapping, replay version, and single-weight/replay are each assigned to a task.
- **Step granularity:** every code task has a real `unittest.TestCase` test, a failing run, an implementation step, a passing run, and a conditional commit.
- **Type consistency:** `score_tools/score_essay/score_chat`, `semantic_key`, `unit_scale`, `normalized_quantity` (Fraction), `group_rows`, `audit`, and meta field names are defined once.
- **Second-pass fixes:** mixed quantities use exact Fractions and normalized carry; `signal_probe_pass` and `generalization_pass` are separate; coverage repair is bounded by the frozen exposure budget.
- **Review focus:** every P1/P2 issue from the independent re-review has a task or a gate, including `unit_scale` vs `normalized_quantity`, initialization-exposure auditing, rubric/tools mode, PowerShell/direct test entry, and coverage-vs-data.
- **Proportion:** the plan specifies interfaces and gates; it does not inline generated data or training code.

## Progress (2026-12-02)

- Tasks 1–8 are implemented and covered by targeted tests; the GPU-side trainer tests pass.
- Task 4 baseline is frozen in `out/baseline-audit-20261202/`; run1 is labeled **basic joint training**, not a valid multi-capability delivery baseline (tools rolling 24/100, unit probes 0).
- Task 6 produced `data/units-elementary-1k-v1` (canonical, SHA `559dd8…`) and `data/units-elementary-1k-v2` (train-side paraphrase, SHA `6c169b…`); `data/units-elementary-10k-v1` is the expanded structure (SHA `11b751…`).
- Task 9's 55-step 1k probe is recorded in `docs/logs/2026-12-02-unit-course-probe.md`: 867/1,000 unique (86.7%), train-row fit 13%, dev 0; `signal_probe_pass=false`.
- Task 10 diagnostic in `docs/logs/2026-12-02-unit-fit-diagnostics.md`: 500-step 1k reaches 99.8–99.9% train fit but dev 20–30%; 10k/555-step reaches 97.9% overall train fit but dev 20% and transfer 7.0%. After review, the 10k total masks a simple-apply fit of only 87/145 and exposure of 308 (vs 2,663 in 1k); classification is a **clear fit-generalization gap with a directly observed simple/mixed sampling mismatch**, not a proven single mechanism. No candidate is deliverable.
- Next branch is not more mixed rows: first split reports (done via `scripts/analyze_unit_diagnostics.py`), then on the same 10k fix the simple-apply quota and restore its exposure; scheduling and unit-pair expansion are separate experiments.
- Simple-quota control is done (`docs/logs/2026-12-02-unit-simple-quota-experiment.md`): simple exposure 308→2,600, fit 87/145→145/145, dev 2→4/10, transfer strict 27→54, numeric+unit 40→82. It restores fitting opportunity but still fails generalization.
- Unseen-first scheduler control is done (`docs/logs/2026-12-03-unit-unseen-first-scheduler.md`): mixed unseen 17.2%→0%, transfer strict 54→58, numeric+unit 82→88, dev unchanged 4/10; chat/cot each −7, exceeding the 5-point regression gate. Scheduler is a coverage tool, not sufficient for rule generalization; no candidate is deliverable.
- Replay audit (`docs/logs/2026-12-03-unit-scheduler-replay-audit.md`): D/S replay is identical at 24,000 rows, 4/cap/update, 0.555 epoch; S's chat/cot replay losses are lower, so dilution is not the cause. Snapshot chat/cot fluctuate; step500 recovers chat to 37 but cot remains 36 (baseline 42), and unit dev is 5/10; still no delivery.
- Old-capability protection (`docs/logs/2026-12-03-unit-chat-cot-replay-weight.md`): only chat/cot replay weights were set to 2× with all data/quota/scheduler settings unchanged. cot 35→39, chat stays 30 (−7), unit dev 4/10, transfer strict 57 / numeric+unit 89; still no delivery. Weighting fixes cot but not chat; do not treat replay ratio as the single cause.
- Error attribution (`docs/logs/2026-12-03-unit-error-attribution.md`): chat exact 37→30 is entirely 17/17 key-fragment/refusal variants, no content/format/early-stop regression. Unit transfer has ~3% unit-only errors but 25–28% value errors, 35–36% both-wrong, 12–13% no/ambiguous answers; composition has 0/8 numeric conversions correct. The next single factor is basic relation/multi-digit supervision, not composition, capacity, or more mixed data.
- Basic supervision (`docs/logs/2026-12-03-unit-basic-supervision-results.md`): facts themselves reach 48/48 in all three formats, but format controls transfer: raw fact format gives canonical 24/34 but 137/384 no/ambiguous transfer answers; direct format gives transfer numeric+unit 89/384 and no/ambiguous 31/384 but canonical 11/34; both formats give canonical 18/34 and transfer 81/384. No variant passes units; next is multi-digit 6–15 trace/decomposition supervision with a new 16–25 transfer set, as one factor.
- Trace supervision (`docs/logs/2026-12-03-unit-trace-supervision.md`): 6–15 trace rows fit 347/384 at 1,111 steps, but 16–25 unseen transfer is strict 0/480 and numeric+unit 70/480 (14.6%); errors are 209 value, 165 both, 2 unit, 34 no/ambiguous. Trace fit did not produce numeric generalization; format (trace vs direct) also makes strict 0. No candidate passes; next focus is numeric/arithmetic generalization, not capacity or more facts.
- Numeric generalization (`docs/logs/2026-12-03-unit-numeric-generalization.md`): adding a pure 144-row arithmetic source reaches 144/144, but 16–25 unit transfer is 56/480 numeric+unit (11.7%), strict 1/480; the three-source quota also drops trace fit to 261/384 (68%). Pure arithmetic does not bind to unit context; next is joint unit-context arithmetic/curriculum, not more arithmetic rows or capacity.
- Joint arithmetic (`docs/logs/2026-12-03-unit-joint-arithmetic.md`): replacing pure arithmetic with 144 unit-context rows (`16千米是多少个1000米？`) fits 139/144, but 16–25 direct transfer is strict 4/480, numeric+unit 72/480; trace remains diluted at 66.7%. Joint form is essentially tied with trace and increases unit errors; the recipe still fails and needs same-source trace/direct ratio control, not more source types.
- Same-source trace/direct 1:1 ratio (`docs/logs/2026-12-03-unit-format-ratio.md`): 192 trace + 192 direct in one 577-row source fits 550/577 (trace 176/192, direct 182/192). 16–25 direct transfer improves from T1111's strict 0 / numeric 70 to strict 48 / numeric 89; no/ambiguous 29, unit error 3, but value error 255. This is a real structural signal, still far below the unit gate; next single factor is numeric calculation supervision, keeping the 1:1 source.
- Numeric calculation supervision (`docs/logs/2026-12-03-unit-numeric-calc-supervision.md`): add 16–25 trace on 12 unit pairs, hold out the other 12 pairs at 16–25 direct. Held-out strict improves 30/240→38/240, numeric+unit 53/240→76/240, but trace fit drops to 332/432 (76.9%) and value errors remain 125/240. Positive signal, still no delivery; next is restoring trace/calculation exposure to fit without changing the split.
- Calculation exposure (`docs/logs/2026-12-03-unit-calc-exposure.md`): same 817-row source, same 1,111 steps, only simple/mixed quota 5,200/34,796→7,000/32,996. Trace fit 332/432→369/432 (85.4%), held-out strict 38/240→44/240, numeric+unit 76/240→100/240 (41.7%), value errors 125→96. Best unit signal so far, still below gate; next is trace fit ≥95% or finer decomposition, same split.
- Further exposure (`docs/logs/2026-12-03-unit-calc-exposure-10k.md`): simple 10,000 / mixed 29,996; trace fit 393/432 (91.0%), held-out strict 44→46, numeric+unit 100→99 (41.3%), value errors 96→94. Exposure has plateaued; do not keep increasing it blindly. Next is finer decomposition/step supervision within the same split.
- Fine decomposition (`docs/logs/2026-12-03-unit-fine-decomposition.md`): finer 16–25 trace (`16=10+6; 10×1000; 6×1000; add`) at the same 10k exposure fits only 266/432 (61.6%) and held-out strict drops to 24/240, numeric+unit 47/240. Fine steps are not automatically better; they need more exposure or shorter targets. No delivery.
