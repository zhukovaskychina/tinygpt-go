#!/usr/bin/env python3
"""Fixed-phrase synonym banks for price, distance and elementary units.

Forward rules replace a canonical phrase with a variant; inverse rules restore
the canonical phrase before the offline verifier parses it. Fixed phrases avoid
capture-group ambiguities. Unit synonyms are separate because 公里 is a normal
unit in the distance task.
"""
from __future__ import annotations

import random

Rule = tuple[str, str, bool]  # canonical, variant, holdout

PRICE: list[Rule] = [
    ("每个", "一个", False),
    ("每个", "每件", True),
    ("买了", "购入", False),
    ("买了", "拿了", True),
    ("涨价到", "涨到", False),
    ("涨价到", "价格变成", True),
    ("如果再多买", "要是再买", False),
    ("不对，是", "更正，", True),
    ("每个多少钱", "多少钱一个", True),
    ("它多少钱", "这个多少钱", False),
    ("它多少钱", "那个多少钱", True),
    ("哪种总价更高", "哪个总价更高", False),
    ("它的单价是多少", "这个东西的单价是多少", True),
    ("今天天气很好。", "今天天气不错。", False),
]

DISTANCE: list[Rule] = [
    ("向东走", "往东走", False),
    ("向东走", "朝东走", True),
    ("向西走", "往西走", False),
    ("向西走", "朝西走", True),
    ("离家多远", "离家的距离是多少", False),
    ("离家多远", "距家多远", True),
    ("谁离家更远", "谁离家的距离更大", False),
    ("她离家多远", "她距家多远", True),
    ("从家出发", "从家里出发", False),
    ("从家出发", "出门", True),
    ("走了很久", "走了很长时间", False),
]

UNITS: list[Rule] = [
    ("等于多少", "是多少", False),
    ("等于多少", "合多少", True),
    ("千米", "公里", False),
    ("千克", "公斤", False),
    ("厘米", "公分", True),
    ("元", "块", True),
    ("平方米", "平米", False),
]

BANKS = {"price": PRICE, "distance": DISTANCE, "units": UNITS}


def paraphrase(text: str, domain: str, rng: random.Random, mode: str = "train",
               max_rules: int = 2) -> tuple[str, bool]:
    """Apply only train variants, or only held-out variants, for one scene."""
    if mode == "holdout":
        applicable = [rule for rule in BANKS[domain] if rule[2] and rule[0] in text]
    else:
        applicable = [rule for rule in BANKS[domain] if not rule[2] and rule[0] in text]
    if not applicable:
        return text, False
    rng.shuffle(applicable)
    used_holdout = False
    for canonical, variant, holdout in applicable[:max_rules]:
        text = text.replace(canonical, variant)
        used_holdout = used_holdout or holdout
    return text, mode == "holdout" and used_holdout


def canonicalize(text: str, domain: str) -> str:
    # Longer variants first so a specific phrase wins over a generic one.
    for canonical, variant, _ in sorted(BANKS[domain], key=lambda r: -len(r[1])):
        text = text.replace(variant, canonical)
    return text
