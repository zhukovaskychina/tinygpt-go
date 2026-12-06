"""Frozen, population-weighted fit/novel algorithm panels; no sealed read."""
import argparse,collections,hashlib,importlib.util,json,math,shutil
from fractions import Fraction
from pathlib import Path
SEED=20261205
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def sample_strata(groups,minimum=20):
 if not groups or any(not values for values in groups.values()):raise ValueError('empty support')
 total=sum(map(len,groups.values()));n=max(minimum,len(groups))
 if n>total:raise ValueError('sampling would require replacement')
 ideal={k:Fraction(n*len(v),total) for k,v in groups.items()};quota={k:max(1,int(ideal[k])) for k in groups}
 while sum(quota.values())>n:
  choices=[k for k in groups if quota[k]>1];k=max(choices,key=lambda k:(Fraction(quota[k])-ideal[k],k));quota[k]-=1
 while sum(quota.values())<n:
  choices=[k for k in groups if quota[k]<len(groups[k])];k=max(choices,key=lambda k:(ideal[k]-quota[k],k));quota[k]+=1
 return {k:sorted(v,key=lambda r:hashlib.sha256(f'{SEED}:{r["fact_id"]}'.encode()).hexdigest())[:quota[k]] for k,v in groups.items()}
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--data',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);a=ap.parse_args()
 if a.out.exists():raise FileExistsError(a.out)
 manifest=a.data/'manifest.json';m=json.loads(manifest.read_text(encoding='utf8'));validator=a.data/m['source_snapshot']/'validate_elementary_algorithm_math.py'
 assert sha(validator)==m['source_code_sha256'][validator.name]
 spec=importlib.util.spec_from_file_location('frozen_algorithm_validator',validator);v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
 inputs=[manifest,validator,a.data/'train.jsonl',a.data/'dev.jsonl',Path(__file__)];before={str(p.resolve()):sha(p) for p in inputs};grouped=collections.defaultdict(lambda:collections.defaultdict(list));cases=[];profiles={}
 for split in ('train','dev'):
  with (a.data/(split+'.jsonl')).open(encoding='utf8') as f:
   for row in map(json.loads,f):
    primitive,view,answer,operands,measures=v.checked_row(row);family=primitive[0];cohort=row['metadata']['cohort'];profile=v.joint_profile(operands,measures)
    grouped[split,view,cohort,family][profile].append(row)
 # Match the ACTUAL full source by explicit population weights; raw panel rows are separately reported.
 panel_mass=collections.defaultdict(Fraction);full_mass=collections.defaultdict(Fraction);panel_profiles=collections.defaultdict(lambda:collections.defaultdict(Fraction));population=collections.Counter()
 for (split,view,cohort,family),cells in grouped.items():
  if split=='train':population[view,cohort]+=sum(map(len,cells.values()))
 for view in ('natural','proof'):
  cap='math' if view=='natural' else 'cot';families=sorted({key[3] for key in grouped if key[0]=='train' and key[1]==view})
  for family in families:
   train=grouped['train',view,'common_domain',family];dev=grouped['dev',view,'common_domain',family]
   if set(train)!=set(dev):raise ValueError('novel support mismatch')
   if v.profile_tv({k:len(x) for k,x in train.items()},{k:len(x) for k,x in dev.items()})>.05:raise ValueError('source common-domain TV gate')
   for label,selected,source_split,cohort in [('common_fit',sample_strata(train),'train','common_domain'),('common_new',dev,'dev','common_domain')]+([('seen_low_fit',sample_strata(grouped['train',view,'fit_cohort',family]),'train','fit_cohort')] if ('train',view,'fit_cohort',family) in grouped else []):
    panel='core_math_'+label+'_'+cap;population_cells=grouped['train',view,cohort,family]
    for profile,chosen in selected.items():
     metric=Fraction(len(population_cells[profile]),population[view,cohort]*len(chosen));full=Fraction(len(population_cells[profile]),8000*len(chosen)) if label!='common_fit' else Fraction(0)
     for row in chosen:
      scope='Opened novel mathematical facts; source-family historical and ancestor split exclusion verified' if label=='common_new' else 'Taught-row fit only; no unseen-rule claim'
      case=dict(id=panel+':'+row['id'],panel=panel,category=family,family=family,source_id=row['fact_id'],scope=scope,messages=row['messages'],expected=row['messages'][-1]['content'],oracle_kind='reference',oracle=None,maximum=768,rolling=False,source_row=row,source_partition=source_split,source_sha256=before[str((a.data/(source_split+'.jsonl')).resolve())],algorithm_joint_profile=profile,population_metric_weight=float(metric),full_source_matrix_weight=float(full),full_source_weight_scope='Only common_new + seen_low_fit combine into the full source matrix; fitted common panel is separate',cohort=cohort)
      cases.append(case);panel_mass[panel]+=metric;full_mass[cap]+=full;panel_profiles[panel][family+'/'+profile]+=metric
 for panel,mass in panel_mass.items():assert mass==1,(panel,mass)
 assert set(full_mass)=={'math','cot'} and all(x==1 for x in full_mass.values())
 for cap in ('math','cot'):
  assert panel_profiles['core_math_common_fit_'+cap]==panel_profiles['core_math_common_new_'+cap]
 assert len(cases)==len({c['id'] for c in cases})
 assert before=={p:sha(p) for p in before},'source changed'
 a.out.mkdir(parents=True);snapshot=a.out/'source-snapshot';snapshot.mkdir();shutil.copyfile(validator,snapshot/validator.name);shutil.copyfile(__file__,snapshot/Path(__file__).name)
 path=a.out/'cases.jsonl'
 with path.open('x',encoding='utf8') as f:
  for case in sorted(cases,key=lambda c:c['id']):f.write(json.dumps(case,ensure_ascii=False,separators=(',',':'))+'\n')
 report=dict(version='elementary-core-math-acceptance-v1',seed=SEED,cases_sha256=sha(path),rows=len(cases),panels=dict(collections.Counter(c['panel'] for c in cases)),source_inputs=before,panel_weight_totals={k:float(x) for k,x in panel_mass.items()},full_source_matrix_weight_totals={k:float(x) for k,x in full_mass.items()},common_fit_to_new_population_weighted_joint_TV=dict(math=0.,cot=0.),source_known_low_fraction=.075,maximum=768,sealed_opened=False,student_updates=0,deployment=False,limitations=['This is an opened development/fit panel, not a blind held-out assessment.','Raw unweighted counts, per-family results, conditional-common weighted results, and mixed known/novel weighted matrix must be reported separately.','Source common joint strata are matched using declared population weights, not by claiming all raw sampled rows have the same distribution.','Only common_new counts as novel rule transfer; seen_low_fit and common_fit are memorization/fitting checks.','Reference exactness is only a strict certificate/lower bound; independent final-value and full-step validity must be checked.','Baseline and candidate both use the same 768-token limit; old96-token math panel is retained separately.'])
 (a.out/'manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(dict(rows=len(cases),panels=report['panels'],manifest_sha256=sha(a.out/'manifest.json')),ensure_ascii=False))
if __name__=='__main__':main()
