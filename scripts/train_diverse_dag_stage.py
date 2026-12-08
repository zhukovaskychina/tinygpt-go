"""Segment math for the registered S120 / direct12 / sparse DAG12 course."""
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import random
import struct

from diverse_dag_training_input import ORDER, ROUTES, check, sha
import visit_premise_loss as premise

def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")

def read(path):
    return json.loads(Path(path).read_bytes())

def write(path, value):
    with Path(path).open("x", encoding="utf8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)

def tensor_sha(model, gradients=False):
    h = hashlib.sha256()
    for p in model.parameters():
        x = p.grad if gradients else p
        h.update(x.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()

class Trace:
    """Retain the physical, logical and teacher vectors actually supplied to Adam."""
    def __init__(self, course, weight):
        self.course = course
        self.weight = weight
        self.draws = bytearray()
        self.teachers = bytearray()
        self.logical = bytearray()
        self.tokens = Counter()
        self.kept = Counter()
        self.sources = Counter()
        self.scenes = Counter()
        self.families = Counter()
        self.applied = premise.Applied(course, weight)
        self.last = None

    def add(self, step, picks, scenes, result):
        check(step == len(self.teachers)//144 + 1, "nonsequential consumed step")
        for name,i,key in picks:
            self.draws.extend(struct.pack("<BI", 11 if name=="triad" else ORDER.index(name), i))
            self.teachers.append(ROUTES.index(key))
            self.sources[name] += 1
        for typ, scene in enumerate(scenes):
            for i in scene["base_rows"]:
                self.logical.extend(struct.pack("<BI",typ,i))
        self.scenes[scenes[1]["scene"]] += 1
        self.families[scenes[1]["family"]] += 1
        self.tokens.update(result["teacher_total_tokens"])
        self.kept.update(result["teacher_correct_tokens"])
        if self.weight:
            self.applied.commit(step,result["aux_ids"])
        self.last = result

    def snapshot(self):
        def digest(data):
            return hashlib.sha256(data).hexdigest()
        count = len(self.teachers)//144
        old = b"".join(self.draws[i:i+600] for i in range(0,count*720,720))
        graph = b"".join(struct.pack("<BI",0,i) for s in range(count)
                         for _,i in struct.iter_unpack("<BI", self.draws[s*720+600:(s+1)*720]))
        return {"steps_done":count, "draw_hashes":{"old":digest(old),"all":digest(self.draws),
                "graph":digest(graph),"teachers":digest(self.teachers)},
                "logical_graph_sources_and_indices":digest(self.logical), "teacher_total_tokens":dict(self.tokens),
                "teacher_correct_tokens":dict(self.kept),"source_rows_consumed":dict(self.sources),
                "distinct_dag_scenes":len(self.scenes),"distinct_dag_families":len(self.families),
                "applied_premises":self.applied.snapshot(),"last_update":self.last}

    def restore(self, src, start, previous, folder):
        check(previous["steps_done"]==start, "wrong saved step")
        for n in range(1,start+1):
            picks,scenes,aux=src.draw(n)
            self.add(n,picks,scenes,{"teacher_total_tokens":{},"teacher_correct_tokens":{},"aux_ids":list(aux) if self.weight else []})
        self.tokens.update(previous["teacher_total_tokens"])
        self.kept.update(previous["teacher_correct_tokens"])
        self.last=previous["last_update"]
        for key,buf in (("physical.bin",self.draws),("logical.bin",self.logical),("teachers.bin",self.teachers)):
            check((folder/key).read_bytes()==buf,"saved trace does not match registered draws: "+key)
        check(self.snapshot()==previous,"saved exposure counters or physical trace differ")

class Trainer:
    def __init__(self, a, source, paths, weights, data=None):
        import torch
        import g_role_trainer as g
        import train_h_scene as original
        import torch_gpt as tg
        import torch_train as tt
        import train_anchored_graph as native
        self.torch,self.g,self.tg,self.native=torch,g,tg,native
        self.a,self.source=a,source
        m=source.manifest
        for n in ORDER:
            check(sha(paths[n])==m["original_replay_sources"][n],"old source mismatch: "+n)
        check(sha(paths["triad"])==m["files"]["train.jsonl"],"primary course mismatch")
        want={"student":m["parent"]["checkpoint_sha256"],**m["teacher_sha256"]}
        check({n:sha(p) for n,p in weights.items()}==want,"student or teacher mismatch")
        check(sha(a.persona)=="8dae5731fdfb71e57ea32a5ef701246f368c3659c3a8d72059a247d678f20888","persona changed")
        if a.device=="cuda":
            check(torch.cuda.device_count()==1 and torch.cuda.is_bf16_supported(),"expected one BF16 CUDA device")
        else:
            torch.set_num_threads(a.cpu_threads)
        random.seed(42)
        torch.manual_seed(42)
        self.models={}
        for n in ("student","parent","chat","tools"):
            c,v,w=tg.read_checkpoint(weights[n])
            if n=="student":
                self.cfg,self.vocab=c,v
            check((c,v)==(self.cfg,self.vocab),"incompatible teacher config or vocabulary")
            model=tg.GPT(c).to(a.device)
            model.load_flat(w)
            del w
            self.models[n]=model.train() if n=="student" else model.requires_grad_(False).eval()
        self.model=self.models["student"]
        encoder=tg.Encoder(self.vocab)
        prefix=tt.PREFIX.format(**read(a.persona))
        self.encode=lambda row: premise.encode_decision(row,encoder,prefix,tt.encode_row,self.cfg["context"],tg.EOS)
        self.aux=premise.Course(source.root/"premises",source.root/"train.jsonl")
        # In the CPU verification data is a projection of the registered first two draws.
        # Physical indices are mapped to exact packed rows. Normal workers use global indices.
        self.remap={}
        actual_paths=paths
        if data:
            actual_paths,self.remap=data
        self.corpora={n:g.Corpus(Path(p),encoder,prefix,tt.encode_row,self.cfg["context"])
                      for n,p in actual_paths.items()}
        graph=self.corpora["triad"]
        self.targets=original.positions(graph,({"rows":range(i,i+6)} for i in range(0,len(graph),6)),encoder,tg.EOS)
        self.opt=torch.optim.Adam(self.model.parameters(),lr=1e-5,betas=(.9,.999),eps=1e-8)

    def update(self, step, weight, expose_gradients=False):
        t=self.torch
        device=self.a.device
        picks,scenes,aux=self.source.draw(step)
        def sample(name,i):
            row=self.remap[name][i] if self.remap else i
            return self.corpora[name],row
        teachers=defaultdict(list)
        for name,i,role in picks[:120]:
            teachers[role].append(sample(name,i))
        self.opt.zero_grad(set_to_none=True)
        terms=Counter()
        total_tokens=Counter()
        kept=Counter()
        budget=(9000,10000000) if device=="cuda" else (1400,800000)
        def amp():
            return t.autocast("cuda",dtype=t.bfloat16,enabled=device=="cuda")
        for role,rows in teachers.items():
            for mb in self.g.microbatches(rows,*budget):
                with amp():
                    loss,correct,n=self.native.native_anchored_loss(self.model,self.models.get(role),mb,device,
                            self.tg.EOS,self.native.s.STRENGTH.get(role,0.))
                loss.backward()
                terms[role or "unanchored"]+=float(loss.detach())
                if role:
                    total_tokens[role]+=n
                    kept[role]+=int(correct)
        rows=[sample(name,i) for name,i,_ in picks[120:]]
        for mb in self.g.microbatches(rows,*budget):
            with amp():
                loss=self.native.graph_loss(t,self.g,self.model,mb,device,self.tg.EOS,self.targets)
            loss.backward()
            terms["graph"]+=float(loss.detach())
        native_grad=tensor_sha(self.model,True) if expose_gradients else None
        side=None
        ids=[]
        if weight:
            with amp():
                side_loss,ids=premise.side_loss(t,self.model,self.aux,step,[i for _,i,_ in picks[120:]],
                                              self.encode,device)
            check(ids==list(aux),"loss was computed on wrong physical premise rows")
            side=float(side_loss.detach())
            (side_loss*weight).backward()
        last=sum(terms.values())+weight*(side or 0.)
        check(math.isfinite(last),"nonfinite objective")
        result={"total_loss":last,"native_terms":dict(terms),"unweighted_premise_ce":side,"aux_ids":ids,
                "teacher_total_tokens":dict(total_tokens),"teacher_correct_tokens":dict(kept)}
        if expose_gradients:
            result.update(native_gradient_sha256=native_grad,applied_gradient_sha256=tensor_sha(self.model,True))
        self.opt.step()
        return picks,scenes,result

def save_snapshot(folder, runtime, trace, lock, export=True):
    from uuid import uuid4
    folder=Path(folder)
    check(not folder.exists(),"refusing to overwrite existing snapshot")
    temp=folder.with_name("staging-"+uuid4().hex)
    temp.mkdir(parents=True)
    t=runtime.torch
    summary=trace.snapshot()
    step=summary["steps_done"]
    check(len(runtime.opt.state)==len(list(runtime.model.parameters())) and
          all(int(s["step"].item())==step for s in runtime.opt.state.values()),"partial Adam state")
    meta={"schema":"sparse-dag-adam-checkpoint-v1","deployment":False,"steps_done":step,
          "selected_at":now(),"input_lock_sha256":lock,"device":runtime.a.device,
          "torch":str(t.__version__),"cuda":t.version.cuda,"exposure":summary}
    for name,buf in (("physical.bin",trace.draws),("logical.bin",trace.logical),("teachers.bin",trace.teachers)):
        (temp/name).write_bytes(buf)
    if export:
        p=temp/"candidate.json"
        runtime.tg.write_checkpoint(str(p),runtime.cfg,runtime.vocab,runtime.model.flat())
        meta["checkpoint_sha256"]=sha(p)
    state={"step":step,"lock":lock,"model":runtime.model.state_dict(),"adam":runtime.opt.state_dict(),
           "trace":summary,"python_rng":random.getstate(),"torch_cpu_rng":t.get_rng_state(),
           "torch_cuda_rng":t.cuda.get_rng_state_all() if runtime.a.device=="cuda" else []}
    with (temp/"optimizer.pt").open("xb") as f:
        t.save(state,f)
    meta["members"]={n:sha(temp/n) for n in ("optimizer.pt","physical.bin","logical.bin","teachers.bin")}
    write(temp/"candidate.json.meta.json",meta)
    temp.rename(folder)
    return meta

def load_snapshot(folder,runtime,trace,lock,start):
    folder=Path(folder)
    meta=read(folder/"candidate.json.meta.json")
    t=runtime.torch
    check((meta["steps_done"],meta["input_lock_sha256"],meta["device"],meta["torch"],meta["cuda"])==
          (start,lock,runtime.a.device,str(t.__version__),t.version.cuda),"runtime, optimizer step or training register changed")
    check(set(meta["members"])=={"optimizer.pt","physical.bin","logical.bin","teachers.bin"} and
          all(sha(folder/n)==value for n,value in meta["members"].items()),"checkpoint state or row trace was modified")
    if "checkpoint_sha256" in meta:
        check(sha(folder/"candidate.json")==meta["checkpoint_sha256"],"inference export changed")
    state=t.load(folder/"optimizer.pt",map_location="cpu",weights_only=True)
    check((state["step"],state["lock"],state["trace"])==(start,lock,meta["exposure"]),"Adam snapshot identity mismatch")
    trace.restore(runtime.source,start,state["trace"],folder)
    runtime.model.load_state_dict(state["model"],strict=True)
    runtime.opt.load_state_dict(state["adam"])
    check(len(runtime.opt.state)==len(list(runtime.model.parameters())) and
          all(int(v["step"].item())==start for v in runtime.opt.state.values()),"wrong restored Adam moment step")
    random.setstate(state["python_rng"])
    t.set_rng_state(state["torch_cpu_rng"])
    if runtime.a.device=="cuda":
        t.cuda.set_rng_state_all(state["torch_cuda_rng"])
    return meta

def check_gate_trace(source, trace, step):
    actual=trace.snapshot()
    expected=read(source.root/"sampler.json")["gates"][str(step)]
    check(all(expected[k]==v for k,v in actual["draw_hashes"].items()) and
          expected["logical_graph_sources_and_indices"]==actual["logical_graph_sources_and_indices"] and
          expected["teacher_total_tokens"]==actual["teacher_total_tokens"] and
          (expected["unique_fit_scenes"],expected["families"])==(actual["distinct_dag_scenes"],actual["distinct_dag_families"]),
          "optimizer exposure disagrees with the preregistered schedule or teacher counts")
    if trace.weight:
        check(expected["premise_sources"]==actual["applied_premises"]["ordered_source_and_aux_indices_sha256"],
              "applied premise trace differs")
    return actual
