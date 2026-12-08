#!/usr/bin/env python3
"""L3 composition probes: combine memorized facts with learned rules.

These are evaluation probes, not training rows. Each probe is generated in a
canonical form and a paraphrased form; the verifier recomputes the result and
uses paraphrase_bank.canonicalize before parsing.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
import random

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paraphrase_bank import canonicalize, paraphrase

M = 100  # cm per metre
KG = 1000


def row(domain: str, user: str, assistant: str, variant: str, mode: str = "") -> dict:
    return {"id": f"{domain}-{hashlib.sha256((user + assistant).encode()).hexdigest()[:12]}",
            "domain": domain, "kind": "composition", "variant": variant,
            "paraphrase_mode": mode,
            "messages": [{"role": "user", "content": user},
                         {"role": "assistant", "content": assistant}]}


def unit_rows() -> list[dict]:
    return [
        row("units", "2米30厘米加80厘米等于多少厘米？",
            "2米30厘米=230厘米，230+80=310厘米；答案：310厘米。", "canonical"),
        row("units", "5米减1米20厘米等于多少厘米？",
            "5米=500厘米，1米20厘米=120厘米，500-120=380厘米；答案：380厘米。", "canonical"),
        row("units", "3千克500克和2千克800克谁重？",
            "3千克500克=3500克，2千克800克=2800克，3千克500克重。", "canonical"),
        row("units", "2米30厘米等于多少毫米？",
            "2米30厘米=230厘米，230×10=2300毫米；答案：2300毫米。", "canonical"),
        row("units", "1千米和900米谁长？",
            "1千米=1000米，1000米>900米，1千米长。", "canonical"),
        row("units", "4千米500米加500米等于多少千米？",
            "4千米500米=4500米，4500+500=5000米=5千米；答案：5千米。", "canonical"),
    ]


def price_rows() -> list[dict]:
    return [
        row("price", "苹果每个5元，买3个；香蕉每个4元，买2个。一共多少钱？",
            "苹果15元，香蕉8元，一共23元。", "canonical"),
        row("price", "苹果每个5元，买3个，带20元够不够？",
            "苹果总价15元，带20元够，还剩5元。", "canonical"),
        row("price", "苹果原价5元，涨价到6元，买3个；香蕉每个4元，买2个。一共多少钱？",
            "苹果涨价后18元，香蕉8元，一共26元。", "canonical"),
    ]


def distance_rows() -> list[dict]:
    return [
        row("distance", "小明先向东走3公里，再向西走1公里；小红向西走4公里。谁离家更远？",
            "小明离家2公里，小红离家4公里，小红更远。", "canonical"),
        row("distance", "小明向东走3公里，再向西走1公里，再向东走4公里；离家多远？",
            "小明现在在家的东边6公里；离家6公里。", "canonical"),
        row("distance", "小明东3西1；小红西4东1。谁离家更远？",
            "小明离家2公里，小红离家3公里，小红更远。", "canonical"),
        row("distance", "小明东3西1；小红西4东1；如果小红再向西2公里，谁离家更远？",
            "小明离家2公里，小红离家5公里，小红更远。", "canonical"),
    ]


def verify_units(user: str, assistant: str) -> None:
    user = canonicalize(user, "units")
    m = re.match(r"^(\d+)米(\d+)厘米加(\d+)厘米等于多少厘米？$", user)
    if m:
        a, b, c = map(int, m.groups())
        result = a * M + b + c
        expected = f"{a}米{b}厘米={a * M + b}厘米，{a * M + b}+{c}={result}厘米；答案：{result}厘米。"
    else:
        m = re.match(r"^(\d+)米减(\d+)米(\d+)厘米等于多少厘米？$", user)
        if m:
            a, c, d = map(int, m.groups())
            left, right = a * M, c * M + d
            result = left - right
            expected = f"{a}米={left}厘米，{c}米{d}厘米={right}厘米，{left}-{right}={result}厘米；答案：{result}厘米。"
        else:
            m = re.match(r"^(\d+)千克(\d+)克和(\d+)千克(\d+)克谁重？$", user)
            if m:
                a, b, c, d = map(int, m.groups())
                left, right = a * KG + b, c * KG + d
                if left == right:
                    expected = f"{a}千克{b}克={left}克，{c}千克{d}克={right}克，一样重。"
                elif left > right:
                    expected = f"{a}千克{b}克={left}克，{c}千克{d}克={right}克，{a}千克{b}克重。"
                else:
                    expected = f"{a}千克{b}克={left}克，{c}千克{d}克={right}克，{c}千克{d}克重。"
            else:
                m = re.match(r"^(\d+)米(\d+)厘米等于多少毫米？$", user)
                if m:
                    a, b = map(int, m.groups())
                    cm = a * M + b
                    result = cm * 10
                    expected = f"{a}米{b}厘米={cm}厘米，{cm}×10={result}毫米；答案：{result}毫米。"
                else:
                    m = re.match(r"^(\d+)千米和(\d+)米谁长？$", user)
                    if m:
                        a, b = map(int, m.groups())
                        left = a * 1000
                        if left > b:
                            expected = f"{a}千米={left}米，{left}米>{b}米，{a}千米长。"
                        elif left < b:
                            expected = f"{a}千米={left}米，{left}米<{b}米，{b}米长。"
                        else:
                            expected = f"{a}千米={left}米，一样长。"
                    else:
                        m = re.match(r"^(\d+)千米(\d+)米加(\d+)米等于多少千米？$", user)
                        if not m:
                            raise SystemExit(f"unsupported unit composition: {user}")
                        a, b, c = map(int, m.groups())
                        metres = a * 1000 + b
                        total = metres + c
                        if total % 1000:
                            raise SystemExit(f"non-integer km result: {user}")
                        km = total // 1000
                        expected = f"{a}千米{b}米={metres}米，{metres}+{c}={total}米={km}千米；答案：{km}千米。"
    if assistant != expected:
        raise SystemExit(f"unit composition mismatch:\n got {assistant}\nwant {expected}")


def verify_price(user: str, assistant: str) -> None:
    user = canonicalize(user, "price")
    m = re.match(r"^(.+?)每个(\d+)元，买(\d+)个；(.+?)每个(\d+)元，买(\d+)个。一共多少钱？$", user)
    if m:
        x, p, q, y, r, s = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4), int(m.group(5)), int(m.group(6))
        total = p * q + r * s
        expected = f"{x}{p * q}元，{y}{r * s}元，一共{total}元。"
    else:
        m = re.match(r"^(.+?)每个(\d+)元，买(\d+)个，带(\d+)元够不够？$", user)
        if m:
            x, p, q, money = m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4))
            total = p * q
            if money >= total:
                expected = f"{x}总价{total}元，带{money}元够，还剩{money - total}元。"
            else:
                expected = f"{x}总价{total}元，带{money}元不够，还差{total - money}元。"
        else:
            m = re.match(r"^(.+?)原价(\d+)元，涨价到(\d+)元，买(\d+)个；(.+?)每个(\d+)元，买(\d+)个。一共多少钱？$", user)
            if not m:
                raise SystemExit(f"unsupported price composition: {user}")
            x, old, new, q, y, r, s = m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4)), m.group(5), int(m.group(6)), int(m.group(7))
            total = new * q + r * s
            expected = f"{x}涨价后{new * q}元，{y}{r * s}元，一共{total}元。"
    if assistant != expected:
        raise SystemExit(f"price composition mismatch:\n got {assistant}\nwant {expected}")


def verify_distance(user: str, assistant: str) -> None:
    user = canonicalize(user, "distance")
    m = re.match(r"^(.+?)先向东走(\d+)公里，再向西走(\d+)公里；(.+?)向西走(\d+)公里。谁离家更远？$", user)
    if m:
        x, a, b, y, c = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4), int(m.group(5))
        p1, p2 = a - b, c
        winner = x if p1 > p2 else y
        expected = f"{x}离家{p1}公里，{y}离家{p2}公里，{winner}更远。"
    else:
        m = re.match(r"^(.+?)向东走(\d+)公里，再向西走(\d+)公里，再向东走(\d+)公里；离家多远？$", user)
        if m:
            x, a, b, c = m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4))
            pos = a - b + c
            side = "东边" if pos > 0 else ("西边" if pos < 0 else "")
            where = f"家的{side}{abs(pos)}公里" if pos else "家"
            expected = f"{x}现在在{where}；离家{abs(pos)}公里。"
        else:
            m = re.match(r"^(.+?)东(\d+)西(\d+)；(.+?)西(\d+)东(\d+)。谁离家更远？$", user)
            if m:
                x, a, b, y, c, d = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4), int(m.group(5)), int(m.group(6))
                p1, p2 = a - b, -c + d
                winner = x if abs(p1) > abs(p2) else y
                expected = f"{x}离家{abs(p1)}公里，{y}离家{abs(p2)}公里，{winner}更远。"
            else:
                m = re.match(r"^(.+?)东(\d+)西(\d+)；(.+?)西(\d+)东(\d+)；如果(.+?)再向西(\d+)公里，谁离家更远？$", user)
                if not m:
                    raise SystemExit(f"unsupported distance composition: {user}")
                x, a, b, y, w, e, who, z = (m.group(1), int(m.group(2)), int(m.group(3)),
                                            m.group(4), int(m.group(5)), int(m.group(6)),
                                            m.group(7), int(m.group(8)))
                p1, p2 = a - b, -w + e - z
                winner = x if abs(p1) > abs(p2) else y
                expected = f"{x}离家{abs(p1)}公里，{y}离家{abs(p2)}公里，{winner}更远。"
    if assistant != expected:
        raise SystemExit(f"distance composition mismatch:\n got {assistant}\nwant {expected}")


def verify(row: dict) -> None:
    user = row["messages"][0]["content"]
    assistant = row["messages"][1]["content"]
    if row["domain"] == "units":
        verify_units(user, assistant)
    elif row["domain"] == "price":
        verify_price(user, assistant)
    elif row["domain"] == "distance":
        verify_distance(user, assistant)
    else:
        raise SystemExit(f"unknown domain: {row['domain']}")


def main() -> None:
    out = Path("data/composition-probes-v1")
    if out.exists():
        raise SystemExit(f"exists: {out}")
    rng = random.Random(20261224)
    rows = unit_rows() + price_rows() + distance_rows()
    for r in rows:
        verify(r)
    paraphrased = []
    for i, r in enumerate(rows):
        mode = "holdout" if i % 3 == 0 else "train"
        user, _ = paraphrase(r["messages"][0]["content"], r["domain"], rng, mode=mode)
        if user == r["messages"][0]["content"]:
            continue
        copy = json.loads(json.dumps(r))
        copy["messages"][0]["content"] = user
        copy["variant"] = "paraphrased"
        copy["paraphrase_mode"] = mode
        verify(copy)
        paraphrased.append(copy)
    all_rows = rows + paraphrased
    out.mkdir(parents=True)
    manifest = {"schema": "composition-probes-v1", "status": "evaluation-only",
                "rows": len(all_rows), "canonical": len(rows), "paraphrased": len(paraphrased),
                "domains": dict(sorted(Counter(r["domain"] for r in all_rows).items())),
                "files": {}}
    for domain in ("units", "price", "distance"):
        subset = [r for r in all_rows if r["domain"] == domain]
        digest = hashlib.sha256()
        with (out / f"{domain}.jsonl").open("wb") as fh:
            for r in subset:
                raw = (json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
                fh.write(raw)
                digest.update(raw)
        manifest["files"][f"{domain}.jsonl"] = digest.hexdigest()
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
