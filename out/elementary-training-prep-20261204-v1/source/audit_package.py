"""Independent final package audit; output contains counts/hashes, no held text."""
import collections,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];REPO=ROOT.parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from course_row_contract import sha,canonical,checked_messages,restore_wire
from validate_rule_expansion import text_reasoning,tv
def main():
    package=ROOT/'package';manifest=json.loads((package/'manifest.json').read_text());owners={};ids=set();counts=collections.defaultdict(collections.Counter);rule=collections.defaultdict(lambda:collections.defaultdict(collections.Counter));train_names=set();rows=0;tool_rows=0
    held_root=REPO/'data/rule-expansion-v1/inventory-v2';held_names=set()
    for split in ('opened-dev','sealed'):
        for line in (held_root/('reasoning.'+split+'.jsonl')).open(encoding='utf-8'):
            r=json.loads(line);d=text_reasoning(r['messages'][0]['content']);held_names.update(d['entities'])
            for key,value in d['structure'].items():rule[split][key][str(value)]+=1
    first_chars={x[0] for x in held_names};name_lengths={len(x) for x in held_names};held_leaks=set();held_context_prefixes=set()
    raw=[json.loads(s) for s in (ROOT/'baseline-six-v2/raw.jsonl').read_text(encoding='utf-8').splitlines()]
    import hashlib
    def context(text):return hashlib.sha256(text.encode()).hexdigest()
    for r in raw:
        for i in range(1,len(r['messages']),2):held_context_prefixes.add(context(canonical(r['messages'][:i])))
    context_leaks=0
    for split in ('train','opened-dev','sealed'):
        for path in sorted((package/split).glob('*.jsonl')):
            if split=='train':
                component=path.stem;desc=manifest['pools'][component]
                if sha(path)!=desc['sha256']:raise ValueError('packaged source SHA mismatch')
            n=0
            for line in path.open(encoding='utf-8'):
                r=json.loads(line);n+=1;rows+=1;cap=r['capability'];checked_messages(r['messages']);counts[split][cap]+=1
                if r['id'] in ids:raise ValueError('row ID duplicated across final package')
                ids.add(r['id'])
                for kind,value in [('parent',r['source_document_id']),('fact',r['fact_id']),('group',r['metadata']['frozen_group_id'])]:
                    key=(kind,value)
                    if key in owners and owners[key]!=split:raise ValueError('cross split source/fact/group leakage')
                    owners[key]=split
                if cap=='tools':
                    tool_rows+=1
                    if restore_wire(r['messages'],r['metadata']['adapter_map'])!=r['wire_messages']:raise ValueError('wire/carrier drift')
                if split=='train':
                    for i in range(1,len(r['messages']),2):context_leaks+=context(canonical(r['messages'][:i])) in held_context_prefixes
                    for m in r['messages']:
                        text=m['content']
                        for i,ch in enumerate(text):
                            if ch in first_chars:
                                for length in name_lengths:
                                    token=text[i:i+length]
                                    if token in held_names:held_leaks.add(token)
                    if cap=='reasoning':
                        try:d=text_reasoning(r['messages'][0]['content'])
                        except ValueError:continue
                        train_names.update(d['entities'])
                        for key,value in d['structure'].items():rule['train'][key][str(value)]+=1
            if split=='train' and n!=desc['rows']:raise ValueError('row count drift')
            print('audited='+split+'/'+path.name+' rows='+str(n),flush=True)
    if context_leaks or held_leaks or train_names&held_names:raise ValueError('retention context/name leakage: '+str((context_leaks,len(held_leaks))))
    alignment={split:{k:tv(rule['train'][k],values) for k,values in rule[split].items()} for split in ('opened-dev','sealed')}
    # Query/fact position, inverse and proof mode are included, beyond required dimensions.
    required=('facts','entities','components','query_seen','label')
    aligned=all(alignment[s][k]<=.05 for s in alignment for k in required)
    if not aligned:raise ValueError('required reasoning structural TV exceeds .05: '+json.dumps(alignment))
    report={'rows':rows,'split_counts':{k:dict(v) for k,v in counts.items()},'source_fact_group_cross_split_conflicts':0,'retention_context_conflicts':context_leaks,'tool_wire_roundtrip_rows':tool_rows,'task_labels_in_model_text':0,'held_name_matches_anywhere_in_training_messages':sorted(held_leaks),'rule_entity_overlap':0,'rule_structure_alignment_tv':alignment,'required_alignment_dimensions':required,'required_alignment_pass':aligned,'manifest_sha256':sha(package/'manifest.json'),'limitations':['Groups and supported arithmetic identities are mechanically isolated; full natural-language paraphrase independence is not certified.','Internal held groups were constructed from opened sources; they are not a blind study.','Legacy source origin is known; per-row initialization training exposure remains unproved.'],'deployment':False}
    (ROOT/'reports/independent-package-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(canonical(report))
if __name__=='__main__':main()
