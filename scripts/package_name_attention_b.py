"""Build the local B launch bundle against the archived A command, trainer and step-2000 metadata."""
import argparse
import ast
import hashlib
import io
import json
import lzma
import shlex
import tarfile
from pathlib import Path, PurePosixPath


ROOT=Path(__file__).resolve().parents[1]
ARTIFACTS=ROOT/"out/reasoning-expansion/clean-goal-20261201"
A_ROOT="/root/autodl-tmp/multihop-clean-20261201"
ORDER=("init","persona","replay","new0","new1","new2","new3","torch_gpt","torch_train")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def archived(name,member):
    with tarfile.open(ARTIFACTS/name) as src:
        return src.extractfile(member).read()


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out",type=Path,required=True)
    args=ap.parse_args()
    launch=archived("foundation-launch.tar.xz","course/run_binding_foundation.sh")
    trainer_a=archived("course-tools-v1.tar.xz","course/scripts/train_binding_course.py")
    meta_path=ARTIFACTS/"foundation-2k/out/binding-foundation-v1/candidate.step2000.json.meta.json"
    meta_bytes=meta_path.read_bytes()
    meta=json.loads(meta_bytes)
    if sha(trainer_a)!=meta["inputs"]["trainer"]["sha256"] or len(launch.split(b"--steps 10000"))!=2:
        raise ValueError("A provenance mismatch")
    if not (meta["steps_done"]==2000 and meta["steps"]==10000 and meta["batch"]==120 and meta["amp"]
            and meta["device"]=="cuda" and meta["seed"]==42 and meta["lr"]==.0001):
        raise ValueError("unexpected A metadata")
    # Parse the archived, actually invoked shell command. Eagerly resolve its
    # variable tokens from verified A artifacts; do not source shell on the build host.
    cmdtext=launch.decode().split('exec "$python" -u course/scripts/train_binding_course.py ',1)[1]
    args_a=shlex.split(cmdtext.replace(chr(92)+"\n"," "))
    aliases={"$init":meta["inputs"]["init"]["path"],"$persona":meta["inputs"]["persona"]["path"],
             "$run/tools":A_ROOT+"/tools"}
    args_b=[]
    for k,v in zip(args_a[::2],args_a[1::2]):
        if k=="--out-dir":
            if v!="$out":
                raise ValueError("unexpected A output")
            continue
        if k=="--steps":
            v="2000"
        elif k in ("--new","--replay"):
            v=str(PurePosixPath(A_ROOT)/v)
        args_b.extend((k,aliases.get(v,v)))
    if args_a[-1]!="--amp":
        raise ValueError("unexpected A AMP flag")
    args_b.extend(("--amp","--attention-align-weight","0.5","--attention-align-layer","-2","--attention-align-head","0"))
    # Keep the A defaults not given in argv frozen explicitly in B.
    args_b.extend(("--token-budget",str(meta["token_budget"]),"--attention-budget",str(meta["attention_budget"]),"--max-seq",str(meta["max_seq"])))
    scripts=ROOT/"scripts"
    bundle={n:(scripts/n).read_bytes() for n in ("launch_name_attention_b.py","run_name_attention_b.sh",
            "train_binding_course.py","train_name_attention.py","name_attention_objective.py")}
    a,b=ast.parse(trainer_a),ast.parse(bundle["train_binding_course.py"])
    def nodes(tree):
        return {n.name:ast.dump(n,include_attributes=False) for n in tree.body if hasattr(n,"name")}
    for name in ("Corpus","sample_update","microbatches","loss_sum"):
        if nodes(a)[name]!=nodes(b)[name]:
            raise ValueError(f"ordinary {name} changed between A and B")
    shared={}
    for name in ORDER:
        orig=meta["inputs"][name]
        shared[name]={"path":str(PurePosixPath(A_ROOT)/orig["path"]),"sha256":orig["sha256"]}
    interpreter_line=(ARTIFACTS/"binding-step1000/logs/binding-foundation-inputs.sha256").read_text().splitlines()[0].split()
    expected={k:meta[k] for k in ("batch","lr","seed","torch_version","numpy_version","device","amp",
                                 "token_budget","attention_budget","log_every","save_every","source_weights","max_seq")}
    expected.update(steps=2000,attention_alignment_weight=.5,attention_alignment_layer=-2,
                    attention_alignment_head=0,eligible_name_rows_per_source=[48000,160000,0,0])
    lock={"status":"local-preparation-only","deployment":False,"a_root":A_ROOT,
          "a_launch_sha256":sha(launch),"a_step2000_meta_sha256":sha(meta_bytes),"a_trainer_sha256":sha(trainer_a),
          "a_argv_as_archived":args_a,
          "a_2000":{k:meta[k] for k in ("steps","steps_done","checkpoint_sha256","new_rows_consumed",
                                         "effective_new_epochs","effective_replay_epochs_by_cap","source_weights","final_loss")},
          "interpreter":{"path":interpreter_line[1],"sha256":interpreter_line[0]},
          "shared_inputs":shared,"trainer_argv":args_b,"expected_b":expected,
          "delta":"auxiliary objective weight 0 to 0.5 on existing layer -2/head 0; same optimizer initialization, sampled row IDs and fixed learning rate on steps 1 through 2000. B terminal save at 2000 corresponds to A intermediate save at 2000."}
    bundle["comparison.json"]=(json.dumps(lock,ensure_ascii=False,indent=2)+"\n").encode()
    bundle["package.sha256"]="".join(f"{sha(blob)}  {name}\n" for name,blob in sorted(bundle.items())).encode()
    args.out.mkdir(parents=True,exist_ok=False)
    for name,blob in bundle.items():
        (args.out/name).write_bytes(blob)
    tar_bytes=io.BytesIO()
    with tarfile.open(fileobj=tar_bytes,mode="w",format=tarfile.USTAR_FORMAT) as tf:
        for name,blob in sorted(bundle.items()):
            member=tarfile.TarInfo(name);member.size=len(blob);member.mode=0o755 if name.endswith(".sh") else 0o644
            tf.addfile(member,io.BytesIO(blob))
    packed=lzma.compress(tar_bytes.getvalue(),preset=6)
    arch=args.out/"attention-b-2k.tar.xz"
    arch.write_bytes(packed)
    with tarfile.open(arch) as tf:
        if {m.name:tf.extractfile(m).read() for m in tf.getmembers()}!=bundle:
            raise ValueError("B bundle roundtrip mismatch")
    (args.out/"attention-b-2k.tar.xz.sha256").write_text(f"{sha(packed)}  {arch.name}\n",encoding="ascii",newline="\n")
    print(json.dumps({"size":len(packed),"sha256":sha(packed),"a_launch_sha256":sha(launch),"args":args_b}))


if __name__=="__main__":
    main()
