"""Build an optional small mixed-length single-fact course and matched open controls."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
import subprocess
import sys
from tempfile import TemporaryDirectory

import expand_one_fact_name_roles as expanded
import prepare_one_fact_name_roles as v1
from audit_one_fact_expansion_scope import rows
from eval_one_fact_name_roles import audit_pair
from seal_name_corpus import screen


ROOT = v1.ROOT
PACK = ROOT / "out/single-fact-role-expansion-verified-20261202-v1/extracted"
BASE = ROOT / "out/one-fact-name-roles-plain-20261202-v2/cpu-packet"
SEED = 202612022977
LENGTHS = ((2, 3), (2, 4), (3, 4))
PROFILES = ("common", "rare")
SPLITS = ("train", "dev-known", "dev-novel")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load(p):
    return json.loads(p.read_bytes())


def write(p, obj):
    with p.open("xb") as f:
        f.write((json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode())


def joined(a, b):
    return tuple(sorted((a, b)))


def stratum(lengths, profile):
    return f"{lengths[0]}+{lengths[1]}/{profile}"


def lexical_guard():
    require(v1.sha(PACK / "files.json") == "c9009a2b8c62c5d966c05b19360bef53457d59e901fd5f62466cf8d060fd124c",
            "I pack contract drift")
    lock = load(PACK / "files.json")
    for name, h in lock["files"].items():
        require(v1.sha(PACK / name) == h, "I file changed " + name)
    for name, h in lock["old_v2"].items():
        require(v1.sha(BASE / name) == h, "V2 file changed " + name)
    pools, old_pairs, hashes = expanded.protected()
    records = {}
    for r in rows(PACK / "scene-pairs.jsonl"):
        for n, o in zip(r["pair"], r["origins"]):
            desc = r["profile"], o, r["family"]
            require(records.setdefault(n, desc) == desc, "mixed I ownership")
    panel_names = {n for s in ("train", "dev-known") for r in rows(PACK / "eval" / (s+".jsonl")) for n in r["pair"]}
    require(len(panel_names) == 768 and len(records) == 8192, "I control inventory changed")
    pools["I_fit_and_new_combinations"] = panel_names
    freq = load(v1.FREQ)
    vocab = v1.read_checkpoint_vocab(ROOT / "out/elementary-20m/run1-full.json")
    return pools, old_pairs, hashes, records, freq, vocab


def usable_pair(guard, x, y):
    if set(x) & set(y):
        return False
    for a, b in ((x, y), (y, x)):
        for cmp in "大小":
            if any(guard.matcher.hits(f"{a}比{b}{cmp}。")):
                return False
    return True


def training_pairs(guard, records, old_pairs, rng):
    bins = defaultdict(list)
    for n, (profile, origin, i_family) in sorted(records.items()):
        if profile in PROFILES and guard.safe(n):
            bins[profile, len(n), origin != "synthetic"].append(n)
    for values in bins.values():
        rng.shuffle(values)
    all_old = {joined(*p) for p in old_pairs["train"]}
    train, known, used = [], [], set()
    for lengths in LENGTHS:
        for profile in PROFILES:
            cell = stratum(lengths, profile)
            families = []
            for family_no in range(32):
                fam_id = f"{cell}/family-{family_no:03d}"
                members = {length: [] for length in lengths}
                family_names = []
                for length in lengths:
                    for j in range(2):
                        historical = length == lengths[family_no % 2] and j == 0
                        opts = bins[profile, length, historical]
                        # Keep skipped candidates for the next family. Draw order remains reproducible.
                        for k in range(len(opts)-1, -1, -1):
                            n = opts[k]
                            if n in used or any(records[n][2] == records[other][2] or not usable_pair(guard, n, other)
                                                for other in family_names):
                                continue
                            opts.pop(k)
                            used.add(n)
                            family_names.append(n)
                            members[length].append(n)
                            break
                        else:
                            raise ValueError("insufficient safe I names for " + cell)
                families.append((fam_id, members))
                for short in members[lengths[0]]:
                    for long in members[lengths[1]]:
                        require(joined(short, long) not in all_old and
                                "synthetic" in (records[short][1], records[long][1]), "historical pair risk")
                        train.append((cell, [short, long], [fam_id]))
            # A shifted bijection pairs two distinct supplement families; each evaluated name occurs once.
            left = list(range(len(families)))
            rng.shuffle(left)
            choices = []
            for shift in range(1, len(left)):
                proposal = []
                for i, idx in enumerate(left):
                    a = families[idx]
                    b = families[left[(i+shift) % len(left)]]
                    candidates = [(x, y) for x in a[1][lengths[0]] for y in b[1][lengths[1]]
                                  if usable_pair(guard, x, y) and joined(x,y) not in all_old
                                  and "synthetic" in (records[x][1], records[y][1])]
                    if not candidates:
                        break
                    x, y = rng.choice(candidates)
                    proposal.append((cell, [x, y], [a[0], b[0]]))
                if len(proposal) == 32:
                    choices = proposal
                    break
            require(len(choices) == 32, "no complete disjoint-partner matching " + cell)
            known.extend(choices)
    return train, known


def open_pairs(guard, records, rng, historical):
    # Here every I name is itself protected, independently of the controls excluded from the training supplement.
    options = defaultdict(list)
    candidate_set = set()
    for key in PROFILES:
        for length in (2, 3, 4):
            names = options[key, length]
            while len(names) < 112:
                n = guard.proposal({"profile": key, "length": length, "members": [""]})
                if n in candidate_set or n in records or n in guard.familiar or not guard.safe(n) or not guard.unused(n):
                    continue
                guard.add(n, "open-synthetic")
                candidate_set.add(n)
                names.append(n)
    hits = screen(candidate_set, historical)
    options = {k: [n for n in names if n not in hits] for k, names in options.items()}
    result = []
    for lengths in LENGTHS:
        for profile in PROFILES:
            for j in range(32):
                x = options[profile, lengths[0]].pop()
                others = options[profile, lengths[1]]
                for i in range(len(others)-1, -1, -1):
                    if usable_pair(guard, x, others[i]):
                        y = others.pop(i)
                        break
                else:
                    raise ValueError("too few unseen names in " + stratum(lengths, profile))
                result.append((stratum(lengths, profile), [x, y], []))
    return result


def freeze(out, seed):
    require(not out.exists(), "output already exists")
    rng = random.Random(seed)
    pools, old_pairs, panel_hashes, records, freq, vocab = lexical_guard()
    names = load(v1.NAME_SET)
    guard = expanded.Course(freq, vocab, names, pools, old_pairs, rng)
    train, known = training_pairs(guard, records, old_pairs, rng)
    novel_guard = expanded.Course(freq, vocab, names, {**pools, "all_I_names": set(records),
                                 "all_V2_train": {n for p in old_pairs["train"] for n in p}}, old_pairs, rng)
    prior = [ROOT / "data/train-names.txt", *v1.HIST, BASE / "train.jsonl", PACK / "train.jsonl"]
    historical_locks = {p.relative_to(ROOT).as_posix(): v1.sha(p) for p in prior}
    novel = open_pairs(novel_guard, records, rng, prior)
    word_owners = {n: f for _, pair, fam in train for n in pair for f in fam}
    partners = defaultdict(set)
    for _, pair, _ in train:
        for n, other in zip(pair, reversed(pair)):
            partners[n].add(other)
    require(len(partners) == 768 and all(len(v) == 2 for v in partners.values()), "training name budget")
    require(all(n in partners and other not in partners[n] and word_owners[n] != word_owners[other]
            for _, pair, _ in known for n, other in zip(pair, reversed(pair))), "new partner is not independent")
    require(len({n for _, pair, _ in known for n in pair}) == 384, "known evaluation name reused")
    require(len({n for _, pair, _ in novel for n in pair}) == 384, "novel evaluation name reused")
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp) / "packet"
        dest.mkdir()
        files, breakdown = {}, {}
        with (dest / "pairs.jsonl").open("xb") as pairs_out:
            for split, cases in zip(SPLITS, (train, known, novel)):
                rng.shuffle(cases)
                stats = Counter()
                path = dest / (split + ".jsonl")
                with path.open("xb") as out_rows:
                    for i, (cell, pair, families) in enumerate(cases):
                        if rng.getrandbits(1):
                            pair = pair[::-1]
                        gid = f"mixlen-{split}-{i:04d}"
                        checker = novel_guard if split == "dev-novel" else guard
                        rendered = list(v1.render(gid, pair, split, cell))
                        for r in rendered:
                            text = r["question"].removeprefix(v1.HEAD)
                            r["question"] = r["messages"][0]["content"] = text
                            for m in r["messages"]:
                                require(all(c in vocab for c in m["content"]) and not any(checker.matcher.hits(m["content"])),
                                        "visible protected spelling or non-native token")
                            out_rows.write(expanded.compact(r))
                        audit_pair(rendered, user_prompt_tag="")
                        pairs_out.write(expanded.compact({"group":gid, "split":split, "cell":cell, "pair":pair,
                              "family":families, "I_name_origins":[records[n][1] if n in records else "open-synthetic" for n in pair]}))
                        stats[cell] += 1
                files[path.name] = {"pairs": len(cases), "rows": len(cases)*24, "sha256": v1.sha(path)}
                breakdown[split] = dict(stats)
        argv = [sys.executable, str(ROOT / "scripts/seal_name_corpus.py"), "--recheck", *[s+".jsonl" for s in SPLITS]]
        receipt = json.loads(subprocess.run(argv, cwd=dest, check=True, capture_output=True, encoding="utf-8").stdout)
        require(receipt["matched_reserved_names"] == 0 and receipt["sources"] == {k:v["sha256"] for k,v in files.items()},
                "anonymous reservation recheck failed")
        write(dest / "reservation-recheck.json", receipt)
        assets = ("persona.json", "eval_one_fact_name_roles.py", "eval_binding_multihop.py")
        for name in assets:
            (dest / name).write_bytes((BASE / name).read_bytes())
        manifest = {"schema":"small-mixed-length-role-v1", "deployment":False, "user_prompt_tag":"", "seed":seed,
                    "files":files, "pair_registry_sha256":v1.sha(dest/"pairs.jsonl"), "strata":breakdown,
                    "source_ownership":"train uses only previously registered I course names; 128 I fit and 256 I re-pair panel endpoints excluded",
                    "protected_full_names_for_train":len(guard.blocked), "protected_full_names_for_new_dev":len(novel_guard.blocked),
                    "new_open_names":384, "new_open_names_in_prior_inputs":0, "historical_inputs_sha256":historical_locks,
                    "anonymous_reservation_receipt":v1.sha(dest/"reservation-recheck.json"),"original_panels_sha256":panel_hashes,
                    "native_scoring_sha256":{n:v1.sha(dest/n) for n in assets}, "I_files_sha256":v1.sha(PACK/"files.json"),
                    "I_name_origins_train":dict(Counter(records[n][1] for n in partners)),
                    "original_vocab_checkpoint_sha256":v1.sha(ROOT/"out/elementary-20m/run1-full.json"),
                    "char_frequency_sha256":v1.sha(v1.FREQ), "generator_sha256":v1.sha(Path(__file__))}
        write(dest/"manifest.json", manifest)
        dest.rename(out)
    print(json.dumps(files), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    freeze(args.out, args.seed)
