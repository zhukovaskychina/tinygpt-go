"""Explicit finite old/new source components over the unchanged training core.

This adapter changes the experiment's inventory and fixed objective weights,
not the model, token loss, optimizer, decoder or production training defaults.
Each source component is independently finite: every row receives 1..2 visits.
"""
import json,math,sys
from pathlib import Path
import train_comprehensive_course as core

def configure(manifest):
    if manifest.get('curriculum_layout')!='source-components-v1':raise ValueError('explicit component layout required')
    weights=manifest['component_weights'];pools=manifest['pools']
    if set(weights)!=set(pools) or not weights:raise ValueError('component weights/inventories differ')
    if any(type(w) not in (int,float) or not math.isfinite(w) or w<=0 for w in weights.values()) or not math.isclose(sum(weights.values()),1,abs_tol=1e-12):raise ValueError('positive weights must sum to one')
    old={k:w for k,w in weights.items() if k.endswith('.old')}
    if set(old)!={c+'.old' for c in ('math','reasoning','dialogue','essay','tools','cot')}:raise ValueError('all six old capability components required')
    if not math.isclose(sum(old.values()),.4,abs_tol=1e-12) or any(not math.isclose(w,.4/6,abs_tol=1e-12) for w in old.values()):raise ValueError('old objective mass must be 40%, equal across six capabilities')
    if not math.isclose(weights.get('knowledge.new',0),.12,abs_tol=1e-12):raise ValueError('knowledge objective mass must stay at 12%')
    for k,v in pools.items():
        cap,origin=k.rsplit('.',1)
        if v.get('capability')!=cap or v.get('replay_class')!=origin or origin not in ('old','new'):raise ValueError('component identity differs from source provenance')
    # All referenced functions resolve these module globals at invocation time.
    # Only pool-mean mode is allowed, so legacy integer quotas are never used.
    core.BASE_QUOTAS={k:1 for k in weights};core.POOL_WEIGHTS=dict(weights)
    return dict(weights)

def main():
    argv=sys.argv[1:]
    if '--manifest' not in argv:raise ValueError('--manifest required')
    path=Path(argv[argv.index('--manifest')+1]);manifest=json.loads(path.read_text(encoding='utf-8'))
    if manifest.get('training_mode')!=core.POOL_MEAN_MODE:raise ValueError('source adapter only supports fixed finite component means')
    configure(manifest);core.main()
if __name__=='__main__':main()
