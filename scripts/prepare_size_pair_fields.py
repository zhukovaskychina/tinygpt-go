"""Offline derivation of explicit slot and equality supervision for frozen size questions."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import tempfile

BASE = Path("data/reasoning-cohort-balance/v1")
BASE_HASH = "818ef15e862ed48244de338e48fca2beb64e203a963a2ae03df8cb5ae512c414"
CHECKPOINT = Path("out/reasoning-4k.json")
TOKENIZER_HASH = "3f1f869504750bdf11b2601f4049ca21ae21dffbc2ac847b6367670715c157dc"
VERSION = "size-pair-fields-v1"
NAMES = "甲乙丙丁戊己庚辛"
EDGE = re.compile(f"([{NAMES}])球比([{NAMES}])球大。")
BIT_ORDER = ["query_subject==fact_greater","query_object==fact_lesser",
             "query_subject==fact_lesser","query_object==fact_greater"]
BUCKETS = ["1000","0100","0010","0001","0000"]
SOURCE_VIEWS = {"train":1600,"dev":24,"dev-shared":192}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",",":"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checked(path, expected):
    raw = path.read_bytes()
    if digest(raw) != expected:
        raise ValueError(f"frozen source digest mismatch: {path}")
    return raw


def derive(row, source_file, source_hash):
    if row["task"] != "size" or row["answer_format"] != "direct" or row["question_negated"] is not False or len(row["facts"]) != 1:
        raise ValueError("expected a direct positive-polarity single-edge query")
    fact = row["facts"][0]
    edge = EDGE.fullmatch(fact)
    a, b = row["query_subject"], row["query_object"]
    if not edge or any(len(x)!=2 or x[0] not in NAMES or x[1]!="球" for x in (a,b)):
        raise ValueError("expected two named endpoints per pair")
    g, l = edge.groups()
    if a==b or g==l:
        raise ValueError("expected distinct names within each pair")
    question = "请根据已知信息回答。"+fact+a+"比"+b+"大吗？"
    world = ["size",[[g+"球",l+"球"]]]
    a, b = a[0], b[0]
    bits = [a==g, b==l, a==l, b==g]
    answer = "是" if all(bits[:2]) else "否" if all(bits[2:]) else "无法确定"
    if (row["question"] != question or row["answer"] != answer
            or row["messages"] != [{"role":"user","content":question},{"role":"assistant","content":"答案："+answer+"。"}]
            or any(json.loads(row[k]) != world for k in ("fact_scene","semantic_scene","root_source_world","root_semantic_scene"))):
        raise ValueError("visible question, world metadata, gold and source messages must agree")
    target = f"推导：事实{g}{l}，问{a}{b}，比"+''.join("是" if bit else "否" for bit in bits)+"；答案："+answer+"。"
    return {**row, "answer_format":"proof","source_version":VERSION,
            "messages":[row["messages"][0],{"role":"assistant","content":target}],
            "proof_components":{"fact":[g,l],"query":[a,b],"matches":bits},
            "derived_from":{"file":source_file,"sha256":source_hash,"id":row["id"],"source_version":row["source_version"]}}


def bit_string(row):
    return ''.join('1' if value else '0' for value in row["proof_components"]["matches"])


def rank(namespace, key):
    return digest((VERSION+"/"+namespace+"/"+key).encode()), key


def select_micro(rows):
    worlds = defaultdict(list)
    for row in rows:
        if row["split"] != "train":
            raise ValueError("micro selection requires training rows")
        worlds[row['fact_scene']].append(row)
    selected = set()
    pairs = defaultdict(list)
    for world, pool in worlds.items():
        pair_key = canonical(sorted(pool[0]["proof_components"]["fact"]))
        pairs[pair_key].append(world)
    chosen_pairs = sorted(pairs,key=lambda key:rank("unordered",key))[:16]
    if len(chosen_pairs)!=16 or any(len(pairs[key])!=2 for key in chosen_pairs):
        raise ValueError("need 16 complete unordered pairs with both directed worlds")
    chosen = sorted((w for key in chosen_pairs for w in pairs[key]),key=lambda w:rank("world",w))
    for world, orientation in zip(chosen,[b for b,n in zip(BUCKETS,(6,6,6,6,8)) for _ in range(n)],strict=True):
        pool = worlds[world]
        for answer in ("是","否"):
            identities = [r["id"] for r in pool if r["answer"]==answer]
            if len(identities)!=1:
                raise ValueError("each selected world needs one forward and one reverse query")
            selected.add(identities[0])
        eligible = [r["id"] for r in pool if r["answer"]=="无法确定" and bit_string(r)==orientation]
        if not eligible:
            raise ValueError(f"missing eligible unknown orientation {orientation}")
        selected.add(min(eligible,key=lambda rid:rank("unknown",rid)))
    micro = [{**r,"category":"size-label-"+r["answer"]} for r in rows if r["id"] in selected]
    if len(micro)!=96 or len(selected)!=96:
        raise ValueError("micro must contain 96 distinct inherited rows")
    for slot in ("fact","query"):
        for i in (0,1):
            if {r["proof_components"][slot][i] for r in micro}!=set(NAMES):
                raise ValueError(f"incomplete micro name coverage at {slot}[{i}]")
    return micro


def keyed_counts(rows, fields):
    return dict(Counter(canonical([r[k] for k in fields]) for r in rows))


def describe(rows, prefix, vocab):
    input_lengths, generation_lengths = [], []
    for r in rows:
        target = r["messages"][1]["content"]
        text = prefix+"问："+r["question"]+"\n答："+target+"\n"
        unknown = set(text)-vocab
        if unknown:
            raise ValueError("characters outside the fixed vocabulary: "+''.join(sorted(unknown)))
        input_lengths.append(1+len(text))  # BOS + all text; EOS is a prediction target
        generation_lengths.append(len(target)+1)  # includes the sampled newline
    if max(input_lengths)>4096 or max(generation_lengths)>64:
        raise ValueError("token budget exceeded")
    counts = lambda k:dict(Counter(r[k] for r in rows))
    return dict(rows=len(rows),task="size",format="proof",split=rows[0]["split"],
                class_counts=counts("answer"),category_counts=counts("category"),
                counterfactual_group_counts=counts("counterfactual_group"),connected_group_counts=counts("group"),
                query_counts=keyed_counts(rows,("counterfactual_group","query_subject","query_object","question_negated")),
                world_counts=keyed_counts(rows,("counterfactual_group","semantic_scene")),
                distinct_worlds=len({r["fact_scene"] for r in rows}),
                match_pattern_counts=dict(Counter(bit_string(r) for r in rows)),
                min_training_input_tokens=min(input_lengths),max_training_input_tokens=max(input_lengths),
                min_gold_generation_tokens=min(generation_lengths),max_gold_generation_tokens=max(generation_lengths))


def prepare(out):
    if out.exists():
        raise FileExistsError(out)
    parent = json.loads(checked(BASE/"manifest.json",BASE_HASH))
    cp = json.loads(checked(CHECKPOINT,TOKENIZER_HASH))
    inventory = cp["vocabulary"]
    vocab = set(inventory)
    if len(inventory)!=647 or len(vocab)!=647 or cp.get("byte_fallback",False):
        raise ValueError("expected the 647-character + BOS/EOS tokenizer")
    persona = checked(BASE/"persona.json",parent["files"]["persona.json"]["sha256"])
    prefix = "角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n".format(**json.loads(persona))
    payloads={"persona.json":persona,"vocabulary.txt":inventory.encode()}
    files={k:{"sha256":digest(v)} for k,v in payloads.items()}
    views={}
    inputs={}
    for view, expected in SOURCE_VIEWS.items():
        source = "size/"+view+".direct.jsonl"
        sha = parent["files"][source]["sha256"]
        raw = checked(BASE/source,sha)
        inputs[source]=sha
        rows = [derive(json.loads(line),source,sha) for line in raw.splitlines()]
        if len(rows)!=expected or len({r["id"] for r in rows})!=expected or len({r["question"] for r in rows})!=expected:
            raise ValueError("unexpected source geometry or repeated input")
        views[view] = rows
    for field in ("id","question","group","counterfactual_group","parent_id","fact_scene","root_source_world"):
        if {r[field] for r in views["train"]} & {r[field] for name in ("dev","dev-shared") for r in views[name]}:
            raise ValueError(f"training/development overlap for {field}")
    unique_questions=len({r["question"] for rows in views.values() for r in rows})
    views["micro-train"]=select_micro(views["train"])
    roles={"micro-train":"training fit gate only","train":"full curriculum training view, deferred",
           "dev":"public internal primary development, excluded from micro selection",
           "dev-shared":"public same-fold auxiliary, excluded from model selection"}
    for view,rows in views.items():
        name="size/"+view+".proof.jsonl"
        payloads[name]=(''.join(canonical(r)+'\n' for r in rows)).encode()
        files[name]={**describe(rows,prefix,vocab),"sha256":digest(payloads[name]),
                     "auxiliary":view=="dev-shared","selection_role":roles[view],
                     "micro_gate_eligible":view=="micro-train","source_file":rows[0]["derived_from"]["file"]}
    manifest=dict(version=1,source_version=VERSION,source_package=BASE.as_posix(),base_manifest_sha256=BASE_HASH,
                  source_files=inputs,generator_sha256=digest(Path(__file__).read_bytes()),files=files,
                  vocabulary_checkpoint=CHECKPOINT.as_posix(),vocabulary_checkpoint_sha256=TOKENIZER_HASH,
                  vocab_size=649,context_limit=4096,generation_limit=64,
                  unique_source_questions=unique_questions,new_independent_questions=0,
                  match_field_order=BIT_ORDER,match_values={"是":True,"否":False},
                  answer_format="proof",output_template="推导：事实{大}{小}，问{主}{宾}，比{一}{二}{三}{四}；答案：{答案}。",
                  sampling={"micro":"three equiprobable answer categories","full":"inherit four source categories"},
                  micro_selection={"unordered_pairs":16, "unordered_rank":"SHA256 UTF-8 of size-pair-fields-v1/unordered/ + compact sorted two-name JSON array, lexical tiebreak; retain both directed worlds",
                                   "world_rank":"SHA256 UTF-8 of size-pair-fields-v1/world/ + canonical source fact_scene; lexical tiebreak",
                                   "worlds":32,"ordered_unknown_quotas":list(zip(BUCKETS,(6,6,6,6,8))),
                                   "per_world":"one forward, reverse and unknown; unknown minimum SHA256 of size-pair-fields-v1/unknown/ + source row ID, lexical tiebreak; emit original training order",
                                   "selected_worlds":sorted({r["fact_scene"] for r in views["micro-train"]},key=lambda w:rank("world",w))},
                  micro_gate={"step500":"diagnostic only","step1000":"sole progression gate","required_complete_fields_and_gold":[96,96]},
                  scope="public internal train/dev views; dev-shared uses the same dev fact worlds, micro reuses full training rows",
                  gold_conditioned_counterexample={"vector_correct":72,"vectors":96,"bits_correct":360,"bits":384,
                      "definition":"Given gold, emit 1100 for yes, 0011 for no and 0000 for unknown. All 24 shared unknown vectors fail. Structural illustration only; gold is unavailable to the model."})
    payloads["manifest.json"]=(json.dumps(manifest,ensure_ascii=False,indent=2,sort_keys=True)+"\n").encode()
    payloads["README.md"]=README.encode()
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        staging=Path(temp)/"package"
        for name,data in payloads.items():
            target=staging/name
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(data)
        staging.rename(out)
    return manifest


README="""# 单事实大小比较的对象与匹配监督

