#!/usr/bin/env python3
"""Probe held-out JSON extraction and function calling (not in training)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

JSON_CASES = [
    ("快递单号SF123456到哪了？",
     '{"content":[{"type":"text","text":"已到达杭州分拣中心"}],"isError":false}',
     "已到达杭州分拣中心。"),
    ("这个包裹的重量是多少？",
     '{"weight":2.5,"unit":"kg","note":"易碎"}',
     "2.5kg。"),
    ("这本书的作者是谁？",
     '{"result":{"data":{"author":"刘洋","title":"数学故事"}}}',
     "刘洋。"),
    ("订单里有哪些商品？",
     '{"items":[{"sku":"A1","qty":12},{"sku":"B2","qty":7}]}',
     "有A1、B2。"),
    ("会员卡余额是多少？",
     '{"content":[{"type":"text","text":"{\\"balance\\":128,\\"level\\":\\"金卡\\"}"}]}',
     "128元。"),
    ("这个账号的状态是什么？",
     '{"result":{"state":"已冻结","since":"2026-11-02"}}',
     "已冻结。"),
    ("航班几点起飞？",
     '{"flight":"CA1234","depart":"18:40","gate":"B7"}',
     "18:40。"),
    ("这台机器现在能用吗？",
     '{"available":false,"reason":"维护中"}',
     "不可用。"),
    ("接口返回了什么消息？",
     '{"message":"操作已完成","code":0}',
     "操作已完成。"),
    ("用户几岁了？",
     '{"user":{"name":"李娜","age":9}}',
     "9岁。"),
    ("现在多少度？",
     '{"temperature":-3,"unit":"celsius"}',
     "-3度。"),
    ("仓库里有哪些书？",
     '{"data":{"list":[{"title":"数学"},{"title":"语文"}]}}',
     "有数学、语文。"),
    ("订单发货了吗？",
     '{"content":[{"type":"text","text":"库存不足"}],"isError":true}',
     "库存不足。"),
    ("会员积分是多少？",
     '{"points":320,"tier":"银卡"}',
     "320。"),
]

FC_CASES = [
    ('可用函数：[{"name":"fetch_weather","description":"查询城市天气","parameters":{"place":"string"}},'
     '{"name":"send_note","description":"发送短信","parameters":{"phone":"string","text":"string"}}]；'
     '查一下南京的天气。',
     {"name": "fetch_weather", "arguments": {"place": "南京"}}),
    ('函数列表：[{"name":"lookup_price","description":"查询书籍价格","parameters":{"book":"string"}},'
     '{"name":"play_music","description":"播放音乐","parameters":{"song":"string"}}]；'
     '问题：《科学入门》多少钱？',
     {"name": "lookup_price", "arguments": {"book": "科学入门"}}),
    ('可用函数：[{"name":"create_reminder","description":"设置提醒","parameters":{"when":"string","content":"string"}},'
     '{"name":"get_rate","description":"查询汇率","parameters":{"unit":"string"}}]；'
     '设一个7点的提醒，内容喝水。',
     {"name": "create_reminder", "arguments": {"when": "7点", "content": "喝水"}}),
    ('可用函数：[{"name":"train_ticket","description":"查询火车票","parameters":{"source":"string","target":"string"}},'
     '{"name":"translate_text","description":"翻译文本","parameters":{"text":"string","lang":"string"}}]；'
     '查一下武汉到西安的火车。',
     {"name": "train_ticket", "arguments": {"source": "武汉", "target": "西安"}}),
    ('可用函数：[{"name":"parcel_track","description":"查询快递","parameters":{"code":"string"}},'
     '{"name":"book_hotel","description":"预订酒店","parameters":{"city":"string","day":"string"}}]；'
     '快递SF778899到哪了？',
     {"name": "parcel_track", "arguments": {"code": "SF778899"}}),
    ('可用函数：[{"name":"search_web","description":"搜索内容","parameters":{"query":"string"}},'
     '{"name":"sum_numbers","description":"加法计算","parameters":{"x":"number","y":"number"}}]；'
     '算一下321加654。',
     {"name": "sum_numbers", "arguments": {"x": 321, "y": 654}}),
    ('可用函数：[{"name":"hotel_book","description":"预订酒店","parameters":{"place":"string","date":"string"}},'
     '{"name":"sms_send","description":"发送短信","parameters":{"to":"string","body":"string"}}]；'
     '帮我订成都2026-10-01的酒店。',
     {"name": "hotel_book", "arguments": {"place": "成都", "date": "2026-10-01"}}),
    ('可用函数：[{"name":"sms_send","description":"发送短信","parameters":{"to":"string","body":"string"}},'
     '{"name":"order_lookup","description":"查询订单状态","parameters":{"no":"string"}}]；'
     '给13800001111发短信说注意安全。',
     {"name": "sms_send", "arguments": {"to": "13800001111", "body": "注意安全"}}),
    ('函数列表：[{"name":"order_lookup","description":"查询订单状态","parameters":{"order_no":"string"}},'
     '{"name":"rate_get","description":"查询汇率","parameters":{"money":"string"}}]；'
     '订单A7788到哪了？',
     {"name": "order_lookup", "arguments": {"order_no": "A7788"}}),
    ('可用函数：[{"name":"rate_get","description":"查询汇率","parameters":{"money":"string"}},'
     '{"name":"music_play","description":"播放音乐","parameters":{"name":"string"}}]；'
     '查一下欧元的汇率。',
     {"name": "rate_get", "arguments": {"money": "欧元"}}),
    ('可用函数：[{"name":"music_play","description":"播放音乐","parameters":{"name":"string"}},'
     '{"name":"calc_add","description":"加法计算","parameters":{"left":"number","right":"number"}}]；'
     '我想听茉莉花。',
     {"name": "music_play", "arguments": {"name": "茉莉花"}}),
    ('可用函数：[{"name":"translate_text","description":"翻译文本","parameters":{"sentence":"string","lang":"string"}},'
     '{"name":"calc_add","description":"加法计算","parameters":{"left":"number","right":"number"}}]；'
     '算一下88加12。',
     {"name": "calc_add", "arguments": {"left": 88, "right": 12}}),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--persona", required=True)
    ap.add_argument("--tools", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--tokens", type=int, default=160)
    args = ap.parse_args()

    sys.path.insert(0, str(Path(args.tools).resolve()))
    import torch_gpt as tg

    cfg, vocab, flat = tg.read_checkpoint(args.model)
    enc = tg.Encoder(vocab)
    model = tg.GPT(cfg).cuda()
    model.load_flat(flat)
    model.eval()
    p = json.loads(Path(args.persona).read_text(encoding="utf-8"))
    prefix = (f"角色：我叫{p['name']}，在{p['city']}上小学{p['grade']}。"
              f"我爸爸叫{p['father']}。\n")
    nl = enc.encode("\n")[0]

    def ask(q):
        prompt = [tg.BOS] + enc.encode(prefix) + enc.encode("问：" + q + "\n") + enc.encode("答：")
        o = tg.generate(model, enc, prompt, args.tokens, {nl}, "cuda")
        return enc.decode(o[len(prompt):]).strip()

    json_ok = 0
    json_rows = []
    for q, ret, gold in JSON_CASES:
        hist = prefix + "问：" + q + "\n" + "答：" + '调用：{"name":"query","arguments":{}}' + "\n" + "问：结果：" + ret + "\n" + "答："
        prompt = [tg.BOS] + enc.encode(hist)
        o = tg.generate(model, enc, prompt, args.tokens, {nl}, "cuda")
        pred = enc.decode(o[len(prompt):]).strip()
        ok = pred == gold
        json_ok += int(ok)
        json_rows.append({"q": q, "ret": ret, "gold": gold, "pred": pred, "ok": ok})

    fc_ok = 0
    fc_rows = []
    for q, gold in FC_CASES:
        pred = ask(q)
        if pred.startswith("调用："):
            try:
                got = json.loads(pred[3:])
            except json.JSONDecodeError:
                got = None
        else:
            got = None
        ok = got == gold
        fc_ok += int(ok)
        fc_rows.append({"q": q, "gold": gold, "pred": pred[:160], "ok": ok})

    summary = {"json_exact": json_ok, "json_rows": len(JSON_CASES),
               "fc_exact": fc_ok, "fc_rows": len(FC_CASES),
               "json": json_rows, "fc": fc_rows}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    if args.out:
        Path(args.out).write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n",
                                  encoding="utf-8")


if __name__ == "__main__":
    main()
