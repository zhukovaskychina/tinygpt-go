"""Trace CoT-format information replay to the exact existing bAbI training dialogues."""
import argparse
from collections import Counter
import json
from pathlib import Path

from audit_public_info_replay import ROOT, SIZE_INFO, normalized, signature
from eval_binding_multihop import sha
from freeze_multihop_replay import content_key


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    replay=ROOT/"data/multihop-six-replay/v1/replay.jsonl"
    proposed=ROOT/"data/multihop-six-replay/v2-public-info-proof/replay.jsonl"
    prior_audit=json.loads(proposed.with_name("audit.json").read_bytes())
    if sha(proposed)!=prior_audit["proposed_file"]["sha256"] or sha(replay)!=prior_audit["inputs"][replay.relative_to(ROOT).as_posix()]:
        raise ValueError("prior replay changed")
    paths=[ROOT/f"data/babi-zh-stage12/v2-large/curriculum/information-step{i}.train.proof.jsonl" for i in (1,2)]
    transformed={}
    for path in paths:
        for s in path.read_bytes().splitlines():
            r=json.loads(s)
            q,ans=r["messages"]
            # This exact transformation comes from scripts/prepare_cot.py.
            msgs=[dict(q,content="【推导】"+q["content"]+"请写出推导过程。"),ans]
            k=content_key(msgs)
            transformed[k]=(r["category"],r["answer"])
    rows=[json.loads(s) for s in replay.read_bytes().splitlines()]
    matched=[(r,transformed[content_key(r["messages"])]) for r in rows if r["capability"]=="cot" and content_key(r["messages"]) in transformed]
    sources=Counter((src+"/"+label+"/"+signature(r)[1]) for r,(src,label) in matched)
    legacy={normalized(json.loads(s)["question"]) for s in (SIZE_INFO/"cases.jsonl").read_bytes().splitlines()}
    suffix="请写出推导过程。"
    additional=set()
    for line in proposed.read_bytes().splitlines():
        r=json.loads(line)
        for m in r["messages"]:
            if m["role"]=="user":
                q=normalized(m["content"]).removesuffix(suffix)
                if q in legacy:
                    additional.add(q)
    if additional:
        raise ValueError(f"{len(additional)} legacy questions overlap after explicit reasoning suffix removal")
    a.out.mkdir(parents=True,exist_ok=False)
    evidence={"sources":{x.relative_to(ROOT).as_posix():sha(x) for x in (*paths,ROOT/"scripts/prepare_cot.py",
                  replay,proposed,SIZE_INFO/"cases.jsonl",Path(__file__).resolve())},
              "distinct_reconstructed_train_dialogues":len(transformed),"prior_cot_rows":sum(r["capability"]=="cot" for r in rows),
              "exact_babi_information_cot_rows":len(matched),"by_source_label_format":dict(sources),
              "old_info_prompt_contract":"【推导】 + original bAbI question + 请写出推导过程。",
              "legacy_overlap_after_tag_whitespace_and_explicit_reasoning_suffix_removal":len(additional)}
    (a.out/"cot-info.json").write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(json.dumps(evidence,ensure_ascii=False))


if __name__=="__main__":
    main()
