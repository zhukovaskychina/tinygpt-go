"""Read a registered precomputed update for the ordinary S120 + direct12 + DAG12 experiment."""
import argparse
from hashlib import file_digest
import json
from pathlib import Path
import struct

COURSE_SHA = '1fcb4d7bd60cec2c014e59ba329803ba0a3776282080187719796056cda3aab7'
ORDER = ('expanded','mixed','role','binding','one','partner','hops2','echo','replay','supplement')
ROUTES = (None,'parent','chat','tools')
TOTAL = 6000


def sha(path):
    with path.open('rb') as f:
        return file_digest(f,'sha256').hexdigest()


def check(ok, reason):
    if not ok:raise ValueError(reason)


class TrainingInput:
    def __init__(self, course, traces):
        self.root=Path(course); traces=Path(traces)
        manifest=self.root/'manifest.json'
        check(sha(manifest)==COURSE_SHA,'course input lock differs')
        self.manifest=json.loads(manifest.read_bytes())
        for n, expected in self.manifest['files'].items():
            check(sha(self.root/n)==expected,'training member differs: '+n)
        self.rows=(traces/'replay-120.bin').read_bytes()
        self.routes=(traces/'teachers-144.bin').read_bytes()
        gates=json.loads((self.root/'sampler.json').read_bytes())['gates']
        check(len(self.rows)==TOTAL*600 and len(self.routes)==TOTAL*144,'incorrect trace lengths')
        import hashlib
        for node,want in gates.items():
            end=int(node)
            check(hashlib.sha256(self.rows[:end*600]).hexdigest()==want['old'] and
                  hashlib.sha256(self.routes[:end*144]).hexdigest()==want['teachers'],'replay prefix differs at '+node)
        with (self.root/'visits.jsonl').open('rb') as f:self.visits=list(map(json.loads,f))
        check(len(self.visits)==TOTAL*2, 'invalid scene count')

    def draw(self, step):
        """Random access with one-based step; reports (source folder key, row, frozen teacher role)."""
        check(type(step) is int and 1<=step<=TOTAL,'step outside registration')
        j=step-1; mask=self.routes[j*144:(j+1)*144]
        check(mask[120:]==bytes(24),'graph has a teacher route')
        old=[(ORDER[t],i,ROUTES[m]) for (t,i),m in zip(struct.iter_unpack('<BI',self.rows[j*600:(j+1)*600]),mask[:120],strict=True)]
        visits=self.visits[j*2:j*2+2]
        check([(v['step'],v['stage'],v['first_row_0based']) for v in visits]==[(step,'direct',j*24),(step,'twohop',j*24+12)],
              'scene order differs')
        return old+[('triad',i,None) for i in range(j*24,j*24+24)], visits, range(j*4,j*4+4)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--course',required=True,type=Path);p.add_argument('--traces',required=True,type=Path)
    p.add_argument('--step',required=True,type=int);a=p.parse_args()
    rows,visits,premises=TrainingInput(a.course,a.traces).draw(a.step)
    print(json.dumps({'step':a.step,'native_rows':rows,'scenes':[v['visit_scene'] for v in visits],
                      'optional_auxiliary_row_indices':list(premises)},ensure_ascii=False))
