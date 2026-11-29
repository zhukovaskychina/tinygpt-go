"""Read-only independent audit of the prepared bAbI Chinese data (no model).

The preparation code uses BFS and intersections. This audit parses Chinese text,
uses Floyd-Warshall for size, and enumerates possible locations for information.
"""
import argparse
import collections
import hashlib
import itertools
import json
import pathlib
import re


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def size_judge(row):
    edges = []
    for text in row["facts"]:
        match = re.fullmatch(r"(.+球)比(.+球)大。", text)
        assert match, text
        edges.append(match.groups())
    query = re.search(r"([甲乙丙丁戊己]球)比([甲乙丙丁戊己]球)大吗？$", row["question"])
    assert query, row["id"]
    a, b = query.groups()
    assert (a, b) == (row["query_subject"], row["query_object"])
    nodes = sorted({name for edge in edges for name in edge})
    inf = 1000
    distances = {(x, y): 0 if x == y else inf for x in nodes for y in nodes}
    for x, y in edges:
        distances[x, y] = 1
    for middle in nodes:
        for x in nodes:
            for y in nodes:
                distances[x, y] = min(distances[x, y], distances[x, middle] + distances[middle, y])
    assert not any(distances[x, y] < inf and distances[y, x] < inf for x in nodes for y in nodes if x != y)
    if distances.get((a, b), inf) < inf:
        return "是", distances[a, b]
    if distances.get((b, a), inf) < inf:
        return "否", distances[b, a]
    return "无法确定", None


def info_facts(row):
    result = []
    for text in row["facts"]:
        match = re.fullmatch(r"([甲乙丙丁戊己庚辛]兔)只能在(.+)。", text)
        if match:
            result.append((match[1], "or", match[2].split("或")))
            continue
        match = re.fullmatch(r"([甲乙丙丁戊己庚辛]兔)(不在|在)(.+地)。", text)
        assert match, text
        result.append((match[1], match[2], [match[3]]))
    return result


def information_judge(facts, person, place, negated, domain):
    allowed = []
    for candidate in domain:
        valid = True
        for p, kind, locations in facts:
            if p != person:
                continue
            if kind in ("在", "or") and candidate not in locations:
                valid = False
            if kind == "不在" and candidate in locations:
                valid = False
        if valid:
            allowed.append(candidate)
    assert allowed, "contradictory world"
    outcomes = [(candidate != place if negated else candidate == place) for candidate in allowed]
    return "是" if all(outcomes) else "否" if not any(outcomes) else "无法确定"


