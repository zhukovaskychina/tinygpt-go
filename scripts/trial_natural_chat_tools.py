#!/usr/bin/env python3
"""Acceptance CLI: natural chat/essay and real host-executed simple tools."""
from __future__ import annotations

import argparse
from datetime import datetime
import json
import re
import sys
from pathlib import Path

TAG = re.compile(r"【[^】]+】")
CALL_PREFIX = "调用："
SCORING_VERSION = "strict-tool-loop-v2"


def unique_object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate key: {key}")
        out[key] = value
    return out


def parse_tool_call(text: str):
    text = text.strip()
    if not text.startswith(CALL_PREFIX):
        return None, "no_tool_call"
    payload = text[len(CALL_PREFIX):].strip()
    try:
        call = json.loads(payload, object_pairs_hook=unique_object)
    except ValueError as exc:
        return None, f"invalid_json:{exc}"
    if (not isinstance(call, dict) or set(call) != {"name", "arguments"}
            or not isinstance(call.get("name"), str)):
        return None, "invalid_call"
    if not isinstance(call.get("arguments"), dict):
        return None, "invalid_arguments"
    return call, None


def validate_arguments(name: str, args: dict) -> None:
    if name == "get_time":
        if args:
            raise ValueError("get_time takes no arguments")
    elif name in ("add", "multiply"):
        if set(args) != {"a", "b"} or any(type(args[k]) is not int for k in args):
            raise ValueError("add/multiply require exactly integer a and b")
    else:
        raise ValueError(f"unsupported tool: {name}")


def execute_tool(call: dict) -> str:
    name, args = call["name"], call["arguments"]
    validate_arguments(name, args)
    if name == "get_time":
        return datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    if name in ("add", "multiply"):
        a, b = args.get("a"), args.get("b")
        return str(a + b if name == "add" else a * b)
    raise ValueError(f"unsupported tool: {name}")


def final_matches_result(name: str, arguments: dict, result: str, final: str) -> bool:
    """Conservative whole-answer contract, not numeric substring matching.

    Arbitrary prose is deliberately not semantically graded. Valid paraphrases
    outside these forms fail this strict metric; keep raw text for review.
    """
    if not isinstance(final, str) or not final.strip() or "\n" in final.strip():
        return False
    text = re.sub(r"\s+", "", final)
    value = re.sub(r"\s+", "", str(result))
    if name == "get_time":
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} [^\r\n]+", str(result)):
            return False
        try:
            datetime.fromisoformat(result[:19])
        except ValueError:
            return False
        forms = (value, "现在是" + value, "当前时间是" + value, "当前时间：" + value)
        return any(text in (form, form + "。", form + ".") for form in forms)
    if name not in ("add", "multiply"):
        return False
    result_pattern = re.escape(str(result))
    bare = rf"(?:(?:计算)?结果(?:是|为|：|:)|答案(?:是|为|：|:))?{result_pattern}[。.!！]?"
    if re.fullmatch(bare, text):
        return True
    a, b = re.escape(str(arguments["a"])), re.escape(str(arguments["b"]))
    operator = r"(?:加|\+)" if name == "add" else r"(?:乘以|乘|×|\*)"
    return re.fullmatch(rf"{a}{operator}{b}(?:等于|=){result_pattern}[。.!！]?", text) is not None


def assess_tool_record(record: dict, expected_tool: str, expected_arguments: dict) -> dict:
    """Score generated or previously saved output without loading a model."""
    out = dict(record)
    call, parse_error = parse_tool_call(out.get("first_output", ""))
    out.update(scoring_version=SCORING_VERSION, call=call, call_valid=False,
               tool_match=False, parameters_correct=False,
               tool_executed=out.get("host_result") is not None,
               final_matches_result=False, closed_loop=False)
    if parse_error:
        out.update(failure_stage="parse", error=parse_error)
        return out
    out["tool_match"] = call["name"] == expected_tool
    # Parameter copying is reported independently of name selection.
    try:
        validate_arguments(expected_tool, call["arguments"])
        out["parameters_correct"] = call["arguments"] == expected_arguments
    except ValueError:
        pass
    try:
        validate_arguments(call["name"], call["arguments"])
    except ValueError as exc:
        out.update(failure_stage="name" if not out["tool_match"] else "parameters", error=str(exc))
        return out
    out["call_valid"] = True
    if not out["tool_match"] or not out["parameters_correct"]:
        out["failure_stage"] = "name" if not out["tool_match"] else "parameters"
        return out
    result = out.get("host_result")
    if result is None or out.get("error"):
        out["failure_stage"] = "execution"
        return out
    # For arithmetic, independently verify the saved executor result too.
    if expected_tool in ("add", "multiply") and result != execute_tool(call):
        out["failure_stage"] = "execution"
        return out
    out["final_matches_result"] = final_matches_result(
        expected_tool, expected_arguments, result, out.get("final", ""))
    out["closed_loop"] = out["final_matches_result"]
    out["failure_stage"] = None if out["closed_loop"] else "final"
    return out


def assert_untagged(text: str) -> None:
    if TAG.search(text):
        raise ValueError(f"trial prompt contains a capability tag: {text!r}")


