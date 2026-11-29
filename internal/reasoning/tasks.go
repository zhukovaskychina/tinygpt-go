// Package reasoning is an offline data generator and oracle, never used by Reply.
package reasoning

import (
	"fmt"
	"sort"
	"strings"
)

const Unknown = "无法确定"

type Action struct{ Kind, Person, Object, Place string }
type World struct{ People, Places, Holders map[string]string }

func NewWorld() *World { return &World{map[string]string{}, map[string]string{}, map[string]string{}} }
func (w *World) Apply(a Action) error {
	switch a.Kind {
	case "move":
		w.People[a.Person] = a.Place
	case "take":
		if w.People[a.Person] == "" || w.Places[a.Object] != w.People[a.Person] || w.Holders[a.Object] != "" {
			return fmt.Errorf("illegal take")
		}
		w.Holders[a.Object] = a.Person
	case "drop":
		if w.Holders[a.Object] != a.Person || w.People[a.Person] == "" {
			return fmt.Errorf("illegal drop")
		}
		w.Places[a.Object] = w.People[a.Person]
		delete(w.Holders, a.Object)
	default:
		return fmt.Errorf("unknown action")
	}
	return nil
}
func (w *World) Where(object string) string {
	place := w.Places[object]
	if holder := w.Holders[object]; holder != "" {
		place = w.People[holder]
	}
	if place == "" {
		return Unknown
	}
	return place
}

type Edge struct{ Greater, Lesser string }

func Compare(edges []Edge, a, b string) (string, error) {
	graph := map[string][]string{}
	for _, e := range edges {
		graph[e.Greater] = append(graph[e.Greater], e.Lesser)
	}
	state := map[string]int{}
	var visit func(string) bool
	visit = func(v string) bool {
		if state[v] == 1 {
			return false
		}
		if state[v] == 2 {
			return true
		}
		state[v] = 1
		for _, n := range graph[v] {
			if !visit(n) {
				return false
			}
		}
		state[v] = 2
		return true
	}
	for v := range graph {
		if !visit(v) {
			return "", fmt.Errorf("cyclic comparison")
		}
	}
	var reachable func(string, string, map[string]bool) bool
	reachable = func(v, target string, seen map[string]bool) bool {
		if v == target {
			return true
		}
		if seen[v] {
			return false
		}
		seen[v] = true
		for _, n := range graph[v] {
			if reachable(n, target, seen) {
				return true
			}
		}
		return false
	}
	if a == b {
		return "否", nil
	}
	if reachable(a, b, map[string]bool{}) {
		return "是", nil
	}
	if reachable(b, a, map[string]bool{}) {
		return "否", nil
	}
	return Unknown, nil
}

// possibilities is explicitly exhaustive only for a disjunction/known location.
func Locate(possibilities []string, excluded, query string) string {
	if query == excluded {
		return "否"
	}
	if len(possibilities) == 0 {
		return Unknown
	}
	for _, p := range possibilities {
		if p == query {
			if len(possibilities) == 1 {
				return "是"
			}
			return Unknown
		}
	}
	return "否"
}
func EdgeKey(edges []Edge) string {
	parts := make([]string, len(edges))
	for i, e := range edges {
		parts[i] = e.Greater + ">" + e.Lesser
	}
	sort.Strings(parts)
	return strings.Join(parts, ",")
}
