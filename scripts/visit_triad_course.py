"""Physical training visit rows and the independently identical logical fixed-triad schedule."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct

import small_graph_course as old
from train_anchored_graph import k


class VisitIndex:
    def __init__(self, root, base):
        self.root=root
        self.visits=[]
        with (root/"visits.jsonl").open("rb") as fp:
            for line in fp:self.visits.append(json.loads(line))
        original=old.load_triads(base)
        self.base={sc["scene"]:sc for v in original.values() for sc in v}
        counts=Counter()
        for j,item in enumerate(self.visits):
            step=j//2+1
            stage="direct" if j%2==0 else "turn" if step%2 else "rewire"
            key=item["scene"]
            sc=self.base[key]
            counts[key]+=1
            indices=[i for rep in k.REPS for i in sc["representations"][rep]]
            k.check(item["step"]==step and item["rows"]==12 and item["first_row_0based"]==j*12 and
                    item["visit"]==counts[key] and item["stage"]==stage==sc["stage"] and item["base_rows"]==indices,
                    "invalid per-visit input at record "+str(j))
        k.check(len(self.visits)==12000 and set(counts)==set(self.base),"wrong frozen intervention population")
        self.fit_rows={}
        with (root/"fit.jsonl").open("rb") as fp:
            for b in fp:
                row=json.loads(b)
                self.fit_rows[row["id"]]=row
        k.check(len(self.fit_rows)==1440 and len({r["base_scene"] for r in self.fit_rows.values()})==120 and
                all(r["visit"]==1 and 1<=r["step"]<=256 for r in self.fit_rows.values()),"consumed fit must use first scheduled visits")
        # Attach the extra two same-structure panels to the exact original source population.
        ordered_base=list(map(json.loads,(base/"train.jsonl").read_bytes().splitlines()))
        base_rows={r["id"]:r for r in ordered_base}
        used=set()
        for n in (1,2,3):
            source=root/f"original-alias-{n}/fit.jsonl"
            group=list(map(json.loads,source.read_bytes().splitlines()))
            k.check(len(group)==1440 and all(base_rows[r["id"]]==r for r in group),"original name panel differs")
            ids={r["id"] for r in group};k.check(len(ids)==1440 and not used.intersection(ids),"overlapping original panels")
            used.update(ids)
            if n==1:k.check(source.read_bytes()==(base/"fit.jsonl").read_bytes(),"fixed 120 membership differs")
        k.check(used==set(base_rows),"original 360 coverage differs")
        self.fit_indices=set()
        with (root/"train.jsonl").open("rb") as fp:
            size=0
            for i,b in enumerate(fp):
                row=json.loads(b);v=self.visits[i//12]
                k.check(row["base_scene"]==v["scene"] and row["visit"]==v["visit"] and row["base_row"]==v["base_rows"][i%12]
                        and row["step"]==v["step"],"physical training rows and visit index differ")
                original=ordered_base[row["base_row"]]
                k.check(row["base_id"]==original["id"] and len(row["question"])==len(original["question"]) and
                        row["question"]!=original["question"] and row["messages"][1:]==original["messages"][1:] and
                        all(row[q]==original[q] for q in ("answer","world","cell","layout","representation","stage")),"changed task or non-intervened training form")
                if row["id"] in self.fit_rows:
                    k.check(row==self.fit_rows[row["id"]],"native consumed fit row differs from training bytes")
                    self.fit_indices.add(i)
                size+=1
        k.check(size==144000 and len(self.fit_indices)==1440,"training membership incomplete")

    def validate_schedule(self,base,proof):
        stream=old.Stream(old.load_triads(base),{kind:[] for kind in k.KINDS},42,"triad-only")
        physical=hashlib.sha256();logical=hashlib.sha256();base_u32=hashlib.sha256()
        for step in range(1,6001):
            _,scenes=stream.draw(step)
            v=self.visits[(step-1)*2:step*2]
            k.check([g["scene"] for g in scenes]==[g["scene"] for g in v],"materialized name visits use a different source order")
            for x,i in enumerate(i for item in v for i in item["base_rows"]):
                logical.update(struct.pack("<BI",0,i));physical.update(struct.pack("<BI",0,(step-1)*24+x));base_u32.update(struct.pack("<I",i))
            entry=proof["gates"].get(str(step))
            if entry:
                k.check((logical.hexdigest(),physical.hexdigest(),base_u32.hexdigest(),step*24)==
                        (entry["control_graph"],entry["graph"],entry["base_rows_u32"],entry["unique_physical_rows"]),
                        "registered materialized and logical schedules differ")

    def translate(self,step,scenes,logical,rename):
        visits=self.visits[2*step-2:2*step]
        k.check([v["scene"] for v in visits]==[s["scene"] for s in scenes],"logical scene draw differs from visit material")
        graph=[i for src,i,t in logical[120:]]
        k.check(graph==[i for v in visits for i in v["base_rows"]],"logical graph row order changed")
        first=(step-1)*24
        picked=[("triad",i,None) for i in range(first,first+24)] if rename else logical[120:]
        return logical[:120]+picked,visits


class Sampler:
    def __init__(self,base_graphs,k_graph,seed):
        self.logical=old.Stream(base_graphs,k_graph,seed,"triad-only")
        # Runtime aliases expose the exact mutable bags and generators consumed by the frozen baseline.
        self.rng,self.items,self.bags=self.logical.random,self.logical.triads,self.logical.bags

    def draw(self,step):
        return self.logical.draw(step)


def setup(a,sources,h,enc,eos):
    base=old.load_triads(a.triad)
    stream=Sampler(base,k.load_graph(a.graph),a.seed)
    groups=([{"rows":range(i,i+6)} for i in range(0,len(sources["triad"]),6)] if a.rename else
            [{"rows":sc["representations"][rep]} for group in base.values() for sc in group for rep in k.REPS])
    return stream,h.positions(sources["triad"],groups,enc,eos)


def encode(logical):
    return b"".join(struct.pack("<BI",old.SOURCE_ORDER.index(n),i) for n,i,t in logical)


def verify_prefix(a,reg,side,step,kl):
    k.check(side["steps_done"]==step and side["batch"]==144 and side["init_sha256"]==a.parent_sha and
            side["settings"]["rename"]==a.rename and side["source_rows_sha256"]==reg["source_sha256"] and
            side["input_lock_sha256"]==k.digest(a.out/"inputs.json"),"unexpected training registration")
    traces=a.out/"train";r=a.visit_index
    proof=a.control_proof[str(step)]
    original_rows={n:c for n,c in enumerate(old.SOURCE_ORDER)}
    logical_hashes=old.DrawHashes();physical_hashes=old.DrawHashes()
    teachers=Counter();count=Counter();stages=Counter();seen=Counter();caps=Counter();gold=Counter();fit=set()
    with Path(reg["sources"]["replay"]).open("rb") as fp:capnames=[json.loads(b)["capability"] for b in fp]
    with (a.triad/"train.jsonl").open("rb") as fp:labels=[json.loads(b)["answer"] for b in fp]
    with (traces/"ordered-draws.bin").open("rb") as actual,(traces/"logical-draws.bin").open("rb") as original_stream, (traces/"teachers.bin").open("rb") as tt,(traces/"scene-draws.jsonl").open("rb") as sc:
        for n in range(1,step+1):
            physical=actual.read(720);raw=original_stream.read(720);mask=tt.read(144);v=r.visits[2*n-2:2*n]
            record=json.loads(sc.readline())
            k.check(len(physical)==len(raw)==720 and len(mask)==144 and physical[:600]==raw[:600],"original 120 draws changed")
            pairs=[]
            for src,i in struct.iter_unpack("<BI",raw):
                name=original_rows[src]
                k.check(i<(4320 if name=="triad" else side["source_rows"][name]),"logical training index out of original corpus")
                if name=="replay":
                    cap=capnames[i];teacher=cap if cap in ("chat","tools") else None;caps[cap]+=1
                elif name=="supplement":teacher="tools"
                elif name=="triad":teacher=None;gold[labels[i]]+=1
                else:teacher="parent"
                teachers[teacher or "none"]+=1;count[name]+=1;pairs.append((name,i,teacher))
            ids=[x["scene"] for x in v]
            k.check(record=={"step":n,"source":"triad","scenes":ids,"visits":[x["visit"] for x in v]},"scene and visit trace changed")
            resolved,_=r.translate(n,[r.base[s] for s in ids],pairs,a.rename)
            lp,lt=logical_hashes.consume(pairs);pp,pt=physical_hashes.consume(resolved)
            k.check(raw==lp and physical==pp and mask==lt==pt,"row and teacher trace stream disagrees")
            if a.rename:fit.update(i for _,i,_ in resolved[120:] if i in r.fit_indices)
            stages.update(x["stage"] for x in v);seen.update(ids)
    ref=logical_hashes.values();actual=physical_hashes.values()
    k.check(all(proof[name]==v for name,v in ref.items()) and proof["teacher_total_tokens"]==side["teacher_total_tokens"] and
            proof["teacher_row_counts"]==teachers and side["source_rows_consumed"]==count==proof["source_rows_consumed"] and
            side["old_cap_consumed"]==caps and gold==side["first_token_counts"]==dict.fromkeys(k.LABELS,8*step) and
            seen==side["scene_visits"] and actual==side["draw_hashes"] and ref==side["logical_draw_hashes"],"wrong native cumulative schedule")
    k.check(not a.rename or step<256 or fit==r.fit_indices,"evaluation includes unconsumed physical training rows")
    independent=a.visit_proof["gates"][str(step)]
    k.check(ref["all"]==independent["control_all"] and ref["graph"]==independent["control_graph"] and
            actual["old"]==independent["old"] and actual["teachers"]==independent["teachers"] and
            actual["all"]==independent["all" if a.rename else "control_all"] and actual["graph"]==independent["graph" if a.rename else "control_graph"] and
            side["teacher_total_tokens"]==independent["teacher_total_tokens"],"independent physical/logical input proof differs")
    return {"logical_baseline":ref,"physical":actual,"teacher_rows":dict(teachers),"counts":dict(count),"visit_stage":dict(stages),
            "first_tokens":dict(gold),"consumed_fit_rows":len(fit),"real_training_scenes":len(seen)}
