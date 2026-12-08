"""Read-only verification of original and expanded plain single-fact role corpora."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
from itertools import groupby
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from audit_held_name_exposure import NameMatcher
from eval_one_fact_name_roles import audit_pair
from prepare_char_identity_course import read_checkpoint_vocab

ROOT = Path(__file__).resolve().parents[1]
DIAG = ROOT/"data/reasoning-diagnostics"
ORIGINAL = DIAG/"one-fact-name-roles-v2-plain"
DELIVERY = ROOT/"out/one-fact-name-roles-plain-20261202-v2/delivery.json"
PROFILE = ("common","rare","shared-prefix","shared-suffix")
BASE_SHA = "69f4151e21b453868dce6dd58d7654da9545eb8d71266aaabb5fc297d580a8ba"


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def records(path):
    with path.open("rb") as f:
        yield from map(json.loads, f)


def canon(pair):
    return tuple(sorted(pair))


def old_data():
    require(sha(DELIVERY) == BASE_SHA, "wrong original V2 package receipt")
    locked = read(DELIVERY)["files"]
    for name, digest in locked.items():
        if name.endswith(".py"):
            path = ROOT/"scripts"/name
        elif name == "persona.json":
            path = ROOT/"data/persona/rabbit.json"
        else:
            path = ORIGINAL/name
        require(sha(path) == digest, "original frozen input drifted: "+name)
    old_pairs = {}
    for split in ("train","dev-known","dev-novel"):
        groups = {}
        for group, batch in groupby(records(ORIGINAL/(split+".jsonl")),lambda x:x["group"]):
            rows = list(batch)
            audit_pair(rows,"")
            require(group not in groups, "duplicate old group")
            groups[group] = canon(rows[0]["pair"])
        old_pairs[split] = groups
    require([len(d) for d in old_pairs.values()] == [384,120,120], "old V2 group sizes changed")
    return old_pairs, locked


def public_names(old):
    protected = {s:{n for pair in old[s].values() for n in pair} for s in ("dev-known","dev-novel")}
    matched = DIAG/"matched-binding-names-open-v1/mappings.jsonl"
    rewire = DIAG/"open-degree-rewire-v1/names-by-scene.json"
    depth = DIAG/"depth-course-3to9-v2"
    hashes = {"matched":sha(matched),"rewire":sha(rewire),"depth_manifest":sha(depth/"manifest.json")}
    require(list(hashes.values()) == [
        "2d272b5430b3a48b7dbdbeedd9d348eea94dbbe6554c414e1e1f9bfcdaf4daaa",
        "47391d4260610410b6ba2260c1c5e50385da8a7cef5aaeb2552d87547c5a4c42",
        "22ea12e36bc7286d4d632d26cf460beecf13c19df823cb98e90ec4d38856ec2f"], "wrong opened name panels")
    protected["matched-novel"] = {n for r in records(matched) for n in r["names_in_role_order"]["public_novel"]}
    protected["rewire-novel"] = {n for r in read(rewire).values() for n in r["public_novel"]["names"]}
    inventory = ROOT/"out/depth-course-open-20261202-v1"
    actual = inventory/"name-inventory.json"
    synthetic = inventory/"synthetic-inventory.json"
    holdout = ROOT/"data/holdout-names.txt"
    hashes.update(depth_public_inventory=sha(actual), depth_synthetic_inventory=sha(synthetic), old_holdout=sha(holdout))
    require(hashes["depth_public_inventory"]=="edd788df469ff3c64f2e8be7db81d4bbd53b1dfa37fd760642cac42bb7a5e723" and
            hashes["depth_synthetic_inventory"]=="702b5402f05bedbd7b1b6b1d959e5a3197771553bd068395a8c3abdcd4e79424" and
            hashes["old_holdout"]=="a075d2a690fc4367668e80543ec1adf004d777ea41dbee41a1b2c85738e615e3", "wrong protected inventories")
    synth = read(synthetic)
    protected["depth-public-inventory"] = set(read(actual)["public_novel"])
    protected["depth-synthetic-inventory"] = ({n for row in synth["nested_families"] for n in row[2:]} |
                                               {row[1] for row in synth["fillers"]})
    protected["previous-open-holdout"] = set(holdout.read_text(encoding="utf8").split())
    prior = ROOT/"out/open-rewire-source-audit-20261202-v1/names.json"
    protected["all-original-public"] = set(read(prior)["public_novel"])
    require((len(protected["depth-public-inventory"]),len(protected["depth-synthetic-inventory"]),
             len(protected["previous-open-holdout"]),len(protected["all-original-public"]))==(14431,22220,20000,6007),
            "public inventory population mismatch")
    protected["depth-public"] = set()
    protected["depth-synthetic"] = set()
    manifest = read(depth/"manifest.json")
    for h in range(3,10):
        path = depth/f"h{h}-open.jsonl.gz"
        hashes[path.name] = sha(path)
        require(hashes[path.name] == manifest["depths"][str(h)]["open"]["sha256"], "wrong opened depth source")
        with gzip.open(path,"rb") as f:
            for r in map(json.loads,f):
                for field, dest in (("public_novel","depth-public"),("synthetic_nested","depth-synthetic")):
                    for group in r["names"].get(field,[]):
                        protected[dest].update(group)
    return protected, hashes


def check_profile(profile,a,b,frequency):
    require(profile in PROFILE and a!=b and a not in b and b not in a, "invalid pair")
    if profile in ("common","rare"):
        require(not set(a)&set(b),"unplanned same-character distraction")
        if profile=="common":
            require(all(frequency[c]["source_quartile"]>=3 for c in a+b),"wrong common-character stratum")
        else:
            require(all(any(frequency[c]["source_quartile"]==1 for c in n) for n in (a,b)),"wrong rare-character stratum")
    else:
        require(len(a)==len(b) and sum(x!=y for x,y in zip(a,b,strict=True))==1, "near names differ at wrong count")
        require((a[:-1]==b[:-1]) if profile=="shared-prefix" else (a[1:]==b[1:]), "near-name position differs")


def check_rendered_rows(pack, locked_pairs, protected, frequency):
    forbidden = set.union(*protected.values())
    matcher = NameMatcher(sorted(forbidden))
    dev = protected["dev-known"] | protected["dev-novel"]
    require(len(dev)==480, "wrong old develop name cohort")
    forbidden_substrings = {n[i:j] for n in forbidden for i in range(len(n)) for j in range(i+2,len(n)+1)}
    groups = {}
    degree = Counter()
    profiles = Counter()
    messages = Counter()
    unique_pairs = set()
    role_counts = Counter()
    chars = {name:Counter() for name in ("answer_name_tokens","user_tokens","assistant_tokens","unique_names_with_char")}
    for group, block in groupby(records(pack/"train.jsonl"),lambda r:r["group"]):
        rows = list(block)
        require(group not in groups and group not in locked_pairs["train"],"duplicate scene or ID reused from prior train")
        cells = audit_pair(rows, "")
        first = rows[0]
        a,b = first["pair"]
        profile = first["profile"]
        pair = canon((a,b))
        require(pair not in unique_pairs,"duplicate unordered training pair")
        unique_pairs.add(pair)
        check_profile(profile,a,b,frequency)
        require(not {a,b}&forbidden_substrings,"a train name is nested inside a protected name")
        for row in rows:
            require(row["scene"]==group and row["split"]=="train" and row["hops"]==1 and
                    row["style"]==profile and row["id"]=="/".join((group,row["view"],row["comparator"],row["slot"])),
                    "mutable group or invalid ID")
            for msg in row["messages"]:
                require(next(iter(matcher.hits(msg["content"])), None) is None, "protected literal occurs in model input or target")
                messages[msg["role"]] += 1
                chars[msg["role"]+"_tokens"].update(msg["content"])
            chars["answer_name_tokens"].update(row["answer"])
        for order in ("ab","ba"):
            for slot in ("larger","smaller"):
                p,q = cells[order,"大",slot],cells[order,"小",slot]
                require(sum(x!=y for x,y in zip(p["question"],q["question"],strict=True))==1
                        and p["answer"]!=q["answer"], "comparator flip is not minimal")
                role_counts[slot] += 1
        groups[group] = (a,b,profile)
        profiles[profile] += 1
        degree.update([a,b])
    require(profiles == dict.fromkeys(PROFILE,2048) and len(groups)==8192,"expected 8192 balanced source scenes")
    require(messages == {"user":196608,"assistant":196608}, "partial visible-message audit")
    old_edges = set(locked_pairs["train"].values())
    require(not unique_pairs&old_edges,"new edge duplicates an older training pair")
    require(sum(k>=2 for k in degree.values())>=512,"fewer than 512 names have more than one partner")
    for name in degree:
        chars["unique_names_with_char"].update(set(name))
    return groups, chars, {"unique_edges":len(unique_pairs),"new_scenes":len(groups),"rows":sum(messages.values())//2,
            "profiles":dict(profiles),"messages":dict(messages),"protected_literal_hits":0,"old_development_nested_hits":0,
            "old_training_pair_overlap":0,"names":len(degree),"names_with_multiple_partners":sum(k>=2 for k in degree.values()),
            "degree_histogram":dict(sorted(Counter(degree.values()).items())),"minimal_comparator_pairs":dict(role_counts)}


def name_origins(pack, groups, old, frequency, registry):
    full_names = set()
    held_registry = set(registry["public_novel"])
    families = defaultdict(list)
    old_names = {n for edge in old["train"].values() for n in edge}
    origins = {}
    seen_scenes = set()
    lengths = Counter()
    for r in records(pack/"scene-pairs.jsonl"):
        group = r["group"]
        a,b,profile = groups[group]
        require(group not in seen_scenes and r["pair"]==[a,b] and r["profile"]==profile,"edge registry differs from rendered rows")
        require(len(a)==len(b)==r["length"] and r["length"] in (2,3,4),"lengths differ")
        seen_scenes.add(group)
        for n, origin in zip((a,b),r["origins"],strict=True):
            require(origin == origins.setdefault(n,origin),"inconsistent name source attribution")
            if n in old_names:
                require(origin=="v2-train","prior trained name mislabeled")
            elif registry["familiar"].get(n,0)>=3:
                require(origin=="A-familiar","previously attested frequent name mislabeled")
            else:
                require(origin=="synthetic" and n not in registry["familiar"],"invalid synthetic name attribution")
            require(n not in held_registry and all(c in frequency for c in n),"unapproved name characters or public entry")
            full_names.add(n)
        families[r["family"]].append((profile,r["length"],r["cycle_position"],a,b))
    require(seen_scenes==groups.keys(),"partial scene metadata")
    degrees = Counter()
    cohort = Counter()
    anchors = Counter()
    by_family = {}
    for family, rows in families.items():
        require(len(rows)==4 and len({(p,k) for p,k,_,_,_ in rows})==1 and len({i for _,_,i,_,_ in rows})==4, "bad family")
        nodes = Counter(n for _,_,_,a,b in rows for n in (a,b))
        require(len(nodes)==4 and set(nodes.values())=={2},"not a four-name cycle")
        require(sum(origins[n]=="synthetic" for n in nodes)==3,"each family needs exactly one previous-name anchor")
        for n in nodes:
            require(n not in by_family,"different families share names")
            by_family[n]=family
        profile, size, *_ = rows[0]
        lengths[profile,size] += 1
        anchors[profile] += any(n in old_names for n in nodes)
        cohort.update(origins[n] for n in nodes)
        degrees.update(nodes)
    require(len(families)==2048 and len(full_names)==8192 and set(degrees.values())=={2}, "incomplete cycle graph")
    require(lengths=={(p,k):n for p in PROFILE for k,n in ((2,256),(3,128),(4,128))},"wrong per-stratum lengths")
    for n in full_names:
        for k in range(2,len(n)):
            require(all(n[i:i+k] not in full_names for i in range(len(n)-k+1)), "complete train names nested")
    million = ROOT/"data/train-names.txt"
    require(sha(million)=="a06551a3d440da7fa1960f6f9398aeed7c7d98e7c8dc57fe72a53552a8c4e994","wrong original name dictionary")
    invent = {n for n in full_names if origins[n]=="synthetic"}
    # Test both directions without loading the million-element dictionary or a table of all its substrings.
    shorter = defaultdict(set)
    for n in invent:
        for i in range(len(n)):
            for j in range(i+2,len(n)+1):
                if j-i < len(n):
                    shorter[n[i:j]].add(n)
    synthetic_with_old_part = set()
    with million.open(encoding="utf8") as f:
        for text in f:
            n = text.strip()
            synthetic_with_old_part.update(shorter.get(n,()))
            require(not any(n[i:j] in invent for i in range(len(n)) for j in range(i+2,len(n)+1)),
                    "complete new name appears literally in the historic training-name dictionary")
    return invent, {"families":len(families),"family_degree":{str(k):n for k,n in Counter(degrees.values()).items()},
            "synthetic_names":len(invent),"complete_synthetic_names_inside_million":0,
            "synthetic_names_containing_shorter_million_pool_names":len(synthetic_with_old_part),"historic_name_dictionary_sha256":sha(million),
            "origins":dict(cohort),"old_anchor_families":dict(anchors),
            "length_counts_per_profile":{p:{str(i):lengths[p,i] for i in (2,3,4)} for p in PROFILE}}


def check_prior_exposure(names):
    sources = read(ORIGINAL/"manifest.json")["historical_training_sources"]
    require(len(sources)==16,"incomplete original training source inventory")
    matcher = NameMatcher(sorted(names))
    audited = {}
    with TemporaryDirectory() as temp:
        patterns = Path(temp)/"synthetic.txt"
        patterns.write_text("\n".join(sorted(names))+"\n",encoding="utf8")
        for rel, registry in sources.items():
            path = ROOT/rel
            require(sha(path)==registry["sha256"],"old training source changed")
            # Escaped or mixed Chinese strings require decoding even without a raw literal match.
            command = ["rg","--no-config","--no-heading","--no-filename","--no-line-number","--color","never",
                       "-a","-F","-f",str(patterns),"-e",r"\u","--",str(path)]
            candidates = 0
            with subprocess.Popen(command,stdout=subprocess.PIPE) as proc:
                for line in proc.stdout:
                    candidates += 1
                    for m in json.loads(line)["messages"]:
                        if next(iter(matcher.hits(m["content"])),None) is not None:
                            proc.kill()
                            raise ValueError("newly composed training name occurred in model-visible historical data: "+rel)
                require(proc.wait() in (0,1),"historical prefilter failed")
            audited[rel] = {"source_sha256":registry["sha256"],"source_rows":registry["rows"],
                            "candidate_rows_decoded":candidates,"synthetic_visible_hits":0}
    return audited


def verify(pack):
    old, locked = old_data()
    manifest = read(pack/"manifest.json")
    protected, panel_hashes = public_names(old)
    frequencies = DIAG/"char-identity-course-v1/character-frequencies.json"
    registry = ROOT/"out/open-rewire-source-audit-20261202-v1/names.json"
    require(sha(frequencies)=="46b9092a190700d0fd156ef0633098829a8feb4e9d819fa3e26e409099a23b00"
            and sha(registry)=="286dec065f59cd7072119e5b5364092c137cc327b6ad7051d23210e26f5b2a6f","wrong name/exposure tables")
    freq = read(frequencies)
    for name, spec in manifest["files"].items():
        require(Path(name).name==name and sha(pack/name)==spec["sha256"], "expanded manifest SHA mismatch: "+name)
    require(manifest.get("user_prompt_tag","")=="" and manifest["files"]["train.jsonl"]["rows"]==196608 and
            manifest["original_v2_file_sha256"]=={k:locked[k] for k in ("train.jsonl","dev-known.jsonl","dev-novel.jsonl")}
            and manifest["original_v2_manifest"]==locked["manifest.json"], "wrong original/expanded source")
    groups, chars, geometry = check_rendered_rows(pack,old,protected,freq)
    synthetic, graph = name_origins(pack,groups,old,freq,read(registry))
    historical = check_prior_exposure(synthetic)
    char_table = read(pack/"characters.json")["characters"]
    for c in chars["answer_name_tokens"]:
        actual = char_table[c]
        for key, counts in chars.items():
            require(actual[key]==counts[c],"character exposure differs from actual text")
        for key in ("source_occurrences","source_quartile"):
            require(actual[key]==freq[c][key],"character source exposure mismatch")
    model = ROOT/"out/reasoning-expansion/clean-goal-20261201/weights/mixed-2026-12-02-011457-bridge-ce-replay-2k.json"
    require(sha(model)=="f1d3da2a808440e26b639f46d0b7c6d91240999287a390bc22fc96635bde637a","wrong vocabulary checkpoint")
    vocab = set(read_checkpoint_vocab(model))
    require((chars["user_tokens"].keys()|chars["assistant_tokens"].keys())<=vocab,"out of vocabulary model text")
    seal = read(pack/"reservation-recheck.json")
    proc = subprocess.run([sys.executable,str(ROOT/"scripts/seal_name_corpus.py"),"--recheck","train.jsonl"],
                          cwd=pack,text=True,encoding="utf8",capture_output=True,check=True)
    require(json.loads(proc.stdout)==seal and seal["matched_reserved_names"]==0 and seal["sources"]=={"train.jsonl":sha(pack/"train.jsonl")},
            "opaque reservation fingerprint recheck disagrees")
    return {"verified":True,"expanded_file_hashes":{n:sha(pack/n) for n in
            ("manifest.json","train.jsonl","scene-pairs.jsonl","characters.json","reservation-recheck.json")},
            "original_v2_file_sha256":locked,"geometry":geometry,"graph":graph,
            "synthetic_visible_history":historical,"vocabulary_source_sha256":sha(model),"visible_oov":0,
            "character_answer_codepoints_checked":len(chars["answer_name_tokens"]),
            "protected_name_counts":{k:len(ns) for k,ns in protected.items()},"protected_inventory_sha256":panel_hashes,
            "anonymous_reservation_matches":0,"checker_sha256":sha(Path(__file__))}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    result=verify(args.pack.resolve())
    with args.out.open("x",encoding="utf8",newline="\n") as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
        f.write("\n")
    print(json.dumps(result["geometry"],ensure_ascii=False))
