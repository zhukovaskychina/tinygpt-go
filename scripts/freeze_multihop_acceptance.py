"""Freeze a matched, machine-audited, unopened Chinese reasoning acceptance pack."""
import argparse
import hashlib
import io
import json
import random
import re
import zipfile
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path

from audit_binding_curriculum import distance
from seal_name_corpus import DEST, ROOT, VOCAB, sha

STYLES = ("disjoint", "shared-prefix", "shared-suffix", "proper-prefix")
SLOTS = ("yes", "no", "unknown", "flip", "copy", "subject", "object")
KNOWN_SOURCE = ROOT / "data/reasoning-diagnostics/name-partner-binding-v1/train.jsonl"
LEADS = ("", "根据已知比较作答。", "请读完这些事实再回答。")
COPIES = ("请原样写出这个名字：", "请完整抄写这个名字：", "请照抄这个名字：")


class Known:
    def __init__(self):
        observed = set()
        with KNOWN_SOURCE.open(encoding="utf-8") as src:
            for raw in src:
                r = json.loads(raw)
                observed.add(r["anchor"])
                if r["id"].endswith("-q0-plain-base"):
                    for f in r["question"].split("。")[-5:-1]:
                        observed.update(f[:-1].split("比"))
        self.names = sorted(n for n in observed if len(n) == 3)
        self.allowed = observed
        self.pairs = defaultdict(list)
        self.pairs["proper-prefix"] = sorted((n[:3], n) for n in observed if len(n) == 4 and n[:3] in observed)
        for style in ("shared-prefix", "shared-suffix"):
            buckets = defaultdict(list)
            for n in self.names:
                buckets[n[:2] if style == "shared-prefix" else n[-2:]].append(n)
            self.pairs[style] = [members for members in buckets.values() if len(members) > 1]

    def draw(self, rng, style, count, forbidden):
        while True:
            if style == "disjoint":
                a, b = rng.sample(self.names, 2)
                if set(a) & set(b):
                    continue
            elif style == "proper-prefix":
                a, b = rng.choice(self.pairs[style])
            else:
                a, b = rng.sample(rng.choice(self.pairs[style]), 2)
            if not {a, b} & forbidden:
                break
        ns = [a, b]
        while len(ns) < count:
            n = rng.choice(self.names)
            if n not in ns and n not in forbidden:
                ns.append(n)
        return ns


class Novel:
    def __init__(self, families, reserved_focal_count):
        self.focal = iter(families[:reserved_focal_count])
        self.fillers = iter([n for f in families[reserved_focal_count:] for n in [f[0], f[2], f[3]]])
        self.allowed = {n for f in families for n in f}

    def draw(self, rng, style, count, forbidden):
        f = next(self.focal)
        if style == "disjoint":
            a, b = f[0], next(self.fillers)
            while set(a) & set(b):
                b = next(self.fillers)
        else:
            a, b = f[0], f[{"proper-prefix":1, "shared-prefix":2, "shared-suffix":3}[style]]
        return [a, b] + [next(self.fillers) for _ in range(count - 2)]


def scene(rng, hop, i):
    # Primary path from 0 to hop+1; 1 is the confusable distractor.
    path = [0, *range(2, hop + 2)]
    terminal = path[-1]
    edges = list(zip(path, path[1:]))
    if i % 2:
        # Same-component siblings share a lower bound but cannot be ordered.
        extra = hop + 2
        edges += [(1, path[1]), (extra, 1)]
        su, ob = (1, extra), (1, path[1])
        count = hop + 3
    else:
        distractor_len = (hop if i % 4 == 0 else 1)
        second = [1, *range(hop + 2, hop + 2 + distractor_len)]
        edges += list(zip(second, second[1:]))
        su, ob = (path[1], 0), (1, second[1])
        count = hop + distractor_len + 2
    cut = rng.choice(edges[:hop])
    rng.shuffle(edges)
    flips = [bool(rng.randrange(2)) if i % 3 else False for _ in edges]
    unknown = (0, 1) if rng.randrange(2) else (1, 0)
    return {"edges":edges,"cut":edges.index(cut),"forms":flips,"count":count,"end":terminal,
            "unknown":unknown,"su":su,"ob":ob,"query_inverse":bool(rng.randrange(2)),
            "lead":rng.choice(LEADS),"copy":rng.choice(COPIES),"surface":rng.randrange(2),
            "swap_names":bool(rng.randrange(2))}


