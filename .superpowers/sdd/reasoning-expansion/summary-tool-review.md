# Offline diagnostic summary review

**PASS.** The sole finding from the first review is resolved. Each result now contributes to its `family-depth/<difficulty>/<proof_depth>` cell as well as the existing overall, family, depth and label counts.

An independent four-row synthetic check produced identical marginal counts for two different assignments of correct answers. Their `family-depth/two/2` results were 1/1 and 0/1, as expected.

The earlier review independently reproduced the step-1000 dev counterfactual pair counts, verified parent-based matching with shuffled rows, checked changed and exact-control denominators, and confirmed that a changed greedy output on an identical input raises an error. The re-review used only the synthetic fixture and current aggregation code. No sealed predictions were accessed.
