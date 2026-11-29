# Phase B, scoped re-review of v2

**All five original findings addressed. Specification PASS and engineering quality PASS for freezing this diagnostic dataset and its evaluator.** I found no regression attributable to these corrections.

| Original finding | Independent verification |
| --- | --- |
| Size endpoint shortcut | Recomputed the best possible per-signature majority using only the subject/object roles of the two entities. Its upper bounds are 40/96 train, 40/96 dev and 232/528 sealed. Both counterfactual worlds remain in the same cohort. Every one of the 8 train, 8 dev and 44 sealed cohorts contains a matched query with different truth under the changed facts. |
| Final-candidate information shortcut | Candidate display order and survivor selection use independent permutations. Holding a list and query fixed, siblings change which location is excluded. The aggregate audit found matched truth changes in all 8 train, 8 dev and 68 sealed information cohorts. In the sealed elimination questions, two-choice survivor positions contribute 56/56 rows and three-choice positions 44/28/36. Both polarities are queried. |
| Strict direct output | Only direct evaluation selects raw decoder output. CLI and default proof evaluation keep the previous trimming behavior. The saved-model regression generated a leading tab and a trailing space, reached a real newline stop, preserved the raw string in its evaluation report and correctly failed strict scoring. |
| Incomplete scene metric | Expected counts come from all rows in the supplied cases file before filters. Both one-row filter runs reported one partial scene and zero complete or wholly correct scenes. A mixed fixture with differing outcomes correctly distinguished complete-success, complete-failure, partially evaluated and untouched groups. |
| Deep acceptance denominators | Recounted actual per-query depth within its named family. Size has 104 depth-two and 104 depth-three questions. Information has 100 and 100. Those denominators count distinct questions, including related queries in a cohort. The corresponding number of independent cohorts per named family is 13 for size and 25 for information. |

The independently computed v2 manifest SHA256 is `cfa8e975a27183edaa8daa49ab17ed6900212956689bf44b267510be627edc9a`. All 24 JSONL digests match it. I checked the paired input-change flags against actual question equality, and each derivative's parent, cohort and label against its base record. These checks used aggregate outputs only.

Fresh focused command, Go 1.27.2 on Windows:

```powershell
& 'C:/Users/zx187/go/go1.27.2/bin/go.exe' test . -run '^(TestDirectEvalGeneratedWhitespaceAndPartialScenes|TestCompleteAndPartialSceneConsistency)$' -count=1 -v
```

Exit 0, `ok tinygpt 0.697s`. I also inspected the packaged fix, live owning files and before/after evidence in the fix report. This verifies data and scoring behavior. Model accuracy and transfer to new reasoning patterns require separate experiments.
