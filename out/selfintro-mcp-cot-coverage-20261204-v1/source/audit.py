"""Final source readback, type/trace checks, hashes and explicit coverage scope."""
from collections import Counter
import json
from pathlib import Path
from prepare import ROOT,dumps,sha,rowcheck,validate_extra,now
from mcp_course import validate as validate_mcp
from persistent_memory import validate as validate_memory
from comparison_remainder import validate as validate_explained
from validate_rule_expansion import validate_row
SOURCES=[('selfintro','prepared-v3/selfintro.jsonl'),('new_short_traces','prepared-v3/new-short-traces.jsonl'),('existing_selected_traces','prepared-v3/existing-verified-traces.selected.jsonl'),('derived_comparison_remainder','comparison-remainder/explained-comparison-remainder.jsonl'),('mcp_tools','mcp-v2/mcp-read-memory-tools.jsonl'),('registered_tool_dialogues','discovery/registered-tool-dialogues.jsonl'),('cross_session_memory','persistent-memory/cross-session-memory.jsonl')]
def main():
    files=[];seen=set();duplicates=0;total=0;maxlen=0;roles=Counter();contentchars=0
    for name,relative in SOURCES:
        path=ROOT/relative;counts=Counter();n=0;cap=Counter();duplicate_here=0
        for line in path.open(encoding='utf-8'):
            r=json.loads(line);rowcheck(r);n+=1;total+=1;counts[r['category']]+=1;cap[r['capability']]+=1
            for m in r['messages']:roles[m['role']]+=1;contentchars+=len(m['content'])
            maxlen=max(maxlen,sum(len(m['content'])+3 for m in r['messages'])+100)
            signature=dumps(r['messages'])
            if signature in seen:duplicate_here+=1;duplicates+=1
            seen.add(signature)
            if name=='new_short_traces':validate_extra(r)
            elif name=='existing_selected_traces':validate_row(r)
            elif name=='derived_comparison_remainder':validate_explained(r)
            elif name in ('mcp_tools','registered_tool_dialogues'):validate_mcp(r)
            elif name=='cross_session_memory':validate_memory(r)
        files.append({'name':name,'path':relative,'rows':n,'sha256':sha(path),'categories':dict(counts),'capabilities':dict(cap),'exact_duplicate_messages_against_previous':duplicate_here})
        print('verified_source='+name+' rows='+str(n),flush=True)
    if duplicates:raise ValueError('cross-file exact duplicates: '+str(duplicates))
    report={'status':'prepared-candidates-not-final-training-admission','finished_at':now(),'files':files,'rows':total,'selfintro_rows':1200,'mcp_and_memory_rows':8018,'short_trace_rows':27000,'existing_or_same_fact_derived_trace_rows':24000,'new_short_trace_rows':3000,'message_roles':dict(roles),'message_content_characters_including_tool_schema_and_carriers':contentchars,'max_conservative_encoded_length':maxlen,'final_student_encoder_checked':False,'global_old_corpus_dedup_checked':False,'global_split_checked':False,'student_training_started':False,'deployment':False,'source_code_sha256':{p.name:sha(p) for p in (ROOT/'source').glob('*.py')},'limits':['not a certificate of student capabilities','profile statements describe learning scope, not guaranteed accuracy','MCP tools/list and persistence are offline fixtures, not a live MCP agent implementation','existing traces and same-fact derivatives are not additional independent facts','raw messages include schema/carrier overhead; not 40M unique semantic token proof']}
    with (ROOT/'coverage-manifest.json').open('x',encoding='utf-8') as f:f.write(dumps(report)+'\n')
    print(dumps({k:v for k,v in report.items() if k not in ('files','source_code_sha256')}))
if __name__=='__main__':main()
