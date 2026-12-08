"""Four indexed training rows: the changed and preserved answers to one printed fact in both worlds."""
import hashlib
import itertools
import json
from pathlib import Path
import random

TRAIN_SHA="a4024a7c016a55b728be4e613ee4e0070bfb9a3493c34a4ee178928c5b4206fa"
STRATA=tuple(itertools.product(("copy","position","role"),("left","right"),("大","小")))


class BoundaryFourSampler:
    """draw(0), draw(1), … use only the frozen train file; numbering is by boundary block."""
    def __init__(self,train_file,seed=42):
        path=Path(train_file)
        with path.open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest()!=TRAIN_SHA:raise ValueError("wrong frozen training source")
        self.seed=seed
        self.families={2:[],3:[]}
        self.indices={}
        seen=set()
        with path.open(encoding="utf8") as f:
            for idx,row in enumerate(map(json.loads,f)):
                family=row["boundary_family"];variant=row["boundary_variant"];focus=row["boundary_focus"]
                width=len(focus)-(variant=="long")
                if family not in seen:self.families[width].append(family);seen.add(family)
                left=row["question"].split("比",1)[0]
                side="left" if focus==left else "right"
                slot=row["slot"]
                task="copy" if slot.startswith("copy_") else "role" if slot in ("larger","smaller") else "position"
                key=(family,task,side,row["comparator"],row["answer"]==focus,variant)
                if key in self.indices:raise ValueError("duplicate sampling cell")
                self.indices[key]=idx
        if len(self.indices)!=7680 or any(len(fs)!=80 for fs in self.families.values()):
            raise ValueError("incomplete training families")
        self.cycle=None
        self.order={}

    def draw(self,block_index):
        """Return zero-based indices: focal short,long, then unchanged partner short,long."""
        if type(block_index)!=int or block_index<0:raise ValueError("block_index must be a nonnegative integer")
        cycle,index=divmod(block_index,1920)
        if cycle!=self.cycle:
            for width in (2,3):
                rng=random.Random(f"boundary-four-v1/{self.seed}/{cycle}/{width}")
                fs=self.families[width].copy();ss=list(STRATA)
                rng.shuffle(fs);rng.shuffle(ss);self.order[width]=fs,ss
            self.cycle=cycle
        step,parity=divmod(index,2);families,strata=self.order[2+parity]
        # lcm(80,12)=240. Four shifts cover the four residue classes for every family.
        family=families[(step+step//240)%80]
        cell=(family,*strata[step%12])
        return tuple(self.indices[(*cell,changed,variant)] for changed in (True,False) for variant in ("short","long"))
