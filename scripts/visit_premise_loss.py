"""Four native next-token decisions on direct premises from the currently drawn two-hop world."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import struct


ROLES={"first-descending","first-ascending","second-descending","second-ascending"}
PAIR=re.compile(r"([^比大小。？]+)比([^比大小。？]+)([大小])")
LEAD="请根据已知信息回答。"


def require(test,message):
    if not test:raise ValueError(message)


def digest(path):
    with path.open("rb") as fp:return hashlib.file_digest(fp,"sha256").hexdigest()


def relation(text):
    m=PAIR.fullmatch(text)
    require(m is not None,"unrecognized comparison text")
    return m.groups()


def evidence(text):
    require(text.startswith(LEAD) and text.endswith("吗？"),"unrecognized native prompt")
    pieces=text[len(LEAD):-2].split("。")
    edges=set()
    for f in pieces[:-1]:
        left,right,sign=relation(f)
        edges.add((left,right) if sign=="大" else (right,left))
    a,b,sign=relation(pieces[-1])
    return text.rsplit("。",1)[0],edges,(a,b,sign)


def validate_group(step,header,primary,rows):
    start=(step-1)*24
    a,b=(header["source_forward_row_0based"],header["source_reverse_row_0based"])
    require(header["step"]==step and header["first_aux_row_0based"]==4*(step-1) and start+12<=a<b<start+24,
            "premises do not address the physical second scene")
    f,r=primary[a-start],primary[b-start]
    require((f["cell"],r["cell"])==("forward","reverse") and {f["answer"],r["answer"]}=={"是","否"} and
            all(x[k]==header[k] for x in (f,r) for k in ("step","base_scene","scene","stage","visit","representation","world")),
            "wrong source visit or conclusion")
    before,edges,(left,right,sign)=evidence(f["question"])
    require(evidence(r["question"])==(before,edges,(right,left,sign)),"reverse conclusion changed its printed context")
    upper,lower=(left,right) if (f["answer"]=="是")==(sign=="大") else (right,left)
    mids={mid for u,mid in edges if u==upper and (mid,lower) in edges}
    require(len(mids)==1 and (upper,lower) not in edges and (lower,upper) not in edges,"source lacks the stated unique two-hop witness")
    mid=mids.pop();physical=[q["aux_row_0based"] for q in rows]
    require(physical==list(range(4*step-4,4*step)) and [q["role"] for q in rows]==header["roles"] and
            set(header["roles"])==ROLES,"missing or reordered registered premise roles")
    for q in rows:
        require(q["cohort"]=="train_source" and q["hops"]==1 and q["midpoint"]==mid and
                all(q[k]==header[k] for k in ("step","base_scene","scene","visit","stage","layout","representation","world",
                                              "source_forward_row_0based","source_reverse_row_0based")) and
                (q["source_forward_id"],q["source_reverse_id"])==(f["id"],r["id"]),"premise does not match the selected source row")
        first,orientation=q["role"].split("-")
        u,v=(upper,mid) if first=="first" else (mid,lower)
        if orientation=="ascending":u,v=v,u
        expect="是" if ((u,v) if sign=="大" else (v,u)) in edges else "否"
        require(evidence(q["question"])==(before,edges,(u,v,sign)) and q["answer"]==expect and
                q["messages"]==[{"role":"user","content":q["question"]},{"role":"assistant","content":f"答案：{expect}。"}],
                "premise changes evidence, role or native gold")
    require(Counter(x["answer"] for x in rows)=={"是":2,"否":2},"unbalanced premise targets")


class Course:
    def __init__(self,folder,physical):
        self.folder=Path(folder);self.manifest=json.loads((self.folder/"manifest.json").read_bytes())
        m=self.manifest
        require(m["schema"]=="small-query-visit-premises-v1" and m["deployment"] is False and m["steps"]==6000 and
                m["source_sha256"]==digest(physical),"unregistered premise training inputs")
        for n in ("updates.jsonl","train.jsonl"):
            require(digest(self.folder/n)==m["files"][n]["sha256"],"changed premise source "+n)
        self.updates=[];self.offsets=[];trace=hashlib.sha256()
        with physical.open("rb") as source,(self.folder/"train.jsonl").open("rb") as aux,(self.folder/"updates.jsonl").open("rb") as index:
            for step in range(1,6001):
                h=json.loads(next(index));primary=[json.loads(next(source)) for _ in range(24)]
                self.offsets.append(aux.tell());rows=[json.loads(next(aux)) for _ in range(4)]
                validate_group(step,h,primary,rows);self.updates.append(h)
                for q in rows:trace.update(trace_bytes(h,q["aux_row_0based"]))
                if str(step) in m["gates"]:
                    require(trace.hexdigest()==m["gates"][str(step)]["ordered_source_and_aux_indices_sha256"],"changed premise trace")
            require(not any((source.read(1),aux.read(1),index.read(1))),"unexpected trailing premise/source rows")

    def rows(self,step):
        with (self.folder/"train.jsonl").open("rb") as fp:
            fp.seek(self.offsets[step-1]);return [json.loads(next(fp)) for _ in range(4)]


def trace_bytes(h,row):
    return struct.pack("<III",h["source_forward_row_0based"],h["source_reverse_row_0based"],row)


def encode_decision(q,enc,prefix,encode_row,context,eos):
    label=q["answer"]
    require(label in ("是","否") and q["messages"]==[{"role":"user","content":q["question"]},{"role":"assistant","content":f"答案：{label}。"}],
            "not a validated single native premise")
    ids,mask=encode_row(q,enc,prefix);active=[i for i,on in enumerate(mask) if on]
    marker=enc.encode("答案：");target=enc.encode(label)
    require(len(target)==1 and len(active)>len(marker) and [ids[i] for i in active]==enc.encode(f"答案：{label}。\n")+[eos] and
            active==list(range(active[0],len(ids))),"unexpected teacher-forced suffix or shifted mask")
    pos=active[len(marker)]
    require(pos<=context and ids[pos]==target[0] and ids[pos-len(marker):pos]==marker,"invalid first gold offset or context")
    return tuple(ids[:pos]),target[0]


def first_ce(torch,model,batch,device):
    require(len(batch)==4 and len(set(g for ids,g in batch))==2 and set(Counter(g for ids,g in batch).values())=={2},
            "four balanced direct judgments required")
    lengths=[len(ids) for ids,gold in batch]
    require(min(lengths)>0,"empty premise prefix")
    ids=torch.zeros((4,max(lengths)),device=device,dtype=torch.long)
    for i,(prefix,_) in enumerate(batch):ids[i,:len(prefix)]=torch.tensor(prefix,device=device)
    col=torch.tensor(lengths,device=device)-1
    logits=model(ids)[torch.arange(4,device=device),col].float()
    gold=torch.tensor([g for _,g in batch],device=device,dtype=torch.long)
    return torch.nn.functional.cross_entropy(logits,gold,reduction="mean")


class Applied:
    def __init__(self,course,weight):
        self.course=course;self.weight=weight;self.trace=hashlib.sha256();self.rows_applied=0
    def commit(self,step,rows):
        require(self.rows_applied==4*(step-1) and len(rows)==4,"out-of-order premise update")
        for i,row in enumerate(rows):
            h=self.course.updates[step-1]
            require(row==4*(step-1)+i,"unexpected premise optimizer index")
            self.trace.update(trace_bytes(h,row));self.rows_applied+=1
    def snapshot(self):
        return {"weight":self.weight,"denominator":4,"rows":self.rows_applied,"labels":{"是":self.rows_applied//2,"否":self.rows_applied//2},
                "ordered_source_and_aux_indices_sha256":self.trace.hexdigest()}
    def restore(self,step,previous):
        if self.weight:
            for n in range(1,step+1):self.commit(n,range(4*n-4,4*n))
        require(self.snapshot()==previous,"saved applied-premise prefix differs")


def side_loss(torch,student,course,step,selected,prefix_encode,device):
    h=course.updates[step-1];ref={h["source_forward_row_0based"],h["source_reverse_row_0based"]}
    require(len(selected)==24 and list(selected)==list(range(24*step-24,24*step)) and ref<=set(selected[12:]),
            "auxiliary training source is outside this optimizer draw")
    rows=course.rows(step)
    return first_ce(torch,student,[prefix_encode(q) for q in rows],device),[r["aux_row_0based"] for r in rows]
