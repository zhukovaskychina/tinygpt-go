#!/usr/bin/env python3
"""Pull the ReIceCream/zuowen rows through the HF datasets-server row API.

The repository is a single 552 MB JSON file and direct downloads are throttled
to ~80 KB/s here. The row API serves 100 rows per request; fetching shards in
parallel is ~10x faster. Output is raw, one JSON object per line.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

API = "https://datasets-server.huggingface.co/rows"


def fetch(offset: int, length: int, retries: int) -> list[dict]:
    query = urllib.parse.urlencode({
        "dataset": "ReIceCream/zuowen",
        "config": "default",
        "split": "train",
        "offset": offset,
        "length": length,
    })
    url = f"{API}?{query}"
    delay = 2.0
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=45) as resp:
                payload = json.load(resp)
            return [row["row"] for row in payload["rows"]]
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            if attempt == retries - 1:
                raise SystemExit(f"offset {offset} failed: {exc}")
            time.sleep(delay)
            delay *= 2
    return []


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--total", type=int, default=269370)
    ap.add_argument("--length", type=int, default=100)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--retries", type=int, default=4)
    args = ap.parse_args()

    shards = args.out / "shards"
    shards.mkdir(parents=True, exist_ok=True)
    offsets = list(range(0, args.total, args.length))
    pending = [o for o in offsets if not (shards / f"{o:07d}.jsonl").exists()]
    print(f"shards total={len(offsets)} pending={len(pending)}", flush=True)

    done = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(fetch, o, args.length, args.retries): o for o in pending}
        for fut in as_completed(futures):
            rows = fut.result()
            path = shards / f"{futures[fut]:07d}.jsonl"
            with open(path, "x", encoding="utf-8", newline="\n") as fh:
                for row in rows:
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            done += 1
            if done % 100 == 0:
                print(f"done={done}/{len(pending)}", flush=True)
    print("FETCH_DONE", flush=True)


if __name__ == "__main__":
    main()
