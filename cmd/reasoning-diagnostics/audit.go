package main

import (
	"fmt"
	"strings"
)

// These audits only inspect offline examples. The endpoint majority is an
// optimistic bound for any classifier that observes just the two endpoint roles.
type splitAudit struct {
	Rows                  int                       `json:"rows"`
	Cohorts               int                       `json:"independent_cohorts"`
	Worlds                int                       `json:"distinct_fact_worlds"`
	Labels                map[string]int            `json:"labels"`
	Depths                map[string]map[int]int    `json:"family_actual_depth_counts"`
	EndpointRoles         map[string]map[string]int `json:"endpoint_role_labels,omitempty"`
	EndpointMajority      int                       `json:"endpoint_majority_correct,omitempty"`
	SurvivorPositions     map[string]map[string]int `json:"deep_length_position_labels,omitempty"`
	CounterfactualCohorts int                       `json:"cohorts_with_matched_query_truth_change"`
}

func auditSplit(task, split string, rows []record) (splitAudit, error) {
	a := splitAudit{Rows: len(rows), Labels: map[string]int{}, Depths: map[string]map[int]int{}, EndpointRoles: map[string]map[string]int{}, SurvivorPositions: map[string]map[string]int{}}
	worlds, cohorts, changes := map[string]bool{}, map[string]bool{}, map[string]bool{}
	firstAnswer := map[string]string{}
	for _, r := range rows {
		worlds[r.FactScene], cohorts[r.Group] = true, true
		a.Labels[r.Answer]++
		if a.Depths[r.Difficulty] == nil {
			a.Depths[r.Difficulty] = map[int]int{}
		}
		a.Depths[r.Difficulty][r.ProofDepth]++
		key := fmt.Sprintf("%s/%s/%s/%t", r.Group, r.QueryA, r.QueryB, r.Negated)
		if task == "size" {
			role := func(e string) string {
				out, in := false, false
				for _, fact := range r.Facts {
					left, right, _ := strings.Cut(strings.TrimSuffix(fact, "大。"), "比")
					out = out || left == e
					in = in || right == e
				}
				switch {
				case in && out:
					return "interior"
				case out:
					return "source"
				case in:
					return "sink"
				default:
					return "absent"
				}
			}
			sig := role(r.QueryA) + "/" + role(r.QueryB)
			key += "/" + sig
			increment(a.EndpointRoles, sig, r.Answer)
		} else {
			for _, fact := range r.Facts {
				options, exists := strings.CutPrefix(fact, r.QueryA+"只能在")
				if !exists {
					continue
				}
				options = strings.TrimSuffix(options, "。")
				key += "/" + options
				if r.ProofDepth < 2 {
					continue
				}
				choices := strings.Split(options, "或")
				for i, choice := range choices {
					if choice == r.QueryB {
						increment(a.SurvivorPositions, fmt.Sprintf("%d/position-%d", len(choices), i+1), r.Answer)
					}
				}
			}
		}
		if previous, ok := firstAnswer[key]; ok && previous != r.Answer {
			changes[r.Group] = true
		} else {
			firstAnswer[key] = r.Answer
		}
	}
	a.Cohorts, a.Worlds, a.CounterfactualCohorts = len(cohorts), len(worlds), len(changes)
	if a.Cohorts != a.CounterfactualCohorts || a.Worlds != 2*a.Cohorts {
		return a, fmt.Errorf("missing grouped counterfactual in %s/%s", task, split)
	}
	if 3*a.Labels["是"] != len(rows) || 3*a.Labels["否"] != len(rows) || 3*a.Labels["无法确定"] != len(rows) {
		return a, fmt.Errorf("unbalanced answers")
	}
	if task == "size" {
		for _, counts := range a.EndpointRoles {
			best := 0
			for _, n := range counts {
				best = max(best, n)
			}
			a.EndpointMajority += best
		}
		if a.EndpointMajority*3 > len(rows)*2 || len(a.EndpointRoles["interior/interior"]) != 3 || a.EndpointRoles["source/sink"]["无法确定"] == 0 || a.EndpointRoles["sink/source"]["无法确定"] == 0 {
			return a, fmt.Errorf("size endpoint role shortcut or missing counterexample")
		}
	}
	if split == "test" {
		for _, family := range []string{"basic", "variation"} {
			total := 0
			for _, n := range a.Depths[family] {
				total += n
			}
			if total < 100 {
				return a, fmt.Errorf("sealed family %s only %d cases", family, total)
			}
		}
		if a.Depths["two"][2] < 100 || a.Depths["three"][3] < 100 {
			return a, fmt.Errorf("insufficient true-depth holdouts")
		}
		if task == "information" {
			for _, n := range []int{2, 3} {
				for i := 1; i <= n; i++ {
					if len(a.SurvivorPositions[fmt.Sprintf("%d/position-%d", n, i)]) != 2 {
						return a, fmt.Errorf("incomplete survivor coverage %d/%d", n, i)
					}
				}
			}
		}
	}
	return a, nil
}

func increment(table map[string]map[string]int, key, label string) {
	if table[key] == nil {
		table[key] = map[string]int{}
	}
	table[key][label]++
}
