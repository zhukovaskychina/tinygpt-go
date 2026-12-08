"""Training-only marginal attention loss on exact source-name spans. No learned parameters."""
import array
import math
import re
from collections import Counter
from pathlib import Path

from train_binding_course import Corpus, loss_sum


LABELS = {"是","否","无法确定"}
ORDINALS = "一二三四五六七八九十"
DIRECT_POLICY = ("只看直接比较。没有唯一答案就答无法确定。",
                 "请按原文的直接关系回答。找不到或有多个答案时答无法确定。",
                 "根据直接写出的事实回答，若没有唯一的名字，就答无法确定。")
NAME = r"[^比大小，：、；。？\s]{2,4}"
FACT = re.compile(rf"({NAME})比({NAME})([大小])。")
ROSTER = re.compile(rf"名单：({NAME}(?:、{NAME})+)。请写出第([一二三四])个名字。")
ROLE = re.compile(r"第([一二])条比较(?:(的左边是谁|的右边是谁)|中，(谁更大|谁更小))？")
PARTNER = ((rf"谁比({NAME})([大小])？",False), (rf"比({NAME})([大小])的是谁？",False),
           (rf"({NAME})直接比谁([大小])？",True),(rf"哪个对象直接比({NAME})([大小])？",False))


def evidence(row):
    """Return full entity spans only for the two frozen structured training schemas."""
    if row.get("task") not in ("binding","direct-partner") or row.get("answer") in LABELS:
        return None
    if row.get("split")!="train":
        return None
    q, ans = row["question"], row["answer"]
    if (not re.fullmatch(NAME,ans) or row["messages"] != [{"role":"user","content":q},
            {"role":"assistant","content":f"答案：{ans}。"}]):
        raise ValueError("name supervision requires an exact single-turn answer")
    pos = len("【抽取】") if q.startswith("【抽取】") else 0
    kind = row["kind"]
    if row["task"]=="binding" and kind=="copy":
        m=re.fullmatch(rf"(?:请照抄这个名字：|请原样写出名字：)({NAME})。",q[pos:])
        if not m or m[1]!=ans:
            raise ValueError("cannot recover the copy literal")
        return [(pos+m.start(1),pos+m.end(1))]
    if row["task"]=="binding" and kind=="ordinal":
        m=ROSTER.fullmatch(q[pos:])
        if not m:
            raise ValueError("unexpected roster syntax")
        spans=[(pos+m.start(1)+x.start(),pos+m.start(1)+x.end()) for x in re.finditer(NAME,m[1])]
        if q[slice(*spans[ORDINALS.index(m[2])])]!=ans:
            raise ValueError("roster target mismatch")
        return spans
    is_partner = row["task"]=="direct-partner"
    if is_partner:
        heading=next((t for t in DIRECT_POLICY if q.startswith(t,pos)),None)
        if not heading:
            raise ValueError("unsupported direct-partner instructions")
        pos+=len(heading)
    facts,spans=[],[]
    while m:=FACT.match(q,pos):
        spans.extend((m.span(1),m.span(2)))
        facts.append((m[1],m[2],m[3]))
        pos=m.end()
    if not facts:
        raise ValueError("missing structured facts")
    if is_partner:
        for pat,invert in PARTNER:
            m=re.fullmatch(pat,q[pos:])
            if m:
                anchor=m[1]
                larger=(m[2]=="大") != invert
                break
        else:
            raise ValueError("unsupported partner query")
        pairs=[(a,b) if sign=="大" else (b,a) for a,b,sign in facts]
        matches={pair[0 if larger else 1] for pair in pairs if pair[1 if larger else 0]==anchor}
        if row.get("state")!="unique" or matches!={ans} or row.get("anchor")!=anchor or row.get("direction")!=("larger" if larger else "smaller"):
            raise ValueError("partner must be the unique direct neighbour")
    else:
        m=ROLE.fullmatch(q[pos:])
        if not m:
            raise ValueError("unrecognized evidence/role query")
        role={"的左边是谁":"left","的右边是谁":"right","谁更大":"larger","谁更小":"smaller"}[m[2] or m[3]]
        a,b,sign=facts[ORDINALS.index(m[1])]
        target={"left":a,"right":b,"larger":a if sign=="大" else b,"smaller":b if sign=="大" else a}[role]
        if kind!=role or target!=ans:
            raise ValueError("role target mismatch")
    return spans


