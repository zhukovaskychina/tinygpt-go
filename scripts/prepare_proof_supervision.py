"""Small V5 control: exact direct rows, proof targets copy the relevant clause."""
import argparse
import collections
import hashlib
import json
from pathlib import Path

SOURCE_MANIFEST = "61a70a0136c997bf71a0991bc4e4df6810a61da47776c5d9d599c85a5319d3c8"
INIT = "3f1f869504750bdf11b2601f4049ca21ae21dffbc2ac847b6367670715c157dc"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def grounded_target(row):
    facts = [fact for fact in row["facts"] if fact.startswith(row["query_subject"])]
    if len(facts) != 1:
        raise ValueError("one-constraint course requires exactly one queried-person fact")
    return "推导："+facts[0].removesuffix("。")+"；答案："+row["answer"]+"。"


def select_lines(lines, count, namespace):
    parents = collections.Counter(json.loads(line)["parent_id"] for line in lines)
    if any(n != 12 for n in parents.values()) or count < 1 or len(parents) < count:
        raise ValueError("requires complete 12-row parents and sufficient inventory")
    chosen = set(sorted(parents, key=lambda p: (sha((namespace+"/"+p).encode()), p))[:count])
    return [line for line in lines if json.loads(line)["parent_id"] in chosen]


def prepare(source, out, checkpoint=Path("out/reasoning-4k.json")):
    if out.exists():
        raise FileExistsError("preserve existing dataset")
    raw_manifest = (source / "manifest.json").read_bytes()
    if sha(raw_manifest) != SOURCE_MANIFEST:
        raise ValueError("frozen V5 manifest changed")
    original = json.loads(raw_manifest)
    cp_bytes = checkpoint.read_bytes()
    if sha(cp_bytes) != INIT:
        raise ValueError("frozen initializer changed")
    cp = json.loads(cp_bytes)
    vocab = set(cp["vocabulary"])
    if cp.get("byte_fallback", False) or cp["config"]["vocab_size"] != 649 or len(vocab)+2 != 649:
        raise ValueError("requires exact character-only 649 vocabulary")
    persona_bytes = (source / "persona.json").read_bytes()
    p = json.loads(persona_bytes)
    prefix = f"角色：我叫{p['name']}，在{p['city']}上小学{p['grade']}。我爸爸叫{p['father']}。\n"
    files, payloads, source_files, buckets, direct_folds = {}, {}, {}, {}, {}
    for split in ("train", "dev", "holdout"):
        aligned = None
        for mode in ("direct", "proof"):
            relative = f"symbolic/curriculum/information-step1.{split}.{mode}.jsonl"
            raw = (source / relative).read_bytes()
            if sha(raw) != original["files"][relative]["sha256"]:
                raise ValueError("source file hash mismatch")
            source_files[relative] = sha(raw)
            lines = [line for line in raw.decode("utf-8").splitlines(keepends=True) if line.strip()]
            selected = select_lines(lines, 8, "proof-supervision-v1/"+split)
            rows = [json.loads(line) for line in selected]
            if len(rows) != 96 or len({r["id"] for r in rows}) != 96 or collections.Counter(r["answer"] for r in rows) != {"是": 32, "否": 32, "无法确定": 32}:
                raise ValueError("unexpected subset")
            semantic_rows = [{k: v for k, v in r.items() if k not in ("answer_format", "messages")} for r in rows]
            if aligned is None:
                aligned = semantic_rows
                direct_folds[split] = rows
            elif aligned != semantic_rows:
                raise ValueError("direct/proof identity, input, gold, or metadata mismatch")
            if mode == "proof":
                for row in rows:
                    row["messages"][1]["content"] = grounded_target(row)
            lengths, outputs = [], []
            for row in rows:
                if row["task"] != "information" or row["curriculum_step"] != 1 or row["split"] != split or row["answer_format"] != mode:
                    raise ValueError("row contract mismatch")
                messages = row["messages"]
                if len(messages) != 2 or messages[0] != dict(role="user", content=row["question"]) or messages[1]["role"] != "assistant":
                    raise ValueError("messages mismatch")
                framed = prefix+"问："+row["question"]+"\n答："+messages[1]["content"]+"\n"
                if set(framed)-vocab:
                    raise ValueError("OOV in fixed vocabulary")
                lengths.append(1+len(framed))  # BOS, then full text; EOS is the held-out last target.
                outputs.append(len(messages[1]["content"])+1)  # Includes generated newline stop.
            if max(lengths) > 4096 or max(outputs) > (32 if mode == "direct" else 64):
                raise ValueError("context/output limit violation")
            target = f"curriculum/information-step1.{split}.{mode}.jsonl"
            payload = ("".join(selected) if mode == "direct" else "".join(json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(",",":"))+"\n" for row in rows)).encode("utf-8")
            payloads[target] = payload
            files[target] = dict(sha256=sha(payload), rows=len(rows), split=split, format=mode,
                                 max_training_input_tokens=max(lengths), max_gold_generation_tokens=max(outputs))
        buckets[split] = dict(rows=96, labels={"是":32,"否":32,"无法确定":32},
                              parents=len({r["parent_id"] for r in direct_folds[split]}),
                              connected_groups=len({r["group"] for r in direct_folds[split]}),
                              parent_ids=sorted({r["parent_id"] for r in direct_folds[split]}))
    for field in ("id", "group", "semantic_scene", "root_semantic_scene", "root_source_world", "parent_semantic_scene", "question"):
        seen = set()
        for split, rows in direct_folds.items():
            values = {r[field] for r in rows}
            if seen & values:
                raise ValueError("cross-fold duplicate "+field)
            seen |= values
    payloads["persona.json"] = persona_bytes
    files["persona.json"] = dict(sha256=sha(persona_bytes))
    manifest = dict(source=str(source), source_manifest_sha256=SOURCE_MANIFEST, source_files=source_files,
                    initial_checkpoint_sha256=INIT, vocabulary_size=649, byte_fallback=False,
                    selector="8 complete parent_id groups per fold, SHA256(namespace/parent) ordering",
                    namespace="proof-supervision-v1/{split}", buckets=buckets, files=files,
                    direct_source_row_bytes_preserved=True,
                    proof_target_transform="only assistant content: copy sole queried-person fact for ALL labels, then unchanged class; metadata/input unchanged; not a full deductive proof",
                    logical_questions=288, views_not_additional_questions=["direct","proof"],
                    new_blind_set=False, training_performed=False, script_sha256=sha(Path(__file__).read_bytes()))
    out.mkdir(parents=True, exist_ok=False)
    for relative, payload in payloads.items():
        path = out / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
    (out / "manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    (out / "README.md").write_text("# 相关事实监督96题控制\n\n构造时未训练。源V5完整父组子集，每fold96题/8父组/每类32。direct保留原字节；proof仅改assistant目标：三类都复制所问人物的唯一事实从句，再接原答案。原未知proof没有写出相关约束，v1未训练且不用于此实验。v2仍沿用v1命名空间，选择的ID不变。\n\n两视图是相同问题，不算新增问题；原输入、答案、血缘、元数据和fold不变，既有源留出子集不算新盲测。前半段只衡量相关事实生成，不等同完整逻辑证明；未知support/depth元数据仍不虚构有限证明。\n\n来源V5 bAbI中文派生数据，CC BY 3.0及原来源档案沿用，未新增下载。固定649词表，未迁移检查点。推理时从普通问题自行生成完整输出，不提供gold事实。\n\n预声明与判分：docs/reasoning-proof-supervision-control.md。构造后实际训练状态以实验报告为准，manifest保持冻结。\n",encoding="utf-8")
    return manifest


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",type=Path,default=Path("data/babi-zh-stage12/v5-counterfactual"))
    parser.add_argument("--out",type=Path,default=Path("data/babi-proof-supervision/v2-grounded"))
    args=parser.parse_args()
    manifest=prepare(args.source,args.out)
    print(json.dumps(dict(buckets=manifest["buckets"], files=manifest["files"]),ensure_ascii=False,indent=2))
