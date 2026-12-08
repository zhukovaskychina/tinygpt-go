"""Materialize the source-word ledger used by the per-visit small-graph study."""
import argparse
from pathlib import Path

from prepare_small_query_triad import save
from small_visit_name_guard import pool,ROOT
from verify_role_expansion import sha


def build(out):
    out.mkdir(parents=True,exist_ok=False)
    names,_,policy,protected=pool()
    for file,words in (("eligible-training-names.txt",names),("protected-complete-names.txt",sorted(protected))):
        (out/file).write_text("\n".join(words)+"\n",encoding="utf8",newline="\n")
    policy.update(eligible_names_sha256=sha(out/"eligible-training-names.txt"),
                  protected_names_sha256=sha(out/"protected-complete-names.txt"),
                  selector_sha256=sha(ROOT/"scripts/small_visit_name_guard.py"))
    save(out/"source-policy.json",policy)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    build(p.parse_args().out)
