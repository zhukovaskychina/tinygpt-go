"""Prepare one new comprehensive snapshot; never submit a training process."""
import argparse,array,copy,hashlib,json,math,shutil,sys
from pathlib import Path
from core_optimization_plan import SOURCES,integrate_weights
from typed_exposure_schedule import make_plan

REPO=Path(__file__).resolve().parents[1]
BASE=REPO/'out/elementary-learning-unit-repair-20261205-v1'
def sha(path):
 with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(path):return json.loads(Path(path).read_text(encoding='utf8'))
def save(path,value):
 with Path(path).open('x',encoding='utf8') as f:json.dump(value,f,ensure_ascii=False,indent=2)
def local(remote):
 if not remote.startswith('/root/autodl-tmp/'):raise ValueError('unexpected source location')
 result=REPO/'out'/remote.removeprefix('/root/autodl-tmp/')
 if not result.exists() and 'elementary-unified-repair-20261204-v1/student-training-v1/' in remote:
  result=REPO/'out/elementary-unified-repair-20261204-v1/closing-evidence-v1/student-training-v1'/Path(remote).name
 return result
def main():
 p=argparse.ArgumentParser();p.add_argument('--data',type=Path,required=True);p.add_argument('--math-source',type=Path);p.add_argument('--context-source',type=Path);p.add_argument('--tool-variants',type=Path,required=True);p.add_argument('--admission',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
 if a.out.exists():raise FileExistsError(a.out)
 admission=load(a.admission)
 if admission.get('ready') is not True or admission.get('source_scope')!='elementary-core-reviewed-sources-v1':raise ValueError('reviewed source admission required')
 for path,digest in admission['files'].items():
  if sha(path)!=digest:raise ValueError('source admission identity changed: '+path)
 source_dirs=dict(math=a.math_source or a.data/'math',context=a.context_source or a.data/'context')
 if not all(str((source_dirs[k]/'manifest.json').resolve()) in admission['files'] for k in ('math','context')):raise ValueError('admission does not bind both actual source manifests')
 if admission['files'].get(str(a.tool_variants.resolve()))!=sha(a.tool_variants):raise ValueError('tool variants are not bound to reviewed source admission')
 tool_variants=load(a.tool_variants)
 if tool_variants['schema']!='elementary-core-tool-protocol-variants-v1' or set(tool_variants['pools'])!={'tools.new','tools.long.new','tools.numeric.supplement'}:raise ValueError('unexpected tool rewrite set')
 root=a.out.resolve();remote='/root/autodl-tmp/'+root.name
 for directory in ('scripts','tools','source','package/train','package/prior','package/scales','reports','reference'):(root/directory).mkdir(parents=True,exist_ok=True)
 for directory in ('scripts','tools'):
  for f in (BASE/directory).glob('*.py'):shutil.copyfile(f,root/directory/f.name)
 shutil.copyfile(REPO/'AGENTS.md',root/'reference/AGENTS.at-authorization.md');shutil.copyfile(a.admission,root/'reference/source-admission.json')
 for kind,folder in source_dirs.items():
  mirror=root/'reference/reviewed-sources'/kind;mirror.mkdir(parents=True)
  shutil.copyfile(folder/'manifest.json',mirror/'manifest.json');shutil.copyfile(folder/'train.jsonl',mirror/'train.jsonl');shutil.copytree(folder/'source-snapshot',mirror/'source-snapshot')
 mirror=root/'reference/reviewed-sources/tool-protocol';mirror.mkdir(parents=True);shutil.copyfile(a.tool_variants,mirror/'manifest.json')
 tool_validation=a.tool_variants.parent/'validation-v2/validation-receipt.json';tool_review=a.tool_variants.parent/'fresh-review-v2/report.json'
 for path in (tool_validation,tool_review):
  if admission['files'].get(str(path.resolve()))!=sha(path):raise ValueError('tool validation/review was not admitted')
 shutil.copyfile(tool_validation,mirror/'validation-receipt.json');shutil.copyfile(tool_review,mirror/'fresh-review.json')
 shutil.copytree(a.tool_variants.parent/'source',mirror/'original-source')
 shutil.copyfile(REPO/'scripts/prepare_core_tool_protocol_variants.py',mirror/'current-validator.py')
 shutil.copyfile(REPO/'scripts/run_core_optimization.py',root/'source/run_core_optimization.py')
 for name in ('core_optimization_plan.py','test_core_optimization_plan.py','prepare_core_optimization_experiment.py','verify_elementary_core_encoding.py','test_learning_unit_trainer.py','core_literal_slots.py','test_core_literal_slots.py','test_core_optimization_controller.py'):
  shutil.copyfile(REPO/'scripts'/name,root/'scripts'/name)
 # New verified literal slots are preserved; every unmarked historical row delegates unchanged.
 entry=root/'scripts/train_learning_units.py';text=entry.read_text(encoding='utf8')
 anchor='import train_comprehensive_course as core\n'
 assert text.count(anchor)==1
 text=text.replace(anchor,anchor+'from core_literal_slots import with_literal_slots\ncore.annotate_critical=with_literal_slots(core.annotate_critical)\n')
 entry.write_text(text,encoding='utf8')
 m=copy.deepcopy(load(BASE/'package/manifest.training.json'));weights=integrate_weights(m['pools'],m['component_weights']);priors={};addition={k:[] for k in SOURCES};rawsources={}
 for kind in ('math','context'):
  source=source_dirs[kind]/'train.jsonl';digest=sha(source);rawsources[kind]=dict(path=str(source.resolve()),sha256=digest)
  m['source_registry'][digest]=dict(path=str(source.resolve()),paths=[str(source.resolve())],replay_class='new')
  for line,text in enumerate(source.read_text(encoding='utf8').splitlines(),1):
   row=json.loads(text);original_sha=hashlib.sha256(json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest();selected=[]
   for key,spec in SOURCES.items():
    if spec['source']!=kind or spec['capability']!=row['capability']:continue
    if kind=='math' and spec['view']!=row['metadata']['view']:continue
    if kind=='context' and spec['family']!=row['metadata']['offline_family']:continue
    selected.append(key)
   if len(selected)!=1:raise ValueError('source row must enter exactly one capability pool')
   assert row['split']=='train' and row['training_ready'] is False
   row=copy.deepcopy(row);row['package_source']=dict(path=str(source.resolve()),sha256=digest,line=line,original_row_sha256=original_sha)
   row['training_ready']=True;row['readiness_scope']='Reviewed procedural sources mechanically admitted; no teacher/manual content quality certification or model capability claim.'
   addition[selected[0]].append(row)
 for key,rows in addition.items():
  if not rows:raise ValueError('empty added component '+key)
  path=root/'package/train'/(key+'.jsonl')
  with path.open('x',encoding='utf8') as f:
   for row in rows:f.write(json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n')
  m['pools'][key]=dict(path=remote+'/package/train/'+path.name,rows=len(rows),sha256=sha(path),capability=SOURCES[key]['capability'],replay_class='new')
  prior=root/'package/prior'/(key+'.u8');prior.write_bytes(bytes(len(rows)));m['prior_exposures'][key]=dict(path=remote+'/package/prior/'+prior.name,sha256=sha(prior))
  m['exposure_policies'][key]=dict(kind='context' if SOURCES[key]['capability']=='user_state' else 'rule',passes=1,ceiling=2)
 tool_proof=dict(pools={})
 for key,item in tool_variants['pools'].items():
  old=m['pools'][key];parent={name:old[name] for name in ('path','sha256')}
  if {name:item['parent'][name] for name in parent}!=parent or item['rows']!=old['rows'] or item['prior']['sha256']!=m['prior_exposures'][key]['sha256'] or item['objective_scales']!=old['objective_scales']:raise ValueError('tool rewrite changed parent/row/prior/scale inheritance')
  source=Path(item['path']);assert sha(source)==item['sha256'];path=root/'package/train'/(key+'.jsonl');shutil.copyfile(source,path)
  old.update(path=remote+'/package/train/'+path.name,sha256=sha(path))
  tool_proof['pools'][key]=dict(parent=parent,replacement={name:old[name] for name in ('path','sha256')},rows=old['rows'])
 save(root/'reference/tool-protocol-rewrite.json',tool_proof)
 for key,desc in m['prior_exposures'].items():
  path=root/'package/prior'/Path(desc['path']).name if key in SOURCES else local(desc['path'])
  if sha(path)!=desc['sha256']:raise ValueError('ancestral prior changed')
  priors[key]=path.read_bytes()
 m['component_weights']=weights;plan=make_plan({k:v['rows'] for k,v in m['pools'].items()},weights,m['exposure_policies'],priors,32)
 for key,desc in m['pools'].items():
  path=root/'package/scales'/(key+'.f64le')
  if key not in SOURCES:
   original=local(desc['objective_scales']['path']);assert sha(original)==desc['objective_scales']['sha256'];shutil.copyfile(original,path)
  else:
   vector=array.array('d',[1.]*desc['rows'])
   if sys.byteorder!='little':vector.byteswap()
   path.write_bytes(vector.tobytes());desc['objective_scales']=dict(dtype='float64-le',rows=desc['rows'],mode='row',mean_over_eligible=1.,whole_work_full_body_share=None)
  desc['objective_scales'].update(path=remote+'/package/scales/'+path.name,sha256=sha(path))
 # Recount complete semantic rows, including all unchanged teacher text, with the actual frozen accounting implementation.
 sys.path.insert(0,str(BASE/'scripts'));from course_content_budget import ContentAudit
 audit=ContentAudit();ids=set()
 for key,desc in m['pools'].items():
  path=root/'package/train'/Path(desc['path']).name if key in SOURCES else local(desc['path']);assert sha(path)==desc['sha256']
  with path.open(encoding='utf8') as f:
   for text in f:
    row=json.loads(text);assert row['id'] not in ids;ids.add(row['id']);audit.add(row)
 report=audit.report();m['content_characters']=report['content_characters'];m['plan']=plan;m['experiment']=root.name
 m['learning_unit_objective'].update(comparison='Integrated representation plus optimizer repair, NOT a single-variable experiment; sibling from989c with original frozen prior, not continuation of rejected candidate.',source_weights_unchanged=False,six_capability_weights_unchanged=True,teacher_prose_and_old_replay_unchanged=True,new_student_visits=plan['total_visits'],extra_epochs_authorized=False)
 m['core_optimization']=dict(schema='elementary-core-optimization-v1',source_admission_sha256=sha(a.admission),source_admission=remote+'/reference/source-admission.json',sources=rawsources,internal_transfers=SOURCES,batch=32,microbatch=32,max_microbatch_attention=268435456,seed=20261205,lr=.0003,answer_aux_weight=.5,critical_aux_weight=.5,stop_aux_weight=.25,clip=1.,dtype='fp32',log_every=250,observer_every=4096,ancestral_init_unchanged=True,existing_row_exposure_caps_unchanged=True,standalone_math_training=False,deployment=False)
 m['core_optimization']['tool_protocol_rewrite']=dict(path=remote+'/reference/tool-protocol-rewrite.json',sha256=sha(root/'reference/tool-protocol-rewrite.json'),pools=tool_proof['pools'])
 m['learning_unit_objective']['comparison']='Integrated representation, optimizer and controlled equivalent tool-protocol input repair; NOT single-variable. Same989c ancestor and frozen row priors; no failed-candidate ledger reset.'
 m['additional_acceptance']={}
 for label,folder in [('core-math',REPO/'out/elementary-core-math-acceptance-20261205-v1'),('core-context-names',REPO/'out/elementary-core-context-matched-20261205-v2/same-world-name'),('core-context-worlds',REPO/'out/elementary-core-context-matched-20261205-v2/independent-world')]:
  target=root/'package/evaluation'/label;shutil.copytree(folder,target);case_manifest=load(target/'manifest.json')
  assert sha(target/'cases.jsonl')==case_manifest['cases_sha256']
  m['additional_acceptance'][label]=dict(cases=remote+'/package/evaluation/'+label+'/cases.jsonl',cases_sha256=case_manifest['cases_sha256'],manifest=remote+'/package/evaluation/'+label+'/manifest.json',manifest_sha256=sha(target/'manifest.json'))
 recipes=root/'reference/case-builders';recipes.mkdir()
 for name in ('prepare_core_math_acceptance.py','test_core_math_acceptance.py','prepare_core_context_matched.py','test_core_context_matched.py'):
  shutil.copyfile(REPO/'scripts'/name,recipes/name)
 m['approval_scope']='User requested actual comprehensive repair. No cumulative-cap expansion; finite sibling experiment, all six jointly evaluated; deployment=false.'
 m['gates_passed']=True;m['formal_execution_authorized']=True
 save(root/'package/manifest.training.json',m);save(root/'reports/content-budget.json',report)
 save(root/'reports/preparation.json',dict(inventory=plan['total_inventory_rows'],active=sum(v['eligible_rows'] for v in plan['pools'].values()),visits=plan['total_visits'],steps=plan['steps'],batch=32,tail=plan['last_batch_rows'],base_manifest_sha256=sha(BASE/'package/manifest.training.json'),manifest_sha256=sha(root/'package/manifest.training.json'),source_admission_sha256=sha(a.admission),six_weights_unchanged=True,old_replay=.4,teacher_text_unchanged=True,existing_prior_unchanged=True,new_prior_zero_only_for_new_rows=True,deployment=False))
 print(json.dumps(dict(root=str(root),steps=plan['steps'],visits=plan['total_visits'],batch=32,tail=plan['last_batch_rows']),ensure_ascii=False))
if __name__=='__main__':main()