问题沿用 818 清单的原文、答案和样本 ID。回答依次写出事实的较大/较小对象、问题的主/宾对象，以及四位比较。以事实“丁球比己球大”、问题“丁球比庚球大吗？”为例，目标为“推导：事实丁己，问丁庚，比是否否否；答案：无法确定。”。四位比较依次判断问主=事实大、问宾=事实小、问主=事实小、问宾=事实大。“是”和“否”分别编码匹配与不匹配。训练时监督回复，测评时模型须从原问题自由生成整段，最多 64 个 token。

完整训练视图 1,600 题、公开主开发 24 题、同折共享端点辅助 192 题均保留父组、事实世界和划分。完整训练有四个采样类别。微集重复使用其中 96 个训练 ID，按三个答案类别采样。SHA256 固定选出 16 个无向训练对象对，各保留双向事实，共 32 个有向世界。每个已知查询在相反事实下有相反答案。每个世界恰取一题是、一题否、一题未知。未知题四种单端匹配方向各 6 题，两端均不匹配 8 题。微集共用一个源连通组；96 行和 32 个事实世界不等于同等数量的独立场景。微集第 500 步仅作诊断，第 1000 步是唯一推进判定，要求全部字段及答案 96/96 同时正确。辅助不参与选模。没有新增独立问题，未读取内部留出题目。

一个结构性反例可说明逐位准确率的局限。如果离线预先给出标准答案，对是/否/未知依次直接填 1100、0011、0000，四位全对有 72/96，逐位正确有 360/384（93.75%），但全部 24 个共享端点未知题的四位向量均错误。模型评测只提供原问题，不提供标准答案；这些数值是说明指标结构的计算，不是模型成绩。应分别看四种共享方向、四位全对、全部字段及答案同时正确。

在项目根目录运行 `python -B scripts/prepare_size_pair_fields.py --out <新目录>` 可重建本包，现有目录受保护。校验清单记录词表、persona、准入源文件、输出、脚本的 SHA256 和每个视图的长度及组数。当前交付是离线训练材料，不包含训练结果。
"""


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    result=prepare(cli.parse_args().out)
    for name,entry in result["files"].items():
        if "rows" in entry:
            print(name,entry["rows"],entry["max_training_input_tokens"],entry["max_gold_generation_tokens"])
