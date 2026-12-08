#!/usr/bin/env python3
"""Audit CrossWOZ and RiSAWOZ for state-tracking suitability.

Reports dialogue/turn counts, state fields, character coverage against the
project vocabulary, and sequence lengths. It does not write training data.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def summarize(dialogue_lengths: list[int], turn_lengths: list[int], oov: set[str],
              full: int, total: int) -> dict:
    def pct(values: list[int], q: float) -> int:
        values = sorted(values)
        return values[min(len(values) - 1, int(q * len(values)))] if values else 0
    return {
        "dialogues": total,
        "turns": len(turn_lengths),
        "dialogues_over_1024": sum(1 for n in dialogue_lengths if n > 1024),
        "dialogues_over_4096": sum(1 for n in dialogue_lengths if n > 4096),
        "dialogue_chars_avg": round(sum(dialogue_lengths) / len(dialogue_lengths), 1) if dialogue_lengths else 0,
        "dialogue_chars_p50": pct(dialogue_lengths, 0.50),
        "dialogue_chars_p95": pct(dialogue_lengths, 0.95),
        "dialogue_chars_max": max(dialogue_lengths, default=0),
        "turn_chars_avg": round(sum(turn_lengths) / len(turn_lengths), 1) if turn_lengths else 0,
        "turn_chars_p50": pct(turn_lengths, 0.50),
        "turn_chars_p95": pct(turn_lengths, 0.95),
        "turn_chars_max": max(turn_lengths, default=0),
        "full_dialogues_in_unified": full,
        "oov_chars": len(oov),
        "oov_sample": "".join(sorted(oov)[:50]),
    }


def crosswoz(path: Path, vocab: set[str]) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    lengths, turn_lengths, oov = [], [], set()
    full = 0
    state_fields = {"user_state": 0, "sys_state": 0, "sys_state_init": 0, "dialog_act": 0}
    turn_counts = []
    for dialogue in data.values():
        messages = dialogue.get("messages", [])
        turn_counts.append(len(messages))
        text = "".join(m.get("content", "") for m in messages)
        lengths.append(len(text))
        missing = set(text) - vocab
        oov |= missing
        if not missing:
            full += 1
        for message in messages:
            turn_lengths.append(len(message.get("content", "")))
            for field in state_fields:
                if field in message:
                    state_fields[field] += 1
    out = summarize(lengths, turn_lengths, oov, full, len(data))
    out.update({
        "avg_messages_per_dialogue": round(sum(turn_counts) / len(turn_counts), 2),
        "state_field_turns": state_fields,
        "has_explicit_coref_or_ellipsis": False,
    })
    return out


def risawoz(path: Path, vocab: set[str]) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    lengths, turn_lengths, oov = [], [], set()
    full = 0
    belief_turns = action_turns = segmented_turns = 0
    turn_counts = []
    domains = {}
    for dialogue in data:
        turns = dialogue.get("dialogue", [])
        turn_counts.append(len(turns))
        for domain in dialogue.get("domains", []):
            domains[domain] = domains.get(domain, 0) + 1
        text = ""
        for turn in turns:
            piece = turn.get("user_utterance", "") + turn.get("system_utterance", "")
            text += piece
            turn_lengths.append(len(piece))
            if "belief_state" in turn:
                belief_turns += 1
            if "user_actions" in turn or "system_actions" in turn:
                action_turns += 1
            if "segmented_user_utterance" in turn:
                segmented_turns += 1
        lengths.append(len(text))
        missing = set(text) - vocab
        oov |= missing
        if not missing:
            full += 1
    out = summarize(lengths, turn_lengths, oov, full, len(data))
    out.update({
        "avg_turns_per_dialogue": round(sum(turn_counts) / len(turn_counts), 2),
        "belief_state_turns": belief_turns,
        "action_turns": action_turns,
        "segmented_utterance_turns": segmented_turns,
        "domains": dict(sorted(domains.items(), key=lambda kv: -kv[1])),
        "has_explicit_coref_or_ellipsis": False,
    })
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--crosswoz", required=True, help="val.json path")
    ap.add_argument("--risawoz", required=True, help="dev.json path")
    ap.add_argument("--vocab", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    vocab = set(Path(args.vocab).read_text(encoding="utf-8"))
    report = {
        "crosswoz": crosswoz(Path(args.crosswoz), vocab),
        "risawoz": risawoz(Path(args.risawoz), vocab),
    }
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
