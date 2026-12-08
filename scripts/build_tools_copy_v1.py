#!/usr/bin/env python3
"""Build a tools entity-copy course.

The p0 tools corpus only ever uses 16 cities and 6 clock phrases, so the model
retrieves a memorized entity instead of copying the one in the question/tool
result. This corpus draws carriers from large pools disjoint from the tools
generalization set, forcing copy behavior.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

SCHEMA = "tinygpt-course-row-v1"

# Tools generalization set entities (2026-12-07) — never appear in training.
EVAL_CITIES = {"厦门", "大连", "昆明", "森林", "沙漠", "海边", "长沙", "青岛"}
EVAL_TIMES = {"傍晚6点", "凌晨2点", "夜里3点", "深夜11点", "黎明5点"}

CITIES = [
    "北京", "上海", "广州", "深圳", "杭州", "南京", "苏州", "无锡", "常州", "徐州",
    "宁波", "温州", "绍兴", "嘉兴", "金华", "台州", "湖州", "衢州", "丽水", "舟山",
    "合肥", "芜湖", "蚌埠", "安庆", "黄山", "滁州", "阜阳", "宿州", "六安", "马鞍山",
    "福州", "泉州", "漳州", "莆田", "三明", "南平", "龙岩", "宁德", "南昌", "赣州",
    "九江", "上饶", "宜春", "吉安", "抚州", "景德镇", "萍乡", "新余", "鹰潭", "济南",
    "烟台", "潍坊", "淄博", "临沂", "济宁", "泰安", "威海", "日照", "滨州", "德州",
    "聊城", "菏泽", "枣庄", "东营", "郑州", "洛阳", "开封", "新乡", "焦作", "安阳",
    "南阳", "许昌", "平顶山", "信阳", "商丘", "周口", "驻马店", "三门峡", "武汉",
    "宜昌", "襄阳", "荆州", "黄石", "十堰", "孝感", "荆门", "黄冈", "咸宁", "随州",
    "长沙", "株洲", "湘潭", "衡阳", "岳阳", "常德", "益阳", "郴州", "永州", "怀化",
    "娄底", "邵阳", "张家界", "成都", "绵阳", "德阳", "宜宾", "泸州", "南充", "乐山",
    "自贡", "攀枝花", "广元", "遂宁", "内江", "眉山", "雅安", "广安", "达州", "巴中",
    "资阳", "贵阳", "遵义", "六盘水", "安顺", "毕节", "铜仁", "凯里", "都匀", "昆明",
    "曲靖", "玉溪", "大理", "丽江", "保山", "昭通", "普洱", "临沧", "西安", "咸阳",
    "宝鸡", "渭南", "延安", "榆林", "汉中", "安康", "商洛", "铜川", "兰州", "天水",
    "白银", "酒泉", "张掖", "武威", "平凉", "庆阳", "定西", "陇南", "西宁", "银川",
    "乌鲁木齐", "呼和浩特", "包头", "鄂尔多斯", "赤峰", "通辽", "哈尔滨", "齐齐哈尔",
    "牡丹江", "佳木斯", "大庆", "吉林", "四平", "通化", "白山", "松原", "白城", "长春",
    "沈阳", "大连", "鞍山", "抚顺", "本溪", "丹东", "锦州", "营口", "阜新", "辽阳",
    "盘锦", "铁岭", "朝阳", "葫芦岛", "石家庄", "唐山", "秦皇岛", "邯郸", "邢台",
    "保定", "张家口", "承德", "沧州", "廊坊", "衡水", "太原", "大同", "阳泉", "长治",
    "晋城", "朔州", "晋中", "运城", "忻州", "临汾", "吕梁", "南宁", "柳州", "桂林",
    "梧州", "北海", "防城港", "钦州", "贵港", "玉林", "百色", "贺州", "河池", "来宾",
    "海口", "三亚", "儋州", "琼海", "文昌", "万宁", "东方", "五指山",
]
PLACES = [
    "草原", "山谷", "河畔", "岛屿", "雪原", "高原", "湖畔", "丛林", "田野", "山坡",
    "峡谷", "沼泽", "冰川", "火山", "盆地", "丘陵", "河口", "礁石", "沙洲", "林场",
]
WEATHER = [
    "晴", "多云", "阴", "小雨", "中雨", "大雨", "暴雨", "雷阵雨", "阵雨", "小雪",
    "中雪", "大雪", "雨夹雪", "雾", "霾", "大风", "冷", "热", "凉", "闷热",
    "干燥", "潮湿", "冰雹", "霜冻", "微风", "炎热", "寒冷", "阴天", "晴天",
]


TIME_RANGES = {
    "凌晨": range(0, 6), "黎明": range(5, 7), "早上": range(6, 9),
    "上午": range(8, 12), "中午": range(11, 13), "下午": range(12, 18),
    "傍晚": range(17, 19), "晚上": range(18, 23), "夜里": range(1, 5),
    "深夜": range(22, 24), "午夜": range(0, 1),
}


def time_pool() -> list[str]:
    out = [f"{prefix}{h}点" for prefix, hours in TIME_RANGES.items() for h in hours]
    return [t for t in dict.fromkeys(out) if t not in EVAL_TIMES]


WEATHER_QS = ["{c}今天天气怎么样？", "{c}的天气如何？", "帮我查一下{c}的天气。",
              "{c}现在天气怎么样？", "查一下{c}的天气。", "{c}今天什么天气？"]
WEATHER_AS = ["{c}今天是{r}。", "{c}天气是{r}。", "{c}今天是{r}天气。", "今天{c}是{r}。"]
ERROR_AS = ["我查不到{c}的天气。", "{c}的天气查不到。"]
TIME_QS = ["现在几点了？", "现在是什么时间？", "几点了？"]
TIME_AS = ["现在是{t}。", "{t}了。"]

NO_CALL_OBJECTS = ["书包", "铅笔", "尺子", "橡皮", "水杯", "帽子", "外套", "鞋子"]
COLORS = ["红色", "蓝色", "绿色", "黄色", "白色", "黑色", "粉色", "紫色"]
FRUITS = ["苹果", "香蕉", "西瓜", "葡萄", "橘子", "草莓", "桃子", "梨"]
ANIMALS = ["小猫", "小狗", "兔子", "小鸟", "金鱼", "小马", "熊猫", "松鼠"]
ACTIVITIES = ["唱歌", "画画", "跳绳", "跑步", "写字", "下棋"]


def no_call_pairs() -> list[tuple[str, str]]:
    pairs = []
    for obj in NO_CALL_OBJECTS:
        for color in COLORS:
            pairs.append((f"你的{obj}是什么颜色的？", f"我的{obj}是{color}。"))
    for fruit in FRUITS:
        pairs.append((f"你喜欢吃什么水果？", f"我喜欢吃{fruit}。"))
    for animal in ANIMALS:
        pairs.append((f"你喜欢什么小动物？", f"我喜欢{animal}。"))
    for act in ACTIVITIES:
        pairs.append((f"你会{act}吗？", f"会一点，我{act}得不太好。"))
    pairs += [("你今天开心吗？", "我很开心，谢谢你问我。"),
              ("你会写作文吗？", "会，我会写短作文。"),
              ("你叫什么名字？", "我叫小星。"),
              ("你几岁了？", "我九岁了。"),
              ("今天过得怎么样？", "今天过得很好。")]
    return pairs


def row(category, q, turns, idx, generator_sha, family):
    messages = [{"role": "user", "content": q}]
    spans = []
    for role, content in turns:
        messages.append({"role": role, "content": content})
        if role == "assistant":
            start = 3 if content.startswith("调用：") else 0
            spans.append({"message_index": len(messages) - 1, "start": start, "end": len(content)})
    return {
        "schema": SCHEMA,
        "id": f"{category}-{idx:06d}",
        "capability": "tools",
        "category": category,
        "subject": "tools",
        "format": "multi-turn",
        "messages": messages,
        "answer_spans": spans,
        "split": "train",
        "source_origin_class": "new",
        "quality_status": "programmatic-verified-tools-copy-v1",
        "training_ready": True,
        "deployment": False,
        "metadata": {"family": family},
        "provenance": {"generator": "scripts/build_tools_copy_v1.py",
                       "generator_sha256": generator_sha, "split": "train"},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--weather", type=int, default=30000)
    ap.add_argument("--weather-error", type=int, default=200)
    ap.add_argument("--time", type=int, default=200)
    ap.add_argument("--no-call", type=int, default=90)
    ap.add_argument("--add", type=int, default=8000)
    ap.add_argument("--mul", type=int, default=8000)
    ap.add_argument("--vocab", type=Path, default=None,
                    help="character table; carriers with any OOV char are dropped")
    ap.add_argument("--seed", type=int, default=20261210)
    args = ap.parse_args()

    if any(args.out.glob("*.jsonl")):
        raise FileExistsError(f"refusing to overwrite {args.out}")
    args.out.mkdir(parents=True, exist_ok=True)

    rng = random.Random(args.seed)
    sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    rows = []
    seen = set()

    def emit(category, q, turns, family):
        key = (q, tuple(turns))
        if key in seen:
            return False
        seen.add(key)
        rows.append(row(category, q, turns, len(rows), sha, family))
        return True

    vocab = set(args.vocab.read_text(encoding="utf-8")) if args.vocab else None

    def in_vocab(s: str) -> bool:
        return vocab is None or set(s) <= vocab

    cities = [c for c in CITIES if c not in EVAL_CITIES and in_vocab(c)]
    places = [p for p in PLACES if p not in EVAL_CITIES and in_vocab(p)]
    weather = [w for w in WEATHER if in_vocab(w)]
    times = [t for t in time_pool() if in_vocab(t)]
    # weather ok
    n = 0
    tries = 0
    while n < args.weather:
        tries += 1
        if tries > 2_000_000:
            raise SystemExit(f"weather pool exhausted at {n}/{args.weather}")
        c = rng.choice(cities)
        r = rng.choice(weather)
        q = rng.choice(WEATHER_QS).format(c=c)
        a = rng.choice(WEATHER_AS).format(c=c, r=r)
        turns = [("assistant", f'调用：{{"name":"get_weather","arguments":{{"city":"{c}"}}}}'),
                 ("user", f"结果：{r}"), ("assistant", a)]
        if emit("p0-tools-copy-weather", q, turns, "weather"):
            n += 1
    # weather error
    n = 0
    tries = 0
    while n < args.weather_error:
        tries += 1
        if tries > 200_000:
            raise SystemExit(f"error pool exhausted at {n}/{args.weather_error}")
        c = rng.choice(places)
        q = rng.choice(WEATHER_QS).format(c=c)
        a = rng.choice(ERROR_AS).format(c=c)
        turns = [("assistant", f'调用：{{"name":"get_weather","arguments":{{"city":"{c}"}}}}'),
                 ("user", "结果：错误：城市不对"), ("assistant", a)]
        if emit("p0-tools-copy-error", q, turns, "weather-error"):
            n += 1
    # time
    n = 0
    tries = 0
    while n < args.time:
        tries += 1
        if tries > 200_000:
            raise SystemExit(f"time pool exhausted at {n}/{args.time}")
        t = rng.choice(times)
        q = rng.choice(TIME_QS)
        a = rng.choice(TIME_AS).format(t=t)
        turns = [("assistant", '调用：{"name":"get_time","arguments":{}}'),
                 ("user", f"结果：{t}"), ("assistant", a)]
        if emit("p0-tools-copy-time", q, turns, "time"):
            n += 1
    # add / multiply with fresh operands (p0 tools rows stay at their own budget)
    n = 0
    tries = 0
    while n < args.add:
        tries += 1
        if tries > 2_000_000:
            raise SystemExit(f"add pool exhausted at {n}/{args.add}")
        a, b = rng.randint(1000, 9999), rng.randint(1000, 9999)
        q = f"帮我算一下{a}加{b}。"
        turns = [("assistant", f'调用：{{"name":"add","arguments":{{"a":{a},"b":{b}}}}}'),
                 ("user", f"结果：{a + b}"), ("assistant", f"{a}加{b}等于{a + b}。")]
        if emit("p0-tools-copy-add", q, turns, "add"):
            n += 1
    n = 0
    tries = 0
    while n < args.mul:
        tries += 1
        if tries > 2_000_000:
            raise SystemExit(f"mul pool exhausted at {n}/{args.mul}")
        a, b = rng.randint(100, 999), rng.randint(10, 99)
        q = f"请计算{a}乘{b}。"
        turns = [("assistant", f'调用：{{"name":"multiply","arguments":{{"a":{a},"b":{b}}}}}'),
                 ("user", f"结果：{a * b}"), ("assistant", f"{a}乘{b}等于{a * b}。")]
        if emit("p0-tools-copy-mul", q, turns, "mul"):
            n += 1
    # no call
    pairs = no_call_pairs()
    rng.shuffle(pairs)
    for q, a in pairs[:args.no_call]:
        emit("p0-tools-copy-no-call", q, [("assistant", a)], "no-call")

    path = args.out / "tools.train.jsonl"
    with open(path, "x", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    manifest = {"schema": "tools-copy-v1", "seed": args.seed, "rows": len(rows),
                "files": {"tools.train.jsonl": {
                    "rows": len(rows),
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}},
                "generator_sha256": sha, "deployment": False, "training_ready": True}
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"rows": len(rows), **manifest["files"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
