#!/usr/bin/env python3
"""Split each answer into three columns: relation, number, unit copy.

Input is a per-row eval dump produced by eval_answer.py:
    OK  holdout/tx-backward exp=155克 got=147厘米 | 推导：...
Answers fall into three buckets so N/A rows never dilute the totals:
  relation   - gold is 是/否/无法确定 or a name (no numeric part)
  unit       - gold is <number><unit>; unit copy is scored
  unitless   - gold is a bare number; unit copy is N/A
For unit answers all three columns must pass.
"""
import re
import sys
from collections import defaultdict
from pathlib import Path

LINE = re.compile(r"^(OK |ERR) (\S+) exp=(\S*) got=(\S*)")
NUM_UNIT = re.compile(r"^(\d+)(.*)$")


def split(answer: str):
    m = NUM_UNIT.match(answer)
    return (int(m.group(1)), m.group(2)) if m else (None, None)


def main() -> None:
    path = Path(sys.argv[1])
    stats = defaultdict(lambda: {"rel": [0, 0], "unit": [0, 0, 0, 0, 0], "num": [0, 0, 0]})
    for line in path.read_text(encoding="utf-8").splitlines():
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

    print(f"{'key':30s} {'rel n/ok':>10s} {'unit n/exact':>14s} {'num':>6s} {'unit':>6s} "
          f"{'all3':>6s} {'bare n/num':>12s}")
    tot = defaultdict(int)
    for key in sorted(stats):
        s = stats[key]
        r, u, b = s["rel"], s["unit"], s["num"]
        print(f"{key:30s} {r[0]:5d}/{r[1]:<4d} {u[0]:6d}/{u[1]:<7d} {u[2]:6d} {u[3]:6d} "
              f"{u[4]:6d} {b[0]:6d}/{b[2]:<5d}")
        tot["rel_n"] += r[0]; tot["rel_ok"] += r[1]
        tot["u_n"] += u[0]; tot["u_exact"] += u[1]; tot["u_num"] += u[2]
        tot["u_unit"] += u[3]; tot["u_all"] += u[4]
        tot["b_n"] += b[0]; tot["b_exact"] += b[1]; tot["b_num"] += b[2]
    all_n = tot["rel_n"] + tot["u_n"] + tot["b_n"]
    print()
    print(f"relation  exact={tot['rel_ok']}/{tot['rel_n']}")
    print(f"unit      n={tot['u_n']} exact={tot['u_exact']} num={tot['u_num']} "
          f"unit={tot['u_unit']} all3={tot['u_all']}")
    print(f"unitless  n={tot['b_n']} exact={tot['b_exact']} num={tot['b_num']}")
    print(f"rows={all_n}")


if __name__ == "__main__":
    main()
