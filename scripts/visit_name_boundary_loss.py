"""Four training-only, full-vocabulary name-ending predictions from the frozen 160-family source."""
import hashlib
import json
import struct
from collections import Counter
from pathlib import Path

from boundary_four_sampler import BoundaryFourSampler, TRAIN_SHA


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


class Course:
    def __init__(self, path):
        self.path = Path(path)
        self.sampler = BoundaryFourSampler(self.path, seed=42)
        with self.path.open(encoding="utf8") as f:
            self.data = [json.loads(s) for s in f]
        require(len(self.data) == 7680 and all(r["split"] == "train" for r in self.data), "unexpected training split")

    def ids(self, step):
        require(type(step) is int and 1 <= step <= 6000, "step outside pre-registered interval")
        return self.sampler.draw(step - 1)

    def rows(self, step):
        ids = self.ids(step)
        rows = [self.data[i] for i in ids]
        short, long, ps, pl = rows
        require([q["boundary_variant"] for q in rows] == ["short","long","short","long"]
                and len({q["boundary_family"] for q in rows}) == 1 and len(set(ids)) == 4,
                "incomplete boundary sample")
        require(long["answer"][:-1] == short["answer"] == short["boundary_focus"]
                and long["answer"] == long["boundary_focus"] and ps["answer"] == pl["answer"]
                and ps["answer"] != short["answer"] and pl["answer"] != long["answer"],
                "unmatched focus or partner answer")
        for lo, hi in ((short,long),(ps,pl)):
            require(hi["question"].replace(long["answer"],short["answer"]) == lo["question"],
                    "extra text changed alongside name")
        # Both partner prompts have the same target token. Switching every two steps
        # covers both focal lengths equally and balances punctuation vs characters.
        partner_period = (step-1)//2 % 2 == 0
        roles = ("focus-period","focus-suffix",*(["partner-period" if partner_period else "partner-suffix"]*2))
        return [dict(row, source_idx=i, decision_role=role) for row,i,role in zip(rows,ids,roles)]


def encode_decision(row, enc, prefix, encode_row, context, eos):
    name = row["answer"]
    msg = row["messages"]
    require(msg == [{"role":"user","content":row["question"]},{"role":"assistant","content":"答案："+name+"。"}],
            "unexpected native messages")
    ids, mask = encode_row(row, enc, prefix)
    active = [i for i,m in enumerate(mask) if m]
    require(active and active == list(range(active[0],len(ids))) and
            ids[active[0]:] == enc.encode("答案："+name+"。\n")+[eos], "invalid assistant boundary")
    marker = enc.encode("答案：")
    name_ids = enc.encode(name)
    require(len(name_ids) == len(name) and all(len(enc.encode(c))==1 for c in name), "requires one token per character")
    period = row["decision_role"].endswith("-period")
    gold = "。" if period else name[-1]
    pos = active[0] + len(marker) + len(name_ids) - int(not period)
    want = enc.encode(gold)
    require(1<=pos<=context and len(want)==1 and ids[pos]==want[0]
            and ids[active[0]:pos]==enc.encode("答案："+(name if period else name[:-1])), "wrong gold slot")
    return tuple(ids[:pos]), want[0]


def chosen_losses(torch, student, encoded, device):
    require(len(encoded)==4 and all(prefix for prefix,_ in encoded), "four nonempty native prefixes required")
    lengths=[len(prefix) for prefix,_ in encoded]
    ids=torch.zeros((4,max(lengths)),dtype=torch.long,device=device)
    for i,(prefix,_) in enumerate(encoded):
        ids[i,:len(prefix)]=torch.as_tensor(prefix,device=device)
    idx=torch.arange(4,device=device)
    logits=student(ids)[idx,torch.as_tensor(lengths,device=device)-1].float()
    gold=torch.as_tensor([target for _,target in encoded],device=device)
    return torch.nn.functional.cross_entropy(logits,gold,reduction="none")


def side_loss(torch,student,course,step,selected,prefix_encode,device):
    require(list(selected)==list(range(24*step-24,24*step)), "visit draw does not match this optimizer step")
    rows=course.rows(step)
    losses=chosen_losses(torch,student,[prefix_encode(q) for q in rows],device)
    return losses.mean(),[r["source_idx"] for r in rows]


class Applied:
    def __init__(self,course,weight):
        self.course=course
        self.weight=weight
        self.trace=hashlib.sha256()
        self.n=0
        self.categories=Counter()

    def commit(self,step,indices):
        require(step==self.n+1 and tuple(indices)==self.course.ids(step),"incorrect boundary update")
        self.trace.update(struct.pack("<5I",step,*indices))
        self.categories.update(r["decision_role"] for r in self.course.rows(step))
        self.n=step

    def snapshot(self):
        return dict(objective="name-end-next-token-ce",weight=self.weight,denominator=4,steps_applied=self.n,
                    rows=4*self.n,source_sha256=TRAIN_SHA,events=dict(self.categories),trace_sha256=self.trace.hexdigest())

    def restore(self,step,previous):
        if self.weight:
            for n in range(1,step+1):
                self.commit(n,self.course.ids(n))
        require(self.snapshot()==previous,"boundary registration, applied indices, or checkpoint state changed")
