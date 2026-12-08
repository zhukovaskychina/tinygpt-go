"""Preserve the released S teacher objective and K gates while attaching the registered small-course stream."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import shutil
import tarfile
from package_k_pair_objective import changed,digest,write_json

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"out"
BASE=OUT/"anchored-S-plus-K-144-engine-20261202-v2/engine"
BASE_SHA="86d71ba0dd5e6c3c104b48eab70563f346c0a42ef0f3e2b95513f93d15ac3d16"
DATA=OUT/"small-query-triad-release-20261202-v1/extracted"
DATA_SHA="89d82b37b987f7089feda1e9bbed6a7f780ef08eaa4ff1163e4ca48015e3688b"
PROOF=OUT/"anchored-S-plus-small-graph-144-sampler-20261202-v1/sampler-audit.json"
PROOF_SHA="f58f1023e13bb7980802f1519fca816406a4f23d6e00a6375b7eccc3bd88154d"


def trainer():
    text=(BASE/"train_anchored_graph.py").read_text(encoding="utf8")
    node=next(n for n in ast.parse(text).body if isinstance(n,ast.FunctionDef) and n.name=="fit")
    fn=ast.get_source_segment(text,node)
    fn=changed(fn,'"source_order":list(QUOTAS)','"source_order":list(SOURCE_ORDER)')
    fn=changed(fn,"        for name in QUOTAS:","        for name in SOURCE_ORDER:")
    a=fn.index("        graph=k.load_graph(a.graph);stream=")
    b=fn.index("        eligible_count=",a)
    fn=fn[:a]+"        stream,all_targets=setup_graphs(a,sources,original,enc,tg.EOS)\n"+fn[b:]
    fn=changed(fn,'                graph_samples=[(sources["graph"],i) for _,i,_ in picks[S_TOTAL:]]',
               '                active=picks[S_TOTAL][0];target=all_targets[active]\n'
               '                graph_samples=[(sources[active],i) for _,i,_ in picks[S_TOTAL:]]')
    fn=changed(fn,'{"step":step,"scenes":scene_ids}','{"step":step,"source":active,"scenes":scene_ids}')
    head=("from collections import Counter,defaultdict\nfrom pathlib import Path\nimport json,math,random,signal,sys,time\n"
          "import train_anchored_role_repair as s\nimport train_k_paired_structures as k\n"
          "from train_anchored_graph import native_anchored_loss,graph_loss,BATCH,S_TOTAL,GRAPH_ROWS,FIRST_WEIGHT\n"
          "from small_graph_course import draw,setup_graphs,DrawHashes,SOURCE_ORDER\n\n")
    return head+fn+"\n"


def build(out):
    if digest(BASE/"study-lock.json")!=BASE_SHA or digest(DATA/"files.json")!=DATA_SHA or digest(PROOF)!=PROOF_SHA:
        raise ValueError("unexpected frozen dataset, engine or trace")
    folder=out/"engine";folder.mkdir(parents=True,exist_ok=False)
    lock=json.loads((BASE/"study-lock.json").read_bytes())
    for n,h in {**lock["files"],"study-lock.json":BASE_SHA}.items():
        if digest(BASE/n)!=h:raise ValueError(n)
        shutil.copyfile(BASE/n,folder/n)
    for n in ("run_small_graph_gate.py","small_graph_course.py"):shutil.copyfile(ROOT/"scripts"/n,folder/n)
    shutil.copyfile(PROOF,folder/"sampler-small-144.json")
    source=trainer();compile(source,"train_small_graph.py","exec")
    (folder/"train_small_graph.py").write_bytes(source.encode())
    plain=(BASE/"anchored_graph_k_evaluation.py").read_text(encoding="utf8")
    score=changed(plain,"from run_anchored_graph_gate import exposure","from run_small_graph_gate import exposure")
    assert ast.dump(ast.parse(plain).body[-1])==ast.dump(ast.parse(score).body[-1])
    (folder/"small_graph_k_evaluation.py").write_bytes(score.encode())
    course={p.name:digest(p) for p in DATA.iterdir() if p.is_file()}
    assert course["train.jsonl"]==json.loads(PROOF.read_bytes())["source_sha256"]["triad"]
    new={"schema":"small-S144-v1","deployment":False,"anchored_base_lock":BASE_SHA,"frozen_course_lock":DATA_SHA,
         "course_files":course,"plan_default":"triad-only","optional_plan":"triad-1000-then-k",
         "sampling_proof":PROOF_SHA,"engine_files":{p.name:digest(p) for p in sorted(folder.iterdir())}}
    write_json(folder/"triad-study-lock.json",new)
    archive=out/"S-plus-small-triad-144-v1.tar.xz"
    with tarfile.open(archive,"x:xz",preset=6) as t:
        for p in sorted(folder.iterdir()):
            info=tarfile.TarInfo(p.name);info.size=p.stat().st_size
            with p.open("rb") as f:t.addfile(info,f)
    with tarfile.open(archive) as t:
        assert len(t.getnames())==len(set(t.getnames()))==len(list(folder.iterdir()))
        for n in t.getnames():assert hashlib.sha256(t.extractfile(n).read()).hexdigest()==digest(folder/n)
    info={"archive":archive.name,"bytes":archive.stat().st_size,"sha256":digest(archive),
          "triad_study_lock_sha256":digest(folder/"triad-study-lock.json"),"study_lock_sha256":BASE_SHA,
          "k_lock_sha256":digest(folder/"k-lock.json"),"course_lock_sha256":DATA_SHA,"sampler_sha256":PROOF_SHA}
    write_json(out/"delivery.json",info);return info


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True)
    print(json.dumps(build(p.parse_args().out),indent=2))
