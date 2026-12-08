"""Build the visit-renaming lexicon from real training entities and explicit already-opened public inputs."""
from collections import Counter,defaultdict
import gzip
import json
from pathlib import Path
import re

from depth_name_isolation import possible_reserved
from prepare_char_identity_course import read_checkpoint_vocab
from verify_role_expansion import ROOT,DIAG,public_names,old_data,records,read,require,sha

HAN=re.compile(r"[\u3400-\u9fff]+")
REL=re.compile(r"([\u3400-\u9fff]{1,4})比([\u3400-\u9fff]{1,4})[大小](?:吗)?")
ROSTER=re.compile(r"名单：([^。；\n]+)")
SMALL=DIAG/"small-query-triad-v1"
EQUAL=DIAG/"small-query-equal-degree-v1"
HISTORY=ROOT/"out/reasoning-expansion/clean-goal-20261201"
MODEL=HISTORY/"weights/mixed-2026-12-02-025654-anchored-role-repair-1024.json"


def split_words(text):
    return {w for span in HAN.findall(text) for i in range(len(span)) for j in range(i+2,min(i+4,len(span))+1)
            if (w:=span[i:j])}


def printed_names(text):
    names=set()
    for group in ROSTER.findall(text):
        names.update(w for w in group.split("、") if HAN.fullmatch(w) and len(w)<=4)
    for clause in re.split(r"[。，：；？\n]",text):
        if m:=REL.fullmatch(clause):
            names.update(m.groups())
    return names


def opened_inputs():
    families={
        "char-identity-course-v1":("dev.jsonl",),
        "name-binding-multihop-v1":("train-pool.jsonl","holdout-pool.jsonl"),
        "name-partner-binding-v1":("dev.jsonl","holdout.jsonl"),
        "entity-bridge-course-v1":("dev-*.jsonl","degree-control-dev.jsonl"),
        "entity-bridge-course-v2":("dev-*.jsonl","degree-control-dev.jsonl"),
        "open-degree-rewire-v1":("cases.jsonl",),
        "matched-binding-names-open-v1":("cases.jsonl",),
        "one-fact-name-roles-v2-plain":("dev-*.jsonl",),
        "one-fact-mixed-length-v1":("dev-*.jsonl",),
        "name-end-boundary-v1":("dev-novel.jsonl",),
        "twohop-paired-structure-k-v1":("open.jsonl",),
        "twohop-paired-structure-k-v2":("open.jsonl",),
        "small-query-triad-v1":("open.jsonl","train.jsonl"),
        "small-query-equal-degree-v1":("open.jsonl","open-sham.jsonl"),
    }
    paths=[]
    for family,globs in families.items():
        for glob in globs:
            files=sorted((DIAG/family).glob(glob))
            require(files,"missing public panel "+family+"/"+glob)
            paths.extend(files)
    for folder in ("reasoning-multihop-2hop-big/v1","reasoning-multihop-2hop-big/v2-clean","reasoning-multihop-pool/v1"):
        paths.extend(ROOT/"data"/folder/f"eval-{s}.jsonl" for s in ("seen","holdout"))
    paths.extend(sorted((ROOT/"data/generalization-7m/v1").glob("*.generalization.jsonl")))
    paths.extend(sorted((ROOT/"out/single-fact-role-expansion-verified-20261202-v1/extracted/eval").glob("*.jsonl")))
    paths.extend((HISTORY/"matrix/cases.jsonl",ROOT/"out/legacy-size-info-frozen-v1/legacy-size-info/cases.jsonl"))
    return sorted(set(paths))


def protection():
    known,old_hashes=public_names(old_data()[0])
    proper=set.union(*known.values())
    visible=set()
    stats={}
    for p in opened_inputs():
        texts=set()
        named=set()
        for r in records(p):
            for m in r.get("messages",()):
                texts.add(m["content"])
            for k in ("question","input","prompt","answer","target"):
                if isinstance(r.get(k),str):
                    texts.add(r[k])
            if isinstance(r.get("pair"),list):
                named.update(r["pair"])
            if isinstance(r.get("family"),list) and r.get("stage")!="echo":
                named.update(r["family"])
        for text in texts:
            named.update(printed_names(text))
            visible.update(split_words(text))
        proper.update(named)
        stats[p.relative_to(ROOT).as_posix()]=dict(sha256=sha(p),distinct_visible_strings=len(texts),proper_entities=len(named))
    for family in ("depth-course-3to9-v1","depth-course-3to9-v2","depth-interior-direction-v1"):
        for p in sorted((DIAG/family).glob("h*-open.jsonl.gz")):
            ns=set()
            with gzip.open(p,"rb") as f:
                for scene in map(json.loads,f):
                    ns.update(n for views in scene["names"].values() for group in views for n in group)
            proper.update(ns)
            stats[p.relative_to(ROOT).as_posix()]=dict(sha256=sha(p),proper_entities=len(ns),all_name_views=True)
    for folder in (SMALL,EQUAL):
        p=folder/"opened-novel-names.json"
        proper.update(read(p))
        stats[p.relative_to(ROOT).as_posix()]=dict(sha256=sha(p),listed_novel=len(read(p)))
    # Any candidate contained within another complete opened identity is also excluded.
    for name in proper:
        visible.update(split_words(name))
    return proper,visible,{"legacy_public_inventory_sha256":old_hashes,"public_visible_files":stats}


def pool():
    dictionary=ROOT/"data/train-names.txt"
    require(sha(dictionary)=="a06551a3d440da7fa1960f6f9398aeed7c7d98e7c8dc57fe72a53552a8c4e994","wrong training name pool")
    permitted=set(dictionary.read_text(encoding="utf8").split())
    source=ROOT/"data/reasoning-multihop-2hop-big/v2-clean/train.jsonl"
    in_train=Counter()
    for r in records(source):
        in_train.update(printed_names(r["messages"][0]["content"]))
    proper,visible,receipt=protection()
    vocab=read_checkpoint_vocab(MODEL)
    require(sha(MODEL)=="8c609dfabb02f8ca5c90a06fbcc3bf86b990a0c5e518b6a1828bd39adcdaad5b","wrong ordinary model vocabulary")
    table=read(DIAG/"char-identity-course-v1/character-frequencies.json")
    chosen={n for n in in_train if n in permitted and 2<=len(n)<=4 and n not in visible and HAN.fullmatch(n) and
            set(n)<=vocab and set(n)<=table.keys() and not set(n)&set("比大小") and not possible_reserved(n) and
            not any(n[i:j] in proper for i in range(len(n)) for j in range(i+1,len(n)+1))}
    cnt=Counter(map(len,chosen))
    require(all(cnt[k]>=1000 for k in (2,3,4)),"insufficient legal pre-existing training names")
    receipt.update(names_dictionary_sha256=sha(dictionary),actual_train_evidence_source=source.relative_to(ROOT).as_posix(),
         actual_train_evidence_sha256=sha(source),actual_source_full_entities=len(in_train),
         proper_protected_entities=len(proper),proper_single_characters=sum(len(n)==1 for n in proper),
         scanned_text_substrings_2_to_4=len(visible),eligible_by_length=dict(sorted(cnt.items())),
         vocabulary_sha256=sha(MODEL),character_frequency_sha256=sha(DIAG/"char-identity-course-v1/character-frequencies.json"))
    return sorted(chosen),table,receipt,proper
