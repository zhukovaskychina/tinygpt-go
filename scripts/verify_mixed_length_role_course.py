"""Read back the mixed-length role course, check held names, and archive a verified scoring packet."""
import argparse
from collections import Counter, defaultdict
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile

from audit_held_name_exposure import NameMatcher
from eval_one_fact_name_roles import load as scored_rows
from prepare_char_identity_course import read_checkpoint_vocab
from seal_name_corpus import screen
from verify_role_expansion import check_profile, old_data, public_names, read, records, require, sha


ROOT = Path(__file__).resolve().parents[1]
ORIG = ROOT / "out/single-fact-role-expansion-verified-20261202-v1/extracted"
SPLITS = ("train", "dev-known", "dev-novel")


def words_inside(n):
    return {n[i:j] for i in range(len(n)) for j in range(i+2, len(n)+1)}


def new_file(path, item):
    with path.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(item, f, ensure_ascii=False, indent=2)
        f.write("\n")


def audit(pack):
    old, old_files = old_data()
    public, fingerprints = public_names(old)
    I_registry = read(ORIG / "files.json")
    require(sha(ORIG / "files.json") == "c9009a2b8c62c5d966c05b19360bef53457d59e901fd5f62466cf8d060fd124c",
            "extension source identity changed")
    old_names = {n for pair in old["train"].values() for n in pair}
    locked = set.union(*public.values())
    I_names = {}
    for r in records(ORIG / "scene-pairs.jsonl"):
        I_names.update(zip(r["pair"], r["origins"]))
    fit_repair = {n for s in ("train", "dev-known") for r in records(ORIG/"eval"/(s+".jsonl")) for n in r["pair"]}
    require(len(fit_repair) == 768 and len(locked) == 42515 and len(I_names) == 8192, "protected inventory changed")
    frozen = locked | fit_repair
    m = read(pack / "manifest.json")
    require(all(sha(pack/k) == old_files[k] for k in ("persona.json","eval_one_fact_name_roles.py","eval_binding_multihop.py")),
            "native scorer/persona changed")
    require(sha(pack/"pairs.jsonl") == m["pair_registry_sha256"], "pair metadata identity changed")
    index = {r["group"]: r for r in records(pack/"pairs.jsonl")}
    freq = read(ROOT/"data/reasoning-diagnostics/char-identity-course-v1/character-frequencies.json")
    vocab = read_checkpoint_vocab(ROOT/"out/elementary-20m/run1-full.json")
    sets = {}
    edges = {}
    partner_map = defaultdict(set)
    family_map = {}
    strata = {}
    all_names = {}
    for split, quota in zip(SPLITS, (128,32,32)):
        by_group = defaultdict(list)
        block = frozen | set(I_names) | old_names if split=="dev-novel" else frozen
        matcher = NameMatcher(sorted(block))
        subwords = {part for n in block for part in words_inside(n)}
        for row in scored_rows(pack, split, 0):
            for msg in row["messages"]:
                require(not any(matcher.hits(msg["content"])) and all(c in vocab for c in msg["content"]),
                        "exposed protected name or non-native input token")
            by_group[row["group"]].append(row)
        lens, undirected, names = Counter(), set(), set()
        member_counts = Counter()
        for group, batch in by_group.items():
            sample = batch[0]
            pair = tuple(sample["pair"])
            edge = tuple(sorted(pair))
            profile = sample["profile"].split("/")[-1]
            lengths = tuple(sorted(map(len, pair)))
            cell = f"{lengths[0]}+{lengths[1]}/{profile}"
            require(lengths in ((2,3),(2,4),(3,4)) and cell == sample["profile"] and cell == sample["style"],
                    "actual name lengths and profile disagree")
            require(group in index and index[group]["split"] == split and tuple(index[group]["pair"]) == pair,
                    "pair registry and scored text differ")
            check_profile(profile, *pair, freq)
            require(edge not in undirected, "duplicate scene edge")
            undirected.add(edge)
            for n in pair:
                require(n not in subwords and not (words_inside(n)&block), "bidirectional name containment")
                require((n in I_names) == (split!="dev-novel"), "name source ownership mismatch")
                member_counts[n] += 1
                names.add(n)
            if split == "train":
                require(index[group]["family"] and len(index[group]["family"])==1, "no registered training family")
                for n, p in zip(pair, reversed(pair)):
                    partner_map[n].add(p)
                    require(family_map.setdefault(n,index[group]["family"][0])==index[group]["family"][0], "family reused")
            lens[cell] += 1
        require(len(lens)==6 and set(lens.values()) == {quota} and all(v==(2 if split=="train" else 1)
                for v in member_counts.values()), "unbalanced stratum or reused evaluation name")
        sets[split], edges[split], strata[split], all_names[split] = names, undirected, dict(lens), len(names)
    require(len(index)==1152 and len(partner_map)==768 and all(len(v)==2 for v in partner_map.values()),
            "source-pair or partner count differs")
    require(sets["dev-known"] <= sets["train"] and not sets["dev-novel"] & sets["train"] and
            all(family_map[a]!=family_map[b] for a,b in edges["dev-known"]), "new combination crosses split incorrectly")
    old_edges = set(old["train"].values())
    I_edges = {tuple(sorted(r["pair"])) for r in records(ORIG/"scene-pairs.jsonl")}
    require(not edges["train"] & (old_edges|I_edges) and not edges["dev-known"] & (edges["train"]|old_edges|I_edges),
            "pair repeated in historical training or supplemental training")
    children = [ROOT/p for p in m["historical_inputs_sha256"]]
    require(len(children)==19 and all(sha(p)==m["historical_inputs_sha256"][p.relative_to(ROOT).as_posix()] for p in children),
            "historical SHA drift")
    require(not screen(sets["dev-novel"], [*children,pack/"train.jsonl"]), "actual new-name historical literal exposure")
    historically_novel = {n for n in sets["train"] if I_names[n]=="synthetic"}
    require(all(set(e)&historically_novel for e in edges["train"] | edges["dev-known"]) and
            not screen(historically_novel, [p for p in children if p!=ORIG/"train.jsonl"]), "old co-occurrence cannot be excluded")
    # A new diagonal can be absent as an explicit edge but still co-occur in an older dialogue.
    lookup = defaultdict(set)
    for a,b in edges["dev-known"] | edges["train"]:
        lookup[a].add(b)
        lookup[b].add(a)
    matcher = NameMatcher(sorted(lookup))
    for r in records(ORIG/"train.jsonl"):
        seen = {hit for msg in r["messages"] for hit in matcher.hits(msg["content"])}
        require(not any(seen & lookup[n] for n in seen), "historical I dialogue contained both mixed names")
    matcher = NameMatcher(sorted(sets["dev-known"]))
    for r in records(pack/"train.jsonl"):
        seen = {hit for msg in r["messages"] for hit in matcher.hits(msg["content"])}
        require(not any(tuple(sorted((n,other))) in edges["dev-known"] for n in seen for other in seen if n!=other),
                "held combination text visible in supplement")
    result = subprocess.run([sys.executable,str(ROOT/"scripts/seal_name_corpus.py"),"--recheck",*[s+".jsonl" for s in SPLITS]],
                            cwd=pack,check=True,capture_output=True,encoding="utf-8")
    reservation = json.loads(result.stdout)
    require(reservation==read(pack/"reservation-recheck.json") and reservation["matched_reserved_names"]==0,
            "anonymous reservation recheck disagrees")
    return {"verified":True,"roots":{"original_public_names":len(locked),"I_extra_control_names":len(fit_repair)},
            "strata":strata,"unique_names":all_names,"subset_history_checked":len(children),"unseen_history_hits":0,
            "new_mixed_pairs_historical_visible_cotrajectories":0,"dev_known_pair_text_hits_in_supplement":0,
            "native_full_groups_loaded":{s:len(edges[s]) for s in SPLITS},"native_scoring_sha256":m["native_scoring_sha256"],
            "anonymous_reservation":reservation, "generator_sha256":m["generator_sha256"],"audit_script_sha256":sha(Path(__file__))}


