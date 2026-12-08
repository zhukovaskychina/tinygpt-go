#!/usr/bin/env python3
"""Run the multi-step planning probe.

Loop: model emits ``调用：{...}`` -> deterministic tool return -> model sees it
and emits the next call/answer, up to the row's max_steps. Success is
programmatic (final answer and/or required side effects), so this measures
planning behavior rather than text similarity.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import torch
import torch_gpt as tg  # noqa: E402

PREFIX = "角色：我叫{name}，在{city}上小学{grade}。我爸爸叫{father}。\n"


def norm(text: str) -> str:
    text = text.strip()
    if text.startswith("答案："):
        text = text[len("答案："):]
    return text.strip().rstrip("。").strip()


def parse_call(text: str):
    body = text.strip()
    if body.startswith("调用："):
        body = body[len("调用："):]
    start = body.find("{")
    if start < 0:
        return None
    try:
        obj, _ = json.JSONDecoder().raw_decode(body[start:])
    except json.JSONDecodeError:
        return None
    return obj if isinstance(obj, dict) else None


def execute(row: dict, call: dict, state: dict):
    family = row["metadata"]["family"]
    params = row["metadata"]["params"]
    name = call.get("name")
    args = call.get("arguments") or {}
    if family == "add_chain":
        if name != "calc_sum":
            return {"error": "unknown tool"}, False
        try:
            a, b = int(args["a"]), int(args["b"])
        except (KeyError, TypeError, ValueError):
            return {"error": "invalid args"}, False
        state["calls"] += 1
        return {"value": a + b}, True
    if family == "file_chain":
        if name == "fetch_file":
            if args.get("path") != params["src"]:
                return {"error": "文件不存在"}, False
            state["read"] = True
            return {"content": params["content"]}, True
        if name == "store_file":
            ok = args.get("path") == params["dst"] and args.get("text") == params["content"]
            state["written"] = ok
            return {"ok": ok}, ok
        return {"error": "unknown tool"}, False
    if family == "branch":
        if name == "order_lookup":
            if args.get("number") != params["number"]:
                return {"error": "订单不存在"}, False
            state["status"] = params["status"]
            return {"status": params["status"]}, True
        if name == "notify_user":
            if args.get("phone") != params["phone"]:
                return {"error": "号码不对"}, False
            state["notified"] = True
            state["notified_text"] = str(args.get("text", ""))
            return {"ok": True}, True
        return {"error": "unknown tool"}, False
    return {"error": "unknown family"}, False


def success(row: dict, final: str, state: dict) -> bool:
    family = row["metadata"]["family"]
    if family == "add_chain":
        return norm(final) == row["metadata"]["expected"]
    if family == "file_chain":
        return (state.get("read") is True and state.get("written") is True
                and "已完成" in final)
    if family == "branch":
        if state.get("status") != row["metadata"]["expected"]:
            return False  # the lookup itself must succeed before any branch counts
        if row["metadata"]["expected"] == "已发货":
            return state.get("notified") is True and "已发货" in state.get("notified_text", "")
        return state.get("notified") is not True and "已跳过" in final
    return False


def build_prompt(enc, prefix: str, history: list[tuple[str, str]]) -> list[int]:
    text = prefix
    for role, content in history:
        text += ("问：" if role == "user" else "答：") + content + "\n"
    text += "答："
    return [tg.BOS] + enc.encode(text)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--persona", required=True)
    ap.add_argument("--probe", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tokens", type=int, default=120)
    ap.add_argument("--device", default="cuda")
    args = ap.parse_args()

    persona = json.loads(Path(args.persona).read_text(encoding="utf-8"))
    prefix = PREFIX.format(**persona)
    cfg, vocab, flat = tg.read_checkpoint(args.model)
    model = tg.GPT(cfg).to(args.device)
    model.load_flat(flat)
    model.eval()
    enc = tg.Encoder(vocab)
    nl = enc.ids.get("\n", -1)
    rows = [json.loads(line) for line in Path(args.probe).read_text(encoding="utf-8").splitlines() if line.strip()]

    per = {}
    details = []
    for row in rows:
        family = row["metadata"]["family"]
        sl = per.setdefault(family, {"rows": 0, "success": 0, "steps": 0, "invalid": 0})
        sl["rows"] += 1
        history = [("user", row["messages"][0]["content"])]
        state = {"calls": 0}
        final, steps, invalid = "", 0, 0
        for _ in range(int(row["metadata"]["max_steps"]) + 1):
            prompt = build_prompt(enc, prefix, history)
            with torch.inference_mode():
                out = tg.generate(model, enc, prompt, args.tokens, {nl}, args.device)
            text = enc.decode(out[len(prompt):]).strip()
            call = parse_call(text)
            if call is None:
                final = text
                break
            steps += 1
            result, ok = execute(row, call, state)
            if not ok:
                invalid += 1
            history.append(("assistant", text))
            history.append(("user", "工具返回：" + json.dumps(result, ensure_ascii=False,
                                                           separators=(",", ":"))))
        ok = success(row, final, state)
        sl["success"] += int(ok)
        sl["steps"] += steps
        sl["invalid"] += invalid
        if len(details) < 30:
            details.append({"id": row["id"], "family": family, "ok": ok,
                            "final": final[:40], "steps": steps, "invalid": invalid})
    for sl in per.values():
        sl["success_rate"] = round(sl["success"] / sl["rows"], 3) if sl["rows"] else 0
        sl["mean_steps"] = round(sl["steps"] / sl["rows"], 2) if sl["rows"] else 0
    report = {"summary": per, "examples": details}
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
