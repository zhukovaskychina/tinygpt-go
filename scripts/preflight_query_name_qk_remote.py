"""Upload the verified small delta and run only registration, for both weight values on the actual training host."""
import json
from pathlib import Path
import sys

from package_query_name_qk import DEST,PLAIN,ROOT
from verify_role_expansion import read
from package_small_query_triad import write

TARGET="/root/autodl-tmp/query-name-qk-small-triad-20261202-v1"


def main():
    sys.path.insert(0,str(ROOT/"out/twohop-paired-K-engine-20261202-v2"))
    import publish_verified as pub
    receipt=read(DEST/"delivery.json")
    pub.HERE=DEST
    pub.PACKETS={"qk":(DEST/receipt["archive"],TARGET,receipt["sha256"],"qk-lock.json",receipt["lock"])}
    pub.publish("qk")
    original=read(PLAIN/"actual-triad-only-launch.json")["command"]
    args=original.copy()
    args[2]=TARGET+"/run_qk_small_gate.py"
    args[3]="preflight"
    folder=args.index("--out")+1
    args[folder]="/root/autodl-tmp/qk-small-triad-registration-unused"
    args.extend(("--qk-lock-sha",receipt["lock"]))
    result=pub.remote(f"""
import json,subprocess
from datetime import datetime
from pathlib import Path
args={args!r}
out=Path(args[args.index('--out')+1])
assert not out.exists()
result={{}}
for weight in ('0','0.10'):
    command=[*args,'--qk-weight',weight]
    proc=subprocess.run(command,capture_output=True,text=True,check=True)
    reg=json.loads(proc.stdout.splitlines()[-1])
    assert reg['query_name_qk']['weight']==float(weight) and not out.exists()
    assert reg['settings']['seed']==42 and reg['settings']['graph_plan']=='triad-only' and reg['settings']['batch']==144
    result[weight]={{'command':command,'registration':reg,'finished_at':datetime.now().astimezone().isoformat(timespec='seconds')}}
print(json.dumps(result))
""")
    write(DEST/"real-S1024-preflights.json",result)
    # Store a reproducible future invocation. This script never executes it.
    future=[*args,"--qk-weight","0.10"]
    future[3]="train"
    future[folder]="/root/autodl-tmp/S1024-triad-only-query-name-qk-20261202-v1"
    write(DEST/"registered-command.json",dict(started=False,command=future))
    print("Both S1024 read-only registrations passed")


if __name__=="__main__":
    main()
