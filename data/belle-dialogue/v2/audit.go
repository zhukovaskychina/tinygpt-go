//go:build ignore

// Offline structural/token-length audit and explicit preview quarantine.
package main

import (
	"bufio"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"unicode/utf8"
)

var exclusions = map[string]string{
	"belle-635bc9de781296478e16": "Preview: malformed travel/medication advice; unsuitable as a clean child-dialogue target",
	"belle-14afdb48800488f50874": "Preview: calls a lion king of the desert; factual/content quality failure",
	"belle-dabbcfdd7774a0b15b1c": "Preview: adult romance narrative; outside the chosen child-dialogue scope",
	"belle-36d6fc9609c777c001e8": "Preview: recommends dangerous/stimulating sports; outside the chosen child-dialogue scope",
}

type msg struct {
	Role    string `json:"role"`
	Content string `json:"content"`
}
type rec struct {
	ID       string `json:"id"`
	Messages []msg  `json:"messages"`
	Group    string `json:"conversation_group"`
	Turns    int    `json:"turns"`
	Runes    int    `json:"content_runes"`
}
type cp struct {
	Vocabulary   string `json:"vocabulary"`
	ByteFallback bool   `json:"byte_fallback"`
}
type persona struct {
	Name   string `json:"name"`
	City   string `json:"city"`
	Grade  string `json:"grade"`
	Father string `json:"father"`
}

