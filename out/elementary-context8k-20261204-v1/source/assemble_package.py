import collections,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OLD=ROOT.parents[1]/'out/elementary-training-prep-20261204-v1'
sys.path.insert(0,str(ROOT/'scripts'))
from course_row_contract import sha,canonical,checked_messages,restore_wire
from course_quality_rules import analyze
from course_content_budget import ContentAudit,student_budget
from train_context8k import configure
import train_comprehensive_course as core
old=json.loads((OLD/'package/manifest.training-v2.json').read_text());long=json.loads((ROOT/'long-course-v2/manifest.json').read_text());audit=ContentAudit();group_owner={};names={s:set() for s in ('train','opened-dev','sealed')};quarantine=[]
for key,desc in long['files'].items():
    split=key.split('.',1)[1];path=ROOT/desc['path']
    if sha(path)!=desc['sha256']:raise ValueError('long source SHA changed')
    for line,text in enumerate(path.open(encoding='utf-8'),1):
        row=json.loads(text);checked_messages(row['messages']);group=row['source_document_id']
        if group in group_owner and group_owner[group]!=split:raise ValueError('long parent crossed split')
        group_owner[group]=split
        if row['capability']=='tools':
            if restore_wire(row['messages'],row['metadata']['adapter_map'])!=row['wire_messages']:raise ValueError('long tool round trip')
            result=analyze(row)
            if result['quarantine']:quarantine.append({'file':key,'line':line,'findings':result['findings']})
        import re
        for message in row['messages']:names[split].update(re.findall(r'成员[tds]\d+',message['content']))
        if split=='train':audit.add(row)
if quarantine:raise ValueError('long tool row checks failed '+canonical(quarantine[:2]))
if any(names[a]&names[b] for a in names for b in names if a<b):raise ValueError('long name pools overlap')
pools={k:{**v,'path':'../../elementary-training-prep-20261204-v1/package/'+v['path']} for k,v in old['pools'].items()}
weights={k:v for k,v in old['component_weights'].items() if k.endswith('.old') or k=='knowledge.new'}
other=[k for k in old['pools'] if k.endswith('.new') and k!='knowledge.new'];denom=sum(old['component_weights'][k] for k in other)
weights.update({k:.24*old['component_weights'][k]/denom for k in other})
for cap,weight in [('reading',.08),('user_state',.12),('tools',.04)]:
    key=cap+'.long.new';d=long['files'][cap+'.train'];pools[key]={**d,'path':'../'+d['path']};weights[key]=weight
prior={}
for k,d in old['pools'].items():
    path=ROOT/'prior'/(k+'.exposure.u8');data=path.read_bytes()
    if len(data)!=d['rows'] or max(data)>1:raise ValueError('prior exposure/source inventory mismatch')
    prior[k]={'path':'../prior/'+path.name,'sha256':sha(path),'rows':len(data),'visits':sum(data)}
m={'schema':'balanced-course-package-v2','curriculum_layout':'source-components-context8k-v1','training_mode':core.POOL_MEAN_MODE,'pools':pools,'component_weights':weights,'source_registry':{**old['source_registry'],**long['source_registry']},'prior_exposures':prior,'content_characters':old['content_characters']+audit.report()['content_characters'],'gates_passed':False,'deployment':False,'replay_ratio':.4,'excluded_categories':[],'student_budget':student_budget(dict(old['student_budget']['student_config'],context=8192,gelu=True))}
configure(m);m['plan']=core.budget_plan({k:v['rows'] for k,v in pools.items()},None,512,core.POOL_MEAN_MODE)
(ROOT/'package/manifest.candidate.json').write_text(json.dumps(m,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
(ROOT/'reports/long-course-audit.json').write_text(json.dumps({'rows':sum(v['rows'] for v in long['files'].values()),'source_groups':len(group_owner),'cross_split_parent_conflicts':0,'cross_split_names':0,'quarantined_rows':quarantine,'length_distribution':long['lengths'],'semantic_content':audit.report(),'base_original_train_rows_retained':sum(v['rows'] for v in old['pools'].values()),'total_train_rows':sum(v['rows'] for v in pools.values()),'plan':m['plan'],'deployment':False},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(canonical({'rows':sum(v['rows'] for v in pools.values()),'macro_batch':m['plan']['batch'],'parameters':m['student_budget']['actual_student_parameters'],'long_rows':1536,'base_rows_retained':545008}))
