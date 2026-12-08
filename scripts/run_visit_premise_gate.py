"""Register the optional four-premise training loss and reuse the signed visit controller and all native gates."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import sys
from unittest.mock import patch
import visit_premise_loss as premise


HERE=Path(__file__).resolve().parent
GPU=Path("/root/autodl-tmp")
ORIGINAL_LOCK="3df7696f1b29fab8d403ed2700d84845b9762614308cf8b846882d566b6f0d71"
DATA_LOCK="8429504edbcfb9f27eedefabda3836b21e8aa8a9ccc7e01c238245aa1d15273c"


def locked(root,file,expected):
    file=root/file
    premise.require(premise.digest(file)==expected,"unexpected release lock "+str(file))
    doc=json.loads(file.read_bytes())
    for name,digest in doc["files"].items():
        f=(root/name).resolve()
        premise.require(f.is_relative_to(root.resolve()) and premise.digest(f)==digest,"changed registered member "+name)
    return doc


def audit_inputs(a):
    locked(HERE,"premise-lock.json",a.premise_lock_sha)
    locked(a.visit_engine,"visit-lock.json",ORIGINAL_LOCK)
    locked(a.premises,"files.json",DATA_LOCK)
    return premise.Course(a.premises,a.visits/"train.jsonl")


def main():
    p=argparse.ArgumentParser(add_help=False)
    p.add_argument("--visit-engine",type=Path,default=GPU/"per-visit-renamed-triad-engine-20261202-v1")
    p.add_argument("--premises",type=Path,default=GPU/"small-query-visit-premises-course-20261202-v1")
    p.add_argument("--premise-lock-sha",required=True)
    p.add_argument("--premise-weight",type=float,choices=(0.,.25),default=0.)
    own,rest=p.parse_known_args()
    if rest and rest[0]=="verify-inputs":
        inputs=argparse.ArgumentParser()
        inputs.add_argument("--visits",type=Path,required=True)
        options=inputs.parse_args(rest[1:]);options.__dict__.update(vars(own))
        course=audit_inputs(options)
        print(json.dumps({"training_started":False,"deployment":False,"weight":own.premise_weight,
              "updates":len(course.updates),"premise_rows":4*len(course.updates),"gates":course.manifest["gates"],
              "control_lock":ORIGINAL_LOCK,"course_lock":DATA_LOCK,"engine_lock":own.premise_lock_sha}),flush=True)
        return
    locked(own.visit_engine,"visit-lock.json",ORIGINAL_LOCK)
    sys.path.insert(0,str(own.visit_engine))
    import run_visit_triad_gate as control
    with patch.object(sys,"argv",[sys.argv[0],*rest]):a0=control.cli()
    premise.require(a0.rename==1 and a0.lock_sha==ORIGINAL_LOCK,"premise comparison requires the frozen per-visit arm")
    a0.__dict__.update(vars(own))
    course=audit_inputs(a0)
    register=control.checked
    with ExitStack() as stack:
        def extended(options):
            a,h,gl,reg,kl,eligible,proof,serial=register(options)
            a.premise_weight=own.premise_weight;a.premise_course=course
            reg.update(schema="per-visit-same-context-premises-v1",extra_objective=own.premise_weight,
                       premise_control_lock=own.premise_lock_sha,premise_data_lock=DATA_LOCK,
                       premise_manifest_sha256=premise.digest(own.premises/"manifest.json"),premise_rows_sha256=course.manifest["files"]["train.jsonl"]["sha256"],
                       premise_updates_sha256=course.manifest["files"]["updates.jsonl"]["sha256"],premise_native_ce_rows=0,premise_first_denominator=4,
                       premise_rows_per_optimizer_step=4 if own.premise_weight else 0)
            reg["settings"]["premise_weight"]=own.premise_weight
            import train_visit_triad_segment as previous
            import train_visit_premise_segment as worker
            import visit_triad_evaluation as gates
            original=gates.evaluate
            def checked_gate(a,h,gl,reg,kl,step,ck,side):
                if step:
                    audit=premise.Applied(course,own.premise_weight)
                    audit.restore(step,side["applied_premises"])
                    if own.premise_weight:
                        registered=course.manifest["gates"][str(step)]["ordered_source_and_aux_indices_sha256"]
                        premise.require(audit.trace.hexdigest()==registered,"missing consumed training-only auxiliary exposure")
                    else:premise.require(side["last_unweighted_premise_first_ce"] is None,"unexpected side loss in zero arm")
                return original(a,h,gl,reg,kl,step,ck,side)
            stack.enter_context(patch.object(previous,"fit",worker.fit))
            stack.enter_context(patch.object(gates,"evaluate",checked_gate))
            print(f"premise_weight={own.premise_weight} registered_steps=6000 side_rows=24000 training_only=true",flush=True)
            return a,h,gl,reg,kl,eligible,proof,serial
        stack.enter_context(patch.object(control,"cli",lambda:a0))
        stack.enter_context(patch.object(control,"checked",extended))
        # Child workers must re-enter this wrapper so they re-verify its loss, source lock and strength.
        stack.enter_context(patch.object(control,"__file__",str(Path(__file__).resolve())))
        control.main()


if __name__=="__main__":main()