def render(spec, group, view, style, hop, ns):
    if spec["swap_names"]:
        ns[0], ns[1] = ns[1], ns[0]
    for slot in SLOTS:
        sentences = []
        for i, ((a, b), inv) in enumerate(zip(spec["edges"], spec["forms"], strict=True)):
            if inv:
                a, b = b, a
            word = "小" if inv ^ (slot == "flip" and i == spec["cut"]) else "大"
            sentences.append(f"{ns[a]}比{ns[b]}{word}。")
        body = spec["lead"] + "".join(sentences)
        if slot in ("yes","no","unknown","flip"):
            q = (spec["end"],0) if slot == "no" else spec["unknown"] if slot == "unknown" else (0,spec["end"])
            a, b = q[::-1] if spec["query_inverse"] else q
            word = "小" if spec["query_inverse"] else "大"
            prompt = body + f"{ns[a]}比{ns[b]}{word}吗？"
            answer = {"yes":"是","no":"否","unknown":"无法确定","flip":"否" if hop == 1 else "无法确定"}[slot]
        elif slot == "copy":
            prompt, answer = spec["copy"] + ns[0] + "。", ns[0]
        else:
            anchor, ans = spec["su"] if slot == "subject" else spec["ob"]
            target_op = "大" if slot == "subject" else "小"
            other = "小" if slot == "subject" else "大"
            prompt = body + (f"原文中，谁直接比{ns[anchor]}{target_op}？" if spec["surface"] else
                             f"按直接关系，{ns[anchor]}比谁{other}？")
            answer = ns[ans]
        yield {"id":f"{group}/{view}/{slot}", "group":group, "view":view, "slot":slot,
               "hops":hop, "style":style, "question":prompt, "answer":answer,
               "messages":[{"role":"user","content":prompt},{"role":"assistant","content":f"答案：{answer}。"}]}


def parse(row):
    q = row["question"]
    for prefix in COPIES:
        if q.startswith(prefix):
            name = q[len(prefix):-1]
            return [], [name], name, None
    for prefix in LEADS[1:]:
        q = q.removeprefix(prefix)
    *parts, query = q.split("。")
    facts = [re.fullmatch(r"([^比]+)比([^比]+)([大小])", s).groups() for s in parts]
    direct = [(a,b) if word == "大" else (b,a) for a,b,word in facts]
    m = re.fullmatch(r"([^比]+)比([^比]+)([大小])吗？", query)
    if m:
        a,b,word = m.groups()
        x,y = (a,b) if word == "大" else (b,a)
        f, r = distance(facts,x,y), distance(facts,y,x)
        return facts, [a,b], ("是" if f else "否" if r else "无法确定"), f or r
    m = re.fullmatch(r"原文中，谁直接比([^比]+)([大小])？", query)
    if m:
        anchor, op = m.groups()
        larger = op == "大"
    else:
        anchor, op = re.fullmatch(r"按直接关系，([^比]+)比谁([大小])？", query).groups()
        larger = op == "小"
    answers = {e[0 if larger else 1] for e in direct if e[1 if larger else 0] == anchor}
    if len(answers) != 1:
        raise ValueError("direct relation not unique")
    return facts, [anchor], answers.pop(), None


