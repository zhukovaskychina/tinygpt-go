#!/usr/bin/env python3
"""Side-by-side three-column comparison of two per-row eval dumps."""
import re
import sys
from collections import defaultdict
from pathlib import Path

LINE = re.compile(r"^(OK |ERR) (\S+) exp=(\S*) got=(\S*)")
NUM_UNIT = re.compile(r"^(\d+)(.*)$")


def split(answer: str):
    m = NUM_UNIT.match(answer)
    return (int(m.group(1)), m.group(2)) if m else (None, None)


def collect(path):
    stats = defaultdict(lambda: {"rel": [0, 0], "unit": [0, 0, 0, 0, 0], "num": [0, 0, 0]})
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        m = LINE.match(line)
        if not m:
            continue
        key, exp, got = m.group(2), m.group(3), m.group(4)
        s = stats[key]
        en, eu = split(exp)
        if en is None:
            s["rel"][0] += 1
            s["rel"][1] += int(exp == got)
            continue
        gn, gu = split(got)
        num_ok = int(gn == en)
        if eu:
            s["unit"][0] += 1
            s["unit"][1] += int(exp == got)
            s["unit"][2] += num_ok
            s["unit"][3] += int(gu == eu)
            s["unit"][4] += int(num_ok and gu == eu)
        else:
            s["num"][0] += 1
            s["num"][1] += int(exp == got)
            s["num"][2] += num_ok
    return stats


def main() -> None:
    a_path, b_path = sys.argv[1], sys.argv[2]
    a, b = collect(a_path), collect(b_path)
    print(f"{'key':34s} {'':>2s} {'unit n':>6s} {'exact':>7s} {'num':>7s} {'unit':>7s} {'all3':>7s}")
    keys = sorted(set(a) | set(b))
    for key in keys:
        for tag, stats in (("A", a), ("B", b)):
            s = stats.get(key)
            if not s:
                continue
            u = s["unit"]
            if u[0]:
                print(f"{key:34s} {tag:>2s} {u[0]:6d} {u[1]:7d} {u[2]:7d} {u[3]:7d} {u[4]:7d}")
    for tag, stats in (("A", a), ("B", b)):
        rel = [sum(s["rel"][0] for s in stats.values()), sum(s["rel"][1] for s in stats.values())]
        u = [sum(s["unit"][i] for s in stats.values()) for i in range(5)]
        n = [sum(s["num"][i] for s in stats.values()) for i in range(3)]
        print(f"\n{tag} TOTAL relation exact={rel[1]}/{rel[0]}  "
              f"unit n={u[0]} exact={u[1]} num={u[2]} unit={u[3]} all3={u[4]}  "
              f"unitless n={n[0]} exact={n[1]} num={n[2]}")


if __name__ == "__main__":
    main()