def bundle(pack, out):
    require(not out.exists(), "output exists")
    report = audit(pack)
    out.mkdir(parents=True)
    new_file(out/"audit.json",report)
    items = {p.name:p for p in pack.iterdir() if p.is_file()}
    items["audit.json"] = out/"audit.json"
    hashes = {k:sha(v) for k,v in sorted(items.items())}
    new_file(out/"files.json",{"deployment":False,"files":hashes,"training_source":"train.jsonl","open_splits":list(SPLITS[1:])})
    items["files.json"] = out/"files.json"
    archive = out/"mixed-length-single-fact-v1.tar.xz"
    with tarfile.open(archive,"x:xz",format=tarfile.USTAR_FORMAT,preset=6) as sink:
        for name, path in sorted(items.items()):
            content = path.read_bytes()
            item = tarfile.TarInfo(name)
            item.size = len(content)
            sink.addfile(item, io.BytesIO(content))
    with tarfile.open(archive,"r:xz") as restored:
        require(set(restored.getnames())==set(items) and all(hashlib.sha256(restored.extractfile(k).read()).hexdigest()==sha(p)
                for k,p in items.items()), "archive failed read-back")
    delivery={"archive":archive.name,"sha256":sha(archive),"bytes":archive.stat().st_size,"files_sha256":sha(out/"files.json")}
    new_file(out/"delivery.json",delivery)
    print(json.dumps(delivery),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    bundle(a.pack.resolve(),a.out)
