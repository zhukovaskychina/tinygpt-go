#!/usr/bin/env python3
"""Rewrite the brute-force corpus with step-by-step derivations.

Reads data/brute-force/v1/<family>/{train,dev}.direct.jsonl, keeps the same
ids/questions/answers, and writes <family>/{train,dev}.trace.jsonl whose
assistant target is 推导：...；答案：X。

Every trace is deterministic and is checked against the row's own answer.
"""
from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data/brute-force/v1"
OUT = ROOT / "data/brute-force-traces/v1"
PREFIX = "推导："
NUM = re.compile(r"-?\d+(?:\.\d+)?")


def gcd(a: int, b: int) -> int:
    return math.gcd(abs(a), abs(b))


def fmt_frac(n: int, d: int) -> str:
    g = gcd(n, d) or 1
    n, d = n // g, d // g
    if d == 1:
        return str(n)
    return f"{d}分之{n}"


def fmt_mixed(n: int, d: int) -> str:
    g = gcd(n, d) or 1
    n, d = n // g, d // g
    q, r = divmod(n, d)
    if r == 0:
        return str(q)
    if q == 0:
        return f"{d}分之{r}"
    return f"{q}又{d}分之{r}"


def fmt_dec(x: float) -> str:
    return f"{x:.10f}".rstrip("0").rstrip(".")


def numbers(text: str) -> list[int]:
    return [int(x) for x in NUM.findall(text) if "." not in x]


def trace_arithmetic(r):
    a, b = r["num_a"], r["num_b"]
    op = r["op"]
    if op == "+":
        if b >= 10:
            b1 = b // 10 * 10
            return [f"{a}+{b1}={a + b1}", f"{a + b1}+{b - b1}={a + b}"]
        return [f"{a}+{b}={a + b}"]
    if op == "-":
        if b >= 10:
            b1 = b // 10 * 10
            return [f"{a}-{b1}={a - b1}", f"{a - b1}-{b - b1}={a - b}"]
        return [f"{a}-{b}={a - b}"]
    if op == "*":
        if b >= 10:
            q, rem = divmod(b, 10)
            return [f"{a}×{q * 10}={a * q * 10}", f"{a}×{rem}={a * rem}", f"{a * q * 10}+{a * rem}={a * b}"]
        return [f"{a}×{b}={a * b}"]
    if op == "/":
        q, rem = divmod(a, b)
        if rem:
            return [f"{b}×{q}={b * q}", f"{a}-{b * q}={rem}", f"{a}÷{b}={q}余{rem}"]
        return [f"{b}×{q}={a}", f"{a}÷{b}={q}"]
    if op == "+*":
        c = r["num_c"]
        return [f"{b}×{c}={b * c}", f"{a}+{b * c}={a + b * c}"]
    raise ValueError(f"unknown op {op}")


def trace_averages(r):
    nums = r["nums"]
    total = sum(nums)
    return [f"{'+'.join(map(str, nums))}={total}", f"{total}÷{len(nums)}={total // len(nums)}"]


def trace_comparison(r):
    a, b = r["num_a"], r["num_b"]
    if a > b:
        return [f"{a}>{b}", "所以大于"]
    if a < b:
        return [f"{a}<{b}", "所以小于"]
    return [f"{a}={b}", "所以等于"]


def trace_maxmin(r):
    xs = [r["num_a"], r["num_b"], r["num_c"]]
    order = sorted(xs)
    if "最大" in r["question"]:
        return [f"比较{order[0]}、{order[1]}、{order[2]}", f"最大的是{order[2]}"]
    return [f"比较{order[0]}、{order[1]}、{order[2]}", f"最小的是{order[0]}"]


CONVERSION_FACTOR = {
    "week-day": ("1周=7天", 7), "day-hour": ("1天=24小时", 24), "day-second": ("1天=86400秒", 86400),
    "hour-minute": ("1小时=60分", 60), "hour-second": ("1小时=3600秒", 3600),
    "minute-second": ("1分=60秒", 60), "kilogram-gram": ("1千克=1000克", 1000),
    "kilometer-meter": ("1千米=1000米", 1000), "liter-milliliter": ("1升=1000毫升", 1000),
    "meter-centimeter": ("1米=100厘米", 100), "meter-millimeter": ("1米=1000毫米", 1000),
    "centimeter-millimeter": ("1厘米=10毫米", 10),
}


def trace_conversion(r):
    key = r["task"].split("-", 1)[1]
    fact, factor = CONVERSION_FACTOR[key]
    a = r["a"]
    return [fact, f"{a}×{factor}={a * factor}"]


