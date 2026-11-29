"""Offline bAbI -> Chinese curricula. No model execution or runtime answer routing.

Only Python's standard library is used. All output goes into a new, refused-if-
existing data directory. Original official test is reference-only, never training.
"""
from __future__ import annotations

import argparse
import collections
import copy
import dataclasses
import gzip
import hashlib
import itertools
import json
import pathlib
import random
import re
import shutil
import tarfile
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
ARCHIVE_URL = "https://s3.amazonaws.com/text-datasets/babi_tasks_1-20_v1-2.tar.gz"
ARCHIVE_SHA = "84f5296ab9a1ad0dc9464e08c491d65cd08830fca3acae9ab86f75e0fb81573c"
CACHE = ROOT / "data/reasoning-sources/v1/babi"
STEMS = {9: "qa9_simple-negation", 10: "qa10_indefinite-knowledge", 18: "qa18_size-reasoning"}
LABEL = {"yes": "是", "no": "否", "maybe": "无法确定"}
PEOPLE = dict(zip(["Mary", "Daniel", "Sandra", "John", "Fred", "Bill", "Julie"], [x + "兔" for x in "甲乙丙丁戊己庚"]))
OBJECTS = dict(zip(["box of chocolates", "chest", "box", "suitcase", "container", "chocolate"], [x + "球" for x in "甲乙丙丁戊己"]))
EN_PLACES = ["bathroom", "bedroom", "garden", "hallway", "kitchen", "office", "school", "park", "cinema"]
PLACES = dict(zip(EN_PLACES, ["甲甲地", "甲乙地", "甲丙地", "甲丁地", "甲戊地", "甲己地", "甲庚地", "甲辛地", "乙甲地"]))
DOMAIN = tuple(PLACES.values())
NATURAL = {**dict(zip(PEOPLE.values(), ["玛丽", "丹尼尔", "桑德拉", "约翰", "弗雷德", "比尔", "朱莉"])),
           **dict(zip(OBJECTS.values(), ["巧克力盒", "大箱子", "盒子", "行李箱", "容器", "巧克力"])),
           **dict(zip(PLACES.values(), ["浴室", "卧室", "花园", "走廊", "厨房", "办公室", "学校", "公园", "电影院"]))}
RULE = "每个人只能在一个地方。"
PREFIX = "请根据已知信息回答。"
SEED = 20261128


def sha(data: bytes | str) -> str:
    return hashlib.sha256(data.encode("utf-8") if isinstance(data, str) else data).hexdigest()


