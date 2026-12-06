"""Verify task-owned frozen inputs. Training requires explicit --train."""
import argparse,hashlib,json,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def main():
    from datetime import datetime
    print('preflight_started_at='+datetime.now().astimezone().isoformat(timespec='seconds'),flush=True)
    ap=argparse.ArgumentParser();ap.add_argument('--train',action='store_true');ap.add_argument('--inputs',default='frozen-inputs-v2.json');ap.add_argument('--config',default='training-config-v2.json');args=ap.parse_args()
    freeze=json.loads((ROOT/args.inputs).read_text(encoding='utf-8'));config=json.loads((ROOT/args.config).read_text(encoding='utf-8'))
    for relative,expected in freeze['files'].items():
        path=(ROOT/relative).resolve()
        if not path.is_relative_to(ROOT.resolve()) or sha(path)!=expected:raise ValueError('frozen input changed: '+relative)
    manifest=json.loads((ROOT/config['manifest']).read_text(encoding='utf-8'))
    from train_source_components import configure
    import train_comprehensive_course as core
    configure(manifest)
    actual=core.budget_plan({k:v['rows'] for k,v in manifest['pools'].items()},None,config['steps'],core.POOL_MEAN_MODE)
    if actual!=manifest['plan']:raise ValueError('frozen schedule differs from actual adapter plan')
    budget=manifest['student_budget'];cfg=dict(budget['student_config'],gelu=budget['gelu'])
    core.validate_formal_gate(manifest,manifest['gate_semantic_content_characters'],cfg,budget['actual_student_parameters'])
    if manifest.get('deployment') is not False or config.get('deployment') is not False:raise ValueError('deployment must remain false')
    if any(not 1<=p['epochs']<=2 for p in actual['pools'].values()):raise ValueError('finite row exposure violated')
    print('frozen_preflight=passed files='+str(len(freeze['files']))+' steps='+str(config['steps'])+' macro_batch='+str(actual['batch'])+' student_updates=0',flush=True)
    if not args.train:return
    destination=ROOT/config['training_output']
    if destination.exists():raise FileExistsError('refusing an existing training output directory')
    command=[sys.executable,'-u',str(ROOT/'scripts/train_source_components.py'),'--manifest',str(ROOT/config['manifest']),'--init',str(ROOT/config['init']),'--persona',str(ROOT/config['persona']),'--out',str(destination)]
    for key in ('steps','microbatch','lr','answer-aux-weight','seed','log-every','save-every'):command.extend(['--'+key,str(config[key])])
    # No detached process or student update occurs without the explicit flag.
    os.execv(sys.executable,command)
if __name__=='__main__':main()
