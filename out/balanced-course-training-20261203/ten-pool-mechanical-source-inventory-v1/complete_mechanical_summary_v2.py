import array,hashlib,json,sys
from collections import Counter,defaultdict
from datetime import datetime
from pathlib import Path
ROOT=Path.cwd();OUT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT/'scripts'))
from prompt_contract import normalize_training_messages
from course_content_budget import semantic_messages
canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(x):return hashlib.sha256(canon(x).encode()).hexdigest()
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rr(p):
 with Path(p).open(encoding='utf-8-sig') as f:
  for i,l in enumerate(f,1):
   if l.strip():yield i,json.loads(l)
def save(p,x):
 with Path(p).open('x',encoding='utf8') as f:f.write(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
inputs=json.loads((OUT/'inputs.candidate.json').read_text());summary=json.loads((OUT/'summary.json').read_text());table=summary['source_table'];stats=[];global_rows=set();global_chars=0;primary_counts=Counter();conversation_groups=defaultdict(set);primary_messages_seen=set()
for item in table:
 path=Path(item['path']);assert sha(path)==item['sha256'];selected=None
 if item.get('admission_line_index'):
  a=array.array('I');a.frombytes(Path(item['admission_line_index']).read_bytes());selected=set(a);item['admission_line_index_sha256']=sha(item['admission_line_index']);item['admission_line_index_byteorder']=sys.byteorder
 parents=Counter();facts=Counter();chars=semchars=supervised=admitted=0;firstpairs=Counter();within=set()
 for line,r in rr(path):
  if selected is not None and line not in selected:continue
  ms=normalize_training_messages(r['messages']);normalized=dict(r,messages=ms);signature=digest(ms)
  if signature in within:continue
  within.add(signature)
  # Existing mechanically rejected rows are represented by selected-line maps.
  if any('\n' in m['content'] or '\r' in m['content'] for m in ms):continue
  semantic=semantic_messages(normalized);n=sum(len(m['content']) for m in semantic)
  of,ff=item.get('origin_field'),item.get('fact_field')
  parent=str(r[of]) if of else 'source-question:'+digest(ms[0]['content'])
  fact=str(r[ff]) if ff else 'exact-question:'+digest(ms[0]['content'])
  parents[parent]+=1;facts[fact]+=1;admitted+=1;chars+=sum(len(m['content']) for m in ms);semchars+=n;supervised+=sum(len(m['content'])+1 for m in ms if m['role']=='assistant')+1
  if item['pool']=='dialogue':firstpairs[digest(ms[:2])]+=1
  if item['role']=='primary-candidate':
   key=digest([(m['role'],m['content']) for m in semantic])
   if key not in global_rows:global_rows.add(key);global_chars+=n
   primary_counts[item['pool']]+=1
   if item['pool']=='dialogue':conversation_groups[digest(ms[:2])].add(item['name']+':'+str(line))
 item.update(selected_candidate_rows=admitted,selected_candidate_message_characters=chars,selected_candidate_semantic_characters=semchars,selected_candidate_supervised_tokens=supervised,mapped_parent_count=len(parents),mapped_fact_count=len(facts),mapped_parent_reuse_histogram=dict(Counter(parents.values())),mapped_fact_reuse_histogram=dict(Counter(facts.values())),first_pair_group_count=len(firstpairs) if firstpairs else None)
 assert admitted==item['mechanical_candidate_rows'],(item['name'],admitted,item['mechanical_candidate_rows'])
 stats.append(dict(item));print('mapped='+item['name']+' rows='+str(admitted)+' parents='+str(len(parents))+' facts='+str(len(facts)),flush=True)
# Prior summary typo is superseded explicitly without changing its frozen bytes.
summary['chat'].update(known_new_ordinary_or_current_teacher=292,current_teacher_scenes=276,new_Belle_known_ordinary=16)
summary['parent_and_fact_mapping_erratum']='Profile raw field precedence/fallback was diagnostic; this v2 reports explicit per-source origin_field/fact_field mappings and admitted-line counts. Character source parent uses character, not fact-specific document_id.'
summary['source_table']=stats;summary['mechanical_total_without_essay']=dict(admitted_primary_rows=dict(primary_counts),global_unique_complete_semantic_rows=len(global_rows),global_deduplicated_semantic_characters=global_chars,source_schema_results_transport_excluded=True,all_content_quality_not_newly_audited=True,formal_selected_recipe=False)
summary['dialogue_first_pair_group_diagnostic']=dict(groups=len(conversation_groups),source_rows=sum(len(v) for v in conversation_groups.values()),repeated_groups=sum(len(v)>1 for v in conversation_groups.values()),max_rows_per_group=max(map(len,conversation_groups.values()),default=0),not_semantic_near_duplicate_certification=True)
raw_intervals={}
for name,scenario in summary['scenarios'].items():
 detail=json.loads((OUT/(name+'.finite-source-weight-intervals.json')).read_text());rows0=scenario['inventory_rows'];unique_old=sum(x['old'] for x in rows0.values());unique_total=sum(sum(x.values()) for x in rows0.values());values=[]
 for step in detail['all_steps']:
  low=high=total=0
  for k,p in step['pools'].items():
   n=p['rows'];old=p['old_source_rows'];extra=p['second_pass_rows'];low+=old+max(0,extra-(n-old));high+=old+min(extra,old);total+=p['visits']
  values.append((low/total,high/total))
 raw_intervals[name]=dict(unique_old_rows_9pools=unique_old,unique_rows_9pools=unique_total,unique_old_row_share_9pools=unique_old/unique_total,possible_committed_old_visit_share_9pools=[min(v[0] for v in values),max(v[1] for v in values)],denominator_note='raw row share normalized within9known pools; objective-source share in summary.scenarios uses frozen ten-pool weights and is NOT normalized to80%; essay source binding pending')
summary['raw_source_row_and_visit_share_intervals']=raw_intervals
summary['finished_at']=datetime.now().astimezone().isoformat();summary['supersedes_summary_sha256']=sha(OUT/'summary.json');summary['v2_no_source_content_edits']=True
pools={k:[] for k in inputs['pools'] if k!='essay'}
for item in stats:pools[item['pool']].append(item)
pools['essay']=inputs['pools']['essay'];inputs['pools']=pools;inputs['supersedes_inputs_sha256']=sha(OUT/'inputs.candidate.json')
save(OUT/'inputs.v2.candidate.json',inputs);save(OUT/'summary.v2.json',summary);save(OUT/'artifact-sha256.v2.json',{str(f.relative_to(OUT)):sha(f) for f in sorted(OUT.rglob('*')) if f.is_file()})
print(canon(dict(inputs_sha256=sha(OUT/'inputs.v2.candidate.json'),summary_sha256=sha(OUT/'summary.v2.json'),primary_rows=dict(primary_counts),semantic_characters=global_chars,row_intervals=raw_intervals)))