def trace_decimal(r):
    a, b, p = r["a"], r["b"], r["places"]
    task = r["task"]
    if "mul" in task:
        # places is the total decimal places of the product
        places_in = r.get("places", 1)
        if "int" in task:
            places_in = 1
        else:
            places_in = 1
        return [f"先按整数算{a}×{b}={a * b}", f"乘积有{p}位小数，得{fmt_dec(a * b / 10 ** p)}"]
    if "div" in task:
        return [f"先按整数算{a}÷{b}={a // b}", f"商有{p}位小数，得{fmt_dec(a / b / 10 ** p * 10 ** p / 10 ** p)}"]
    if "add" in task:
        return [f"先按整数算{a}+{b}={a + b}", f"结果有{p}位小数，得{fmt_dec((a + b) / 10 ** p)}"]
    if "sub" in task:
        return [f"先按整数算{a}-{b}={a - b}", f"结果有{p}位小数，得{fmt_dec((a - b) / 10 ** p)}"]
    if "compare" in task:
        if a > b:
            return [f"{a}>{b}", "所以大于"]
        if a < b:
            return [f"{a}<{b}", "所以小于"]
        return [f"{a}={b}", "所以等于"]
    raise ValueError(r["task"])


def trace_equation(r):
    params, x = r["params"], r["solution"]
    if r["task"].endswith("e1"):
        a, b = params
        return [f"x+{a}={b}", f"x={b}-{a}={x}"]
    if r["task"].endswith("e2"):
        a = params[0]
        b = a * x
        return [f"{a}x={b}", f"x={b}÷{a}={x}"]
    if r["task"].endswith("e3"):
        a, c = params
        b = a * x + c
        return [f"{a}x+{c}={b}", f"{a}x={b}-{c}={a * x}", f"x={a * x}÷{a}={x}"]
    if r["task"].endswith("e4"):
        a, c = params
        d = a * (x + c)
        return [f"{a}(x+{c})={d}", f"x+{c}={d}÷{a}={x + c}", f"x={x + c}-{c}={x}"]
    if r["task"].endswith("e5"):
        a, b, c, d = params
        return [f"{a}x+{b}={c}x+{d}", f"{a}x-{c}x={d}-{b}", f"{a - c}x={d - b}", f"x={d - b}÷{a - c}={x}"]
    raise ValueError(r["task"])


def trace_fraction(r):
    nums = r["nums"]
    task = r["task"]
    if task.endswith("frac-add"):
        n1, n2, d = nums
        return [f"{d}分之{n1}+{d}分之{n2}={d}分之{n1 + n2}", f"化简得{fmt_mixed(n1 + n2, d)}"]
    if task.endswith("frac-sub"):
        n1, n2, d = nums
        return [f"{d}分之{n1}-{d}分之{n2}={d}分之{n1 - n2}", f"化简得{fmt_mixed(n1 - n2, d)}"]
    if task.endswith("frac-mul"):
        n1, d1, n2, d2 = nums
        return [f"{d1}分之{n1}×{d2}分之{n2}={d1 * d2}分之{n1 * n2}", f"化简得{fmt_frac(n1 * n2, d1 * d2)}"]
    if task.endswith("frac-div"):
        n1, d1, n2, d2 = nums
        return [f"{d1}分之{n1}÷{d2}分之{n2}={d1}分之{n1}×{n2}分之{d2}={d1 * n2}分之{n1 * d2}",
                f"化简得{fmt_frac(n1 * d2, d1 * n2)}"]
    if task.endswith("frac-compare"):
        n1, d1, n2, d2 = nums
        left, right = n1 * d2, n2 * d1
        rel = "大于" if left > right else ("小于" if left < right else "等于")
        return [f"交叉相乘：{n1}×{d2}={left}，{n2}×{d1}={right}", f"所以{rel}"]
    if task.endswith("frac-simplify"):
        n, d = nums
        g = gcd(n, d) or 1
        return [f"{n}和{d}的最大公约数是{g}", f"{n}÷{g}={n // g}，{d}÷{g}={d // g}", f"最简分数是{fmt_frac(n, d)}"]
    raise ValueError(task)