def canonical(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


@dataclasses.dataclass(frozen=True)
class Fact:
    kind: str
    a: str
    b: str = ""
    places: tuple[str, ...] = ()
    line: int = 0

    def text(self) -> str:
        if self.kind == "edge":
            return f"{self.a}比{self.b}大。"
        if self.kind == "in":
            return f"{self.a}在{self.places[0]}。"
        if self.kind == "not":
            return f"{self.a}不在{self.places[0]}。"
        if self.kind == "or":
            return f"{self.a}只能在{'或'.join(self.places)}。"
        raise ValueError(self.kind)


def parse_fact(task: int, text: str, line: int) -> Fact:
    if task == 18:
        m = re.fullmatch(r"The (.+) is bigger than the (.+)\.", text)
        if m:
            return Fact("edge", OBJECTS[m[1]], OBJECTS[m[2]], line=line)
        m = re.fullmatch(r"The (.+) fits inside the (.+)\.", text)
        if m:
            return Fact("edge", OBJECTS[m[2]], OBJECTS[m[1]], line=line)
    else:
        m = re.fullmatch(r"(\w+) is either in the (\w+) or the (\w+)\.", text)
        if m:
            return Fact("or", PEOPLE[m[1]], places=tuple(dict.fromkeys([PLACES[m[2]], PLACES[m[3]]])), line=line)
        m = re.fullmatch(r"(\w+) is (?:not|no longer) in the (\w+)\.", text)
        if m:
            return Fact("not", PEOPLE[m[1]], places=(PLACES[m[2]],), line=line)
        m = re.fullmatch(r"(\w+) (?:is in|moved to|went to|went back to|travelled to|journeyed to) the (\w+)\.", text)
        if m:
            return Fact("in", PEOPLE[m[1]], places=(PLACES[m[2]],), line=line)
    raise ValueError(f"unsupported source sentence: {text}")


def parse_question(task: int, text: str) -> tuple[str, str]:
    text = text.strip()
    if task == 18:
        m = re.fullmatch(r"Is the (.+) bigger than the (.+)\?", text)
        if m:
            return OBJECTS[m[1]], OBJECTS[m[2]]
        m = re.fullmatch(r"Does the (.+) fit in the (.+)\?", text)
        if m:
            return OBJECTS[m[2]], OBJECTS[m[1]]
    else:
        m = re.fullmatch(r"Is (\w+) in the (\w+)\?", text)
        if m:
            return PEOPLE[m[1]], PLACES[m[2]]
    raise ValueError(f"unsupported source question: {text}")


def shortest_path(facts: list[Fact], a: str, b: str) -> list[Fact] | None:
    if a == b:
        return []
    graph = collections.defaultdict(list)
    for f in facts:
        graph[f.a].append(f)
    queue = collections.deque([(a, [])])
    seen = {a}
    while queue:
        node, path = queue.popleft()
        for f in sorted(graph[node], key=lambda x: (x.b, x.line)):
            if f.b == b:
                return path + [f]
            if f.b not in seen:
                seen.add(f.b)
                queue.append((f.b, path + [f]))
    return None


def size_world(facts: list[Fact]) -> str:
    nodes = sorted({n for f in facts for n in (f.a, f.b)})
    closure = []
    for a, b in itertools.permutations(nodes, 2):
        if shortest_path(facts, a, b) is not None:
            if shortest_path(facts, b, a) is not None:
                raise ValueError("cyclic size world")
            closure.append((a, b))
    return canonical(["size", nodes, closure])


def info_states(facts: list[Fact]) -> dict[str, set[str]]:
    states = {}
    for f in facts:
        state = states.setdefault(f.a, set(DOMAIN))
        if f.kind == "in":
            state.intersection_update(f.places)
        elif f.kind == "or":
            state.intersection_update(f.places)
        elif f.kind == "not":
            state.difference_update(f.places)
        else:
            raise ValueError("non-information fact")
        if not state:
            raise ValueError("inconsistent location constraints")
    return states


def judge_info(facts: list[Fact], person: str, place: str, negated: bool = False) -> str:
    possibilities = info_states(facts).get(person, set(DOMAIN))
    answer = "否" if place not in possibilities else "是" if len(possibilities) == 1 else "无法确定"
    return {"是": "否", "否": "是", "无法确定": "无法确定"}[answer] if negated else answer


def info_world(facts: list[Fact]) -> str:
    return canonical(["information", {p: sorted(s) for p, s in info_states(facts).items()}])


def min_info_support(facts: list[Fact], a: str, b: str, negated: bool, label: str):
    if label == "无法确定":
        return None  # No finite positive proof; never pretend unknown is a 2-hop proof.
    relevant = [f for f in facts if f.a == a]
    for size in range(1, len(relevant) + 1):
        for subset in itertools.combinations(relevant, size):
            if judge_info(list(subset), a, b, negated) == label:
                return list(subset)
    raise ValueError("no information support")


def base_split(task: int, story: int) -> str:
    n = int(sha(f"{SEED}/qa{task}/story{story}")[:8], 16) % 10
    return "train" if n < 8 else "dev" if n == 8 else "holdout"


def make_record(task: int, story: int, qline: int, facts: list[Fact], a: str, b: str,
                label: str, step: int, support: list[Fact], origin: dict,
                negated: bool = False, derivation: str = "official_translation") -> dict:
    domain = "size" if task == 18 else "information"
    world = size_world(facts) if domain == "size" else info_world(facts)
    query = f"{a}比{b}大吗？" if domain == "size" else f"{a}{'不在' if negated else '在'}{b}吗？"
    question = PREFIX + (RULE if domain == "information" else "") + "".join(f.text() for f in facts) + query
    record = {
        "id": f"babi-qa{task}-s{story:05d}-q{qline:04d}", "task": domain,
        "difficulty": "basic" if step == 1 else "two", "curriculum_step": step,
        "category": f"{domain}-step{step}", "question": question, "answer": label,
        "facts": [f.text() for f in facts], "rules": [RULE] if domain == "information" else [],
        "support": [f.text() for f in support], "support_fact_count": len(support) if label != "无法确定" else None,
        "constraint_count": sum(f.a == a for f in facts) if domain == "information" else None,
        "query_subject": a, "query_object": b, "question_negated": negated,
        "source": "Facebook Research bAbI v1-2 en-10k", "source_version": "v1-2", "license": "CC-BY-3.0",
        "origin_kind": derivation, "source_task": task, "source_story": story,
        "source_question_line": qline, "source_origin": origin,
        "source_story_group": f"qa{task}/story{story}", "split": base_split(task, story),
        "fact_scene": world, "root_source_world": world, "scene_group": sha(world), "group": sha(world),
        "template": 0, "template_family": "babi-symbolic-zh-v1",
        "normalization": "size=deduplicate equivalent edges; information=latest assertion per person; source history retained in reference pool",
    }
    if domain == "size":
        record["proof_depth"] = len(support)
    else:
        record["depth_note"] = "curriculum_step counts input constraints; proof_depth intentionally omitted, unknown is not a finite proof"
    return record


def parse_source(data: bytes, task: int, source_split: str):
    rows, quarantined = [], []
    story = 0
    history = []
    english = []
    for raw in data.decode("utf-8").splitlines():
        number, text = raw.split(" ", 1)
        number = int(number)
        if number == 1:
            story += 1
            history, english = [], []
        if "\t" not in text:
            history.append(parse_fact(task, text, number))
            english.append({"line": number, "english": text, "symbolic_zh": history[-1].text()})
            continue
        question, gold, source_support = text.split("\t")
        a, b = parse_question(task, question)
        label = LABEL[gold]
        origin = {"split": source_split, "file": STEMS[task] + "_" + ("train" if source_split == "official-train" else "test") + ".txt",
                  "question_en": question.strip(), "answer_en": gold, "support_line_ids": [int(x) for x in source_support.split()]}
        if task == 18:
            unique = {}
            for f in history:
                unique.setdefault((f.a, f.b), f)
            facts = list(unique.values())
            size_world(facts)  # Validate acyclicity independently of the source label.
            yes, no = shortest_path(facts, a, b), shortest_path(facts, b, a)
            predicted = "是" if yes else "否" if no else "无法确定"
            support = yes if predicted == "是" else no or []
            step = len(support)
        else:
            latest = {f.a: f for f in history}
            facts = list(latest.values())
            predicted = judge_info(facts, a, b)
            support = [latest[a]]
            step = 1
        if predicted != label or step not in (1, 2):
            quarantined.append({"source_task": task, "source_split": source_split, "story": story, "line": number,
                                "reason": "official_label_disagrees_with_set_semantics" if predicted != label else "not_step1_or_step2",
                                "official_answer": gold, "recomputed_answer": predicted, "origin": origin})
            continue
        row = make_record(task, story, number, facts, a, b, label, step, support, origin)
        row["source_split"] = source_split
        row["source_history_zh"] = [e["symbolic_zh"] for e in english]
        row["source_history_en"] = [e["english"] for e in english]
        row["source_history_line_ids"] = [e["line"] for e in english]
        if source_split == "official-test":
            row["split"] = "official-test-reference-only"
            row["id"] = row["id"].replace("babi-", "babi-official-test-", 1)
        rows.append((row, facts))
    return rows, quarantined


PRIORITY = {"train": 0, "dev": 1, "holdout": 2}


def filter_world_ownership(rows: list[dict]):
    owners = {}
    for row in rows:
        for key in {row["fact_scene"], row["root_source_world"]}:
            if key not in owners or PRIORITY[row["split"]] > PRIORITY[owners[key]]:
                owners[key] = row["split"]
    kept = [r for r in rows if all(owners[k] == r["split"] for k in {r["fact_scene"], r["root_source_world"]})]
    return kept, len(rows) - len(kept)


def derive_information(rows):
    generated = []
    seen = set()
    for original, snapshot in rows:
        if original["task"] != "information":
            continue
        person = original["query_subject"]
        current = next(f for f in snapshot if f.a == person)
        key = (original["fact_scene"], person, original["split"])
        if current.kind != "or" or len(current.places) != 2 or key in seen:
            continue
        seen.add(key)
        other = [f for f in snapshot if f.a != person]
        seed = int(sha(canonical(key))[:16], 16) ^ SEED
        rng = random.Random(seed)
        pair = list(current.places)
        extra = rng.choice([x for x in DOMAIN if x not in pair])
        scenarios = []
        for excluded in pair:
            scenarios.append((pair, excluded, [x for x in pair if x != excluded], False))
        triple = pair + [extra]
        for excluded in triple:
            scenarios.append((triple, excluded, [x for x in triple if x != excluded], True))
        for index, (candidates, excluded, targets, unknown) in enumerate(scenarios):
            candidates = candidates.copy()
            rng.shuffle(candidates)
            constraints = [Fact("or", person, places=tuple(candidates)), Fact("not", person, places=(excluded,))]
            # Both sentence orders are present; the eliminated candidate is not
            # fixed at one display position. All descendants keep one split.
            for order in (0, 1):
                facts = other + (constraints if order == 0 else constraints[::-1])
                for target in targets:
                    for negated in (False, True):
                        answer = judge_info(facts, person, target, negated)
                        support = min_info_support(facts, person, target, negated, answer)
                        if not unknown and len(support or []) != 2:
                            raise ValueError("candidate elimination is not truly two-constraint")
                        suffix = f"-derived-{index}-{order}-{DOMAIN.index(target)}-{int(negated)}"
                        row = make_record(original["source_task"], original["source_story"], original["source_question_line"],
                                          facts, person, target, answer, 2, support or constraints, original["source_origin"], negated,
                                          "derived_three_candidate_unknown_control" if unknown else "derived_candidate_elimination")
                        row["id"] = original["id"] + suffix
                        row["source_split"] = "official-train"
                        row["root_source_world"] = original["fact_scene"]
                        row["parent_id"] = original["id"]
                        row["augmentation"] = {"candidate_count": len(candidates), "excluded_display_index": candidates.index(excluded),
                                               "fact_order": order, "added_location_not_in_original_pair": extra if unknown else None,
                                               "unknown_note": "two constraints are inspected, not a claim of a two-hop positive proof" if unknown else None}
                        generated.append(row)
    return generated


def response(row, style):
    if style == "direct":
        return "答案：" + row["answer"] + "。"
    support = "".join(row["support"]).rstrip("。")
    if row["answer"] == "无法确定":
        support += "，已有信息不能确定"
    return "推导：" + support + "；答案：" + row["answer"] + "。"


def with_messages(row, style):
    result = copy.deepcopy(row)
    result["answer_format"] = style
    result["messages"] = [{"role": "user", "content": row["question"]}, {"role": "assistant", "content": response(row, style)}]
    return result


def balanced_select(rows, limit):
    by_label = collections.defaultdict(list)
    for r in rows:
        by_label[r["answer"]].append(r)
    labels = ["是", "否"] if rows[0]["task"] == "size" else ["是", "否", "无法确定"]
    if any(not by_label[label] for label in labels):
        raise ValueError("missing label in curriculum bucket")
    count = min(limit, *(len(by_label[label]) for label in labels))
    selected = []
    for label in labels:
        worlds = collections.defaultdict(list)
        for row in by_label[label]:
            worlds[row["scene_group"]].append(row)
        keys = sorted(worlds, key=lambda x: sha(f"{SEED}/{label}/{x}"))
        for key in keys:
            worlds[key].sort(key=lambda r: sha(r["id"]))
        offset = 0
        chosen = []
        while len(chosen) < count:
            progress = False
            for key in keys:
                if offset < len(worlds[key]):
                    chosen.append(worlds[key][offset])
                    progress = True
                    if len(chosen) == count:
                        break
            if not progress:
                raise ValueError("selection exhausted unexpectedly")
            offset += 1
        selected.extend(chosen)
    return sorted(selected, key=lambda r: sha(f"{SEED}/order/{r['id']}"))


def jsonl_bytes(rows):
    return ("".join(canonical(r) + "\n" for r in rows)).encode("utf-8")


def stats(rows):
    return {"rows": len(rows), "worlds": len({r["scene_group"] for r in rows}),
            "source_stories": len({r["source_story_group"] for r in rows}),
            "labels": dict(collections.Counter(r["answer"] for r in rows)),
            "origins": dict(collections.Counter(r["origin_kind"] for r in rows))}


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def prepare(out: pathlib.Path, archive: pathlib.Path, train_cap: int, eval_cap: int):
    allowed = (ROOT / "data/babi-zh-stage12").resolve()
    out = out.resolve()
    if not out.is_relative_to(allowed) or out == allowed:
        raise ValueError("output must be a new child of data/babi-zh-stage12")
    build = out.with_name(out.name + ".building")
    if out.exists() or build.exists():
        raise FileExistsError("refusing to overwrite an existing output or partial build")
    build.mkdir(parents=True)
    source = build / "source"
    source.mkdir()
    destination = source / "babi_tasks_1-20_v1-2.tar.gz"
    if archive.exists():
        if sha(archive.read_bytes()) != ARCHIVE_SHA:
            raise ValueError("cached bAbI archive hash mismatch")
        shutil.copyfile(archive, destination)
        acquisition = "reused verified existing official archive"
    else:
        with urllib.request.urlopen(ARCHIVE_URL, timeout=120) as remote, destination.open("wb") as local:
            shutil.copyfileobj(remote, local)
        acquisition = "downloaded official mirror over HTTPS"
    if sha(destination.read_bytes()) != ARCHIVE_SHA:
        raise ValueError("downloaded bAbI archive hash mismatch")
    for name in ("CC-BY-3.0.txt", "dataset-card.md"):
        shutil.copyfile(CACHE / name, source / name)
    vocabulary = (ROOT / "data/reasoning/vocabulary.txt").read_text(encoding="utf-8")
    if len(set(vocabulary)) != len(vocabulary) or vocabulary != "".join(sorted(vocabulary)):
        raise ValueError("expected exact canonical existing character inventory")
    (build / "vocabulary.txt").write_bytes((ROOT / "data/reasoning/vocabulary.txt").read_bytes())
    persona = json.loads((ROOT / "data/persona/rabbit.json").read_text(encoding="utf-8-sig"))
    prefix = f"角色：我叫{persona['name']}，在{persona['city']}上小学{persona['grade']}。我爸爸叫{persona['father']}。\n"
    write_json(build / "persona.json", persona)
    parsed, quarantine, inventory = [], [], []
    official_test = []
    with tarfile.open(destination, "r:gz") as tar:
        for member in tar.getmembers():
            parts = pathlib.PurePosixPath(member.name).parts
            if not member.isfile() or "en-10k" not in parts:
                continue
            for task, stem in STEMS.items():
                for split_name, suffix in (("official-train", "train"), ("official-test", "test")):
                    if parts[-1] != stem + "_" + suffix + ".txt":
                        continue
                    data = tar.extractfile(member).read()
                    path = source / split_name / parts[-1]
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(data)
                    inventory.append({"archive_member": member.name, "path": path.relative_to(build).as_posix(), "sha256": sha(data), "bytes": len(data)})
                    rows, rejected = parse_source(data, task, split_name)
                    quarantine.extend(rejected)
                    if split_name == "official-train":
                        parsed.extend(rows)
                    else:
                        official_test.extend(r for r, _ in rows)
    if len(inventory) != 6:
        raise ValueError("expected exactly 3 official train and 3 official test files")
    # Preserve faithful full chronological translations separately from compact
    # static snapshots used for training. Neither pool file is the training input.
    pool = build / "reference"
    pool.mkdir()
    for name, rows in (("official-train.zh.jsonl.gz", [r for r, _ in parsed]), ("official-test.zh.jsonl.gz", official_test)):
        with (pool / name).open("wb") as handle:
            handle.write(gzip.compress(jsonl_bytes(rows), mtime=0))
    original_kept, original_drop = filter_world_ownership([r for r, _ in parsed])
    kept_ids = {r["id"] for r in original_kept}
    derived = derive_information([(r, f) for r, f in parsed if r["id"] in kept_ids])
    all_rows, cross_drop = filter_world_ownership(original_kept + derived)
    dedup, duplicate_rows = {}, 0
    for row in all_rows:
        key = (row["split"], row["task"], row["curriculum_step"], row["question"], row["answer"])
        if key in dedup:
            duplicate_rows += 1
        else:
            dedup[key] = row
    rows = list(dedup.values())
    selected, bucket_stats = [], {}
    for task, step, split in itertools.product(("size", "information"), (1, 2), ("train", "dev", "holdout")):
        bucket = [r for r in rows if (r["task"], r["curriculum_step"], r["split"]) == (task, step, split)]
        if not bucket:
            raise ValueError(f"empty curriculum bucket: {task} {step} {split}")
        chosen = balanced_select(bucket, train_cap if split == "train" else eval_cap)
        bucket_stats[f"{task}/step{step}/{split}"] = {"pool": stats(bucket), "selected": stats(chosen)}
        selected.extend(chosen)
    world_owner, root_owner, story_owner, q_owner = {}, {}, {}, {}
    max_tokens = {"direct": 0, "proof": 0}
    for row in selected:
        for key, owners in ((row["fact_scene"], world_owner), (row["root_source_world"], root_owner), (row["source_story_group"], story_owner), (row["question"], q_owner)):
            if key in owners and owners[key] != row["split"]:
                raise ValueError("cross-split leakage")
            owners[key] = row["split"]
        for style in ("direct", "proof"):
            text = prefix + "问：" + row["question"] + "\n答：" + response(row, style) + "\n"
            missing = set(text) - set(vocabulary)
            if missing:
                raise ValueError("fixed vocabulary missing characters: " + "".join(sorted(missing)))
            count = len(text) + 2  # BOS and EOS, exactly as the rune tokenizer.
            max_tokens[style] = max(max_tokens[style], count)
            if count > 256:
                raise ValueError(f"example exceeds 256 tokens: {row['id']} {count}")
    curriculum = build / "curriculum"
    curriculum.mkdir()
    for style in ("direct", "proof"):
        converted = [with_messages(r, style) for r in selected]
        for task, step, split in itertools.product(("size", "information"), (1, 2), ("train", "dev", "holdout")):
            bucket = [r for r in converted if (r["task"], r["curriculum_step"], r["split"]) == (task, step, split)]
            (curriculum / f"{task}-step{step}.{split}.{style}.jsonl").write_bytes(jsonl_bytes(bucket))
        for step, split in itertools.product((1, 2), ("train", "dev", "holdout")):
            bucket = [r for r in converted if (r["curriculum_step"], r["split"]) == (step, split)]
            (curriculum / f"stage{step}.{split}.{style}.jsonl").write_bytes(jsonl_bytes(bucket))
    write_json(build / "dictionary.json", {"people": PEOPLE, "objects": OBJECTS, "places": PLACES, "human_readable_zh": NATURAL,
                                          "note": "Model text uses Chinese symbolic aliases so the existing 649-token vocabulary remains exactly unchanged; literal Chinese names are metadata only."})
    write_json(build / "quarantine.json", quarantine)
    manifest = {"version": "babi-zh-stage12-v1", "seed": SEED, "acquisition": acquisition,
                "archive_url": ARCHIVE_URL, "archive_sha256": ARCHIVE_SHA, "upstream": "https://github.com/facebookarchive/bAbI-tasks",
                "license": "CC-BY-3.0", "source_members": inventory, "buckets": bucket_stats,
                "source_translation_rows": len(parsed), "official_test_reference_rows": len(official_test),
                "quarantined": dict(collections.Counter(f"qa{r['source_task']}/{r['source_split']}/{r['reason']}" for r in quarantine)),
                "cross_split_original_world_rows_removed": original_drop, "cross_split_family_rows_removed": cross_drop,
                "exact_duplicate_curriculum_rows_removed": duplicate_rows, "max_complete_training_tokens": max_tokens,
                "fixed_vocabulary_sha256": sha(vocabulary), "vocab_size_with_bos_eos": len(vocabulary) + 2,
                "split_policy": "Official train only. Hash whole source story into 80/10/10 train/dev/holdout; identical semantic worlds and root source worlds follow highest-priority holdout>dev>train owner, lower-priority rows removed, never reassigned. All derived rows inherit source story split.",
                "official_test_policy": "Preserved and translated only in reference/. Not used in curriculum construction, split selection, training, or future hyperparameter selection. Chinese holdout is not the official bAbI test score.",
                "depth_policy": "Size: proof_depth=actual shortest directed edge path. Information: curriculum_step counts constraints, unknown has no finite positive proof, proof_depth omitted; min support of determinate step2 rows is validated as exactly 2.",
                "prior_project_world_exclusions": "Not applied here. Main task must audit against its previously opened/derived worlds before treating this bundle as a new global blind benchmark.",
                "inference_used": False, "training_performed": False, "files": {}}
    for path in sorted(build.rglob("*")):
        if path.is_file():
            data = path.read_bytes()
            manifest["files"][path.relative_to(build).as_posix()] = {"bytes": len(data), "sha256": sha(data)}
    write_json(build / "manifest.json", manifest)
    # Both resolved paths are explicitly constrained to the new named data root.
    if build.resolve().parent != out.parent or out.exists() or not build.resolve().is_relative_to(allowed):
        raise ValueError("unsafe final output move")
    build.rename(out)
    print(json.dumps({"output": str(out), "rows": len(selected), "buckets": {k: v["selected"] for k, v in bucket_stats.items()},
                      "quarantined": manifest["quarantined"], "max_tokens": max_tokens}, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=pathlib.Path, default=ROOT / "data/babi-zh-stage12/v1")
    parser.add_argument("--archive", type=pathlib.Path, default=CACHE / "babi_tasks_1-20_v1-2.tar.gz")
    parser.add_argument("--train-per-label", type=int, default=256)
    parser.add_argument("--eval-per-label", type=int, default=96)
    args = parser.parse_args()
    if args.train_per_label < 1 or args.eval_per_label < 1:
        parser.error("per-label limits must be positive")
    prepare(args.out, args.archive, args.train_per_label, args.eval_per_label)


if __name__ == "__main__":
    main()
