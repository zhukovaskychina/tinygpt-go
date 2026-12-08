"""Training-only change in native first-answer log odds for identical printed queries."""
from dataclasses import dataclass
import json


@dataclass(frozen=True)
class Pair:
    before: int
    after: int


def require(condition, message):
    if not condition:
        raise ValueError(message)


def training_pairs(source, scenes):
    require(source.name == "train.jsonl", "pair objective requires graph train.jsonl")
    with source.open(encoding="utf8") as fp:
        rows = [json.loads(line) for line in fp]
    registry = {}
    for group in scenes:
        name = group["scene"]
        require(name.startswith("k2-train-") and name not in registry, "unexpected train scene ID")
        pairs = []
        for rep in ("base", "augmented"):
            cells = {}
            for index in group["representations"][rep]:
                row = rows[index]
                world, cell = row["world"], row["cell"]
                expected_id = "/".join((name, rep, world, cell))
                require(row["id"] == expected_id and row["scene"] == name and row["representation"] == rep,
                        "wrong physical training row or representation")
                require((world, cell) not in cells, "duplicate surface decision")
                cells[world, cell] = index
            require(len(cells) == 6, "incomplete graph representation")
            changed = []
            for (world, cell), before in cells.items():
                if world != "base":
                    continue
                after = cells["cut", cell]
                old, new = rows[before], rows[after]
                query0 = old["messages"][0]["content"].rsplit("。", 1)
                query1 = new["messages"][0]["content"].rsplit("。", 1)
                require(len(query0) == len(query1) == 2 and query0[1] == query1[1] and
                        query0[1].endswith("？") and query0[0] != query1[0],
                        "paired rows must print identical queries and different evidence")
                if old["answer"] != new["answer"]:
                    changed.append(Pair(before, after))
            require(len(changed) == 2, "expected two independent changed cells per representation")
            pairs.extend(changed)
        registry[name] = tuple(pairs)
    return registry


def margins(torch, decision_logits, before_tokens, after_tokens, margin):
    """Rows are interleaved before/after; both token IDs belong to each original full vocabulary."""
    group = torch.arange(before_tokens.numel(), device=decision_logits.device)
    before, after = decision_logits[0::2], decision_logits[1::2]
    old_odds = before[group, after_tokens] - before[group, before_tokens]
    new_odds = after[group, after_tokens] - after[group, before_tokens]
    improvement = new_odds - old_odds
    return torch.nn.functional.softplus(margin - improvement), improvement


def prefixes(torch, graph, targets, indices, device, eos):
    """Keep the native prompt through 答案：. The next token is scored, never included in input."""
    columns = [targets[i][0] for i in indices]
    padded = torch.full((len(indices), max(columns) + 1), eos, dtype=torch.long)
    token_ids = []
    for j, (i, column) in enumerate(zip(indices, columns)):
        start, end = graph.offsets[i:i+2]
        native_id = targets[i][1]
        require(0 <= column and start+column+1 < end and graph.mask[start+column+1] and
                graph.ids[start+column+1] == native_id, "wrong native first-answer offset")
        padded[j, :column+1] = torch.tensor(graph.ids[start:start+column+1], dtype=torch.long)
        token_ids.append(native_id)
    return padded.to(device), torch.tensor(columns, device=device), torch.tensor(token_ids, device=device)


def backward_pairs(torch, model, graph, targets, pairs, device, eos, weight, margin):
    """Separate forward passes keep gradient memory bounded while preserving K's original LM batches."""
    require(weight > 0 and len(pairs) == 8, "expected eight changed train pairs per K update")
    contributions = []
    observations = []
    for offset in range(0, len(pairs), 4):
        chunk = pairs[offset:offset+4]
        indices = [i for p in chunk for i in (p.before, p.after)]
        padded, columns, token_ids = prefixes(torch, graph, targets, indices, device, eos)
        require(all(targets[p.before][1] != targets[p.after][1] for p in chunk), "gold IDs must change")
        with torch.autocast("cuda", dtype=torch.bfloat16, enabled=device == "cuda"):
            native = model(padded)[torch.arange(len(indices), device=device), columns].float()
        losses, difference = margins(torch, native, token_ids[::2], token_ids[1::2], margin)
        term = losses.sum() * (weight / len(pairs))
        term.backward()
        contributions.append(term.detach())
        for p, d in zip(chunk, difference.detach().cpu().tolist()):
            observations.append({"before": p.before, "after": p.after, "A": targets[p.before][1],
                                 "B": targets[p.after][1], "odds_change": d})
    return torch.stack(contributions).sum(), observations
