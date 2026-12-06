import copy,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];REPO=ROOT.parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from course_row_contract import convert,sha,canonical
from course_quality_rules import analyze
source=REPO/'data/legacy-tools-unified-v1/eval.opened-retention100.jsonl'
expected='10844c02e1cbdc4ea16251b2c3618eada21ca5e3c74d5cfc628b894632acf08f'
if sha(source)!=expected:raise ValueError('opened tool panel source drift')
out=ROOT/'evaluation/tools.closedloop.opened100.jsonl'
with out.open('x',encoding='utf-8') as stream:
    for line,text in enumerate(source.read_text(encoding='utf-8').splitlines(),1):
        original=json.loads(text)
        row,_=convert(original,{'pool':'tools','path':str(source),'sha256':expected,'replay_class':'old'},line)
        result=analyze(row)
        if result['quarantine']:raise ValueError('tool eval source failed mechanical checks')
        row=result['row'];row['tool_schemas']=json.loads(row['wire_messages'][0]['content'])['tools']
        for key in ('execution_fixtures','evaluation_user_events','oracle_trace','expected_calls','expected_stop'):
            if key in original:row[key]=copy.deepcopy(original[key])
        row['evaluation_scope']='previously opened retention; real offline executor results; not live services'
        stream.write(canonical(row)+'\n')
print(canonical({'rows':line,'sha256':sha(out),'source_sha256':expected}))
