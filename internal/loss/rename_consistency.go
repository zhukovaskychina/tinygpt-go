package loss

import (
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"math/rand"
	"sort"
	"strings"
	"tinygpt/internal/autograd"
	"tinygpt/internal/data"
	"tinygpt/internal/tokenizer"
)

const RenameConsistencySamplingMode = "rename-consistency-pair-balanced-v1"

type RenameConsistencyPair struct {
	Left  int
	Right int
}

type RenameConsistencyPairGroups map[string][]RenameConsistencyPair

type RenameConsistencyEntry struct {
	index    int
	category string
	answer   string
	entities map[string]struct{}
}

func RenameConsistencyStructure(row data.DialogExample) (string, map[string]struct{}, error) {
	if row.ID == "" || row.Category == "" || row.Question == "" || row.Answer == "" || row.FactScene == "" || row.QuerySubject == "" || row.QueryObject == "" {
		return "", nil, fmt.Errorf("example %s is missing rename-consistency metadata", row.ID)
	}
	if row.Category != "size-label-"+row.Answer || !strings.Contains("\x00是\x00否\x00无法确定\x00", "\x00"+row.Answer+"\x00") {
		return "", nil, fmt.Errorf("example %s requires a canonical size category and answer", row.ID)
	}
	var scene []json.RawMessage
	if err := json.Unmarshal([]byte(row.FactScene), &scene); err != nil || len(scene) != 2 {
		return "", nil, fmt.Errorf("example %s has an invalid single-fact scene", row.ID)
	}
	var task string
	var edges [][]string
	if err := json.Unmarshal(scene[0], &task); err != nil || task != "size" {
		return "", nil, fmt.Errorf("example %s is not a size-relation scene", row.ID)
	}
	if err := json.Unmarshal(scene[1], &edges); err != nil || len(edges) != 1 || len(edges[0]) != 2 || edges[0][0] == "" || edges[0][1] == "" || edges[0][0] == edges[0][1] {
		return "", nil, fmt.Errorf("example %s must contain exactly one directed size fact", row.ID)
	}
	factSubject, factObject := edges[0][0], edges[0][1]
	ids := map[string]int{factSubject: 0, factObject: 1}
	nextID := 2
	canonicalID := func(entity string) int {
		if id, ok := ids[entity]; ok {
			return id
		}
		id := nextID
		nextID++
		ids[entity] = id
		return id
	}
	querySubjectID := canonicalID(row.QuerySubject)
	queryObjectID := canonicalID(row.QueryObject)
	if querySubjectID == queryObjectID {
		return "", nil, fmt.Errorf("example %s asks a self-comparison", row.ID)
	}
	question := row.Question
	if len(row.Messages) != 2 || row.Messages[0].Role != "user" || row.Messages[0].Content != question {
		return "", nil, fmt.Errorf("example %s question metadata does not match the user message", row.ID)
	}
	if row.Messages[1].Role != "assistant" || row.Messages[1].Content != "答案："+row.Answer+"。" {
		return "", nil, fmt.Errorf("example %s must use the unchanged direct answer target", row.ID)
	}
	entityNames := make([]string, 0, len(ids))
	for entity := range ids {
		entityNames = append(entityNames, entity)
	}
	sort.Slice(entityNames, func(i, j int) bool {
		if len(entityNames[i]) != len(entityNames[j]) {
			return len(entityNames[i]) > len(entityNames[j])
		}
		return entityNames[i] < entityNames[j]
	})
	for _, entity := range entityNames {
		question = strings.ReplaceAll(question, entity, fmt.Sprintf("<e%d>", ids[entity]))
	}
	structure, err := json.Marshal(struct {
		Task                 string `json:"task"`
		FactSubject          int    `json:"fact_subject"`
		FactObject           int    `json:"fact_object"`
		QuerySubject         int    `json:"query_subject"`
		QueryObject          int    `json:"query_object"`
		Answer               string `json:"answer"`
		NormalizedUserPrompt string `json:"normalized_user_prompt"`
	}{task, 0, 1, querySubjectID, queryObjectID, row.Answer, question})
	if err != nil {
		return "", nil, err
	}
	entitySet := make(map[string]struct{}, len(ids))
	for entity := range ids {
		entitySet[entity] = struct{}{}
	}
	return string(structure), entitySet, nil
}

