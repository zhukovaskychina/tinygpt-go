package main

import (
	"fmt"
	"math/rand"
	"sort"
	"strings"
)

func developerSeenWords(rows []sample) []sample {
	out := make([]sample, len(rows))
	for i, s := range rows {
		q := s.Question
		switch s.Task {
		case "position":
			obj := strings.Split(s.Group, "/")[2]
			q = strings.Replace(q, "现在"+obj+"在哪个地方？", obj+"现在在哪里？", 1)
		case "size":
			q = strings.Replace(q, "根据这些信息，", "", 1)
		case "information":
			q = strings.Replace(q, "按前面的信息，", "", 1)
		}
		s.ID += "-seen-words"
		s.Question = q
		s.Template = 0
		s.Messages = []message{{"user", q}, s.Messages[1]}
		out[i] = s
	}
	return out
}

func canonicalRenamedGroup(group string) string {
	if strings.HasPrefix(group, "size/") {
		edges := strings.Split(strings.TrimPrefix(group, "size/"), ",")
		sort.Strings(edges)
		return "size/" + strings.Join(edges, ",")
	}
	if strings.HasPrefix(group, "information/") {
		parts := strings.Split(group, "/")
		locations := strings.Fields(strings.Trim(parts[2], "[]"))
		sort.Strings(locations)
		parts[2] = "[" + strings.Join(locations, " ") + "]"
		return strings.Join(parts, "/")
	}
	return group
}

// Paired offline interventions; none of these files is ever loaded by training.
func ablations(rows []sample) (map[string][]sample, error) {
	out := map[string][]sample{"ablation-no-noise.jsonl": {}, "ablation-seen-words.jsonl": {}, "ablation-renamed.jsonl": {}}
	rng := rand.New(rand.NewSource(20261128))
	for _, original := range rows {
		if original.Difficulty != "variation" {
			continue
		}
		makeCase := func(suffix, question, answer, group, trace string) sample {
			s := original
			s.ID += "-" + suffix
			s.Difficulty = "variation_" + suffix
			s.Category = s.Task + "-" + s.Difficulty
			s.Question = question
			s.Answer = answer
			s.Group = group
			s.Trace = trace
			if suffix == "seen_words" {
				s.Template = 0
			}
			s.Messages = []message{{"user", question}, {"assistant", "推导：" + trace + "；答案：" + answer + "。"}}
			return s
		}
		parts := strings.Split(original.Group, "/")
		mainPerson := ""
		if original.Task != "size" {
			mainPerson = parts[1]
		}
		noNoise := original.Question
		for _, p := range people {
			if p == mainPerson {
				continue
			}
			for _, place := range places {
				noNoise = strings.ReplaceAll(noNoise, p+"在"+place+"。", "")
				noNoise = strings.ReplaceAll(noNoise, p+"不在"+place+"。", "")
			}
		}
		if original.Task == "size" {
			core := map[string]bool{}
			for _, edge := range strings.Split(strings.TrimPrefix(original.Group, "size/"), ",") {
				core[edge] = true
			}
			for _, a := range objects {
				for _, b := range objects {
					if !core[a+">"+b] {
						noNoise = strings.ReplaceAll(noNoise, a+"比"+b+"大。", "")
					}
				}
			}
		}
		out["ablation-no-noise.jsonl"] = append(out["ablation-no-noise.jsonl"], makeCase("no_noise", noNoise, original.Answer, original.Group, original.Trace))
		words := original.Question
		switch original.Task {
		case "position":
			obj := parts[2]
			words = strings.Replace(words, "最后，"+obj+"留在哪个地点？", obj+"现在在哪里？", 1)
		case "size":
			words = strings.Replace(words, "只看前面的话，请判断：根据这些信息，", "", 1)
		case "information":
			words = strings.Replace(words, "只根据已知条件，请回答：按前面的信息，", "", 1)
		}
		if words == original.Question {
			return nil, fmt.Errorf("missing variation query marker: %s", original.ID)
		}
		out["ablation-seen-words.jsonl"] = append(out["ablation-seen-words.jsonl"], makeCase("seen_words", words, original.Answer, original.Group, original.Trace))
		found := false
		for attempt := 0; attempt < 1000; attempt++ {
			pairs := []string{}
			for _, domain := range [][]string{people, objects, places} {
				permutation := rng.Perm(len(domain))
				for i, name := range domain {
					pairs = append(pairs, name, domain[permutation[i]])
				}
			}
			rename := strings.NewReplacer(pairs...)
			group := canonicalRenamedGroup(rename.Replace(original.Group))
			if group == original.Group || split(group) != "test" {
				continue
			}
			out["ablation-renamed.jsonl"] = append(out["ablation-renamed.jsonl"], makeCase("renamed", rename.Replace(original.Question), rename.Replace(original.Answer), group, rename.Replace(original.Trace)))
			found = true
			break
		}
		if !found {
			return nil, fmt.Errorf("cannot find held-out entity renaming")
		}
	}
	return out, nil
}
