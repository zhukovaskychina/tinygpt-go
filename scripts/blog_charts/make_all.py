"""Rebuild every blog figure.

Run from the repo root:
    uv run --with matplotlib python scripts/blog_charts/make_all.py
"""

from make_01 import main as make_01
from make_02 import main as make_02
from make_03 import main as make_03
from make_04 import main as make_04
from make_05 import main as make_05
from make_06 import main as make_06
from make_07 import main as make_07
from make_08 import main as make_08
from make_09 import main as make_09
from make_10 import main as make_10
from make_11 import main as make_11


def main() -> None:
    make_01()
    make_02()
    make_03()
    make_04()
    make_05()
    make_06()
    make_07()
    make_08()
    make_09()
    make_10()
    make_11()


if __name__ == "__main__":
    main()
