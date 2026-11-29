"""Offline trace annotation only. Never imported/called by Go generation."""
import argparse
import collections
import hashlib
import json
from pathlib import Path

SOURCE_MANIFEST="ef074763dc249eb887adf5a56eb6bd917cab472f735eddbd1de015c9b731abe7"
TOKENIZER="3f1f869504750bdf11b2601f4049ca21ae21dffbc2ac847b6367670715c157dc"
CURRICULUM_INIT="ff242a3bf54a09e15d78ae1b24d2a18160dbe1663439a08185cab5e9c1e2bc04"


def sha(data):return hashlib.sha256(data).hexdigest()


def combine(comparison, negated):
    if comparison not in ("是","否","无") or negated not in ("是","否"):
        raise ValueError("invalid three-valued comparison/negation code")
    if comparison=="无":return "无法确定"
    value=comparison=="是"
    if negated=="是":value=not value
    return "是" if value else "否"


def trace_fields(row):
    actor,place,negative=row["query_subject"],row["query_object"],row["question_negated"]
    if type(negative) is not bool:raise ValueError("negation metadata must be boolean")
    query=actor+("不在" if negative else "在")+place+"吗？"
    if not row["question"].endswith(query):raise ValueError("question tail disagrees with metadata")
    facts=[fact for fact in row["facts"] if fact.startswith(actor)]
    if len(facts)!=1:raise ValueError("only one queried-person constraint is supported")
    fact=facts[0].removesuffix("。")
    clause=fact[len(actor):]
    if clause.startswith("只能在"):
        candidates=clause.removeprefix("只能在").split("或")
        if len(candidates)!=2 or len(set(candidates))!=2:raise ValueError("requires two distinct candidates")
        comparison="无" if place in candidates else "否"
    elif clause.startswith("不在"):
        comparison="否" if place==clause.removeprefix("不在") else "无"
    elif clause.startswith("在"):
        comparison="是" if place==clause.removeprefix("在") else "否"
    else:raise ValueError("unknown source clause")
    negated="是" if negative else "否"
    if combine(comparison,negated)!=row["answer"]:raise ValueError("derived truth disagrees with original label")
    return dict(fact=fact,place=place,comparison=comparison,negated=negated,answer=row["answer"])


def render_trace(row):
    f=trace_fields(row)
    return f"推导：{f['fact']}，问地：{f['place']}，比：{f['comparison']}，否定：{f['negated']}；答案：{f['answer']}。"


def prepare(source,out):
    if out.exists():raise FileExistsError("preserve existing trace data")
    source_bytes=(source/"manifest.json").read_bytes()
    if sha(source_bytes)!=SOURCE_MANIFEST:raise ValueError("frozen fact-supervision source changed")
    original=json.loads(source_bytes)
    tokenizer_bytes=Path("out/reasoning-4k.json").read_bytes()
    if sha(tokenizer_bytes)!=TOKENIZER:raise ValueError("fixed tokenizer reference changed")
    cp=json.loads(tokenizer_bytes);vocab=set(cp["vocabulary"])
    if cp.get("byte_fallback",False) or len(vocab)+2!=649:raise ValueError("requires fixed character vocabulary")
    persona_bytes=(source/"persona.json").read_bytes()
    if sha(persona_bytes)!=original["files"]["persona.json"]["sha256"]:raise ValueError("persona changed")
    p=json.loads(persona_bytes)
    prefix=f"角色：我叫{p['name']}，在{p['city']}上小学{p['grade']}。我爸爸叫{p['father']}。\n"
    files,payloads,source_files={}, {}, {}
    for split in ("train","dev","holdout"):
        relative=f"curriculum/information-step1.{split}.proof.jsonl"
        raw=(source/relative).read_bytes()
        if sha(raw)!=original["files"][relative]["sha256"]:raise ValueError("source view changed")
        source_files[relative]=sha(raw)
        rows=[json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
        if len(rows)!=96 or collections.Counter(r["answer"] for r in rows)!={"是":32,"否":32,"无法确定":32}:raise ValueError("source geometry mismatch")
        lengths,outputs=[],[]
        for row in rows:
            if row["task"]!="information" or row["curriculum_step"]!=1 or row["split"]!=split or row["answer_format"]!="proof" or row["messages"][0]["content"]!=row["question"]:
                raise ValueError("source row contract mismatch")
            target=render_trace(row)
            row["messages"][1]["content"]=target
            framed=prefix+"问："+row["question"]+"\n答："+target+"\n"
            if set(framed)-vocab:raise ValueError("OOV trace marker")
            lengths.append(1+len(framed));outputs.append(len(target)+1)
        if max(lengths)>4096 or max(outputs)>64:raise ValueError("trace exceeds declared context/output budget")
        payload="".join(json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(",",":"))+"\n" for row in rows).encode()
        payloads[relative]=payload
        files[relative]=dict(sha256=sha(payload),rows=96,split=split,format="proof",max_training_input_tokens=max(lengths),max_gold_generation_tokens=max(outputs))
    payloads["persona.json"]=persona_bytes;files["persona.json"]=dict(sha256=sha(persona_bytes))
    manifest=dict(source=str(source),source_manifest_sha256=SOURCE_MANIFEST,source_files=source_files,buckets=original["buckets"],files=files,
                  annotation="logical-trace-v1; sole fact / queried location / affirmative proposition truth 是否无 / query negation 是否 / unchanged final class",
                  tokenizer_checkpoint_sha256=TOKENIZER,recommended_curriculum_init_sha256=CURRICULUM_INIT,vocabulary_size=649,byte_fallback=False,
                  logical_questions=288,not_new_questions=True,new_blind_set=False,training_performed=False,script_sha256=sha(Path(__file__).read_bytes()))
    out.mkdir(parents=True,exist_ok=False)
    for relative,payload in payloads.items():
        path=out/relative;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(payload)
    (out/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    (out/"README.md").write_text("# 同96题的比较与否定步骤监督\n\n构造时未训练。沿用v2-grounded全部原问题、ID、label、行顺序、元数据、fold，仅改proof助手目标，未知support/depth仍不填。每fold96、每类32、8完整父组。旧来源子集，不是新增问题或新盲测。\n\n输出：推导：原相关事实，问地：原问题地点，比：是/否/无，否定：是/否；答案：原标签。比为肯定位置命题，单字无表示未知；否定只翻转已知真假。独立从事实求值并核对原label，未改答案。\n\n逻辑仅用于离线标注/评分。生成时所有字段和答案都由Go模型从普通问题生成，Python不参与模型运行。固定649词、4K、输出64。bAbI中文派生来源和CC BY3.0归档沿用源包。计划docs/reasoning-logical-trace-control.md，实际训练状态以实验报告为准，manifest保持冻结。\n",encoding="utf-8")
    return manifest


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",type=Path,default=Path("data/babi-proof-supervision/v2-grounded"))
    parser.add_argument("--out",type=Path,default=Path("data/babi-proof-supervision/v3-trace"))
    args=parser.parse_args();m=prepare(args.source,args.out)
    print(json.dumps(m["files"],ensure_ascii=False,indent=2))
