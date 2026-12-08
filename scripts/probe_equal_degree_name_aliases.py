"""Compare the same open graphs after assigning easy one-character and matched-length aliases."""
import argparse
import json
from pathlib import Path
import random
import re
import sys

from eval_binding_multihop import measure_chunk, sha
from score_equal_degree_triad import summarize, META

ALIASES=tuple("春夏秋冬林安云月风花山水青白")
S="8c609dfabb02f8ca5c90a06fbcc3bf86b990a0c5e518b6a1828bd39adcdaad5b"


def remap(row,mode):
    text=row["question"]
    pre,*sentences=text.split("。")
    if pre!="请根据已知信息回答":
        raise ValueError("unexpected prompt")
    endpoints=[]
    for i,s in enumerate(sentences):
        ending="吗？" if i==len(sentences)-1 else ""
        match=re.fullmatch(r"([^比]+)比([^比]+)([大小])"+ending,s)
        if not match:
            raise ValueError("malformed printed comparison")
        endpoints.append(match.groups())
    names=sorted({name for a,b,_ in endpoints[:-1] for name in (a,b)})
    if not all(n in names for n in endpoints[-1][:2]) or len(names) not in (5,6):
        raise ValueError("missing queried entity")
    rep="base" if row["representation"]=="sham" else row["representation"]
    rng=random.Random("alias-native-v1/"+row["scene"]+"/"+rep)
    codes=rng.sample(ALIASES,len(names))
    mapping={n:(v if mode=="single" else v*len(n)) for n,v in zip(names,codes)}
    parts=[mapping[a]+"比"+mapping[b]+pred for a,b,pred in endpoints]
    question=pre+"。"+"。".join(parts)+"吗？"
    if mode=="matched-length" and len(question)!=len(text):
        raise ValueError("prompt length changed")
    return {**row,"question":question,"messages":[{"role":"user","content":question},row["messages"][1]]},mapping


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("pack","model","tools","persona","out"):
        p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--threads",type=int,default=3)
    a=p.parse_args()
    if sha(a.model)!=S:
        raise ValueError("expected the registered S1024 model")
    sys.path.insert(0,str(a.tools.resolve()))
    import torch
    import torch_gpt as tg
    import torch_train as tt
    torch.set_num_threads(a.threads)
    manifest=json.loads((a.pack/"manifest.json").read_bytes())
    src=[]
    files={}
    for name in ("open.jsonl","open-sham.jsonl"):
        source=a.pack/name
        if sha(source)!=manifest["files"][name]["sha256"]:
            raise ValueError("case source changed")
        files[name]=sha(source)
        src.extend(json.loads(x) for x in source.read_bytes().splitlines())
    if len(src)!=1440 or len({r["id"] for r in src})!=1440:
        raise ValueError("incomplete native cases")
    cfg,vocab,flat=tg.read_checkpoint(a.model)
    model=tg.GPT(cfg).eval();model.load_flat(flat);del flat
    enc=tg.Encoder(vocab);prefix=tt.PREFIX.format(**json.loads(a.persona.read_bytes()))+"问："
    a.out.mkdir(parents=True,exist_ok=False)
    info={"model":S,"persona":sha(a.persona),"inputs":files,"scorer":sha(__file__),"native_decode":sha(Path(__file__).with_name("eval_binding_multihop.py")),
          "torch_gpt":sha(tg.__file__),"torch_train":sha(tt.__file__),"torch_version":str(torch.__version__),"tokens":32,"batch":24,"device":"cpu","threads":a.threads}
    (a.out/"inputs.json").write_text(json.dumps(info,indent=2),encoding="utf8")
    with torch.inference_mode():
        for mode in ("single","matched-length"):
            output=a.out/(mode+"-raw.jsonl");scores=[]
            with output.open("x",encoding="utf8",newline="\n") as f:
                for start in range(0,len(src),24):
                    original=src[start:start+24]
                    mapped=[remap(r,mode) for r in original];batch=[r for r,_ in mapped]
                    ids=[[tg.BOS]+enc.encode(prefix+r["question"]+"\n答：") for r in batch]
                    new=measure_chunk(torch,tg,model,enc,ids,batch,32,"cpu")
                    for old,(case,mapping),r in zip(original,mapped,new,strict=True):
                        r.update({k:case[k] for k in META});r.update(original_question=old["question"],name_map=mapping)
                        f.write(json.dumps(r,ensure_ascii=False)+"\n")
                    scores.extend(new)
                    if start%240==0:
                        print(mode,start+len(batch),len(src),flush=True)
            result=summarize(scores)
            result["raw_sha256"]=sha(output)
            (a.out/(mode+"-summary.json")).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")
            print(mode,result["groups"]["all"]["primary_all12"],flush=True)


if __name__=="__main__":
    main()
