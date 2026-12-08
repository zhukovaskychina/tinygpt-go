"""Train the frozen ordinary K course from G and track the later I name targets."""
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import sys


ENGINE = Path("/root/autodl-tmp/twohop-paired-K-engine-20261202-v2")
LOCK = "6ceb1d23b4a5b9b8646bcd82c2f4df14e6227e84ee73502c5f8b0064127f271c"


def verdict(initial, current, final_step):
    """Report every unmet target. Protect all parent capabilities and all six historical scores."""
    allowed = set(initial)
    if not allowed or any(not name.startswith("retention/I2k/") for name in allowed):
        raise ValueError("G's registered starting differences must be exclusively I name improvements")
    current = set(current)
    return {"unmet_I_name_targets":sorted(allowed & current),"new_failures":sorted(current - allowed),
            "passed_all_original_gates":not current,
            "stop_reasons":sorted(current if final_step else current - allowed)}


def main():
    sys.path.insert(0,str(ENGINE))
    import run_k_paired_gate as k
    a=k.config()
    if a.parent_kind!="G" or a.parent_sha!=k.G6 or a.lock_sha!=LOCK or a.device!="cuda":
        raise ValueError("this control uses the frozen retained G6k, original K-v2 settings and native CUDA scoring")
    sys.path.insert(0,str(a.h))
    import run_h_scene_gate as h
    gl, reg, kl = k.register(a,h)
    initial=reg["published_parent_floor_failures"]
    verdict(initial,initial,False)
    reg.update(study="twohop-training-from-retained-G",control_sha256=k.digest(Path(__file__)),
               inherited_name_targets=initial,
               selection="Every inherited I target, six-capability gate and new graph task still apply for delivery.")
    if a.action=="preflight":
        print(reg,flush=True)
        return
    a.out.mkdir(parents=True,exist_ok=False)
    with h.exclusive(a.out):
        h.save(a.out/"inputs.json",reg)
        with (a.out/"training.log").open("x",encoding="utf8",buffering=1) as log,redirect_stdout(log),redirect_stderr(log):
            print(f"registered_at={h.now()} parent={a.parent_sha} deployment=false",flush=True)
            def review(n,path,side):
                failures=k.evaluate(a,h,gl,reg,kl,n,path,side)
                if n==0 and set(failures)!=set(initial):
                    raise ValueError("current G zero differs from the independently measured historical parent")
                state=verdict(initial,failures,n==a.steps)
                report=a.out/f"evaluations/step-{n}/report.json"
                h.save(report.with_name("acquisition.json"),{"step":n,"checked_report_sha256":k.digest(report),
                       "checkpoint_sha256":side["checkpoint_sha256"],"deployment":False,**state})
                print(f"review_step={n} outstanding_name_targets={len(state['unmet_I_name_targets'])} "
                      f"new_failures={state['new_failures']}",flush=True)
                return state["stop_reasons"]
            review(0,a.parent,{"checkpoint_sha256":a.parent_sha})
            from train_k_paired_structures import train
            result=train(a,reg,review,h)
        h.save(a.out/"result.json",{key:result.get(key) for key in
               ("deployment","status","steps_done","checkpoint_sha256","gate_failures","finished_at","stopped_at")})


if __name__=="__main__":
    main()
