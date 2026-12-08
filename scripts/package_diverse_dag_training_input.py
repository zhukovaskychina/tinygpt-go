"""Package the data-only prospective experiment and verify every member after xz compression."""
from pathlib import Path
import hashlib
import lzma
import tarfile

from audit_visit_rename_stream import s0,save
from check_diverse_dag_replay_exposure import RELEASE
from diverse_dag_training_input import TrainingInput,check
from prepare_diverse_dag_visit_course import OUT


def main():
    registered=TrainingInput(OUT, RELEASE)
    audit=s0.OUT/'diverse-dag-twohop-independent-20261202-v1/6000-visits.json'
    check(s0.sha(audit)=='e2f8dd11b08dce924d834bbd4fb485019de23e1b61674b2c2a8f6670a188a3e7','independent proof differs')
    members={'course/'+p.relative_to(OUT).as_posix():p for p in sorted(OUT.rglob('*')) if p.is_file()}
    members.update({'replay/'+name:RELEASE/name for name in ('replay-120.bin','teachers-144.bin')})
    members.update({'proof/'+name:RELEASE/name for name in ('real-component-preflight.json','replay-name-exposure.json')})
    members.update({'proof/independent-visits.json':audit,'diverse_dag_training_input.py':Path(__file__).with_name('diverse_dag_training_input.py'),
                    'visit_premise_loss.py':s0.OUT/'per-visit-premise-first-ce-engine-20261202-v1/engine/visit_premise_loss.py'})
    archive=RELEASE/'diverse-dag-training-input-v1.tar.xz';check(not archive.exists(),'archive already frozen')
    with lzma.open(archive,'xb',preset=4) as stream,tarfile.open(fileobj=stream,mode='w|') as tar:
        for name,path in sorted(members.items()):
            meta=tarfile.TarInfo(name);meta.size=path.stat().st_size;meta.mode=0o644
            with path.open('rb') as f:tar.addfile(meta,f)
    hashes={k:s0.sha(p) for k,p in members.items()};recovered={}
    with tarfile.open(archive,'r|xz') as tar:
        for member in tar:
            check(member.name not in recovered and member.isfile(),'duplicate archive member')
            with tar.extractfile(member) as f:
                digest=hashlib.sha256()
                for chunk in iter(lambda:f.read(1<<20),b''):digest.update(chunk)
                recovered[member.name]=digest.hexdigest()
    check(hashes==recovered and len(registered.draw(6000)[0])==144,'archive differs')
    save(RELEASE/'delivery.json',dict(artifact=archive.name,sha256=s0.sha(archive),bytes=archive.stat().st_size,
         files=hashes,training_started=False,deployment=False,usage='python diverse_dag_training_input.py --course course --traces replay --step 1'))
    print(s0.sha(archive),archive.stat().st_size,flush=True)


if __name__=='__main__':main()
