"""Classify name errors from frozen binding/partner raw.jsonl. No checkpoint or inference needed."""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import re

from audit_partner_binding import decode as decode_partner
from eval_binding_multihop import LABELS, sha
from prepare_binding_multihop import parse_row

NAME_SLOTS = {"copy", "subject", "object", "partner"}
TOKEN = r"[^。；：\s，、]+"
FULL = re.compile(rf"答案：({TOKEN})。")
TAIL = re.compile(rf"[；。]答案：({TOKEN})。$")
BARE = re.compile(r"([\u3400-\u9fff]{1,8})。?")
LABEL_MARKER = re.compile(r"答案：(是|否|无法确定)。")


def payload(text):
    match = FULL.fullmatch(text)
    if match:
        return match[1], "canonical"
    if text.count("答案：") == 1 and (match := TAIL.search(text)):
        return match[1], "explanation_and_answer"
    if match := re.fullmatch(rf"答案：({TOKEN})", text):
        return match[1], "missing_period"
    if match := BARE.fullmatch(text):
        return match[1], "bare"
    return "", "unparsed"


def name_evidence(row):
    if row["slot"] == "partner":
        edges, anchor, larger = decode_partner(row["question"])
        alternatives = {e[0 if larger else 1] for e in edges if e[1 if larger else 0] == anchor}
        expected = next(iter(alternatives)) if len(alternatives) == 1 else "无法确定"
        names = {n for e in edges for n in e}
    else:
        edges, query, expected, _ = parse_row(row)
        names = {n for e in edges for n in e} | set(query)
    if expected != row["answer"]:
        raise ValueError(f"{row['id']}: gold label disagrees with prompt")
    return expected, names


def analyze_row(row, gold, names):
    predicted, form = payload(row["raw"])
    stopped = row["finish_reason"] in {"newline", "eos"}
    if not stopped and row["finish_reason"] != "length":
        raise ValueError(f"{row['id']}: unknown stop reason")
    strict = stopped and row["output_ids"] == row["gold_ids"][:-2]
    if strict != row["correct"] or (strict and (form != "canonical" or gold != predicted)):
        raise ValueError(f"{row['id']}: strict token result inconsistent")
    start = row["answer_token_start"]
    ces = row["answer_token_ce"]
    if (len(ces) != len(gold) or row["gold_token_ce"][start:start+len(gold)] != ces
        or any(not math.isfinite(v) or v < 0 for v in ces)):
        raise ValueError(f"{row['id']}: invalid character CE alignment")
    common = 0
    for a,b in zip(predicted,gold):
        if a != b:
            break
        common += 1
    other = predicted in names and predicted != gold
    truncated = bool(predicted and predicted != gold and gold.startswith(predicted))
    shared = bool(common and predicted != gold)
    if strict:
        category = "strict_exact"
    elif predicted == gold:
        category = "right_name_bad_format_or_stop"
    elif predicted in LABELS:
        category = "relation_label"
    elif other:
        category = "other_evidence_entity"
    elif truncated:
        category = "truncated_gold_name"
    elif shared:
        category = "other_shared_prefix"
    elif not predicted:
        category = "unparsed_or_empty"
    else:
        category = "unrelated_payload"
    return dict(category=category, payload=predicted, payload_form=form, prefix=common, ce=ces,
                other_entity=other, proper_prefix_of_gold=truncated, wrong_shared_prefix=shared,
                other_entity_shared_prefix=other and shared, embedded_label=bool(LABEL_MARKER.search(row["raw"])),
                label=predicted if predicted in LABELS else None, strict=strict,
                length_limit=not stopped, gold=gold, id=row["id"], slot=row["slot"],
                hops=row["hops"],style=row["style"])


def metrics(items):
    counts = Counter(r["category"] for r in items)
    sizes = [len(r["gold"]) for r in items]
    by_pos = {}
    for i in range(max(sizes)):
        support = [r for r in items if len(r["ce"]) > i]
        by_pos[str(i+1)] = {"n":len(support), "mean_gold_ce":sum(r["ce"][i] for r in support)/len(support),
                            "entire_prefix_correct":sum(r["prefix"] > i for r in support)}
    return {"rows":len(items),"strict_exact":counts["strict_exact"],"categories":dict(counts),
            "payload_forms":dict(Counter(r["payload_form"] for r in items)),
            "first_character_correct":sum(r["prefix"] > 0 for r in items),
            "matching_prefix_characters":sum(r["prefix"] for r in items),"total_gold_characters":sum(sizes),
            "mean_gold_token_ce":sum(sum(r["ce"]) for r in items)/sum(sizes),
            "by_gold_character_position":by_pos,
            "overlapping_flags":{k:sum(r[k] for r in items) for k in
               ("other_entity","proper_prefix_of_gold","wrong_shared_prefix","other_entity_shared_prefix",
                "embedded_label","length_limit")},
            "predicted_relation_labels":dict(Counter(r["label"] for r in items if r["label"]))}


def analyze(path, summary):
    digest = sha(path)
    if json.loads(summary.read_text(encoding="utf-8"))["raw_sha256"] != digest:
        raise ValueError(f"raw hash mismatch for {path}")
    buckets = defaultdict(list)
    ids = set()
    exclusions = Counter()
    examples = defaultdict(list)
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["id"] in ids:
            raise ValueError(f"duplicate row {row['id']}")
        ids.add(row["id"])
        if row["slot"] not in NAME_SLOTS:
            exclusions["binding_relation_questions"] += 1
            continue
        gold, names = name_evidence(row)
        if row["slot"] == "partner" and gold == "无法确定":
            exclusions["partner_questions_without_unique_name"] += 1
            continue
        r = analyze_row(row,gold,names)
        for k in ("all",f"slot/{r['slot']}",f"depth/{r['hops']}",f"style/{r['style']}",
                  f"slot-depth/{r['slot']}/{r['hops']}",f"slot-style/{r['slot']}/{r['style']}",
                  f"slot-depth-style/{r['slot']}/{r['hops']}/{r['style']}"):
            buckets[k].append(r)
        if len(examples[r["category"]]) < 3:
            examples[r["category"]].append({k:row[k] for k in ("id","question","answer","raw","finish_reason")})
    if not buckets:
        raise ValueError("no questions requiring an entity name")
    per_character = defaultdict(list)
    for r in buckets["all"]:
        for char, value in zip(r["gold"], r["ce"]):
            per_character[char].append(value)
    return {"raw_sha256":digest,"source_summary_sha256":sha(summary),"analyzer_sha256":sha(Path(__file__)),
            "raw_rows":len(ids),"excluded":dict(exclusions),
            "buckets":{k:metrics(v) for k,v in sorted(buckets.items())},"examples":dict(examples),
            "mean_gold_ce_by_character":{c:{"n":len(v),"mean_ce":sum(v)/len(v)}
                                         for c,v in sorted(per_character.items())}}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw",type=Path,required=True)
    ap.add_argument("--summary",type=Path)
    ap.add_argument("--out",type=Path,required=True)
    args=ap.parse_args()
    summary = args.summary or args.raw.with_name(args.raw.name.replace("raw.jsonl","summary.json"))
    report = analyze(args.raw,summary)
    with args.out.open("x",encoding="utf-8",newline="\n") as f:
        json.dump(report,f,ensure_ascii=False,indent=2,allow_nan=False)
        f.write("\n")
    print(json.dumps(report["buckets"]["all"],ensure_ascii=False))


if __name__=="__main__":
    main()

