"""Add independently inventoried historical panels and literal grammar seams to the visit-name policy."""
import argparse
from collections import Counter
from pathlib import Path

from audit_held_name_exposure import NameMatcher
from prepare_small_query_triad import INTRO,save
from small_visit_name_guard import ROOT
from verify_role_expansion import read,require,sha

BASE=ROOT/"out/small-triad-visit-rename-release-20261202-v1"
EXTRA=ROOT/"out/triad-visit-rename-independent-20261202-v1"


def write(path, values):
    path.write_text("\n".join(sorted(values))+"\n",encoding="utf8",newline="\n")
    return sha(path)


def build(out):
    old=BASE/"name-policy"
    previous=read(old/"source-policy.json")
    proof=read(EXTRA/"historical-guard-preflight.json")
    require(sha(EXTRA/"historical-guard-preflight.json")=="0c160bb078cfdf4608b46884522d178e05e34350862f165e3b835b99d1b1e85b",
            "independent historical inventory changed")
    def words(path,digest):
        require(sha(path)==digest,"name ledger mismatch: "+str(path))
        return set(path.read_text(encoding="utf8").splitlines())
    names=words(old/"eligible-training-names.txt",proof["original_pool_sha256"])
    excluded=words(EXTRA/"additional-exclusions.txt",proof["exclude_list_sha256"])
    protected=words(old/"protected-complete-names.txt",previous["protected_names_sha256"])
    protected.update(words(EXTRA/"historical-open-entities.txt",proof["additional_complete_entities_sha256"]))
    matcher=NameMatcher(sorted(protected))
    for text in (INTRO,"比","小吗","大吗","答案：是。","答案：否。","答案：无法确定。"):
        require(not list(matcher.hits(text)),"protected name fully contained in fixed grammar")
    require(all("比" not in n for n in protected),"relation glue requires joint endpoint scan")
    remaining=names-excluded
    boundaries={n for n in remaining if any(matcher.hits("比"+n+"大吗")) or any(matcher.hits("比"+n+"小吗"))}
    eligible=remaining-boundaries
    require(len(excluded)==392 and excluded<=names,"additional exclusion cohort mismatch")
    out.mkdir(parents=True,exist_ok=False)
    previous.update(schema="visit-name-policy-v2",previous_policy_sha256=sha(old/"source-policy.json"),
        initial_candidate_pool=len(names),historical_removed=len(excluded),grammar_seam_removed=len(boundaries),
        eligible_names_sha256=write(out/"eligible-training-names.txt",eligible),
        protected_names_sha256=write(out/"protected-complete-names.txt",protected),
        grammar_seam_exclusions_sha256=write(out/"grammar-seam-exclusions.txt",boundaries),
        separately_verified_historical_panels=proof["sweep"]["files"],
        historical_scan_sha256=sha(EXTRA/"historical-guard-preflight.json"),
        historical_exclusion_sha256=proof["exclude_list_sha256"],
        eligible_by_length=dict(sorted(Counter(map(len,eligible)).items())),
        proper_protected_entities=len(protected),proper_single_characters=sum(len(n)==1 for n in protected),
        revision_implementation_sha256=sha(Path(__file__)))
    save(out/"source-policy.json",previous)
    print(len(eligible),len(protected),len(boundaries),previous["eligible_names_sha256"],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=BASE/"name-policy-v2")
    build(p.parse_args().out)
