"""Freeze diverse, deduplicated six-ability replay from the original run1 training file."""
import argparse
from collections import Counter, defaultdict, deque
import hashlib
import heapq
import json
from pathlib import Path

CAPS = ("math", "reasoning", "chat", "essay", "tools", "cot")


def content_key(messages):
    return json.dumps([(m["role"], m["content"]) for m in messages],
                      ensure_ascii=False, separators=(",", ":")).encode()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--train", type=Path, required=True)
    p.add_argument("--eval-dir", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--each", type=int, default=4000)
    a = p.parse_args()
    if a.each < 1 or a.out.exists():
        raise ValueError("choose a positive sample size and a fresh output directory")
    exclusions = set()
    eval_hashes = {}
    for cap in CAPS:
        path = a.eval_dir / f"{cap}.generalization.jsonl"
        eval_hash = hashlib.sha256()
        with path.open("rb") as lines:
            for line in lines:
                eval_hash.update(line)
                exclusions.add(hashlib.sha256(content_key(json.loads(line)["messages"])).digest())
        eval_hashes[path.name] = eval_hash.hexdigest()
    candidates, seen, collisions, total = defaultdict(list), set(), Counter(), Counter()
    source = hashlib.sha256()
    with a.train.open("rb") as rows:
        for idx, line in enumerate(rows, 1):
            source.update(line)
            r = json.loads(line)
            cap = r["capability"]
            total[cap] += 1
            key = hashlib.sha256(content_key(r["messages"])).digest()
            if key in exclusions:
                collisions[cap] += 1
                continue
            if key in seen:
                continue
            seen.add(key)
            task = r.get("task") or r.get("category") or "unspecified"
            queue = candidates[cap, task]
            priority = -int.from_bytes(key[:16], "big")
            entry = (priority, idx)
            if len(queue) < a.each:
                heapq.heappush(queue, entry)
            elif priority > queue[0][0]:
                heapq.heapreplace(queue, entry)
    selected = {}
    strata = defaultdict(Counter)
    for cap in CAPS:
        groups = deque((task, iter(sorted(q, reverse=True))) for (c,task),q in sorted(candidates.items()) if c == cap)
        count = 0
        while count < a.each and groups:
            task, items = groups.popleft()
            item = next(items, None)
            if item is None:
                continue
            selected[item[1]] = (cap, task)
            strata[cap][task] += 1
            count += 1
            groups.append((task, items))
        if count != a.each:
            raise ValueError(f"only {count} distinct training cases available for {cap}")
    a.out.mkdir(parents=True, exist_ok=False)
    replay = a.out / "replay.jsonl"
    with replay.open("xb") as dest, a.train.open("rb") as rows:
        for idx, line in enumerate(rows, 1):
            if idx in selected:
                cap, task = selected[idx]
                r = json.loads(line)
                slim = {"id": f"run1:{idx}", "capability": cap, "task": task, "messages": r["messages"]}
                dest.write((json.dumps(slim, ensure_ascii=False, separators=(",", ":")) + "\n").encode())
    info = {"source": str(a.train), "source_sha256": source.hexdigest(), "source_rows": total,
            "eval_files_sha256":eval_hashes, "full_dialog_overlap_rows_excluded":collisions,
            "selection":"smallest dialog content hashes per task, round robin within ability",
            "rows":len(selected), "per_ability":a.each, "per_task":strata,
            "replay_sha256":hashlib.sha256(replay.read_bytes()).hexdigest()}
    (a.out / "manifest.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    print(info["rows"], info["replay_sha256"])


if __name__ == "__main__":
    main()