func sha(b []byte) string { h := sha256.Sum256(b); return hex.EncodeToString(h[:]) }
func main() {
	src := flag.String("source-dir", "", "v2 selected folder")
	out := flag.String("out", "", "new candidate folder")
	model := flag.String("model", "", "checkpoint for encoding length audit only")
	person := flag.String("persona", "", "persona JSON")
	flag.Parse()
	if e := run(*src, *out, *model, *person); e != nil {
		fmt.Fprintln(os.Stderr, e)
		os.Exit(1)
	}
}
func run(src, out, model, person string) error {
	if src == "" || out == "" || model == "" || person == "" {
		return fmt.Errorf("missing flags")
	}
	if _, e := os.Stat(out); e == nil {
		return fmt.Errorf("refusing to overwrite %s", out)
	} else if !os.IsNotExist(e) {
		return e
	}
	modelBytes, e := os.ReadFile(model)
	if e != nil {
		return e
	}
	var checkpoint cp
	if e = json.Unmarshal(modelBytes, &checkpoint); e != nil {
		return e
	}
	if !checkpoint.ByteFallback {
		return fmt.Errorf("this audit expects the current byte-fallback checkpoint")
	}
	vocab := map[rune]bool{}
	for _, r := range checkpoint.Vocabulary {
		vocab[r] = true
	}
	pb, e := os.ReadFile(person)
	if e != nil {
		return e
	}
	var p persona
	if e = json.Unmarshal(pb, &p); e != nil {
		return e
	}
	prefix := fmt.Sprintf("角色：我叫%s，在%s上小学%s。我爸爸叫%s。\n", p.Name, p.City, p.Grade, p.Father)
	tokenCount := func(s string) int {
		n := 0
		for _, r := range s {
			if vocab[r] {
				n++
			} else {
				n += utf8.RuneLen(r)
			}
		}
		return n
	}
	if e = os.MkdirAll(out, 0755); e != nil {
		return e
	}
	groups, ids := map[string]bool{}, map[string]bool{}
	foundExcluded := map[string]string{}
	files := map[string]any{}
	turns := map[int]int{}
	maxContent, maxMessageTokens, maxEncoded := 0, 0, 0
	over128, maxRecordOver512 := 0, 0
	allMessageCount, allFallbackRunes, allRunes := 0, 0, 0
	trainChars := map[rune]int{}
	trainingFallbackChars := map[rune]int{}
	for _, name := range []string{"train.jsonl", "dev.jsonl", "source-holdout.jsonl"} {
		b, e := os.ReadFile(filepath.Join(src, name))
		if e != nil {
			return e
		}
		sc := bufio.NewScanner(strings.NewReader(string(b)))
		sc.Buffer(make([]byte, 65536), 1<<20)
		var kept []byte
		count, excluded := 0, 0
		for sc.Scan() {
			line := sc.Bytes()
			var r rec
			if e = json.Unmarshal(line, &r); e != nil {
				return e
			}
			if why, ok := exclusions[r.ID]; ok {
				if name != "train.jsonl" {
					return fmt.Errorf("preview quarantine unexpectedly touched %s", name)
				}
				foundExcluded[r.ID] = why
				excluded++
				continue
			}
			if r.ID == "" || r.Group == "" || ids[r.ID] || groups[r.Group] {
				return fmt.Errorf("empty/duplicate/leaked ID/group %s", r.ID)
			}
			ids[r.ID] = true
			groups[r.Group] = true
			if len(r.Messages) < 4 || len(r.Messages) > 8 || len(r.Messages)%2 != 0 {
				return fmt.Errorf("invalid turn count %s", r.ID)
			}
			total := 0
			fullTokens := 1 + tokenCount(prefix) + 1
			for i, m := range r.Messages {
				role, label := "user", "问："
				if i%2 == 1 {
					role, label = "assistant", "答："
				}
				n := utf8.RuneCountInString(m.Content)
				if m.Role != role || n < 2 || n > 100 || strings.ContainsAny(m.Content, "\r\n") || !utf8.ValidString(m.Content) || strings.ContainsRune(m.Content, '\uFFFD') {
					return fmt.Errorf("invalid message %s/%d", r.ID, i)
				}
				total += n
				allMessageCount++
				mt := tokenCount(m.Content)
				if mt > maxMessageTokens {
					maxMessageTokens = mt
				}
				if role == "assistant" && mt+1 > 128 {
					over128++
				}
				fullTokens += tokenCount(label + m.Content + "\n")
				for _, c := range m.Content {
					allRunes++
					if !vocab[c] {
						allFallbackRunes++
					}
					if name == "train.jsonl" {
						trainChars[c]++
						if !vocab[c] {
							trainingFallbackChars[c]++
						}
					}
				}
			}
			if total > 300 || total != r.Runes || len(r.Messages)/2 != r.Turns {
				return fmt.Errorf("bad recorded size %s", r.ID)
			}
			if fullTokens > 4096 {
				return fmt.Errorf("actual encoded dialogue exceeds 4K: %s", r.ID)
			}
			if fullTokens > 512 {
				maxRecordOver512++
			}
			if fullTokens > maxEncoded {
				maxEncoded = fullTokens
			}
			if total > maxContent {
				maxContent = total
			}
			turns[r.Turns]++
			kept = append(kept, line...)
			kept = append(kept, '\n')
			count++
		}
		if e = sc.Err(); e != nil {
			return e
		}
		if e = os.WriteFile(filepath.Join(out, name), kept, 0644); e != nil {
			return e
		}
		files[name] = map[string]any{"rows": count, "sha256": sha(kept), "excluded_known_preview_groups": excluded}
	}
	if len(foundExcluded) != len(exclusions) {
		return fmt.Errorf("not all preview exclusions were found")
	}
	type charFreq struct {
		Character   string `json:"character"`
		Occurrences int    `json:"occurrences"`
	}
	freq := []charFreq{}
	for c, n := range trainingFallbackChars {
		freq = append(freq, charFreq{string(c), n})
	}
	sort.Slice(freq, func(i, j int) bool {
		if freq[i].Occurrences != freq[j].Occurrences {
			return freq[i].Occurrences > freq[j].Occurrences
		}
		return freq[i].Character < freq[j].Character
	})
	if len(freq) > 30 {
		freq = freq[:30]
	}
	report := map[string]any{"status": "PASS-STRUCTURE-ONLY; automatic candidates, not semantic approval", "source_selected_manifest": "../selected/manifest.json", "files": files, "retained_unique_groups": len(groups), "turn_distribution": turns, "max_content_runes": maxContent, "baseline_model": model, "baseline_model_sha256": sha(modelBytes), "model_forward_or_training_executed": false, "encoding_rule": "1 token for a vocabulary rune, otherwise UTF-8 byte tokens; exact current persona/问：/答：/newline/BOS/EOS lengths", "max_full_encoded_dialogue_tokens": maxEncoded, "records_over_512_encoded_tokens": maxRecordOver512, "max_message_content_tokens": maxMessageTokens, "assistant_messages_exceeding_default_128_with_stop": over128, "message_count": allMessageCount, "content_runes": allRunes, "fallback_rune_occurrences": allFallbackRunes, "distinct_training_characters": len(trainChars), "distinct_training_characters_using_fallback": len(trainingFallbackChars), "training_only_fallback_top30": freq, "known_preview_exclusions": foundExcluded, "semantic_review": "Only 12 v2 train-preview dialogues were read; four groups excluded; remaining records have NOT been fully human verified", "source_holdout_note": "Technical integrity/encoding audit only; this is not an independent gold benchmark"}
	rb, e := json.MarshalIndent(report, "", "  ")
	if e != nil {
		return e
	}
	if e = os.WriteFile(filepath.Join(out, "audit.json"), append(rb, '\n'), 0644); e != nil {
		return e
	}
	fmt.Println(string(rb))
	return nil
}
