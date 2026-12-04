"""Independent offline oracle: parse actual Chinese problem text and recompute.

No import from the builder. Metadata is audited against derived fields, never
used to decide a correct answer. This module is never called by model serving.
"""
import argparse
import ast
import collections
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re


def exact(expression):
    """Small arithmetic grammar, with decimal literals preserved exactly."""
    source = expression.replace("×", "*").replace("÷", "/")
    def walk(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return Fraction(ast.get_source_segment(source, node))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -walk(node.operand)
        if isinstance(node, ast.BinOp):
            a, b = walk(node.left), walk(node.right)
            if isinstance(node.op, ast.Add): return a + b
            if isinstance(node.op, ast.Sub): return a - b
            if isinstance(node.op, ast.Mult): return a * b
            if isinstance(node.op, ast.Div): return a / b
        raise ValueError("unsupported arithmetic syntax")
    return walk(ast.parse(source, mode="eval").body)


def fact_expression(expression):
    source = expression.replace("×", "*").replace("÷", "/")
    def walk(n):
        if isinstance(n, ast.Constant): return str(Fraction(ast.get_source_segment(source, n)))
        if isinstance(n, ast.BinOp):
            # Fraction operands such as 1/3 are atomic numbers.
            if "÷" not in expression and isinstance(n.op, ast.Div) and isinstance(n.left, ast.Constant) and isinstance(n.right, ast.Constant):
                return str(exact(ast.get_source_segment(source, n)))
            a, b = walk(n.left), walk(n.right)
            op = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/"}[type(n.op)]
            if op in ("+", "*"): a, b = sorted((a, b))
            return f"({a}{op}{b})"
        raise ValueError("bad fact syntax")
    return walk(ast.parse(source, mode="eval").body)


def text_math(prompt):
    p = re.sub(r"题纸编号\d+，这个编号不参与计算。", "", prompt)
    p = re.sub(r"(?:只给结果。|请列出每一步算式，最后写答案。)$", "", p)
    patterns = [r"请计算：(.+)。", r"求出(.+)的值。", r"算式(.+)等于多少？",
                r"下面算式的结果是多少：(.+)？", r"完成计算(.+)。", r"请把(.+)算出来。",
                r"用准确的数回答：(.+)=？", r"(.+)的计算结果是什么？"]
    for pattern in patterns:
        m = re.fullmatch(pattern, p)
        if m:
            expr = m[1]
            return {"kind": "arithmetic", "expression": expr, "value": exact(expr), "fact": fact_expression(expr)}
    m = re.fullmatch(r"比较(.+)和(.+)，前者是大于、小于还是等于后者？只回答关系。", p)
    if not m: m = re.fullmatch(r"(.+)与(.+)相比是什么关系？请回答大于、小于或等于。", p)
    if m:
        a, b = exact(m[1]), exact(m[2])
        return {"kind": "comparison", "value": "大于" if a > b else "小于" if a < b else "等于",
                "fact": f"compare:{a}:{b}"}
    m = re.fullmatch(r"把(\d+)个球平均装进(\d+)个袋子，每袋装几个，还剩几个？只给商和余数，格式为商q，余数r。", p)
    if not m: m = re.fullmatch(r"(\d+)本书按每(\d+)本一包来分，可以装满几包，还余几本？只给商和余数，格式为商q，余数r。", p)
    if m:
        a, b = map(int, m.groups())
        q, r = divmod(a, b)
        return {"kind": "remainder", "value": f"商{q}，余数{r}", "fact": f"remainder:{a}:{b}"}
    word_patterns = [
        (r"盒里原有(\d+)支铅笔，又放入(\d+)支。桌上另有\d+块橡皮，橡皮不放入盒里。现在盒里有几支铅笔？", "+"),
        (r"书架原有(\d+)本书，新添(\d+)本。旁边有\d+张桌子。书架现在共有多少本书？", "+"),
        (r"仓库先存(\d+)箱牛奶，后来运来(\d+)箱。门口有\d+辆自行车。仓库现有多少箱牛奶？", "+"),
        (r"盒里有(\d+)支铅笔，取走(\d+)支。桌上另有\d+块橡皮。盒里还剩几支铅笔？", "-"),
        (r"书架有(\d+)本书，借出(\d+)本。教室里有\d+把椅子。书架还剩多少本书？", "-"),
        (r"仓库有(\d+)箱牛奶，运走(\d+)箱。另有\d+只空袋。仓库还存多少箱牛奶？", "-"),
        (r"每盒装(\d+)支铅笔，共有(\d+)盒。旁边另放\d+块橡皮。这些盒里一共有几支铅笔？", "×"),
        (r"每排摆(\d+)盆花，共摆(\d+)排。花架边有\d+张椅子。花盆总数是多少？", "×"),
        (r"每袋放(\d+)颗糖，共有(\d+)袋。桌面还有\d+本书。袋子中共有多少颗糖？", "×"),
        (r"把(\d+)支铅笔平均分给(\d+)人，正好分完。旁边有\d+块橡皮。每人分到几支铅笔？", "÷"),
        (r"(\d+)盆花平均放在(\d+)个架子上，正好放完。另有\d+把椅子。每个架子放几盆花？", "÷"),
        (r"(\d+)颗糖平均装入(\d+)个袋子，正好装完。另有\d+本书。每袋装多少颗糖？", "÷")]
    for pattern, op in word_patterns:
        m = re.fullmatch(pattern, p)
        if m:
            expr = op.join(m.groups())
            return {"kind": "arithmetic", "expression": expr, "value": exact(expr), "fact": fact_expression(expr)}
    raise ValueError("unparsed math text: " + prompt)


def text_reasoning(prompt):
    m = re.fullmatch(r"(?:已知：|有这些大小关系：|只根据下面的事实判断：|请阅读这些比较事实：|下面给出几条信息：|考虑以下条件：|从给出的关系出发：|只使用本题提供的条件：)(.+)。(?:问题：|请问：|判断：)([^；，。？]+)比([^；，。？]+)大吗？(?:只回答是、否或无法确定。|请给出一条依据，最后写答案。)", prompt)
    if not m: raise ValueError("unparsed reasoning question")
    facts, a, b = m.groups()
    edges, entities, position, inverse = [], set(), {}, 0
    for index, clause in enumerate(facts.split("；")):
        f = re.fullmatch(r"(.+)比(.+)(大|小)", clause)
        if not f: raise ValueError("unparsed relation")
        x, y, direction = f.groups()
        entities.update((x, y))
        position.setdefault(x, index); position.setdefault(y, index)
        inverse += direction == "小"
        edges.append((x, y) if direction == "大" else (y, x))
    graph = collections.defaultdict(list)
    for x, y in edges: graph[x].append(y)
    def path(start, end):
        queue = collections.deque([(start, [start])]); visited = {start}
        while queue:
            x, p = queue.popleft()
            for y in graph[x]:
                if y == end: return p + [y]
                if y not in visited: visited.add(y); queue.append((y, p+[y]))
        return None
    if a == b or any(path(x, x) for x in entities): raise ValueError("cyclic/self query")
    yes_path, no_path = path(a, b), path(b, a)
    label = "是" if yes_path else "否" if no_path else "无法确定"
    components = []
    unvisited = set(entities)
    while unvisited:
        component = {unvisited.pop()}
        while True:
            new = {y for x,y in edges if x in component} | {x for x,y in edges if y in component}
            new -= component
            if not new: break
            component.update(new); unvisited.difference_update(new)
        components.append(len(component))
    # Invariant to entity spelling and sentence order; retain topology edges
    # after normalizing names by their sorted order (split pools are disjoint).
    structure = {"facts": len(edges), "entities": len(entities), "components": len(components),
                 "component_sizes": ",".join(map(str, sorted(components))),
                 "query_seen": int(a in entities)+int(b in entities), "inverse_facts": inverse,
                 "label": label, "mode": "proof" if "一条依据" in prompt else "direct",
                 "query_fact_position": f"{position.get(a,'absent')}:{position.get(b,'absent')}"}
    return {"kind": "reasoning", "value": label, "edges": edges,
            "entities": sorted(entities | {a,b}), "query": [a,b], "path": yes_path or no_path,
            "structure": structure}


def validate_row(row):
    for key in ("id", "capability", "subject", "category", "scene_id", "split", "answer", "messages", "metadata"):
        if key not in row: raise ValueError("missing " + key)
    if row["split"] not in ("train", "opened-dev", "sealed"): raise ValueError("invalid split")
    messages = row["messages"]
    if [m["role"] for m in messages] != ["user", "assistant"]: raise ValueError("invalid roles")
    if any(not isinstance(m["content"], str) or "\n" in m["content"] or "\r" in m["content"] for m in messages): raise ValueError("line break")
    prompt, output = [m["content"] for m in messages]
    if prompt.startswith("【"): raise ValueError("task label")
    cap = row["capability"]
    if cap not in ("math", "reasoning"): raise ValueError("wrong capability")
    if row["subject"] != ("mathematics" if cap == "math" else "reasoning"): raise ValueError("wrong subject")
    d = text_math(prompt) if cap == "math" else text_reasoning(prompt)
    answer = output.split("答案：")[-1]
    if row["answer"] != answer: raise ValueError("answer field disagrees with actual output")
    if cap == "reasoning":
        if answer != d["value"]: raise ValueError("incorrect closure answer")
        if "一条依据" in prompt:
            if answer == "无法确定":
                if output != "证据不足；答案：无法确定": raise ValueError("invalid insufficient proof")
            else:
                m = re.fullmatch(r"依据：(.+)；答案：(是|否)", output)
                if not m: raise ValueError("missing proof")
                chain = m[1].split(">")
                start,end = d["query"] if answer == "是" else list(reversed(d["query"]))
                if chain[0] != start or chain[-1] != end or any((x,y) not in d["edges"] for x,y in zip(chain, chain[1:])):
                    raise ValueError("false proof edge")
        elif output != answer: raise ValueError("extra reasoning text")
    elif d["kind"] in ("comparison", "remainder"):
        if output != d["value"]: raise ValueError("wrong relation/remainder")
    else:
        try:
            if exact(answer) != d["value"]: raise ValueError("wrong arithmetic answer")
        except (SyntaxError, ZeroDivisionError) as e: raise ValueError("invalid numeric answer") from e
        if "列出每一步" in prompt:
            parts = output.split("；")
            if not parts[-1].startswith("答案：") or len(parts) < 2: raise ValueError("missing steps")
            # Every equation must be true; first must derive from the question.
            expected = d["expression"]
            nested = re.fullmatch(r"\((.+)\)([+×-])(.+)", expected)
            expected_lefts = [nested[1]] if nested else [expected]
            if nested:
                expected_lefts.append(str(exact(nested[1]))+nested[2]+nested[3])
            if len(parts)-1 != len(expected_lefts): raise ValueError("wrong trace step count")
            previous = None
            for i, step in enumerate(parts[:-1]):
                bits = step.split("=")
                if len(bits) != 2 or exact(bits[0]) != exact(bits[1]): raise ValueError("false trace equation")
                if fact_expression(bits[0]) != fact_expression(expected_lefts[i]):
                    raise ValueError("unrelated trace")
                previous = exact(bits[1])
            if previous != d["value"]: raise ValueError("trace does not reach result")
        elif output != answer: raise ValueError("extra arithmetic text")
    return d


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024*1024), b""): h.update(block)
    return h.hexdigest()