func BuildRenameConsistencyPairs(rows []data.DialogExample) (RenameConsistencyPairGroups, []string, string, error) {
	type signatureRows struct {
		category string
		entries  []RenameConsistencyEntry
	}
	byCategory := map[string]map[string]*signatureRows{}
	ids := make(map[string]struct{}, len(rows))
	for index, row := range rows {
		if _, exists := ids[row.ID]; exists {
			return nil, nil, "", fmt.Errorf("duplicate example id %q in rename-consistency data", row.ID)
		}
		ids[row.ID] = struct{}{}
		structure, entities, err := RenameConsistencyStructure(row)
		if err != nil {
			return nil, nil, "", err
		}
		if byCategory[row.Category] == nil {
			byCategory[row.Category] = map[string]*signatureRows{}
		}
		group := byCategory[row.Category][structure]
		if group == nil {
			group = &signatureRows{category: row.Category}
			byCategory[row.Category][structure] = group
		}
		group.entries = append(group.entries, RenameConsistencyEntry{index: index, category: row.Category, answer: row.Answer, entities: entities})
	}

	categories := make([]string, 0, len(byCategory))
	for category := range byCategory {
		categories = append(categories, category)
	}
	sort.Strings(categories)
	pairs := make(RenameConsistencyPairGroups, len(categories))
	hash := sha256.New()
	for _, category := range categories {
		signatures := make([]string, 0, len(byCategory[category]))
		for signature := range byCategory[category] {
			signatures = append(signatures, signature)
		}
		sort.Strings(signatures)
		for _, signature := range signatures {
			entries := byCategory[category][signature].entries
			used := make([]bool, len(entries))
			for left := range entries {
				if used[left] {
					continue
				}
				for right := left + 1; right < len(entries); right++ {
					if used[right] || !RenameEntitiesDisjoint(entries[left].entities, entries[right].entities) {
						continue
					}
					pair := RenameConsistencyPair{Left: entries[left].index, Right: entries[right].index}
					pairs[category] = append(pairs[category], pair)
					used[left], used[right] = true, true
					fmt.Fprintf(hash, "%s\t%s\t%s\n", category, rows[pair.Left].ID, rows[pair.Right].ID)
					break
				}
			}
		}
		if len(pairs[category]) == 0 {
			return nil, nil, "", fmt.Errorf("category %q has no isomorphic examples with disjoint entity names", category)
		}
	}
	return pairs, categories, fmt.Sprintf("%x", hash.Sum(nil)), nil
}

func RenameEntitiesDisjoint(left, right map[string]struct{}) bool {
	for entity := range left {
		if _, overlap := right[entity]; overlap {
			return false
		}
	}
	return true
}

func SampleRenameConsistencyPair(rng *rand.Rand, pairs RenameConsistencyPairGroups, categories []string) RenameConsistencyPair {
	category := categories[rng.Intn(len(categories))]
	group := pairs[category]
	return group[rng.Intn(len(group))]
}

func CountRenameConsistencyPairs(pairs RenameConsistencyPairGroups) int {
	count := 0
	for _, categoryPairs := range pairs {
		count += len(categoryPairs)
	}
	return count
}

func DirectAnswerDecisionPosition(tok *tokenizer.Tokenizer, ids []int, answer string) (int, int, error) {
	marker, err := tok.Encode("答案：")
	if err != nil {
		return 0, 0, err
	}
	answerTokens, err := tok.Encode(answer)
	if err != nil || len(marker) == 0 || len(answerTokens) == 0 {
		return 0, 0, fmt.Errorf("missing direct answer marker or value")
	}
	markerStart := -1
	for i := 0; i+len(marker) <= len(ids); i++ {
		match := true
		for j := range marker {
			if ids[i+j] != marker[j] {
				match = false
				break
			}
		}
		if match {
			markerStart = i
		}
	}
	answerStart := markerStart + len(marker)
	if markerStart < 0 || answerStart+len(answerTokens) > len(ids) {
		return 0, 0, fmt.Errorf("direct answer span not found")
	}
	for i, token := range answerTokens {
		if ids[answerStart+i] != token {
			return 0, 0, fmt.Errorf("answer metadata does not match direct target")
		}
	}
	return answerStart - 1, answerTokens[0], nil
}

func SymmetricRenameConsistencyKL(t *autograd.Tape, leftLogits, rightLogits []*autograd.Value) (*autograd.Value, error) {
	if len(leftLogits) == 0 || len(leftLogits) != len(rightLogits) {
		return nil, fmt.Errorf("rename consistency requires equal non-empty vocab logits")
	}
	leftLogP, leftP, err := TapeLogSoftmax(t, leftLogits)
	if err != nil {
		return nil, err
	}
	rightLogP, rightP, err := TapeLogSoftmax(t, rightLogits)
	if err != nil {
		return nil, err
	}
	loss := &autograd.Value{}
	for i := range leftP {
		probabilityDifference := t.Add(leftP[i], t.Scale(rightP[i], -1))
		logProbabilityDifference := t.Add(leftLogP[i], t.Scale(rightLogP[i], -1))
		loss = t.Add(loss, t.Scale(t.Mul(probabilityDifference, logProbabilityDifference), 0.5))
	}
	if !autograd.Finite(loss.Data) || loss.Data < -1e-10 {
		return nil, fmt.Errorf("rename consistency KL is invalid: %g", loss.Data)
	}
	if loss.Data < 0 {
		return &autograd.Value{}, nil
	}
	return loss, nil
}

func TapeLogSoftmax(t *autograd.Tape, logits []*autograd.Value) ([]*autograd.Value, []*autograd.Value, error) {
	for i, logit := range logits {
		if logit == nil || !autograd.Finite(logit.Data) {
			return nil, nil, fmt.Errorf("non-finite vocabulary logit at %d", i)
		}
	}
	_, sum, shift := t.SumExpShifted(logits)
	logNormalizer := t.AddScalar(t.Log(sum), shift)
	logP, probability := make([]*autograd.Value, len(logits)), make([]*autograd.Value, len(logits))
	for i, logit := range logits {
		logP[i] = t.Add(logit, t.Scale(logNormalizer, -1))
		probability[i] = t.Exp(logP[i])
	}
	return logP, probability, nil
}