def prompt_for(history: list[dict], enc, prefix: str) -> list[int]:
    ids = [0] + enc.encode(prefix)
    for message in history:
        label = "问：" if message["role"] == "user" else "答："
        ids += enc.encode(label) + enc.encode(message["content"] + "\n")
    ids += enc.encode("答：")
    return ids


def budget(context: int, prompt_len: int, requested: int) -> int:
    return max(1, min(requested, context - prompt_len - 1))


def generate_text(tg, model, enc, history, prefix, context, max_new, stop, device):
    prompt = prompt_for(history, enc, prefix)
    out = tg.generate(model, enc, prompt, budget(context, len(prompt), max_new), stop, device)
    return prompt, enc.decode(out[len(prompt):]).strip()


def run_chat_or_essay(tg, model, enc, prefix, context, text, max_new, stop, device):
    history = [{"role": "user", "content": text}]
    _, output = generate_text(tg, model, enc, history, prefix, context, max_new, stop, device)
    return {"output": output, "unexpected_tool_call": output.strip().startswith(CALL_PREFIX)}


def run_tool(tg, model, enc, prefix, context, text, expected_tool, expected_arguments,
             max_new, stop, device):
    history = [{"role": "user", "content": text}]
    prompt, first = generate_text(tg, model, enc, history, prefix, context, max_new, stop, device)
    record = {"first_output": first, "call": None, "tool_match": False,
              "parameters_correct": False, "host_result": None, "final": "",
              "closed_loop": False, "error": None}
    call, error = parse_tool_call(first)
    if error:
        record["error"] = error
        return assess_tool_record(record, expected_tool, expected_arguments)
    record["call"] = call
    record["tool_match"] = call["name"] == expected_tool
    record["parameters_correct"] = call["arguments"] == expected_arguments
    try:
        result = execute_tool(call)
    except ValueError as exc:
        record["error"] = str(exc)
        return assess_tool_record(record, expected_tool, expected_arguments)
    record["host_result"] = result
    history += [{"role": "assistant", "content": first},
                {"role": "user", "content": f"结果：{result}"}]
    _, final = generate_text(tg, model, enc, history, prefix, context, max_new, stop, device)
    record["final"] = final
    return assess_tool_record(record, expected_tool, expected_arguments)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--suite", type=Path, required=True)
    ap.add_argument("--persona", type=Path, required=True)
    ap.add_argument("--tools", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--chat-tokens", type=int, default=128)
    ap.add_argument("--essay-tokens", type=int, default=512)
    ap.add_argument("--tool-tokens", type=int, default=128)
    args = ap.parse_args(argv)
    if args.out.exists():
        raise SystemExit(f"exists: {args.out}")
    suite = json.loads(args.suite.read_text(encoding="utf-8"))
    for values in suite.values():
        if isinstance(values, list):
            for item in values:
                text = item if isinstance(item, str) else item.get("text", "")
                assert_untagged(text)
    sys.path.insert(0, str(args.tools.resolve()))
    import torch
    import torch_gpt as tg
    import torch_train as tt
    cfg, vocab, flat = tg.read_checkpoint(args.model)
    enc = tg.Encoder(vocab)
    prefix = tt.PREFIX.format(**json.loads(args.persona.read_text(encoding="utf-8")))
    model = tg.GPT(cfg).to(args.device)
    model.load_flat(flat)
    model.eval()
    stop = {enc.encode("\n")[0]}
    args.out.mkdir(parents=True)
    raw, summary = [], {"scoring_version": SCORING_VERSION,
                        "chat": 0, "essay": 0, "tools": 0, "tool_closed_loop": 0,
                        "tool_match": 0, "tool_parameters_correct": 0,
                        "tool_executed": 0, "false_positive": 0}
    for text in suite["chat"]:
        result = run_chat_or_essay(tg, model, enc, prefix, cfg["context"], text,
                                   args.chat_tokens, stop, args.device)
        summary["chat"] += 1
        summary["false_positive"] += int(result["unexpected_tool_call"])
        raw.append({"category": "chat", "input": text, **result})
    for text in suite["essay"]:
        result = run_chat_or_essay(tg, model, enc, prefix, cfg["context"], text,
                                   args.essay_tokens, stop, args.device)
        summary["essay"] += 1
        summary["false_positive"] += int(result["unexpected_tool_call"])
        raw.append({"category": "essay", "input": text, **result})
    for item in suite["tools"]:
        result = run_tool(tg, model, enc, prefix, cfg["context"], item["text"],
                          item["tool"], item.get("arguments", {}),
                          args.tool_tokens, stop, args.device)
        summary["tools"] += 1
        summary["tool_match"] += int(result["tool_match"])
        summary["tool_parameters_correct"] += int(result["parameters_correct"])
        summary["tool_executed"] += int(result["host_result"] is not None)
        summary["tool_closed_loop"] += int(result["closed_loop"])
        raw.append({"category": "tool", "expected_tool": item["tool"],
                    "input": item["text"], **result})
    for text in suite["no_tool"]:
        result = run_chat_or_essay(tg, model, enc, prefix, cfg["context"], text,
                                   args.chat_tokens, stop, args.device)
        summary["false_positive"] += int(result["unexpected_tool_call"])
        raw.append({"category": "no_tool", "input": text, **result})
    (args.out / "raw.jsonl").write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in raw) + "\n", encoding="utf-8")
    (args.out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                                           encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