def audit(bundle):
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    vocabulary = (bundle / "vocabulary.txt").read_text(encoding="utf-8")
    persona = json.loads((bundle / "persona.json").read_text(encoding="utf-8"))
    prefix = f"角色：我叫{persona['name']}，在{persona['city']}上小学{persona['grade']}。我爸爸叫{persona['father']}。\n"
    dictionary = json.loads((bundle / "dictionary.json").read_text(encoding="utf-8"))
    domain = list(dictionary["places"].values())
    for name, expected in manifest["files"].items():
        path = bundle / name
        assert path.is_file() and path.stat().st_size == expected["bytes"] and digest(path) == expected["sha256"], name
    owner = {}
    stories = {}
    ids = set()
    counts = {}
    totals = collections.Counter()
    roots = collections.defaultdict(set)
    worlds = collections.defaultdict(set)
    all_story = collections.defaultdict(set)
    max_tokens = collections.defaultdict(int)
    excluded_positions = collections.Counter()
    for task, step, split in itertools.product(("size", "information"), (1, 2), ("train", "dev", "holdout")):
        stem = f"{task}-step{step}.{split}"
        direct = read_rows(bundle / "curriculum" / (stem + ".direct.jsonl"))
        proof = read_rows(bundle / "curriculum" / (stem + ".proof.jsonl"))
        assert [r["id"] for r in direct] == [r["id"] for r in proof]
        labels = collections.Counter(r["answer"] for r in direct)
        assert len(set(labels.values())) == 1, (stem, labels)
        for row, paired in zip(direct, proof):
            assert row["id"] not in ids
            ids.add(row["id"])
            assert row["source_split"] == "official-train" and row["split"] == split
            assert row["curriculum_step"] == step and row["task"] == task
            for world in {row["fact_scene"], row["root_source_world"]}:
                assert owner.setdefault(world, split) == split, "semantic/root world crosses splits"
            assert stories.setdefault(row["source_story_group"], split) == split
            roots[split].add(row["root_source_world"])
            worlds[split].add(row["fact_scene"])
            all_story[split].add(row["source_story_group"])
            if task == "size":
                expected, distance = size_judge(row)
                assert expected == row["answer"] and distance == row["proof_depth"] == step
                assert row["support_fact_count"] == len(row["support"]) == step
            else:
                facts = info_facts(row)
                query = re.search(r"([甲乙丙丁戊己庚辛]兔)(不在|在)([^。？]+地)吗？$", row["question"])
                assert query, row["id"]
                person, sign, place = query.groups()
                negated = sign == "不在"
                assert (person, place, negated) == (row["query_subject"], row["query_object"], row["question_negated"])
                assert information_judge(facts, person, place, negated, domain) == row["answer"]
                for p in {f[0] for f in facts}:
                    information_judge(facts, p, place, False, domain)
                assert "proof_depth" not in row
                if row["answer"] != "无法确定":
                    relevant = [f for f in facts if f[0] == person]
                    support_count = None
                    for n in range(1, len(relevant) + 1):
                        if any(information_judge(subset, person, place, negated, domain) == row["answer"] for subset in itertools.combinations(relevant, n)):
                            support_count = n
                            break
                    assert support_count == row["support_fact_count"] == step, row["id"]
                else:
                    assert row["support_fact_count"] is None
                if "augmentation" in row:
                    aug = row["augmentation"]
                    excluded_positions[f"candidates{aug['candidate_count']}/excluded-index{aug['excluded_display_index']}"] += 1
            if row["origin_kind"] == "official_translation":
                assert {"yes": "是", "no": "否", "maybe": "无法确定"}[row["source_origin"]["answer_en"]] == row["answer"]
            for field in set(row) - {"messages", "answer_format"}:
                assert row[field] == paired[field], (row["id"], field)
            for style, item in (("direct", row), ("proof", paired)):
                assert item["messages"][0] == {"role": "user", "content": item["question"]}
                target = item["messages"][1]["content"]
                if style == "direct":
                    assert target == "答案：" + item["answer"] + "。"
                else:
                    assert target.startswith("推导：") and target.endswith("；答案：" + item["answer"] + "。")
                text = prefix + "问：" + item["question"] + "\n答：" + target + "\n"
                assert not set(text) - set(vocabulary), "unknown input/output rune"
                tokens = len(text) + 2
                assert tokens <= 256
                max_tokens[style] = max(max_tokens[style], tokens)
            totals[split] += 1
        counts[stem] = {"rows": len(direct), "labels": dict(labels), "worlds": len({r["scene_group"] for r in direct}),
                        "root_source_worlds": len({r["root_source_world"] for r in direct}), "source_stories": len({r["source_story_group"] for r in direct})}
    report = {"state": "passed; data audit only, no model inference/training", "independent_oracles": "Floyd-Warshall and location-assignment enumeration",
              "rows_counted_once_across_two_output_formats": sum(totals.values()), "totals": dict(totals), "buckets": counts,
              "distinct_worlds": {k: len(v) for k, v in worlds.items()}, "distinct_root_source_worlds": {k: len(v) for k, v in roots.items()},
              "distinct_source_stories": {k: len(v) for k, v in all_story.items()}, "max_complete_dialog_tokens": dict(max_tokens),
              "derived_eliminated_candidate_display_positions": dict(excluded_positions), "manifest_sha256": digest(bundle / "manifest.json"),
              "preparation_script_sha256": digest(pathlib.Path(__file__).with_name("prepare_babi_zh_stage12.py")),
              "audit_script_sha256": digest(pathlib.Path(__file__))}
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=pathlib.Path, default=pathlib.Path(__file__).resolve().parents[1] / "data/babi-zh-stage12/v1")
    args = parser.parse_args()
    print(json.dumps(audit(args.data), ensure_ascii=False, indent=2))