def tv(a,b):
    na,nb=sum(a.values()),sum(b.values())
    return sum(abs(a[k]/na-b[k]/nb) for k in a.keys() | b.keys())/2


def audit(root, out):
    report = {"files": {}, "alignment_tv": {}, "shortcuts": {}, "limitations": [
        "Character-level content counts exclude role/persona/BOS/EOS; integrated tokenizer/context gate remains required.",
        "Closed-grammar oracle certifies generated mathematics/relations, not broad natural language understanding.",
        "Model fit, new-combination, novel-wording and renamed-entity scores have not been measured.",
        "Math full-expression evaluation is the intended algorithm, not a disallowed shortcut."]}
    ids, contents, facts, scenes, pools = set(), set(), {}, {}, collections.defaultdict(set)
    distributions = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    shortcut = collections.defaultdict(collections.Counter)
    for file in sorted(root.glob("*.jsonl")):
        counter=collections.Counter(); chars=0; max_chars=0; categories=collections.Counter(); modes=collections.Counter(); patterns=collections.Counter()
        actual_skeletons=collections.Counter(); math_structures=collections.Counter()
        for line_no,line in enumerate(file.open(encoding="utf-8"),1):
            row=json.loads(line)
            try: d=validate_row(row)
            except Exception as e: raise ValueError(f"{file}:{line_no}: {e}") from e
            cap, split = row["capability"], row["split"]
            if file.name != f"{cap}.{split}.jsonl": raise ValueError("filename/split mismatch")
            if row["id"] in ids: raise ValueError("duplicate id")
            ids.add(row["id"])
            content=json.dumps(row["messages"], ensure_ascii=False, separators=(",", ":"))
            h=hashlib.sha256(content.encode()).digest()
            if h in contents: raise ValueError("duplicate message content")
            contents.add(h)
            scene=row["scene_id"]
            if scene in scenes and scenes[scene] != split: raise ValueError("scene leaks")
            scenes[scene]=split
            if cap == "math":
                fact=d["fact"]
                if fact in facts and facts[fact] != split: raise ValueError("same arithmetic fact crosses split")
                facts[fact]=split
                modes["trace" if "列出每一步" in row["messages"][0]["content"] else "direct"]+=1
            else:
                pools[split].update(d["entities"])
                for key,value in d["structure"].items():
                    distributions[split][key][str(value)]+=1
                    if key != "label": distributions[split][d["value"]+":"+key][str(value)]+=1
                modes[d["structure"]["mode"]]+=1
            prompt,output=[m["content"] for m in row["messages"]]
            skeleton=prompt
            if cap=="reasoning":
                for entity in d["entities"]: skeleton=skeleton.replace(entity,"<entity>")
            skeleton=re.sub(r"\d+(?:\.\d+)?","#",skeleton)
            actual_skeletons[skeleton]+=1
            if cap=="math" and d["kind"]=="arithmetic":
                expr=d["expression"]
                nums=re.findall(r"\d+(?:\.\d+)?",expr)
                math_structures[row["category"]+":numeric_widths="+",".join(str(len(n.split('.')[0])) for n in nums)]+=1
                math_structures[row["category"]+":zero_operand"]+=any(Fraction(x)==0 for x in nums)
                m=re.fullmatch(r"(\d+)([+-])(\d+)",expr)
                if m:
                    a,op,b=m.groups(); carry=0; longest=chain=0
                    for x,y in zip(a[::-1].ljust(max(len(a),len(b)),"0"),b[::-1].ljust(max(len(a),len(b)),"0")):
                        carry=int(int(x)+int(y)+carry>=10) if op=="+" else int(int(x)-carry<int(y))
                        chain=chain+1 if carry else 0; longest=max(longest,chain)
                    math_structures[row["category"]+":max_continuous_carry_or_borrow="+str(longest)]+=1
            n=sum(len(m["content"]) for m in row["messages"]); chars+=n; max_chars=max(max_chars,n)
            categories[row["category"]]+=1; patterns[str(row["metadata"].get("template_id"))]+=1
            counter[str(d["value"])]+=1
            sc=shortcut[cap+":"+row["category"]]; sc["n"]+=1
            digits=re.findall(r"\d+(?:\.\d+)?",prompt)
            if cap == "math" and d["kind"] == "arithmetic":
                for key,pred in [("constant_zero",Fraction(0)),("constant_one",Fraction(1)),
                                 ("first_number",Fraction(digits[0])),("last_number",Fraction(digits[-1])),
                                 ("sum_all_numbers",sum(map(Fraction,digits),Fraction(0)))]:
                    sc[key]+=pred==d["value"]
            elif cap == "math" and d["kind"] == "comparison":
                for label in ("大于","小于","等于"): sc["constant_"+label]+=label==d["value"]
            if cap == "reasoning":
                # Actual first/last stated fact, deliberately ignoring other evidence.
                a,b=d["query"]
                for key,edge in (("first_fact_only",d["edges"][0]),("last_fact_only",d["edges"][-1])):
                    pred="是" if edge==(a,b) else "否" if edge==(b,a) else "无法确定"
                    sc[key]+=pred==d["value"]
                for label in ("是","否","无法确定"): sc["constant_"+label]+=label==d["value"]
                pred="无法确定" if d["structure"]["query_seen"]<2 else "是"
                sc["missing_query_else_yes"]+=pred==d["value"]
                sub=shortcut["reasoning:fact-count-"+str(d["structure"]["facts"])]; sub["n"]+=1
                sub["missing_query_else_yes"]+=pred==d["value"]
            if line_no % 100000 == 0: print(f"verified={file.name}:{line_no}",flush=True)
        report["files"][file.name]={"rows":sum(categories.values()),"content_characters":chars,"max_content_characters":max_chars,
            "categories":dict(categories),"modes":dict(modes),"metadata_templates":dict(patterns),
            "actual_prompt_skeletons":dict(actual_skeletons),"actual_prompt_skeleton_count":len(actual_skeletons),
            "math_structures":dict(math_structures),"sha256":sha(file)}
    for a in pools:
        for b in pools:
            if a<b and pools[a]&pools[b]: raise ValueError("entity pools overlap")
    for split in ("opened-dev","sealed"):
        report["alignment_tv"][split]={key:tv(distributions["train"][key], distributions[split][key]) for key in distributions["train"]}
    report["entity_pool_sizes"]={k:len(v) for k,v in pools.items()}
    report["unique_arithmetic_facts"]=len(facts); report["unique_scenes"]=len(scenes); report["unique_contents"]=len(contents)
    for family,c in shortcut.items():
        n=c.pop("n"); report["shortcuts"][family]={"rows":n,**{k:v/n for k,v in c.items()}}
    report["alignment_pass"]=all(v<0.05 for d in report["alignment_tv"].values() for v in d.values())
    report["validation_pass"]=True
    report["shortcut_issues"]=[{"family":k,"heuristic":h,"accuracy":v} for k,s in report["shortcuts"].items() for h,v in s.items() if h!="rows" and v>0.5]
    report["rule_evidence_ready"]=report["alignment_pass"] and not report["shortcut_issues"]
    if out.exists(): raise FileExistsError(out)
    out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"validation_pass": True,"alignment_pass":report["alignment_pass"],"unique_contents":len(contents),"content_characters":sum(x["content_characters"] for x in report["files"].values())},ensure_ascii=False),flush=True)
    return report


if __name__ == "__main__":
    parser=argparse.ArgumentParser(); parser.add_argument("--root",type=Path,required=True); parser.add_argument("--out",type=Path)
    args=parser.parse_args(); audit(args.root,args.out or args.root/"validation.json")
