"""Screen novel Chinese name families against frozen text, without displaying any cases/names."""
import argparse
import hashlib
import json
import random
import re
import secrets
import subprocess
import tempfile
from pathlib import Path

from audit_held_name_exposure import NameMatcher
from prepare_multihop_pool import ROOT

DEST = ROOT / "data/sealed-multihop-acceptance/v1"
VOCAB = ROOT / "data/vocab/unified-v1/vocabulary.txt"
FAMILY = "赵钱孙李周吴郑王冯陈蒋沈韩杨朱秦许何吕张孔曹严华金魏陶姜谢胡宋苏柳杜叶罗余林江蓝方曾白唐池顾夏陆高钟梁徐石熊孟温程丁童兰文梅宁景舒乔凌常易马于安黄董傅戴康许施萧袁龙谭汪廖邓田邵纪任段潘卢侯鲁"
GIVEN = "云安清秋明书佳思晓晨宁林松嘉文彦柏良旭君辰羽远川棠溪月桥恒玉城方久怀澄虹洲初涛朗泽帆峻钧宜铭轩然棋舒禾乔笙映星璇宸若逸霖林弈瑶翰佳素振海平佳修宏瑞可博和诗竹兰雪蓉晴宛珊燕青芝雨霞岚丹晓佳静涵丽琴红蕾洁英桐榆梅燕新瀚思涵源逸帆川航铮乾之信一仪彤松瑜南景泉岳陶怀银芷树台平久成峰美奕晨沐航沙岑桦珂岐青尘舟衡汐开声云江静恬望荷楠言章白合迎默悠辛凡谷念之绮平惟康樱"
DIGITS = re.compile(rb"\\u([0-9a-fA-F]{4})")


def sha(path):
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def inventory():
    result = []
    for p in (ROOT / "data").rglob("*"):
        if p.is_file() and p.suffix.lower() in {".jsonl", ".json", ".txt", ".md", ".snapshot"} and not p.is_relative_to(DEST.parent):
            result.append(p)
    result.extend(p for p in (ROOT / "out").rglob("*") if p.is_file() and p.suffix.lower() in {".jsonl", ".log", ".txt", ".md"}
                  and not any("sealed" in part for part in p.parts))
    result.extend((ROOT / "docs").rglob("*.md"))
    return sorted(set(result))


def chunks(paths):
    buf, n = [], 0
    for p in paths:
        if n + len(str(p)) + 3 > 16000:
            yield buf
            buf, n = [], 0
        buf.append(str(p))
        n += len(str(p)) + 3
    if buf:
        yield buf


def screen(names, paths):
    """rg selects candidate raw lines; Python checks all nested/overlapping names on those lines.

    A separate fixed-string escape pass also handles JSON produced with ensure_ascii=True.
    Scanning all fields/raw text is deliberately conservative.
    """
    matcher = NameMatcher(names)
    hits = set()
    with tempfile.TemporaryDirectory() as tmp:
        patterns = Path(tmp) / "candidates.txt"
        patterns.write_text("\n".join(sorted(names)) + "\n", encoding="utf-8")
        for paths_in_call in chunks(paths):
            for escaped in (False, True):
                expr = ["-e", "\\u"] if escaped else ["-f", str(patterns)]
                cmd = ["rg", "--no-config", "--no-heading", "--no-filename", "--no-line-number",
                       "--color", "never", "-a", "-F", *expr, "--", *paths_in_call]
                with subprocess.Popen(cmd, stdout=subprocess.PIPE) as p:
                    for raw in p.stdout:
                        if escaped:
                            # Decode even mixed literal/escaped spellings; candidate characters are BMP.
                            raw = DIGITS.sub(lambda m: chr(int(m[1],16)).encode("utf-8", "surrogatepass"), raw)
                        hits.update(matcher.hits(raw.decode("utf-8", "replace")))
                    rc = p.wait()
                    if rc not in (0, 1):
                        raise RuntimeError(f"ripgrep failed with status {rc}")
    return hits


def families(rng):
    vocab = set(VOCAB.read_text(encoding="utf-8-sig"))
    surnames = sorted(set(FAMILY) & vocab)
    given = sorted(set(GIVEN) & vocab)
    groups, unique = [], set()
    while len(groups) < 12000:
        surname, alt = rng.sample(surnames, 2)
        a, b, c, d = rng.sample(given, 4)
        base = surname + a + b
        # 3-character surname/given-name forms; an additional character
        # deliberately creates a nested alias. These are synthetic aliases.
        group = (base, base + c, surname + a + d, alt + a + b)
        if not unique.intersection(group):
            unique.update(group)
            groups.append(group)
    return groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEST)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--recheck", type=Path, nargs="+", help="new/changed exposure input files; report aggregate only")
    args = parser.parse_args()
    private = args.out / "name-families.json"
    if args.recheck is not None:
        names = {n for family in json.loads(private.read_text(encoding="utf-8")) for n in family}
        hits = screen(names, args.recheck)
        print(json.dumps({"files": len(args.recheck), "matched_reserved_names": len(hits),
                          "sources": {str(p):sha(p) for p in args.recheck}}))
        if hits:
            raise SystemExit(1)
        return
    args.out.mkdir(parents=True, exist_ok=False)
    seed = secrets.randbits(63) if args.seed is None else args.seed
    rng = random.Random(seed)
    families_all = families(rng)
    all_names = {n for f in families_all for n in f}
    paths = inventory()
    inventory_file = args.out / "exposure-sources.json"
    source_hashes = {p.relative_to(ROOT).as_posix(): sha(p) for p in paths}
    inventory_file.write_text(json.dumps(source_hashes, indent=2) + "\n", encoding="utf-8")
    print(f"screening {len(all_names)} aliases across {len(paths)} input files", flush=True)
    seen = screen(all_names, paths)
    good = [f for f in families_all if not seen.intersection(f)]
    if len(good) < 4000:
        raise ValueError(f"too few unexposed families: {len(good)}")
    rng.shuffle(good)
    # A canonical UTF-8 serialization, never printed to the console.
    private.write_text(json.dumps(good, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    summary = {"seed":seed,"candidate_families":len(families_all), "reserved_families":len(good),
               "reserved_aliases":4*len(good),"matched_candidate_aliases_discarded":len(seen),
               "reserved_literal_hits":0,"input_files":len(paths),
               "input_bytes":sum(p.stat().st_size for p in paths),
               "source_manifest_sha256":sha(inventory_file),"families_sha256":sha(private),
               "script_sha256":sha(Path(__file__)), "source_scope":"Local data JSONL, JSON, TXT, snapshots, docs and output JSONL/TXT/LOG/MD; literal UTF-8 or JSON Unicode escapes. Includes dictionaries conservatively. Excludes data archives, model weights, all sealed dirs and nontext. Checkpoint lineage must be rechecked on changes."}
    (args.out / "exposure-summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
