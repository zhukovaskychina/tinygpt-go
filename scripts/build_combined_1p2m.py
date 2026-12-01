#!/usr/bin/env python3
"""Combine 900k counterfactual rows and 300k iterative-proof rows into 1.2M."""
import hashlib, json, random
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
CF = ROOT / "data/reasoning-counterfactual-7m/v1/train.jsonl"
IP = ROOT / "data/reasoning-iterative-proof/v1/train.jsonl"
AA = ROOT / "data/reasoning-attribute-arith/v1/train.jsonl"
TX = ROOT / "data/reasoning-transaction-arith/v1/train.jsonl"
NC = ROOT / "data/reasoning-number-chain/v1/train.jsonl"
EE = ROOT / "data/reasoning-entity-extract/v1/train.jsonl"
OUT = ROOT / "data/mixed-counterfactual-iterative-v1"
SEED = 20261201
def rows(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    if OUT.exists(): raise SystemExit(f"exists: {OUT}")
    cf = rows(CF); ip = rows(IP); aa = rows(AA); tx = rows(TX); nc = rows(NC); ee = rows(EE)
    random.Random(SEED).shuffle(cf); random.Random(SEED + 1).shuffle(ip); random.Random(SEED + 3).shuffle(aa)
    random.Random(SEED + 4).shuffle(tx); random.Random(SEED + 5).shuffle(nc); random.Random(SEED + 6).shuffle(ee)
    combined = cf[:350_000] + ip[:250_000] + aa[:200_000] + tx[:200_000] + nc[:100_000] + ee[:100_000]
    random.Random(SEED + 2).shuffle(combined)
    OUT.mkdir(parents=True)
    h = hashlib.sha256()
    with (OUT / "train.jsonl").open("wb") as fh:
        for r in combined:
            raw = (json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
            fh.write(raw); h.update(raw)
    from collections import Counter
    man = {
        "schema": "mixed-counterfactual-iterative-v1",
        "status": "frozen-before-training",
        "seed": SEED,
        "rows": len(combined),
        "composition": {"counterfactual": 350_000, "iterative_proof": 250_000, "attribute_arith": 200_000, "transaction_arith": 200_000, "number_chain": 100_000, "entity_extract": 100_000},
        "sources": {"counterfactual": str(CF.relative_to(ROOT)), "counterfactual_sha256": sha(CF),
                    "iterative": str(IP.relative_to(ROOT)), "iterative_sha256": sha(IP),
                    "attribute": str(AA.relative_to(ROOT)), "attribute_sha256": sha(AA),
                    "transaction": str(TX.relative_to(ROOT)), "transaction_sha256": sha(TX),
                    "number_chain": str(NC.relative_to(ROOT)), "number_chain_sha256": sha(NC),
                    "entity_extract": str(EE.relative_to(ROOT)), "entity_extract_sha256": sha(EE)},
        "tasks": dict(Counter(r["task"] for r in combined)),
        "answers_3class": dict(Counter(r["answer"] for r in combined if r["task"] in ("size", "information", "composition"))),
        "answer_formats": {"size/information/composition": "是/否/无法确定", "iterative-proof": "derived fact phrase", "attribute-arith": "integer"},
        "file_hashes": {"train.jsonl": h.hexdigest()},
    }
    (OUT / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: man[k] for k in ("rows", "tasks", "answers", "file_hashes")}, ensure_ascii=False, indent=2))
if __name__ == "__main__":
    main()
