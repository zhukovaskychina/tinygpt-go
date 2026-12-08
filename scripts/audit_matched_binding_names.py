"""Independently infer each gold role from its rendered Chinese question."""
import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path


def parse(q):
    def end(m,role,mentions,target):
        if not m:
            raise ValueError(q)
        return role,mentions,target
    copy=re.fullmatch(r"【抽取】(?:请原样写出名字|请照抄这个名字)：([^。]+)。",q)
    if copy:
        return end(copy,"copy",[copy.span(1)],copy[1])
    ordinal=re.fullmatch(r"【抽取】名单：([^、。]+)、([^、。]+)、([^、。]+)、([^、。]+)。请写出第([一二三四])个名字。",q)
    if ordinal:
        return end(ordinal,"ordinal",[ordinal.span(i) for i in range(1,5)],ordinal[1+"一二三四".index(ordinal[5])])
    role=re.fullmatch(r"【抽取】([^比。]+)比([^比。]+)([大小])。([^比。]+)比([^比。]+)([大小])。"
                      r"第([一二])条比较(的左边是谁|的右边是谁|中，谁更大|中，谁更小)？",q)
    if not role:
        raise ValueError(q)
    s=1+3*"一二".index(role[7])
    x,y,sign=role[s],role[s+1],role[s+2]
    high,low=(x,y) if sign=="大" else (y,x)
    task,answer={"的左边是谁":("left",x),"的右边是谁":("right",y),
                 "中，谁更大":("larger",high),"中，谁更小":("smaller",low)}[role[8]]
    return end(role,task,[role.span(i) for i in (1,2,4,5)],answer)


def normalized(row,slots):
    q=row["question"]
    role,spans,answer=parse(q)
    if (row["kind"]!=role or row["answer"]!=answer or row["messages"]!=[
            {"role":"user","content":q},{"role":"assistant","content":f"答案：{answer}。"}]):
        raise ValueError(f"gold or role differs from rendered prompt: {row['id']}")
    st=0
    pieces=[]
    for a,b in spans:
        name=q[a:b]
        pieces.extend((q[st:a],(slots.index(name),len(name))))
        st=b
    pieces.append(q[st:])
    return pieces,slots.index(answer)


def read(path):
    with path.open(encoding="utf8") as f:
        yield from map(json.loads,f)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("pack","original","training","a-meta","out"):
        p.add_argument("--"+k,required=True,type=Path)
    a=p.parse_args()
    if a.out.exists():
        raise FileExistsError(a.out)
    manifest=json.loads((a.pack/"manifest.json").read_bytes())
    if json.loads(a.a_meta.read_bytes())["new_rows_consumed"]!=manifest["A_10000_reconstructed_new_row_totals"]:
        raise ValueError("optimizer sampling disagrees with actual A terminal metadata")
    maps={r["scene"]:r["names_in_role_order"] for r in read(a.pack/"mappings.jsonl")}
    original={r["id"]:r for r in read(a.original)}
    training={r["question"] for r in read(a.training)}
    areas=defaultdict(set)
    counts=Counter()
    for group,m in maps.items():
        for view,role_names in m.items():
            if len(set(role_names))!=4 or list(map(len,role_names))!=list(map(len,m["original"])):
                raise ValueError("nonbijective or changed entity length")
            areas[view].update(role_names)
    if any(areas[a]&areas[b] for a,b in [("original","familiar"),("original","public_novel"),("familiar","public_novel")]):
        raise ValueError("entity overlaps across name pools")
    ids=set()
    for row in read(a.pack/"cases.jsonl"):
        id_,view=row["id"].split("/")
        base=original[id_]
        m=maps[base["group"]]
        if row["id"] in ids or (view=="original")!=(row["question"] in training):
            raise ValueError("duplicate row ID or wrong original-training prompt membership")
        ids.add(row["id"])
        if normalized(base,m["original"])!=normalized(row,m[view]):
            raise ValueError("role, order, punctuation, length or evidence changed")
        counts[view]+=1
    if len(maps)!=100 or set(counts.values())!={600} or set(counts)!={"original","familiar","public_novel"}:
        raise ValueError("incomplete panel")
    result={"scenes":len(maps),"questions_checked_by_view":counts,"complete_entity_pool_sizes":{
            k:len(v) for k,v in areas.items()},"cross_view_entity_intersection":0,"renamed_original_training_prompt_hits":0,
            "all_non_name_text_and_role_order_identical":True,"solver_uses_row_labels":False,
            "actual_a_terminal_optimizer_totals_match":True,"auditor_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    a.out.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    print(json.dumps(result))


if __name__=="__main__":
    main()
