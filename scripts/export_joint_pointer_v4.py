#!/usr/bin/env python3
"""导出联合 pointer 模型：Go .tgpt/.json + BIO head JSON。"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import torch

sys.path.insert(0, "tools")
from tgpt_weights import load_json, read, write
from torch_gpt import GPT, write_checkpoint


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--init", required=True, help="v4 plain .tgpt for config/vocab")
    ap.add_argument("--state", required=True, help="joint model_head.pt")
    ap.add_argument("--out", default="out/pointer-export")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    header, _ = read(args.init)
    cfg, vocab = header["config"], header["vocabulary"]
    state = torch.load(args.state, map_location="cpu")
    model = GPT(cfg)
    model.load_state_dict(state["model"])
    model.eval()
    model_json = out / "model.json"
    write_checkpoint(str(model_json), cfg, vocab, model.flat())
    model_tgpt = out / "model.tgpt"
    tgpt_header, tgpt_weights = load_json(str(model_json))
    write(str(model_tgpt), tgpt_header, tgpt_weights, "f32")
    h = state["head"]
    head = {
        "w1": h["net.0.weight"].detach().cpu().tolist(),
        "b1": h["net.0.bias"].detach().cpu().tolist(),
        "w2": h["net.2.weight"].detach().cpu().tolist(),
        "b2": h["net.2.bias"].detach().cpu().tolist(),
    }
    head_json = out / "head.json"
    head_json.write_text(json.dumps(head, ensure_ascii=False), encoding="utf-8")
    manifest = {
        "init": args.init,
        "init_sha256": sha(args.init),
        "state": args.state,
        "state_sha256": sha(args.state),
        "model_json_sha256": sha(model_json),
        "model_tgpt_sha256": sha(model_tgpt),
        "head_sha256": sha(head_json),
        "config": cfg,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