def alignment(row, encoder, prefix, ids, mask):
    spans=evidence(row)
    if spans is None:
        return None
    q,answer=row["question"],row["answer"]
    user_start=1+len(encoder.encode(prefix+"问："))
    answer_start=user_start+len(encoder.encode(q+"\n答：答案："))
    if (len(encoder.encode(q))!=len(q) or ids[user_start:user_start+len(q)]!=encoder.encode(q)
        or ids[answer_start:answer_start+len(answer)]!=encoder.encode(answer)
        or not all(mask[answer_start:answer_start+len(answer)])):
        raise ValueError("alignment incompatible with encoded dialogue")
    keys=[user_start+i for a,b in spans for i in range(a,b)]
    starts=[user_start+a for a,b in spans if q[a:b]==answer]
    if not starts or len(keys)!=len(set(keys)):
        raise ValueError("missing or overlapping complete gold/name span")
    # For source positions in 'keys', predicted answer j is read at the
    # decoder query one token before the j-th gold assistant character.
    return answer_start-1,len(answer),keys,starts


class Index:
    """Compact variable-length position lists, indexed by original corpus row."""
    def __init__(self):
        self.offsets=array.array("Q",[0])
        self.data=array.array("I")
        self.rows=0
        self.by_task=Counter()

    def append(self, target, task):
        if target is not None:
            q,width,keys,starts=target
            self.data.extend((q,width,len(keys),*keys,*starts))
            self.rows+=1
            self.by_task[task]+=1
        self.offsets.append(len(self.data))

    def get(self, idx):
        start,end=self.offsets[idx:idx+2]
        if start==end:
            return None
        q,width,n=self.data[start:start+3]
        return q,width,self.data[start+3:start+3+n],self.data[start+3+n:end]


def marginal_loss(torch, projections, block, head, targets):
    """Sum of per-row mean -log of attention mass over full gold occurrences.

    Normalize across annotated evidence-name characters only. The ordinary
    language model's own attention still uses its standard full causal mask.
    """
    import numpy as np
    q,k=projections["q"],projections["k"]
    char_count=sum(t[1][1] for t in targets)
    span=max(len(t[1][2]) for t in targets)
    batchrows,queries,weights=[],[],[]
    key_indexes=np.zeros((char_count,span),dtype=np.int64)
    valid=np.zeros((char_count,span),dtype=np.bool_)
    gold=np.zeros((char_count,span),dtype=np.bool_)
    for row,(first,width,keys,starts) in targets:
        loc={pos:i for i,pos in enumerate(keys)}
        if max(keys)>=first:
            raise ValueError("evidence must strictly precede the teacher-forced answer")
        for offset in range(width):
            j=len(queries)
            batchrows.append(row); queries.append(first+offset); weights.append(1/width)
            key_indexes[j,:len(keys)]=keys
            valid[j,:len(keys)]=True
            gold[j,[loc[p+offset] for p in starts]]=True
    device=q.device
    batchrows=torch.as_tensor(batchrows,device=device)
    qs=torch.as_tensor(queries,device=device)
    ks=torch.as_tensor(key_indexes,device=device)
    features=slice(head*block.width,(head+1)*block.width)
    # Accumulate logsumexp in at least float32 even under bf16 autocast.
    dtype=torch.float64 if q.dtype==torch.float64 else torch.float32
    vectors=q[batchrows,qs,features].to(dtype)
    sources=k[batchrows[:,None],ks,features].to(dtype)
    scores=(vectors[:,None]*sources).sum(-1)*block.scale
    denominator=scores.masked_fill(~torch.as_tensor(valid,device=device),float("-inf")).logsumexp(1)
    numerator=scores.masked_fill(~torch.as_tensor(gold,device=device),float("-inf")).logsumexp(1)
    return ((denominator-numerator)*torch.as_tensor(weights,device=device,dtype=dtype)).sum()