def audit_group(rows, allowed, vocab):
    parsed = defaultdict(dict)
    canonical, occupied = [], set()
    for row in rows:
        facts, query, correct, depth = parse(row)
        if not (correct == row["answer"] and set(row["question"]+row["messages"][1]["content"]) <= vocab and
                not row["question"].startswith("【") and row["messages"] == [
                    {"role":"user","content":row["question"]},{"role":"assistant","content":f"答案：{correct}。"}]):
            raise ValueError("answer, vocabulary or message audit failed")
        if row["slot"] in ("yes", "no") and depth != row["hops"]:
            raise ValueError("shortest path depth changed")
        parsed[row["view"]][row["slot"]] = (facts,query)
    if len(rows) != 14 or set(parsed) != {"base","rename"}:
        raise ValueError("wrong scene/view count")
    for slots in parsed.values():
        if set(slots) != set(SLOTS):
            raise ValueError("wrong slot count")
        facts, yes = slots["yes"]
        changed, flipq = slots["flip"]
        if not (facts == slots["no"][0] == slots["unknown"][0] and flipq == yes and
                set(slots["unknown"][1]) <= {n for a,b,_ in facts for n in (a,b)} and
                [e[:2] for e in facts] == [e[:2] for e in changed] and sum(a!=b for a,b in zip(facts,changed)) == 1):
            raise ValueError("triad or counterfactual is not matched")
        names = {}
        signature = []
        for slot in SLOTS:
            ff, qq = slots[slot]
            for a,b,word in ff:
                signature.extend((names.setdefault(a,len(names)),names.setdefault(b,len(names)),word))
            signature.extend(names.setdefault(n,len(names)) for n in qq)
        if not names.keys() <= allowed or occupied.intersection(names):
            raise ValueError("foreign name, or name survives its own rename")
        occupied.update(names)
        canonical.append(signature)
    if canonical[0] != canonical[1]:
        raise ValueError("renaming changes graph or query")
    return occupied


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out",type=Path,default=DEST)
    args=ap.parse_args()
    exposure=json.loads((args.out/"exposure-summary.json").read_text(encoding="utf-8"))
    family_path=args.out/"name-families.json"
    if sha(family_path)!=exposure["families_sha256"]:
        raise ValueError("name freeze changed")
    n_per_style=30
    family_list=json.loads(family_path.read_text(encoding="utf-8"))
    rng=random.Random(exposure["seed"] ^ 0xA14C2)
    vocab=set(VOCAB.read_text(encoding="utf-8-sig"))
    pools={"novel":Novel(family_list, 9*n_per_style*len(STYLES)*2),"familiar":Known()}
    streams={k:io.BytesIO() for k in pools}
    counts=Counter()
    novel_used=set()
    for h in range(1,10):
        for i in range(n_per_style):
            for style in STYLES:
                spec=scene(rng,h,i)
                for arm,pool in pools.items():
                    gid=f"{arm}-h{h}-{style}-{i:03d}"
                    rows,prev=[],set()
                    for view in ("base","rename"):
                        ns=pool.draw(rng,style,spec["count"],prev)
                        prev.update(ns)
                        rows.extend(render(spec,gid,view,style,h,ns))
                    used=audit_group(rows,pool.allowed,vocab)
                    if arm=="novel":
                        if used & novel_used:
                            raise ValueError("novel name reused across independent contexts")
                        novel_used.update(used)
                    counts[(arm,h,style)]+=1
                    for row in rows:
                        streams[arm].write((json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n").encode())
    artifact=args.out/"sealed-cases.zip"
    cases={}
    with zipfile.ZipFile(artifact,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
        for arm,stream in streams.items():
            data=stream.getvalue()
            info=zipfile.ZipInfo(arm+".jsonl", (2026,12,2,0,0,0))
            info.compress_type=zipfile.ZIP_DEFLATED
            archive.writestr(info,data)
            cases[arm]={"sha256":hashlib.sha256(data).hexdigest(),"rows":data.count(b"\n")}
    gate={
        "primary_depths":list(range(1,7)),"extrapolation_depths":[7,8,9],
        "strata":STYLES, "scenes_per_depth_per_arm":120,"scenes_per_style_depth_per_arm":30,
        "minimum_rate":0.90,"minimum_strict_format_and_stop":0.99,"maximum_familiar_minus_novel":0.05,
        "required_pass_metrics":["yes","no","unknown","flip","copy","subject","object","all3_both_views",
                                 "flip_pair_both_views","all_name_roles_both_views","all14"],
        "primary_gate_buckets":"each depth 1-6 separately and each of four name styles pooled over 1-6, both arms",
        "report_buckets":"each depth × style, each slot × view, both arms; 7-9 separately; point estimates and scene-based uncertainty",
        "ce":"report teacher-forced answer token CE, conditional three-label CE, strict format/stop and raw token outputs",
        "one_shot":"preselect exactly one candidate SHA256 using development data before opening this archive; score all groups, both arms; retain first raw output; no tuning on this test",
        "lineage":"familiar source exposure is verified against the complete training corpus, not sampled optimizer batches; verify actual final lineage includes the source and scan all later training inputs for novel strings",
        "family_limit":"novel names are three- and four-character synthetic Chinese names; they are not claimed to identify real people; familiar prefixes may repeat across contexts"}
    manifest={"schema":"sealed-multihop-acceptance-v1","state":"machine-audited/model-unopened",
              "selection":"never inspected individual items; no model run during freeze","gate":gate,"cases":cases,
              "zip_sha256":sha(artifact),"novel_distinct_used":len(novel_used),"known_source_sha256":sha(KNOWN_SOURCE),
              "exposure_summary_sha256":sha(args.out/"exposure-summary.json"),"producer_sha256":sha(Path(__file__))}
    with (args.out/"manifest.json").open("x",encoding="utf-8") as dst:
        json.dump(manifest,dst,ensure_ascii=False,indent=2)
        dst.write("\n")
    print(json.dumps({"cases":cases,"zip_sha256":manifest["zip_sha256"],"novel_distinct_used":len(novel_used),
                      "cells":len(counts),"groups_min_per_cell":min(counts.values())}))


if __name__=="__main__":
    main()
