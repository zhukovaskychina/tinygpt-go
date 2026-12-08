"""Build a separately locked K comparison by applying small, checked changes to its frozen source."""
import argparse
import hashlib
import json
import shutil
import tarfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "out/twohop-paired-K-with-S-engine-20261202-v1/engine"
BASE_LOCK = "3593eff8e6e7cf8abf4e7f0daa3ae5baea942ea4b571f92c7749dda938cbac33"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def changed(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f"frozen engine anchor changed: {before!r}")
    return source.replace(before, after)


def training_source(text):
    text = changed(text, "def train(a,reg,callback,h):",
                   "def train(a,reg,callback,h):\n    from k_pair_logodds import training_pairs, backward_pairs\n"
                   "    check(a.pair_weight > 0, 'zero weight must use the unchanged ordinary K trainer')")
    text = changed(text, "        rng=random.Random(a.seed)",
                   "        by_scene=training_pairs(a.graph/'train.jsonl',[s for kind in KINDS for s in graph[kind]])\n"
                   "        meta.update(pair_weight=a.pair_weight,pair_margin=a.pair_margin,pairs_per_step=8)\n"
                   "        rng=random.Random(a.seed)")
    text = changed(text, "                last=total.item();",
                   "                selected=[p for sc in scenes for p in by_scene[sc['scene']]]\n"
                   "                term,observed=backward_pairs(torch,model,sources['graph'],targets,selected,a.device,tg.EOS,a.pair_weight,a.pair_margin)\n"
                   "                total=total+term\n                last=total.item();")
    return changed(text, '"kinds":KINDS}', '"kinds":KINDS,"changed_training_pairs":observed,"weighted_pair_loss":term.item()}')


def controller_source(text):
    text = changed(text, '    a=p.parse_args();', '''    p.add_argument("--pair-weight",type=float,default=0.0,
                   help="Training-only coefficient of the paired change in first-answer log odds")
    a=p.parse_args()
    import math
    check(math.isfinite(a.pair_weight) and a.pair_weight>=0, "invalid pair weight")
    a.pair_margin=1.0
    ''')
    text = changed(text, '"steps","seed","gates","lr","first_weight"', '"steps","seed","gates","lr","first_weight","pair_weight","pair_margin"')
    return changed(text, "            from train_k_paired_structures import train",
                   "            if a.pair_weight:\n                from train_k_pair_logodds import train\n"
                   "            else:\n                from train_k_paired_structures import train")


def write_json(path, value):
    path.write_bytes((json.dumps(value,ensure_ascii=False,indent=2)+"\n").encode("utf8"))


def build(dest):
    if digest(BASE/"k-lock.json") != BASE_LOCK:
        raise ValueError("wrong baseline")
    base = json.loads((BASE/"k-lock.json").read_bytes())
    for name,expected in base["engine_files"].items():
        if digest(BASE/name) != expected:
            raise ValueError("changed baseline member "+name)
    root = dest/"engine"
    root.mkdir(parents=True,exist_ok=False)
    for name in base["engine_files"]:
        shutil.copyfile(BASE/name,root/name)
    shutil.copyfile(ROOT/"scripts/k_pair_logodds.py",root/"k_pair_logodds.py")
    trainer = training_source((BASE/"train_k_paired_structures.py").read_text(encoding="utf8"))
    controller = controller_source((BASE/"run_k_paired_gate.py").read_text(encoding="utf8"))
    (root/"train_k_pair_logodds.py").write_bytes(trainer.encode("utf8"))
    (root/"run_k_pair_logodds_gate.py").write_bytes(controller.encode("utf8"))
    for name in ("train_k_pair_logodds.py","run_k_pair_logodds_gate.py"):
        compile((root/name).read_bytes(),name,"exec")
    policy = {"base_lock_sha256":BASE_LOCK,"default_weight":0.0,"comparison_weight":0.1,"margin":1.0,
              "estimator":"mean softplus(1 - ((zAfterB-zAfterA)-(zBeforeB-zBeforeA)))",
              "train_file_sha256":base["source_sha256"]["graph"],
              "source": "graph/train.jsonl physical zero-based rows only, base and cut worlds",
              "pair_observations_per_step":8, "pairs_in_corpus":8192,
              "unchanged_control":"weight 0 dispatches to the original frozen trainer",
              "inference":"ordinary model and ordinary native decoding"}
    write_json(root/"pair-policy.json",policy)
    lock = dict(base, comparison_base_sha256=BASE_LOCK,
                engine_files={f.name:digest(f) for f in sorted(root.iterdir())})
    write_json(root/"k-lock.json",lock)
    archive = dest/"K-changing-pair-comparison-v1.tar.xz"
    with tarfile.open(archive,"x:xz",preset=6) as tar:
        for path in sorted(root.iterdir()):
            member = tarfile.TarInfo(path.name)
            member.size = path.stat().st_size
            with path.open("rb") as fp:
                tar.addfile(member,fp)
    with tarfile.open(archive) as tar:
        members = tar.getnames()
        if set(members)!={p.name for p in root.iterdir()} or len(set(members))!=len(members):
            raise ValueError("archive membership mismatch")
        for name in members:
            if hashlib.sha256(tar.extractfile(name).read()).hexdigest()!=digest(root/name):
                raise ValueError("archive member changed: "+name)
    report = {"archive":archive.name,"bytes":archive.stat().st_size,"sha256":digest(archive),
              "k_lock_sha256":digest(root/"k-lock.json"),"base_lock_sha256":BASE_LOCK,
              "module_sha256":digest(root/"k_pair_logodds.py"),"policy_sha256":digest(root/"pair-policy.json")}
    write_json(dest/"delivery.json",report)
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    print(json.dumps(build(p.parse_args().out),indent=2))
