#!/usr/bin/env python3
"""Freeze historical size/info regression examples and an xz-compressed Linux evaluator."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
import re
import shutil
import tarfile

from eval_binding_multihop import LABELS,sha

ROOT=Path(__file__).resolve().parents[1]
SIZE=("dev-size2-native","dev-size2-renamed","size2-new-entities","size2-familiar-names")


def terms(q):
    heading="【推理】请根据已知信息回答。"
    if not q.startswith(heading):
        raise ValueError("size prompt tag drift")
    fields=q[len(heading):].split("。")
    out=[]
    for j,s in enumerate(fields):
        m=re.fullmatch(r"([^比]+)比([^比]+)([大小])"+("吗？" if j==len(fields)-1 else ""),s)
        if not m:
            raise ValueError("old size fact or query cannot be parsed")
        out.append(m.groups())
    return out


def verify_pair(x,y):
    if (x["id"],x["answer"])!=(y["id"],y["answer"]):
        raise ValueError("old size paired ID/gold differs")
    mapping,reverse={},{}
    for (a,b,d),(aa,bb,dd) in zip(terms(x["question"]),terms(y["question"]),strict=True):
        if d!=dd:
            raise ValueError("old size relation flipped")
        for left,right in ((a,aa),(b,bb)):
            if mapping.setdefault(left,right)!=right or reverse.setdefault(right,left)!=left:
                raise ValueError("size entity mapping is not bijective within this question")


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--parser",required=True,type=Path)
    ap.add_argument("--out",required=True,type=Path)
    a=ap.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    packet=a.out/"legacy-size-info"
    packet.mkdir()
    size=ROOT/"data/reasoning-diagnostics/rule-memorization-v1"
    info=ROOT/"data/reasoning-diagnostics/info-transfer-v1"
    mixed=ROOT/"data/mixed-7m/v1/dev.jsonl"
    sm,im=[json.loads((d/"manifest.json").read_bytes()) for d in (size,info)]
    provenance={}
    def check(path,h=None):
        actual=sha(path)
        if h is not None and h!=actual:
            raise ValueError(f"source hash mismatch {path}")
        provenance[str(path.relative_to(ROOT)).replace("\\","/")]=actual
    def add(k,r,q,gold_prefix,proof):
        if r["answer"] not in LABELS or proof==q.startswith("【推理】"):
            raise ValueError("unexpected label or native launch tag")
        if "messages" in r and r["messages"]!=[{"role":"user","content":q},
                {"role":"assistant","content":gold_prefix+r["answer"]+"。"}]:
            raise ValueError("dialogue gold disagrees with answer prefix")
        rows[k].append(dict(pack=k,row=len(rows[k]),id=r["id"],question=q,answer=r["answer"],
                gold_prefix=gold_prefix,group=r.get("group"),tokens=48 if proof else 32,go_exclude_bos=proof))
    rows=defaultdict(list)
    for k in SIZE:
        f=size/(k+".jsonl")
        check(f,sm["file_hashes"][f.name])
        for line in f.read_bytes().splitlines():
            r=json.loads(line)
            add(k,r,r["question"],"答案：",False)
    for a1,b in zip(SIZE[::2],SIZE[1::2]):
        for x,y in zip(rows[a1],rows[b],strict=True):
            verify_pair(x,y)
    check(mixed,sm["source_sha256"]["mixed-7m/dev.jsonl"])
    with mixed.open(encoding="utf8") as f:
        for line in f:
            r=json.loads(line)
            k=r.get("category")
            if r.get("capability")=="reasoning" and k in ("information-step1","information-step2") and len(rows[k])<100:
                add(k,r,r["messages"][0]["content"],"答案：",False)
    for split in ("dev","test"):
        f=info/(split+".information.proof.jsonl")
        check(f,im["file_hashes"][f.name])
        for line in f.read_bytes().splitlines():
            r=json.loads(line)
            add("public-info-"+split,r,r["question"],"推导："+r["trace"]+"；答案：",True)
    expected={k:100 for k in (*SIZE,"information-step1","information-step2")}
    expected.update({"public-info-dev":200,"public-info-test":400})
    if {k:len(v) for k,v in rows.items()}!=expected:
        raise ValueError("incomplete historical sources")
    for f in [size/"manifest.json",info/"manifest.json",ROOT/"internal/data/reason_answer.go",
              ROOT/"internal/data/dialog.go",ROOT/"internal/eval/eval_reasoning.go",
              ROOT/"scripts/legacy_reason_parser/main.go",ROOT/"scripts/eval_info_transfer.sh",
              ROOT/"out/reasoning-expansion/speedtest/dev_size2_20m.py",Path(__file__).resolve()]:
        check(f)
    p1,p2=ROOT/"data/persona/rabbit.json",ROOT/"data/reasoning-single-fact-semantic/v2/persona.json"
    check(p1); check(p2)
    if json.loads(p1.read_bytes())!=json.loads(p2.read_bytes()):
        raise ValueError("size and info persona fields differ")
    for src,dst in [(a.parser,"strict-labels"),(p1,"persona.json"),
            *((ROOT/"scripts"/f,f) for f in ("eval_legacy_size_info.py","eval_binding_multihop.py")),
            *((ROOT/"tools"/f,f) for f in ("torch_gpt.py","torch_train.py"))]:
        shutil.copyfile(src,packet/dst)
    with (packet/"cases.jsonl").open("x",encoding="utf8",newline="\n") as c:
        for pack in rows.values():
            for r in pack:
                c.write(json.dumps(r,ensure_ascii=False)+"\n")
    manifest={"schema":"legacy-size-info-v1","status":"previously opened diagnostics",
              "counts":expected,"selection":"historical size packets unchanged; first 100 mixed dev per information step; all public info dev/test",
              "provenance":provenance,"files":{f.name:sha(f) for f in packet.iterdir()},
              "pack_summary":{k:{"distinct_questions":len({r["question"] for r in v}),
                    "distinct_ids":len({r["id"] for r in v}),"gold":dict(Counter(r["answer"] for r in v))}
                    for k,v in rows.items()}}
    (packet/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    archive=a.out/"legacy-size-info.tar.xz"
    with tarfile.open(archive,"x:xz",preset=6) as tar:
        for f in sorted(packet.iterdir()):
            t=tar.gettarinfo(str(f),arcname="legacy-size-info/"+f.name)
            t.mtime=t.uid=t.gid=0
            t.uname=t.gname=""
            t.mode=0o755 if f.name=="strict-labels" else 0o644
            with f.open("rb") as src:
                tar.addfile(t,src)
    print(json.dumps({"packet":str(archive),"sha256":sha(archive),"counts":expected},indent=2))


if __name__=="__main__":
    main()
