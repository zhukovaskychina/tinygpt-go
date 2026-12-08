"""Add training-only single-fact pairs with multiple partners and frozen historical controls."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
import subprocess
import sys
from tempfile import TemporaryDirectory

import audit_one_fact_expansion_scope as opened
from audit_held_name_exposure import NameMatcher
from depth_name_isolation import possible_reserved
from eval_one_fact_name_roles import audit_pair
import prepare_one_fact_name_roles as old
from seal_name_corpus import screen


ROOT=old.ROOT
SEED=202612022819
PROFILES=old.PROFILES
OLD=opened.ROLE
CYCLES={2:256,3:128,4:128}
COHORTS=("v2-train","A-familiar","synthetic")


def read(p):
    return json.loads(p.read_bytes())


def compact(v):
    return (json.dumps(v,ensure_ascii=False,separators=(",",":"))+"\n").encode()


def save(p,v):
    with p.open("xb") as f:f.write((json.dumps(v,ensure_ascii=False,indent=2)+"\n").encode())


def protected():
    groups,pairs,hashes=opened.panelsets()
    extra=opened.O/"depth-course-open-20261202-v1"
    regular=extra/"name-inventory.json";synth=extra/"synthetic-inventory.json";held=ROOT/"data/holdout-names.txt"
    reg=read(synth)
    groups.update(public_full_depth_inventory=set(read(regular)["public_novel"]),
                  synthetic_full_depth_inventory={n for s in reg["nested_families"] for n in s[2:]}|{n[1] for n in reg["fillers"]},
                  full_old_public_name_registry=set(read(old.NAME_SET)["public_novel"]),
                  full_open_holdout_name_list=set(held.read_text(encoding="utf-8-sig").splitlines()))
    for p in (regular,synth,held,old.NAME_SET):hashes[p.relative_to(ROOT).as_posix()]=old.sha(p)
    return groups,pairs,hashes


class Characters:
    def __init__(self, freq, vocab, rng):
        self.rng=rng
        self.all=sorted(c for c in freq if c in vocab and "\u3400"<=c<="\u9fff" and c not in "比大小较")
        self.options={"all":self.all,"high":[c for c in self.all if freq[c]["source_quartile"]>=3],
                      "rare":[c for c in self.all if freq[c]["source_quartile"]==1]}
        self.deck=defaultdict(list)

    def draw(self,key):
        if not self.deck[key]:
            self.deck[key]=self.options[key].copy();self.rng.shuffle(self.deck[key])
        return self.deck[key].pop()


class Course:
    def __init__(self, freq, vocab, registry, pools, old_pairs, rng):
        self.freq=freq;self.rng=rng;self.words=Characters(freq,vocab,rng)
        self.familiar=set(registry["familiar"]);self.old_names={n for p in old_pairs["train"] for n in p}
        self.blocked=set.union(*pools.values());self.forbidden_substrings={x for n in self.blocked for x in old.substr(n)}
        self.matcher=NameMatcher(sorted(self.blocked))
        self.origins={};self.used_parts=Counter();self.black=set();self.confirmed=set();self.families=[]
        self.letters=Counter();self.available=set(self.words.all)
        self.old_profile={}
        for r in opened.rows(OLD/"train.jsonl"):
            if r["slot"]=="larger" and r["view"]=="ab" and r["comparator"]=="大":
                self.old_profile.update(dict.fromkeys(r["pair"],r["profile"]))
        self.old_filtered=Counter()

    def safe(self,n):
        if (not 2<=len(n)<=4 or set(n)-self.available or n in self.forbidden_substrings or old.substr(n)&self.blocked
                or possible_reserved(n)):return False
        context="\0".join((n+"比","比"+n+"大。","比"+n+"小。",old.COPY+n+"。","答案："+n+"。"))
        return not any(self.matcher.hits(context)) and not possible_reserved(context)

    def unused(self,n):
        return not self.used_parts[n] and not any(s in self.origins for s in old.substr(n))

    def add(self,n,origin):
        if n in self.origins or not self.unused(n):raise ValueError("duplicate or embedded full entity")
        self.origins[n]=origin;self.used_parts.update(old.substr(n));self.letters.update(n)

    def remove(self,n):
        del self.origins[n];self.used_parts.subtract(old.substr(n));self.letters.subtract(n)

    def anchors(self):
        by=defaultdict(list)
        for n in sorted(self.old_names):
            if self.safe(n):by[self.old_profile[n],len(n)].append(n);self.add(n,"v2-train")
            else:self.old_filtered[self.old_profile[n]]+=1
        others=sorted(self.familiar-self.old_names);self.rng.shuffle(others)
        available=defaultdict(list)
        for n in others:
            if not self.safe(n):continue
            for p in PROFILES:
                qs=[self.freq[c]["source_quartile"] for c in n]
                if (p=="common" and min(qs)<3) or (p=="rare" and min(qs)!=1):continue
                available[p,len(n)].append(n)
        self.anchors_used=0
        for p in PROFILES:
            for length,quota in CYCLES.items():
                anchors=by[p,length]
                if len(anchors)>quota:raise ValueError("too many original anchors for stratum")
                while len(anchors)<quota:
                    n=available[p,length].pop()
                    if not self.unused(n):continue
                    if any(n in old_n or old_n in n for old_n in self.old_names):continue
                    self.add(n,"A-familiar");anchors.append(n)
                self.rng.shuffle(anchors)
                self.families.extend({"profile":p,"length":length,"members":[n]} for n in anchors)
        self.rng.shuffle(self.families)

    def proposal(self,group,force=None):
        p=group["profile"];length=group["length"];a=group["members"][0]
        if p=="shared-prefix":return a[:-1]+(force or self.words.draw("all"))
        if p=="shared-suffix":return (force or self.words.draw("all"))+a[1:]
        chars=[self.words.draw("high" if p=="common" else "all") for _ in range(length)]
        if p=="rare":chars[self.rng.randrange(length)]=self.words.draw("rare")
        return "".join(chars)

    def valid_synthetic(self,n,group):
        if (n in self.black or n in self.familiar or any(n in f or f in n for f in self.old_names-self.origins.keys()) or
                not self.safe(n) or not self.unused(n)):return False
        if group["profile"] in ("common","rare") and any(set(n)&set(m) for m in group["members"]):return False
        for m in group["members"]:
            for l,r in ((m,n),(n,m)):
                if any(self.matcher.hits(l+"比"+r+"大。")) or any(self.matcher.hits(l+"比"+r+"小。")):return False
        return True

    def fill(self,group):
        for _ in range(20000):
            n=self.proposal(group)
            if self.valid_synthetic(n,group):
                self.add(n,"synthetic");group["members"].append(n);return
        raise ValueError("insufficient safe partners for "+group["profile"])

    def cover_missing(self):
        near=[g for g in self.families if g["profile"].startswith("shared-")]
        for char in self.words.all:
            if self.letters[char]:continue
            self.rng.shuffle(near)
            for g in near:
                n=self.proposal(g,char)
                if not self.valid_synthetic(n,g):continue
                choices=[i for i in range(1,4) if self.letters[g["members"][i][-1 if g["profile"]=="shared-prefix" else 0]]>1]
                if not choices:continue
                idx=self.rng.choice(choices);self.remove(g["members"][idx]);self.add(n,"synthetic");g["members"][idx]=n;break
            else:raise ValueError("cannot cover legal character")

    def screen_generated(self,paths):
        self.anchors()
        for group in self.families:
            for _ in range(3):self.fill(group)
        for attempt in range(12):
            self.cover_missing()
            synthetic={n for n,v in self.origins.items() if v=="synthetic"}
            pending=synthetic-self.confirmed
            hits=screen(pending,paths) if pending else set()
            self.confirmed.update(pending-hits);self.black.update(hits)
            print(f"history_screen={attempt+1} new_candidates={len(pending)} hits_removed={len(hits)}",flush=True)
            if not hits:return
            for group in self.families:
                for n in group["members"][1:].copy():
                    if n in hits:
                        self.remove(n);group["members"].remove(n);self.fill(group)
        raise ValueError("could not finish screening synthetic names")


def build(out,seed):
    if out.exists():raise FileExistsError(out)
    groups,old_pairs,panel_hashes=protected()
    freq=read(old.FREQ);vocab=old.read_checkpoint_vocab(ROOT/"out/elementary-20m/run1-full.json");orig=read(OLD/"manifest.json")
    course=Course(freq,vocab,read(old.NAME_SET),groups,old_pairs,random.Random(seed))
    namefile=ROOT/"data/train-names.txt"
    prior=[namefile,*old.HIST,OLD/"train.jsonl"]
    locks={p.relative_to(ROOT).as_posix():old.sha(p) for p in prior}
    for p,v in orig["historical_training_sources"].items():
        if locks[p]!=v["sha256"]:raise ValueError("historical source SHA drift")
    if (locks[namefile.relative_to(ROOT).as_posix()]!=read(DIAG_CHAR/"manifest.json")["source_names_sha256"] or
            old.sha(old.FREQ)!=orig["name_frequency_sha256"] or old.sha(old.NAME_SET)!=orig["name_registry_sha256"]):raise ValueError("source identity changed")
    course.screen_generated(prior)
    if len(course.origins)!=8192 or any(course.letters[c]<1 for c in course.words.all):raise ValueError("incomplete name/character coverage")
    out.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as temp:
        dest=Path(temp)/"release";dest.mkdir()
        counts=defaultdict(Counter);by_profile=defaultdict(lambda:defaultdict(Counter));name_counts=Counter()
        oldset={frozenset(p) for p in old_pairs["train"]};ndx=0
        for n,o in course.origins.items():
            counts["unique_name_char_occurrences"].update(n);counts["unique_names_with_char"].update(set(n));counts["unique_names_"+o].update(set(n))
        with (dest/"train.jsonl").open("xb") as training,(dest/"scene-pairs.jsonl").open("xb") as scene_file:
            for fi,family in enumerate(course.families):
                names=family["members"];p=family["profile"];l=family["length"]
                for pos in range(4):
                    pair=[names[pos],names[(pos+1)%4]]
                    if frozenset(pair) in oldset:raise ValueError("original pair repeated")
                    gid=f"one-fact-extra-{ndx:05d}";ndx+=1
                    # Random canonical order; the four emitted facts always cross both physical orders.
                    if course.rng.randrange(2):pair.reverse()
                    reasons=[course.origins[n] for n in pair]
                    scene_file.write(compact({"group":gid,"family":f"cycle-{fi:04d}","profile":p,"length":l,"pair":pair,"origins":reasons,"cycle_position":pos}))
                    rendered=list(old.render(gid,pair,"train",p))
                    for r in rendered:
                        q=r["question"].removeprefix(old.HEAD);r["question"]=q;r["messages"][0]["content"]=q
                        a=r["messages"][1]["content"];n=r["answer"]
                        if any(c not in vocab for c in q+a) or any(course.matcher.hits(q)) or any(course.matcher.hits(a)):raise ValueError("unsafe training text")
                        training.write(compact(r));counts["user_tokens"].update(q);counts["assistant_tokens"].update(a)
                        counts["answer_name_tokens"].update(n);by_profile[p]["target_characters"].update(n)
                        by_profile[p]["target_length"][len(n)]+=1;by_profile[p]["target_quartiles"].update(freq[c]["source_quartile"] for c in n)
                        by_profile[p]["target_origin"][course.origins[n]]+=1;name_counts[n]+=1
                    audit_pair(rendered,user_prompt_tag="")
        if ndx!=8192 or set(name_counts.values())!={24}:raise ValueError("name-to-partner balance failure")
        previous=Counter()
        for r in opened.rows(OLD/"train.jsonl"):previous.update(r["answer"])
        chart={}
        for c in sorted(freq):
            chart[c]={"source_occurrences":freq[c]["source_occurrences"],"source_quartile":freq[c]["source_quartile"],
                      "eligible_name_character":c in course.available,"original_v2_answer_tokens":previous[c],
                      **{k:b[c] for k,b in counts.items()},"answer_tokens_by_profile":{p:by_profile[p]["target_characters"][c] for p in PROFILES}}
        summary={p:{k:dict(v) for k,v in by_profile[p].items() if k!="target_characters"} for p in PROFILES}
        save(dest/"characters.json",{"characters":chart,"by_profile":summary})
        seal=subprocess.run([sys.executable,str(ROOT/"scripts/seal_name_corpus.py"),"--recheck","train.jsonl"],cwd=dest,
                            check=True,capture_output=True,encoding="utf8")
        anon=json.loads(seal.stdout)
        if anon["matched_reserved_names"] or list(anon["sources"].values())!=[old.sha(dest/"train.jsonl")]:raise ValueError("anonymous recheck failed")
        save(dest/"reservation-recheck.json",anon)
        files={n:{"sha256":old.sha(dest/n)} for n in ("train.jsonl","scene-pairs.jsonl","characters.json","reservation-recheck.json")}
        files["train.jsonl"]["rows"]=ndx*24;files["scene-pairs.jsonl"]["rows"]=ndx
        info={"schema":"one-fact-name-role-expansion-v1","deployment":False,"seed":seed,"files":files,"pairs":ndx,"families":len(course.families),
              "profiles":dict.fromkeys(PROFILES,2048),"cycles_per_profile_by_name_length":CYCLES,"names_by_origin":dict(Counter(course.origins.values())),
              "old_anchor_rejections_by_profile":dict(course.old_filtered),"legal_source_characters":len(course.available),
              "prior_v2_answer_character_support":len(previous),"new_answer_character_support":len(counts["answer_name_tokens"]),
              "synthetic_historical_hits_discarded":len(course.black),"synthetic_final_text_hits":0,
              "protected_names_by_panel":{k:len(v) for k,v in groups.items()},"protected_union":len(course.blocked),
              "original_v2_file_sha256":{f:orig["files"][f]["sha256"] for f in orig["files"]},"original_v2_manifest":old.sha(OLD/"manifest.json"),
              "original_role_packet_sha256":"fcac6eeb63f7c373b09ca8afdc5838d66c1b0bcb24dd6b04e03d6d25c788dc5c",
              "character_frequency_sha256":old.sha(old.FREQ),"encoder_checkpoint_sha256":orig["ordinary_checkpoint_sha256"],
              "panel_sha256":panel_hashes,"historical_sources_sha256":locks,"generator_sha256":old.sha(Path(__file__)),
              "character_scope":"CJK in checkpoint and original training-name character frequency table, excluding 比大小较",
              "synthetic_scope":"complete new spelling absent as a literal in one-million names and the listed training inputs before this continuation"}
        save(dest/"manifest.json",info);dest.rename(out)
    print(json.dumps({k:info[k] for k in ("pairs","names_by_origin","legal_source_characters","new_answer_character_support","files")}),flush=True)


DIAG_CHAR=ROOT/"data/reasoning-diagnostics/char-identity-course-v1"
if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--out",type=Path,required=True);ap.add_argument("--seed",type=int,default=SEED)
    args=ap.parse_args();build(args.out,args.seed)
