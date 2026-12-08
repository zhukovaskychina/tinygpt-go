"""Check literal historical overlap and native panel eligibility on the emitted optimizer rows."""
from collections import Counter
import gzip
import hashlib
from pathlib import Path

from audit_held_name_exposure import NameMatcher
from depth_name_isolation import possible_reserved
from eval_small_query_triad import choose
from prepare_small_query_triad import save
from prepare_small_visit_rename import DIAG,RELEASE,ROOT,SMALL
from small_visit_name_guard import printed_names
from verify_role_expansion import read,records,require,sha


def run():
    data=DIAG/"small-query-triad-visit-rename-v1"
    manifest=read(data/"manifest.json")
    require(all(sha(data/k)==v["sha256"] for k,v in manifest["files"].items()),"changed data member")
    policy=read(data/"source-policy.json")
    locks=RELEASE/"name-policy-v2"
    def names(k,field):
        require(sha(locks/k)==policy[field],"incorrect policy component")
        return set((locks/k).read_text(encoding="utf8").splitlines())
    allwords=names("eligible-training-names.txt","eligible_names_sha256")
    proper=names("protected-complete-names.txt","protected_names_sha256")
    matcher=NameMatcher(sorted(proper))
    used={r["name"] for r in records(data/"used-names.jsonl")}
    require(used<=allwords and not proper&used,"actual names are outside frozen training pool")
    usedmatcher=NameMatcher(sorted(used))
    require(not any(any(usedmatcher.hits(w)) for w in proper),"training name occurs inside a protected identity")
    require(not any(any(matcher.hits(w)) for w in used),"protected name occurs inside a training identity")
    questions=set();labels=Counter();scenes=set();visible=Counter();text_names=set()
    for r in records(data/"train.jsonl"):
        scenes.add(r["scene"]);labels[r["answer"]]+=1
        for m in r["messages"]:
            text=m["content"]
            require(not any(matcher.hits(text)) and not possible_reserved(text),"protected substring in printed optimizer message")
            visible[m["role"]]+=1
        text_names.update(printed_names(r["question"]))
        questions.add(r["question"])
    require(len(scenes)==12000 and len(questions)==144000 and set(labels.values())=={48000} and text_names==used,
            "actual messages disagree with word ledger or expected label balance")
    history={**policy["public_visible_files"],**policy["separately_verified_historical_panels"]}
    overlaps={}
    for path,meta in history.items():
        p=ROOT/path
        require(sha(p)==meta["sha256"],"historical input changed: "+path)
        if p.suffix!=".jsonl":
            continue
        exact=0;nr=0
        for r in records(p):
            text={m["content"] for m in r.get("messages",())}
            text.update(r[k] for k in ("question","answer","prompt","target","input","expected","gold_prefix")
                        if isinstance(r.get(k),str))
            for q in text:
                require(not any(usedmatcher.hits(q)),"used spelling occurs in actual opened message: "+path)
                exact+=int(q in questions)
            nr+=1
        require(not exact,"exact opened question reused: "+path)
        overlaps[path]=dict(rows=nr,matching_training_texts=exact)
    earlier=ROOT/policy["actual_train_evidence_source"]
    require(sha(earlier)==policy["actual_train_evidence_sha256"],"earlier training source changed")
    source_names=set();same=total=0
    for r in records(earlier):
        q=r["messages"][0]["content"]
        source_names.update(printed_names(q)&used)
        same+=int(q.removeprefix("【推理】") in questions)
        total+=1
    require(source_names==used and not same,"spelling source/overlap contract differs")
    panels={}
    for key,path,split in (("realized-fit",data,"fit"),("opened",data,"open"),
                           *((f"original-alias-{n}",data/f"original-alias-{n}","fit") for n in (1,2,3))):
        raw=list(records(path/(split+".jsonl")))
        require(len(choose(raw,split,0))==1440,"native full-panel contract failed")
        panels[key]=dict(rows=len(raw),scenes=len({r["scene"] for r in raw}),source_sha256=sha(path/(split+".jsonl")))
    report=dict(schema="literal-visit-name-training-audit-v1",train_sha256=sha(data/"train.jsonl"),verifier_sha256=sha(Path(__file__)),
                allowed_names=len(allwords),used_aliases=len(used),protected_all_names=len(proper),protected_single_char_names=sum(len(n)==1 for n in proper),
                full_name_equality=0,used_spelling_within_protected_entity=0,protected_entity_within_used_spelling=0,
                protected_complete_name_anywhere_in_optimizer_message=0,used_spelling_anywhere_in_registered_opened_message=0,
                unique_printed_questions=len(questions),actual_messages_by_role=dict(visible),actual_rows_by_gold=dict(labels),
                earlier_verified_alias_source=dict(rows=total,actual_used_names_found=len(source_names),identical_inputs_after_strip_tag=same),
                open_jsonl_file_count=len(overlaps),open_jsonl_rows_scanned=sum(v["rows"] for v in overlaps.values()),
                compressed_open_graph_view_and_named_inventory_files=len(history)-len(overlaps),
                checked_open_dialog_sources=overlaps,native_panels=panels)
    path=RELEASE/"actual-text-audit.json"
    require(not path.exists(),"audit already frozen")
    save(path,report)
    print(sha(path),len(used),sum(visible.values()),len(overlaps),report["open_jsonl_rows_scanned"],flush=True)


if __name__=="__main__":
    run()