class Objective:
    def __init__(self,weight,layer,head):
        self.weight,self.layer,self.head=weight,layer,head
        self.used_rows,self.used_chars,self.accumulated=0,0,None
        self.lm_rows,self.lm_accumulated=0,None

    def corpus(self,path,encoder,prefix,encode,max_seq):
        targets=Index()
        def annotated(row,enc,pre):
            ids,mask=encode(row,enc,pre)
            targets.append(alignment(row,enc,pre,ids,mask),row.get("task"))
            return ids,mask
        src=Corpus(path,encoder,prefix,annotated,max_seq)
        src.name_alignment=targets
        return src

    def prepare(self,model,sources):
        if not -len(model.blocks)<=self.layer<len(model.blocks):
            raise ValueError("selected attention block does not exist")
        layer=self.layer%len(model.blocks)
        if layer < len(model.blocks)//2 or not 0<=self.head<model.blocks[layer].heads:
            raise ValueError("select an upper block and a valid existing head")
        if not any(src.name_alignment.rows for src in sources):
            raise ValueError("positive alignment weight with no supported name rows")
        return {"attention_block_zero_based":layer,"eligible_name_rows_per_source":[s.name_alignment.rows for s in sources],
                "eligible_by_task":[dict(s.name_alignment.by_task) for s in sources]}

    def loss_sum(self,torch,model,samples,device,eos):
        targets=[]
        for row,(src,idx) in enumerate(samples):
            index=getattr(src,"name_alignment",None)
            if index is not None and (target:=index.get(idx)) is not None:
                targets.append((row,target))
        if not targets:
            lm=loss_sum(torch,model,samples,device,eos)
            self.record_lm(lm,len(samples))
            return lm
        block=model.blocks[self.layer]
        capture={}
        def hook(name):
            def capture_output(module,args,output):
                capture[name]=output
            return capture_output
        with block.q.register_forward_hook(hook("q")), block.k.register_forward_hook(hook("k")):
            lm=loss_sum(torch,model,samples,device,eos)
        self.record_lm(lm,len(samples))
        aux=marginal_loss(torch,capture,block,self.head,targets)
        self.used_rows+=len(targets)
        self.used_chars+=sum(t[1][1] for t in targets)
        self.accumulated=aux.detach() if self.accumulated is None else self.accumulated+aux.detach()
        return lm+self.weight*aux

    def record_lm(self,lm,rows):
        self.lm_rows+=rows
        self.lm_accumulated=lm.detach() if self.lm_accumulated is None else self.lm_accumulated+lm.detach()

    def statistics(self):
        return {"alignment_rows_consumed":self.used_rows,"alignment_characters_consumed":self.used_chars,
                "alignment_mean_nll_per_eligible_row":self.accumulated.item()/self.used_rows if self.used_rows else None,
                "lm_mean_ce_per_all_rows":self.lm_accumulated.item()/self.lm_rows if self.lm_rows else None}


def add_arguments(parser):
    parser.add_argument("--attention-align-weight",type=float,default=0.)
    parser.add_argument("--attention-align-layer",type=int,default=-2,help="zero-based or negative upper-block index")
    parser.add_argument("--attention-align-head",type=int,default=0)


def configuration(args):
    return {"attention_alignment_weight":args.attention_align_weight,"attention_alignment_layer":args.attention_align_layer,
            "attention_alignment_head":args.attention_align_head,"alignment_normalization":"per-name-character, per-eligible-row, then divided by the full optimizer batch",
            "alignment_support":"complete annotated evidence entity tokens only, all acceptable gold occurrences",
            "loss_reporting":"logged loss is LM plus weighted auxiliary; checkpoint also records unweighted cumulative alignment mean"}


def source_files():
    return {"attention_objective":Path(__file__),"attention_entry":Path(__file__).with_name("train_name_attention.py")}


def create(args,parser):
    if not math.isfinite(args.attention_align_weight) or args.attention_align_weight<0:
        parser.error("attention alignment weight must be finite and nonnegative")
    if args.attention_align_weight==0:
        return None
    return Objective(args.attention_align_weight,args.attention_align_layer,args.attention_align_head)
