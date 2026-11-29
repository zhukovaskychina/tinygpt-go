"""Nested coverage control, frozen logical targets, no model calls."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import prepare_logic_trace as teacher

FULL_MANIFEST="61a70a0136c997bf71a0991bc4e4df6810a61da47776c5d9d599c85a5319d3c8"
NARROW_MANIFEST="f26fa8e758e14cfa46b14fac916e2d11433460be71ee03ed9627197ccbce91ff"
TEACHER="91426810cd5303168cf79299e494a01e3f7ef946225dadc292a0932c4a7bf0d4"
TOKENIZER="3f1f869504750bdf11b2601f4049ca21ae21dffbc2ac847b6367670715c157dc"
INITIAL="a5adcb90853210647f15318838af2940818285160ceab1d14ca26cdadce248a2"


def sha(data):return hashlib.sha256(data).hexdigest()


def assert_exact_subset(small_lines,wide_lines):
    small_ids=[json.loads(line)["id"] for line in small_lines]
    wide_ids=[json.loads(line)["id"] for line in wide_lines]
    if len(set(small_ids))!=len(small_ids) or len(set(wide_ids))!=len(wide_ids):raise ValueError("duplicate IDs")
    keep=set(small_ids)
    if small_lines!=[line for line in wide_lines if json.loads(line)["id"] in keep]:raise ValueError("not an exact ordered byte subset")


def prepare(full_source,narrow_source,out):
    if out.exists():raise FileExistsError("preserve existing coverage data")
    full_bytes=(full_source/"manifest.json").read_bytes();narrow_bytes=(narrow_source/"manifest.json").read_bytes()
    if sha(full_bytes)!=FULL_MANIFEST or sha(narrow_bytes)!=NARROW_MANIFEST or sha(Path(teacher.__file__).read_bytes())!=TEACHER:raise ValueError("frozen source/renderer changed")
    full,narrow=json.loads(full_bytes),json.loads(narrow_bytes)
    cp_bytes=Path("out/reasoning-4k.json").read_bytes()
    if sha(cp_bytes)!=TOKENIZER:raise ValueError("fixed tokenizer changed")
    cp=json.loads(cp_bytes);vocab=set(cp["vocabulary"])
    if cp.get("byte_fallback",False) or len(vocab)+2!=649:raise ValueError("fixed 649-character mode required")
    initial=Path("out/reasoning-expansion/logic-trace-v1/trace/information-proof-s42/step001000.json")
    if sha(initial.read_bytes())!=INITIAL:raise ValueError("curriculum initialization changed")
    persona_bytes=(full_source/"persona.json").read_bytes()
    if persona_bytes!=(narrow_source/"persona.json").read_bytes():raise ValueError("persona mismatch")
    p=json.loads(persona_bytes);prefix=f"角色：我叫{p['name']}，在{p['city']}上小学{p['grade']}。我爸爸叫{p['father']}。\n"
    payloads,files,folds,source_files={}, {}, {}, {}
    def describe(relative,payload,split,arm):
        rows=[json.loads(line) for line in payload.decode("utf-8").splitlines() if line.strip()]
        expected=96 if arm=="small" else 768 if split=="train" else 384
        if len(rows)!=expected or len({r["id"] for r in rows})!=expected or collections.Counter(r["answer"] for r in rows)!={"是":expected//3,"否":expected//3,"无法确定":expected//3}:raise ValueError("row/label geometry mismatch")
        question_labels={};lengths=[];outputs=[]
        for row in rows:
            if row["task"]!="information" or row["curriculum_step"]!=1 or row["split"]!=split or row["answer_format"]!="proof" or row["messages"][0]["content"]!=row["question"] or row["messages"][1]["content"]!=teacher.render_trace(row):raise ValueError("view contract mismatch")
            if row["question"] in question_labels and question_labels[row["question"]]!=row["answer"]:raise ValueError("conflicting labels for identical prompt")
            question_labels[row["question"]]=row["answer"]
            text=prefix+"问："+row["question"]+"\n答："+row["messages"][1]["content"]+"\n"
            if set(text)-vocab:raise ValueError("OOV")
            lengths.append(1+len(text));outputs.append(len(row["messages"][1]["content"])+1)
        parents=collections.Counter(r["counterfactual_group"] for r in rows)
        queries=collections.Counter((r["counterfactual_group"],r["query_subject"],r["query_object"],r["question_negated"]) for r in rows)
        worlds=collections.Counter((r["counterfactual_group"],r["semantic_scene"]) for r in rows)
        if len(parents)!=expected//12 or set(parents.values())!={12} or len(queries)!=expected//3 or set(queries.values())!={3} or len(worlds)!=expected//4 or set(worlds.values())!={4}:raise ValueError("incomplete counterfactual groups")
        if max(lengths)>4096 or max(outputs)>64:raise ValueError("context/output budget exceeded")
        files[relative]=dict(sha256=sha(payload),rows=expected,split=split,arm=arm,format="proof",parent_ids=sorted({r["parent_id"] for r in rows}),
                             counterfactual_group_counts=dict(parents),connected_group_counts=dict(collections.Counter(r["group"] for r in rows)),
                             query_groups=len(queries),world_groups=len(worlds),unique_question_count=len(question_labels),
                             query_subject_counts=dict(collections.Counter(r["query_subject"] for r in rows)),
                             max_training_input_tokens=max(lengths),max_gold_generation_tokens=max(outputs))
        payloads[relative]=payload
        return rows
    for split in ("train","dev","holdout"):
        relative=f"symbolic/curriculum/information-step1.{split}.proof.jsonl"
        raw=(full_source/relative).read_bytes()
        if sha(raw)!=full["files"][relative]["sha256"]:raise ValueError("full source view changed")
        source_files[relative]=sha(raw)
        rows=[json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
        for row in rows:row["messages"][1]["content"]=teacher.render_trace(row)
        payload="".join(json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(",",":"))+"\n" for row in rows).encode()
        small_relative=f"curriculum/information-step1.{split}.proof.jsonl"
        small_payload=(narrow_source/small_relative).read_bytes()
        if sha(small_payload)!=narrow["files"][small_relative]["sha256"]:raise ValueError("narrow source view changed")
        assert_exact_subset(small_payload.decode("utf-8").splitlines(keepends=True),payload.decode("utf-8").splitlines(keepends=True))
        target="wide/train.proof.jsonl" if split=="train" else f"common/{split}.proof.jsonl"
        folds[split]=describe(target,payload,split,"wide" if split=="train" else "common")
        if split=="train":describe("small/train.proof.jsonl",small_payload,split,"small")
    for key in ("id","group","semantic_scene","root_semantic_scene","root_source_world","parent_semantic_scene","question"):
        seen=set()
        for rows in folds.values():
            values={r[key] for r in rows}
            if seen & values:raise ValueError("cross-fold overlap: "+key)
            seen|=values
    payloads["persona.json"]=persona_bytes;files["persona.json"]=dict(sha256=sha(persona_bytes))
    manifest=dict(full_source=str(full_source),full_source_manifest_sha256=FULL_MANIFEST,narrow_source=str(narrow_source),narrow_source_manifest_sha256=NARROW_MANIFEST,
                  source_files=source_files,renderer_sha256=TEACHER,tokenizer_checkpoint_sha256=TOKENIZER,curriculum_init_sha256=INITIAL,files=files,
                  vocabulary_size=649,byte_fallback=False,logical_unique_ids=1536,small_is_nested_duplicate_not_new_questions=True,new_blind_set=False,training_performed=False,
                  script_sha256=sha(Path(__file__).read_bytes()))
    out.mkdir(parents=True,exist_ok=False)
    for relative,payload in payloads.items():
        path=out/relative;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(payload)
    (out/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    (out/"README.md").write_text("# 逻辑步骤目标的嵌套覆盖对照\n\n构造时未训练。small训练96为wide训练768的原字节保序子集。两者共同开发384、源留出384，1536个唯一ID，small重复行不计新增问题。全部仅information-step1，目标/renderer/词表/role/输入和labels不变。新来源子集不是新盲测，留出不做生成。\n\n从原V5逐条重标同一逻辑步骤目标，源输入/所有元数据不改；未知support/depth保持。来源bAbI中文派生与CC BY3.0归档沿用，无新增下载。固定649词/4K/生成64，具体长度及真实源连通组分布在manifest。预声明docs/reasoning-trace-coverage-control.md，构造状态与实际训练状态分开记录。\n",encoding="utf-8")
    return manifest


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--full",type=Path,default=Path("data/babi-zh-stage12/v5-counterfactual"))
    parser.add_argument("--narrow",type=Path,default=Path("data/babi-proof-supervision/v3-trace"))
    parser.add_argument("--out",type=Path,default=Path("data/babi-trace-coverage/v1"))
    args=parser.parse_args();m=prepare(args.full,args.narrow,args.out)
    print(json.dumps({key:dict(rows=value.get("rows"),actors=value.get("query_subject_counts"),max_input=value.get("max_training_input_tokens"),max_output=value.get("max_gold_generation_tokens")) for key,value in m["files"].items()},ensure_ascii=False,indent=2))
