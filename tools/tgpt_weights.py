#!/usr/bin/env python3
"""Go 与 Python 共用的二进制权重容器 .tgpt（只依赖标准库）。

布局（全部小端）：

    偏移  长度  内容
    0     4     magic "TGPT"
    4     2     uint16 格式版本（当前 1）
    6     2     uint16 flags：bit0 = ByteFallback
    8     4     uint32 头部长度 H
    12    H     头部 JSON（UTF-8）
    12+H  N*w   权重，按 Go 端 NewGPT 的参数顺序，float32 或 float64
    末尾  4     uint32 CRC32（IEEE）

用法：
    python -I tools/tgpt_weights.py inspect weights/base-v2.tgpt
    python -I tools/tgpt_weights.py convert out/x.json out/x.tgpt --dtype f32
    python -I tools/tgpt_weights.py verify out/x.tgpt out/x.json
"""

import argparse
import array
import json
import struct
import sys
import zlib

MAGIC = b"TGPT"
FORMAT_VERSION = 1
FLAG_BYTE_FALLBACK = 1 << 0
HEADER_FIXED = 12
TRAILER = 4


def _width(dtype):
    if dtype == "f32":
        return 4, "f"
    if dtype == "f64":
        return 8, "d"
    raise ValueError(f"unknown dtype {dtype!r}: want f32 or f64")


def read(path):
    """返回 (header: dict, weights: array.array)。"""
    with open(path, "rb") as fh:
        data = fh.read()
    if len(data) < HEADER_FIXED + TRAILER:
        raise ValueError(f"file too short: {len(data)} bytes")
    if data[0:4] != MAGIC:
        raise ValueError(f"bad magic {data[0:4]!r}, want {MAGIC!r}")
    version, flags = struct.unpack_from("<HH", data, 4)
    if version != FORMAT_VERSION:
        raise ValueError(f"unsupported format version {version}")
    (head_len,) = struct.unpack_from("<I", data, 8)
    if head_len <= 0 or HEADER_FIXED + head_len + TRAILER > len(data):
        raise ValueError(f"invalid header length {head_len}")
    header = json.loads(data[HEADER_FIXED:HEADER_FIXED + head_len].decode("utf-8"))
    if header.get("format") != "TGPT" or header.get("format_version") != FORMAT_VERSION:
        raise ValueError("header/container version mismatch")
    width, code = _width(header["dtype"])
    start = HEADER_FIXED + head_len
    want = start + header["count"] * width + TRAILER
    if len(data) != want:
        raise ValueError(f"size mismatch: got {len(data)} want {want}")
    (stored,) = struct.unpack_from("<I", data, len(data) - TRAILER)
    if stored != zlib.crc32(data[:len(data) - TRAILER]) & 0xFFFFFFFF:
        raise ValueError("crc mismatch: file is corrupted")
    weights = array.array(code)
    weights.frombytes(data[start:start + header["count"] * width])
    if sys.byteorder == "big":
        weights.byteswap()
    header["byte_fallback"] = bool(flags & FLAG_BYTE_FALLBACK) or header.get("byte_fallback", False)
    return header, weights


def write(path, header, weights, dtype=None):
    dtype = dtype or header.get("dtype", "f32")
    width, code = _width(dtype)
    if len(weights) != header["count"]:
        raise ValueError(f"weights {len(weights)} != header count {header['count']}")
    header = dict(header)
    header["dtype"] = dtype
    head = json.dumps(header, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    flags = FLAG_BYTE_FALLBACK if header.get("byte_fallback") else 0
    body = array.array(code, weights)
    if sys.byteorder == "big":
        body.byteswap()
    out = bytearray()
    out += MAGIC
    out += struct.pack("<HH", FORMAT_VERSION, flags)
    out += struct.pack("<I", len(head))
    out += head
    out += body.tobytes()
    out += struct.pack("<I", zlib.crc32(bytes(out)) & 0xFFFFFFFF)
    with open(path, "wb") as fh:
        fh.write(out)
    return len(out)


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    header = {
        "format": "TGPT",
        "format_version": FORMAT_VERSION,
        "model_version": doc.get("version", 0),
        "config": doc["config"],
        "vocabulary": doc["vocabulary"],
        "byte_fallback": bool(doc.get("byte_fallback")),
        "count": len(doc["weights"]),
    }
    return header, doc["weights"]


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("inspect")
    p.add_argument("path")
    p = sub.add_parser("convert")
    p.add_argument("src")
    p.add_argument("dst")
    p.add_argument("--dtype", default="f32")
    p = sub.add_parser("verify")
    p.add_argument("tgpt")
    p.add_argument("json")
    args = ap.parse_args()

    if args.cmd == "inspect":
        header, weights = read(args.path)
        cfg = header["config"]
        print(f"file={args.path} model_version={header['model_version']} dtype={header['dtype']} "
              f"params={header['count']} dim={cfg['dim']} layers={cfg['layers']} "
              f"heads={cfg['heads']} vocab={cfg['vocab_size']} vocab_chars={len(header['vocabulary'])}")
        return
    if args.cmd == "convert":
        header, weights = load_json(args.src)
        header["dtype"] = args.dtype
        size = write(args.dst, header, weights, args.dtype)
        print(f"wrote={args.dst} dtype={args.dtype} params={len(weights)} bytes={size}")
        return
    header, weights = read(args.tgpt)
    _, ref = load_json(args.json)
    if len(weights) != len(ref):
        raise SystemExit(f"param count differs: {len(weights)} vs {len(ref)}")
    diff = max((abs(float(a) - float(b)) for a, b in zip(weights, ref)), default=0.0)
    print(f"verify={args.tgpt} vs {args.json} params={len(ref)} max_abs_diff={diff:.3e}")
    if diff > (1e-6 if header["dtype"] == "f32" else 0):
        raise SystemExit("drift exceeds tolerance")


if __name__ == "__main__":
    main()