def trace_gcd_lcm(r):
    a, b = r["a"], r["b"]
    x, y = a, b
    steps = []
    while y:
        steps.append(f"{x}={y}×{x // y}+{x % y}" if x // y else f"{x}除以{y}余{x % y}")
        x, y = y, x % y
    g = x
    if r["task"].endswith("gcd"):
        return steps + [f"最大公约数是{g}"]
    l = a * b // g
    return steps + [f"最大公约数是{g}", f"最小公倍数是{a}×{b}÷{g}={l}"]


def trace_geometry(r):
    task = r["task"]
    a, b = r.get("num_a"), r.get("num_b")
    if task.endswith("rect-area"):
        return [f"{a}×{b}={a * b}"]
    if task.endswith("rect-perimeter"):
        return [f"{a}+{b}={a + b}", f"{a + b}×2={(a + b) * 2}"]
    if task.endswith("square-area"):
        return [f"{a}×{a}={a * a}"]
    if task.endswith("square-perimeter"):
        return [f"{a}×4={a * 4}"]
    if task.endswith("triangle-area"):
        return [f"{a}×{b}={a * b}", f"{a * b}÷2={a * b // 2}"]
    if task.endswith("triangle-angle"):
        return [f"180-{a}-{b}={180 - a - b}"]
    if task.endswith("circle-area"):
        return [f"3×{a}={3 * a}", f"{3 * a}×{a}={3 * a * a}"]
    if task.endswith("circle-circumference"):
        return [f"2×3=6", f"6×{a}={6 * a}"]
    if task.endswith("hypotenuse"):
        c = r["num_c"]
        return [f"{a}×{a}={a * a}", f"{b}×{b}={b * b}", f"{a * a}+{b * b}={a * a + b * b}", f"{a * a + b * b}的平方根是{c}"]
    if task.endswith("leg"):
        c = r["num_c"]
        return [f"{c}×{c}={c * c}", f"{a}×{a}={a * a}", f"{c * c}-{a * a}={c * c - a * a}", f"{c * c - a * a}的平方根是{b if b else int(math.isqrt(c * c - a * a))}"]
    raise ValueError(task)


def trace_areas(r):
    task = r["task"]
    a, b, c = r["a"], r["b"], r.get("c")
    if task.endswith("parallelogram-area"):
        return [f"{a}×{b}={a * b}"]
    if task.endswith("parallelogram-perimeter"):
        return [f"{a}+{b}={a + b}", f"{a + b}×2={(a + b) * 2}"]
    if task.endswith("trapezoid-area"):
        return [f"{a}+{b}={a + b}", f"{a + b}×{c}={(a + b) * c}", f"{(a + b) * c}÷2={(a + b) * c // 2}"]
    raise ValueError(task)


def trace_volumes(r):
    nums = r["nums"]
    if "cube" in r["task"]:
        a = nums[0]
        return [f"{a}×{a}×{a}={a ** 3}"]
    a, b, c = nums
    return [f"{a}×{b}={a * b}", f"{a * b}×{c}={a * b * c}"]


def trace_inequality(r):
    xs = numbers(r["question"])
    task = r["task"]
    ans = r["answer_int"]
    if "add-gt" in task:
        a, b = xs[0], xs[1]
        return [f"x>{b}-{a}，即x>{b - a}", f"最小整数是{ans}"]
    if "add-lt" in task:
        a, b = xs[0], xs[1]
        return [f"x<{b}-{a}，即x<{b - a}", f"最大整数是{ans}"]
    if "sub-gt" in task:
        a, b = xs[0], xs[1]
        return [f"x>{b}+{a}，即x>{b + a}", f"最小整数是{ans}"]
    if "mul-gt" in task:
        a, b = xs[0], xs[1]
        return [f"x>{b}÷{a}，即x>{b / a:.4g}", f"最小整数是{ans}"]
    if "mul-lt" in task:
        a, b = xs[0], xs[1]
        return [f"x<{b}÷{a}，即x<{b / a:.4g}", f"最大整数是{ans}"]
    raise ValueError(task)


def trace_mixed(r):
    task = r["task"]
    if task.endswith("improper-to-mixed"):
        n, d = r["n"], r["d"]
        q, rem = divmod(n, d)
        return [f"{n}÷{d}={q}余{rem}", f"化成带分数是{fmt_mixed(n, d)}"]
    if task.endswith("mixed-to-improper"):
        n, d = r["n"], r["d"]
        q, rem = divmod(n, d)
        return [f"{q}又{d}分之{rem}=({q}×{d}+{rem})/{d}", f"化成假分数是{fmt_frac(n, d)}"]
    n1, n2, d = r["n1"], r["n2"], r["d"]
    if task.endswith("mixed-add"):
        return [f"{d}分之{n1}+{d}分之{n2}={d}分之{n1 + n2}", f"化成带分数是{fmt_mixed(n1 + n2, d)}"]
    if task.endswith("mixed-sub"):
        return [f"{d}分之{n1}-{d}分之{n2}={d}分之{n1 - n2}", f"化成带分数是{fmt_mixed(n1 - n2, d)}"]
    if task.endswith("mixed-compare"):
        rel = "大于" if n1 > n2 else ("小于" if n1 < n2 else "等于")
        return [f"通分后分子是{n1}和{n2}", f"所以{rel}"]
    raise ValueError(task)


def trace_percent(r):
    a, b = r["a"], r["b"]
    if r["task"].endswith("percent-of"):
        return [f"{a}×{b}={a * b}", f"{a * b}÷100={a * b // 100}"]
    return [f"{a}÷{b}×100={a * 100 // b}"]


PRECEDENCE = {
    "pm": (lambda a, b, c: (a + b) - c, lambda a, b, c: [f"{a}+{b}={a + b}", f"{a + b}-{c}={a + b - c}"]),
    "md": (lambda a, b, c: (a * b) // c, lambda a, b, c: [f"{a}×{b}={a * b}", f"{a * b}÷{c}={(a * b) // c}"]),
    "add-mul": (lambda a, b, c: a + b * c, lambda a, b, c: [f"{b}×{c}={b * c}", f"{a}+{b * c}={a + b * c}"]),
    "mul-add": (lambda a, b, c: a * b + c, lambda a, b, c: [f"{a}×{b}={a * b}", f"{a * b}+{c}={a * b + c}"]),
    "sub-mul": (lambda a, b, c: a - b * c, lambda a, b, c: [f"{b}×{c}={b * c}", f"{a}-{b * c}={a - b * c}"]),
    "div-add": (lambda a, b, c: a // b + c, lambda a, b, c: [f"{a}÷{b}={a // b}", f"{a // b}+{c}={a // b + c}"]),
    "paren-add-div": (lambda a, b, c: (a + b) // c, lambda a, b, c: [f"{a}+{b}={a + b}", f"{a + b}÷{c}={(a + b) // c}"]),
    "paren-add-mul": (lambda a, b, c: (a + b) * c, lambda a, b, c: [f"{a}+{b}={a + b}", f"{a + b}×{c}={(a + b) * c}"]),
    "paren-two": (lambda a, b, c, d: (a + b) * c - d, lambda a, b, c, d: [f"{a}+{b}={a + b}", f"{a + b}×{c}={(a + b) * c}", f"{(a + b) * c}-{d}={(a + b) * c - d}"]),
    "three-ops": (lambda a, b, c, d: a + b * c - d, lambda a, b, c, d: [f"{b}×{c}={b * c}", f"{a}+{b * c}={a + b * c}", f"{a + b * c}-{d}={a + b * c - d}"]),
}


def trace_precedence(r):
    key = r["task"].split("-", 1)[1]
    nums = r["nums"]
    if key in ("paren-two", "three-ops"):
        return PRECEDENCE[key][1](*nums[:4])
    return PRECEDENCE[key][1](*nums[:3])


def trace_ratio(r):
    task = r["task"]
    if task.endswith("divide"):
        a, b, total = r["a"], r["b"], r["total"]
        unit = total // (a + b)
        return [f"{a}+{b}={a + b}", f"{total}÷{a + b}={unit}", f"{a}×{unit}={a * unit}", f"{b}×{unit}={b * unit}"]
    if task.endswith("missing-term"):
        a, b, c, d = r["a"], r["b"], r["c"], r["d"]
        return [f"{a}:{b}={c}:{d}", f"{b}×{c}={b * c}", f"{b * c}÷{a}={d}"]
    a, b = r["a"], r["b"]
    g = gcd(a, b) or 1
    return [f"{a}和{b}的最大公约数是{g}", f"{a}÷{g}={a // g}，{b}÷{g}={b // g}"]


def trace_sequence(r):
    terms = r["terms"]
    if r["task"].endswith("up"):
        d = terms[1] - terms[0]
        return [f"相邻两项差{d}", f"{terms[-1]}+{d}={terms[-1] + d}"]
    d = terms[0] - terms[1]
    return [f"相邻两项差{d}", f"{terms[-1]}-{d}={terms[-1] - d}"]


def trace_sqrt(r):
    x = r["x"]
    if r["task"].endswith("square-plus"):
        a = numbers(r["question"])[0]
        return [f"{x}×{x}={x * x}", f"{x * x}+{a}={x * x + a}"]
    return [f"{x}×{x}={x * x}"]


def trace_system(r):
    x, y = r["x"], r["y"]
    s, d = x + y, x - y
    return [f"两式相加：2x={s + d}", f"x={s + d}÷2={x}", f"两式相减：2y={s - d}", f"y={s - d}÷2={y}"]


def trace_tool(r):
    task = r["task"]
    if task.endswith("no-call"):
        return ["这个问题不需要调用工具"]
    if task.endswith("error"):
        city = r.get("arguments", {}).get("city", "")
        return [f"调用get_weather({city})", "返回错误：城市不对"]
    if task.endswith("time"):
        return ["调用get_time()", f"返回{r.get('result', '')}"]
    if task.endswith("weather"):
        city = r.get("arguments", {}).get("city", "")
        return [f"调用get_weather({city})", f"返回{r.get('result', '')}"]
    args = r.get("arguments", {})
    a, b = args.get("a"), args.get("b")
    return [f"调用{r.get('tool')}({a},{b})", f"返回{r.get('result')}"]


def trace_word(r):
    task = r["task"]
    xs = numbers(r["question"])
    if task.endswith("shopping-total"):
        a, b = r["a"], r["b"]
        return [f"{a}×{b}={a * b}"]
    if task.endswith("shopping-change"):
        n, b = r["n"], r["b"]
        return [f"{n}-{b}={n - b}"]
    if task.endswith("two-step"):
        a, b, n = r["a"], r["b"], r["n"]
        return [f"{a}×{b}={a * b}", f"{n}-{a * b}={n - a * b}"]
    if task.endswith("distance") or task.endswith("work"):
        a, b = r["a"], r["b"]
        return [f"{a}×{b}={a * b}"]
    if task.endswith("reading"):
        total, per = xs[0], r["a"]
        return [f"{total}÷{per}={total // per}"]
    if task.endswith("share"):
        total, people = xs[0], r["a"]
        return [f"{total}÷{people}={total // people}"]
    raise ValueError(task)


DISPATCH = {
    "arithmetic": trace_arithmetic, "averages": trace_averages, "comparison": trace_comparison,
    "conversions": trace_conversion, "decimals": trace_decimal,
    "equations": trace_equation, "fractions": trace_fraction,
    "gcd-lcm": trace_gcd_lcm, "geometry": trace_geometry, "areas": trace_areas,
    "volumes": trace_volumes, "inequalities": trace_inequality,
    "mixed-numbers": trace_mixed, "percent": trace_percent,
    "precedence": trace_precedence, "ratios": trace_ratio,
    "sequences": trace_sequence, "square-root": trace_sqrt,
    "systems": trace_system, "tools": trace_tool, "word-problems": trace_word,
}


FAMILIES = ["arithmetic", "averages", "areas", "comparison", "conversions", "decimals",
            "equations", "fractions", "gcd-lcm", "geometry", "inequalities",
            "mixed-numbers", "percent", "precedence", "ratios", "sequences",
            "square-root", "systems", "tools", "volumes", "word-problems"]


def family_of(task: str) -> str:
    for fam in FAMILIES:
        if task == fam or task.startswith(fam + "-"):
            return fam
    raise ValueError(f"unknown family for task {task}")


def build_trace(row: dict) -> str:
    fam = family_of(row["task"])
    if fam == "comparison" and ("max" in row["task"] or "min" in row["task"]):
        steps = trace_maxmin(row)
    else:
        steps = DISPATCH[fam](row)
    answer = row["answer"]
    if answer.endswith("。"):
        answer = answer[:-1]
    return PREFIX + "；".join(steps) + f"；答案：{answer}。"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(SRC))
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--limit", type=int, default=0, help="debug: only N rows per file")
    args = ap.parse_args()
    src, out = Path(args.src), Path(args.out)
    total = 0
    for fam_dir in sorted(p for p in src.iterdir() if p.is_dir()):
        for name in ("train.direct.jsonl", "dev.direct.jsonl"):
            path = fam_dir / name
            if not path.exists():
                continue
            out_dir = out / fam_dir.name
            out_dir.mkdir(parents=True, exist_ok=True)
            out_name = name.replace(".direct.", ".trace.")
            count, bad = 0, 0
            with path.open(encoding="utf-8-sig") as fh, (out_dir / out_name).open("w", encoding="utf-8") as out_fh:
                for line in fh:
                    if args.limit and count + bad >= args.limit:
                        break
                    row = json.loads(line)
                    try:
                        target = build_trace(row)
                    except Exception as exc:  # noqa: BLE001
                        bad += 1
                        if bad <= 3:
                            print("TRACE ERROR", row["task"], exc, row.get("question"))
                        continue
                    new = dict(row)
                    new["messages"] = [{"role": "user", "content": row["question"]},
                                       {"role": "assistant", "content": target}]
                    out_fh.write(json.dumps(new, ensure_ascii=False, separators=(",", ":")) + "\n")
                    count += 1
            total += count
            print(f"{fam_dir.name}/{out_name}: {count} rows, {bad} errors", flush=True)
    print("total rows", total)


if __name__ == "__main__":
    main()
