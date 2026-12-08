"""Offline census of exact source-token alignment on all four original training files."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

from audit_entity_bridge import inspect_question
from bridge_name_objective import bridge_alignment
from train_bridge_quotas import FOCUS


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("pack","tools","model","persona","out"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    sys.path.insert(0,str(a.tools))
    from torch_gpt import Encoder
    from torch_train import PREFIX,encode_row
    with a.model.open("rb") as f:
        header=f.read(262144).decode("utf8",errors="ignore")
    key=re.search(r'"vocabulary"\s*:\s*',header)
    vocab,_=json.JSONDecoder().raw_decode(header[key.end():])
    enc=Encoder(vocab)
    prefix=PREFIX.format(**json.loads(a.persona.read_bytes()))
    result={"model_sha256":sha(a.model),"persona_sha256":sha(a.persona),"tools":
            {n:sha(a.tools/n) for n in ("torch_gpt.py","torch_train.py")},"stages":{}}
    for stage in FOCUS:
        src=a.pack/f"train-{stage}.jsonl"
        counts=Counter()
        with src.open("rb") as f:
            for row in map(json.loads,f):
                ids,mask=encode_row(row,enc,prefix)
                t=bridge_alignment(row,enc,prefix,ids,mask,inspect_question)
                counts["total"]+=1
                if t is not None:
                    counts["eligible"]+=1
                    counts["multiple_mentions"]+=len(t[3])>1
                    counts["single_character"]+=t[1]==1
        result["stages"][stage]={**counts,"source_sha256":sha(src)}
        print(stage,dict(counts),flush=True)
    with a.out.open("x",encoding="utf8") as out:
        out.write(json.dumps(result,indent=2)+"\n")


if __name__=="__main__":
    main()
