"""Build a deterministic incremental transfer using the actual A archives as read-only references."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import tarfile

from run_char_identity_continuation import CHAR_STAGES, OLD_NEW, TRAINER, digest, read, require_hash


ROOT = Path(__file__).resolve().parents[1]
A = ROOT/"out/reasoning-expansion/clean-goal-20261201"
CHAR = ROOT/"data/reasoning-diagnostics/char-identity-course-v1"
AUDIT = ROOT/"out/char-identity-course-audit-20261202"
LEGACY = ROOT/"out/legacy-size-info-frozen-v1/legacy-size-info.tar.xz"


def archive_refs(archive, select):
    refs = {}
    with tarfile.open(archive, "r|xz") as tf:
        for item in tf:
            if item.isfile() and select(item.name):
                f = tf.extractfile(item)
                if item.name in refs:
                    raise ValueError("duplicated archive entry "+item.name)
                refs[item.name] = hashlib.file_digest(f,"sha256").hexdigest()
    return refs


def build(dest):
    a_inputs = read(A/"binding-step1000/out/binding-foundation-v1/inputs.json")["inputs"]
    refs = {rel:a_inputs[f"new{i}"]["sha256"] for i,rel in enumerate(OLD_NEW)}
    refs["replay/replay.jsonl"] = a_inputs["replay"]["sha256"]
    for mod in ("torch_train","torch_gpt"):
        refs[f"tools/{mod}.py"] = a_inputs[mod]["sha256"]
        require_hash(ROOT/f"tools/{mod}.py", refs[f"tools/{mod}.py"])
    selectors = {"course-tools-v1":(TRAINER,), "course-fit-eval":("course/fit-cases/","course/fit-tools/"),
                 "foundation-launch":("course/verified/eval_partner_retrieval.py","course/verified/eval_binding_multihop.py"),
                 "matrix-tools":("matrix/cases.jsonl","scripts/evaluate_elementary.py","scripts/eval_multihop_matrix.py"),
                 "probe-evaluation-v1":("diagnostics/holdout-pool.jsonl","diagnostics/train-pool.jsonl"),
                 "data":("data/eval-holdout.jsonl","data/eval-seen.jsonl"),
                 "partner-evaluation":("partner-eval/",),"initial-evidence":("raw/matrix-run1/summary.json",)}
    for archive, prefixes in selectors.items():
        additions=archive_refs(A/(archive+".tar.xz"),lambda name:name.startswith(prefixes))
        if not all(any(name.startswith(prefix) for name in additions) for prefix in prefixes):
            raise ValueError("incomplete A archive "+archive)
        refs.update(additions)
    if refs[TRAINER] != a_inputs["trainer"]["sha256"]:
        raise ValueError("A trainer archive changed")
    draw = AUDIT/"char-identity-diagnostic-v1.tar.xz"
    require_hash(draw, "0203cc5b0feae657ca6f4cd6b56738bd53864ef5c7800b1500ded13cdbfa6627")
    require_hash(LEGACY, "8b0df1b6e179722314595e3520e47a88c254cca5f684f253e014497ea51dd1c8")
    char_refs = archive_refs(draw,lambda n:n != "eval-one.sh")
    legacy_refs = {n.removeprefix("legacy-size-info/"):h for n,h in archive_refs(LEGACY,lambda n:True).items()}
    manifest = read(CHAR/"manifest.json")
    require_hash(CHAR/"manifest.json",char_refs["pack/manifest.json"])
    seal = read(AUDIT/"reservation-recheck.json")
    sources = {Path(k.replace("\\","/")).name:v for k,v in seal["sources"].items()}
    if seal["files"] != 4 or seal["matched_reserved_names"] != 0:
        raise ValueError("the four inputs did not pass the anonymous reservation recheck")
    files = {f"train-{k}.jsonl":CHAR/f"train-{k}.jsonl" for k in CHAR_STAGES}
    for name, path in files.items():
        expected = manifest["files"][name]["sha256"]
        require_hash(path,expected)
        if sources[name] != expected:
            raise ValueError("reservation recheck used other input bytes")
    files["run_char_identity_continuation.py"] = Path(__file__).with_name("run_char_identity_continuation.py")
    config = read(A/"foundation-6k/out/binding-foundation-v1/candidate.step6000.json.meta.json")["checkpoint_config"]
    lock = {"schema":"char-identity-continuation-v1","a":refs,"char":char_refs,"legacy":legacy_refs,
            "persona_sha256":a_inputs["persona"]["sha256"],"model_config":config,
            "bundle":{name:digest(path) for name,path in files.items()},
            "training_char_manifest_sha256":digest(CHAR/"manifest.json"),
            "anonymous_reservation_recheck_sha256":digest(AUDIT/"reservation-recheck.json"),
            "matched_reserved_names":seal["matched_reserved_names"]}
    lock_bytes = (json.dumps(lock,ensure_ascii=False,indent=2,sort_keys=True)+"\n").encode()
    dest.mkdir(parents=True,exist_ok=False)
    (dest/"lock.json").write_bytes(lock_bytes)
    packet = dest/"char-identity-continuation-v1.tar.xz"
    with tarfile.open(packet, "x:xz", preset=6, format=tarfile.USTAR_FORMAT) as tf:
        for name,path in sorted(files.items()):
            with path.open("rb") as f:
                member=tarfile.TarInfo(name)
                member.size=path.stat().st_size
                tf.addfile(member,f)
        member=tarfile.TarInfo("lock.json")
        member.size=len(lock_bytes)
        tf.addfile(member,io.BytesIO(lock_bytes))
    frozen = archive_refs(packet,lambda n:True)
    if frozen != {**lock["bundle"],"lock.json":hashlib.sha256(lock_bytes).hexdigest()}:
        raise ValueError("compressed archive failed readback")
    report={"file":packet.name,"bytes":packet.stat().st_size,"sha256":digest(packet),
            "lock_sha256":frozen["lock.json"],"verified_archive_digests":frozen}
    (dest/"delivery.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    build(p.parse_args().out)
