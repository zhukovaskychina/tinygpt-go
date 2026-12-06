"""Offline rescoring of the three frozen, opened core acceptance panels."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import re
import sys
from types import ModuleType

MANIFEST_SHA = '54c14b44e979f0d8d46e8c0c778c4f1c17be7e4499e0a3ac0c4e440fc7b020a2'
MATH_SHA = '168121e9b86e7c9be0fad7cb2ae541561f1f2b6eece163d68d6b0f19f80c2d81'
CONTEXT_SHA = 'e8cf4bbbfafb47bf8fbe4ec1e8d2614d5136aec477f95316eec26658c42b7178'
CONTRACT_SHA = '830334b4fbb76990339a92e4f4ab27c6b4f3ad667bc9050f7deaa3f44c40647e'
LABELS = ('core-math', 'core-context-names', 'core-context-worlds')
TAGS = ('【对话】','【作文】','【解题】','【推理】','【工具】','【推导】')
STOPS = ('eos','newline')
METRICS = ('strict_reference','final_conclusion','complete_content','complete_gate')
NUMBER = r'[+-]?[0-9]+(?:\.[0-9]+|/[0-9]+)?'
TERMINAL_NUMBER = re.compile(rf'(?:答案[：:]|答案是|结果是|等于)?\s*(x\s*[=＝])?\s*({NUMBER})\s*([一-龯a-zA-Z²]*)[。]?')
FINAL_CLAUSE = re.compile(r'(?:[；;。\n]\s*)(?:所以)?(?:答案[：:]|答案是|结果是)\s*')
LOCATIONS = ('是','否','无法确定')


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def digest(obj):
    return hashlib.sha256(json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def read(path):
    return json.loads(Path(path).read_bytes())


def read_lines(path):
    with Path(path).open(encoding='utf-8') as stream:
        return [json.loads(line) for line in stream]


def frozen_module(path, expected):
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == expected, f'wrong frozen validator: {path}')
    module = ModuleType(path.stem)
    module.__file__ = str(path)
    exec(compile(raw,str(path),'exec'),module.__dict__)
    return module


class Verifiers:
    def __init__(self, course):
        base = course / 'reference/reviewed-sources'
        self.math = frozen_module(base/'math/source-snapshot/validate_elementary_algorithm_math.py',MATH_SHA)
        ctx = base/'context/source-snapshot'
        contract_module = frozen_module(ctx/'course_row_contract.py',CONTRACT_SHA)
        previous = sys.modules.get('course_row_contract')
        sys.modules['course_row_contract'] = contract_module
        try:
            self.context = frozen_module(ctx/'validate_elementary_core_context.py',CONTEXT_SHA)
        finally:
            if previous is None:
                del sys.modules['course_row_contract']
            else:
                sys.modules['course_row_contract'] = previous


def exact_result(family, first, second):
    a,b = Fraction(first), Fraction(second)
    if family in ('integer-add','decimal-add','fraction-add'):
        return a+b
    if family == 'integer-sub':
        return a-b
    if family in ('integer-mul','rectangle-area'):
        return a*b
    if family == 'integer-div':
        return a/b
    if family == 'linear-x':
        return b-a
    raise ValueError(f'unsupported family {family}')


def all_known(values):
    if False in values:
        return False
    return None if None in values else True


def contract(g):
    return bool(g['text'].strip() and g['stop'] in STOPS and not any(t in g['text'] for t in TAGS))


def generation(g, maximum):
    require(isinstance(g['text'],str) and g['stop'] in (*STOPS,'length_cap'), 'invalid generation')
    n = g['tokens']
    require(type(n) is int and g['effective_limit']==maximum, 'invalid token budget')
    require(n==maximum if g['stop']=='length_cap' else 0<=n<maximum, 'stop and token count disagree')


def verify_math_gold(c, v):
    q = c['messages'][0]['content']
    family,a,b,mode = v.parse_question(q)
    require(family==c['family'] and len(c['messages'])==2, 'question family or turn mismatch')
    answer,_,_ = v.verify_solution(family,a,b,c['expected'])
    value = exact_result(family,a,b)
    require(Fraction(answer.removesuffix('平方厘米'))==value, 'two arithmetic oracles disagree')
    return family,a,b,mode,value


def commutative_substep(validator, family, a, b, text):
    # Only commute the two integer addends of this exact proof substep. All other
    # characters, including the displayed result and the terminal answer, stay bound.
    label = {'linear-x':'验算','fraction-add':'分子相加'}.get(family)
    if not label:
        return None
    matches = list(re.finditer(rf'；{label}：([0-9]+)\+([0-9]+)=([0-9]+)(?=[，；])',text))
    if len(matches)!=1:
        return None
    match=matches[0]
    if int(match[1])+int(match[2])!=int(match[3]):
        return False
    reordered = text[:match.start(1)]+match[2]+'+'+match[1]+text[match.end(2):]
    try:
        validator.verify_solution(family,a,b,reordered)
    except (ValueError,ZeroDivisionError):
        return None
    return True


def math_content(c, parsed, text, validator):
    family,a,b,mode,expected = parsed
    # Only isolate an explicitly marked terminal clause. Never search for the gold number in prose.
    sep = '；答案：' in text
    final_clauses = list(FINAL_CLAUSE.finditer(text))
    tail = text[final_clauses[-1].end():] if final_clauses else text
    match = TERMINAL_NUMBER.fullmatch(tail.strip())
    numeric = final = simplest = None
    if match:
        variable,literal,unit = match.groups()
        try:
            numeric = Fraction(literal)==expected
        except (ValueError,ZeroDivisionError):
            numeric = False
        if family=='rectangle-area' and unit in ('平方厘米','cm²'):
            final = numeric
        elif family=='rectangle-area' and unit in ('','毫米','厘米','米'):
            final = False
        elif family!='rectangle-area' and not unit:
            final = numeric
        if family=='fraction-add':
            if '/' in literal:
                n,d=map(int,literal.split('/'))
                simplest=d>0 and math.gcd(n,d)==1
            else:
                simplest='.' not in literal
            if not simplest:
                final=False
        if variable and family!='linear-x':
            final = None
    values=dict(numeric_value=numeric,simplification_correct=simplest,final_conclusion=final)
    if final is False:
        return dict(values,complete_content=False,proof=None if not sep and mode=='natural' else False)
    if not final_clauses and match and final is not None:
        return dict(values,proof=False if mode=='proof' else None,complete_content=bool(final and mode=='natural'))
    proof = None
    diagnostic = None
    if sep:
        try:
            validator.verify_solution(family,a,b,text)
            proof = True
        except (ValueError,ZeroDivisionError) as err:
            diagnostic = str(err)
            # Only a numerical contradiction in a recognized trace establishes an incorrect proof.
            # A different derivation, order of commutative operands, or notation can require review.
            if str(err) in {
                'incorrect addition result or carry','incorrect borrow or subtraction column','wrong multiplication carry',
                'incorrect partial product','division remainder is wrong','wrong equivalent fraction',
            }:
                proof = False
            else:
                proof = commutative_substep(validator,family,a,b,text)
    return dict(values,proof=proof,complete_content=proof,
                canonical_process_diagnostic=diagnostic)


def context_gold(c, validator):
    observation = validator.validate(c['source_row'])
    require(observation['answer']==c['oracle_answer'] and observation['world_key']==c['actual_world_key']
            and observation['fact_key']==c['actual_fact_key'] and observation['family']==c['family']
            and observation['mode']==c['view'], 'context oracle or world mismatch')
    return observation


def context_turn(c, observation, index, text, validator):
    family, view = c['family'], c['view']
    question = c['messages'][2*index]['content']
    reference = c['messages'][2*index+1]['content']
    if text == reference:
        return dict(final_conclusion=True,proof=True if view=='proof' else None,complete_content=True)
    final = proof = content = None
    if family == 'copy' and 2*index+2 == len(c['messages']):
        # The actual query explicitly requires literal copying, including punctuation and case.
        final = content = False
    elif family in ('location','tracking'):
        boundaries=list(FINAL_CLAUSE.finditer(text))
        sep=bool(boundaries)
        answer=(text[boundaries[-1].end():] if sep else text).removesuffix('。')
        answer=re.sub('^(?:答案[：:]|答案是)','',answer,count=1)
        vocabulary = set(observation['critical_values']) | set(LOCATIONS)
        if answer in vocabulary:
            final = answer==observation['answer']
            if not final:
                content = False
            elif view=='direct' and not sep:
                content = True
            elif view=='proof' and not sep:
                proof = content = False
        if view=='proof' and final is False:
            proof = False
    elif family=='state' and question in validator.STATE_QUERIES:
        slot,old = validator.STATE_QUERIES[question]
        pattern = (validator.PREVIOUS if old else validator.CURRENT)[slot]
        prefix,suffix = pattern.split('{}')
        if text.startswith(prefix) and text.endswith(suffix) and reference.startswith(prefix):
            # The frozen validator has proved the reference from visible user turns.
            # A different string can still be a paraphrase, especially for places.
            value = text[len(prefix):-len(suffix)]
            pattern = dict(validator.STATE_FACTS)[slot]
            known = set()
            for msg in c['messages'][:2*index+1:2]:
                for clause in msg['content'].split('。'):
                    clause=re.sub('^(?:更正一下|刚才说错了)，','',clause)
                    if match := re.fullmatch(pattern,clause):
                        known.add(match[1])
            if value in known or (slot=='identifier' and re.fullmatch('[0-9]+',value)):
                final = content = False
    return dict(final_conclusion=final,proof=proof,complete_content=content)


def score_case(c, raw, validators):
    for key in ('id','panel','category','source_id','scope','expected'):
        require(raw[key]==c[key], f'{key} differs from frozen case')
    require(raw['case_sha256']==digest(c),'wrong case digest')
    msgs = c['messages']
    require(msgs==c['source_row']['messages'] and c['expected']==msgs[-1]['content'], 'case/source drift')
    family = c['family']
    is_math = family not in ('location','tracking','state','copy')
    oracle = verify_math_gold(c,validators.math) if is_math else context_gold(c,validators.context)
    rolling = c['rolling']
    if rolling:
        turns = raw['rolling_turns']
    else:
        require('rolling_turns' not in raw and len(msgs)==2,'unexpected nonrolling history')
        turns = [dict(turn_index=0,question=msgs[0]['content'],gold_reference=msgs[1]['content'],
                      history=raw['history'],generation=raw['generated'])]
    expected_n = len(msgs)//2
    require(0<len(turns)<=expected_n, 'wrong number of turns')
    history, scores = [], []
    for i,t in enumerate(turns):
        history.append(msgs[2*i])
        ref = msgs[2*i+1]['content']
        require(type(t['turn_index']) is int and t['turn_index']==i and t['question']==msgs[2*i]['content']
                and t['history']==history and t['gold_reference']==ref,'history or reference not bound to actual trajectory')
        g = t['generation']
        generation(g,c['maximum'])
        done = contract(g)
        require(done or i==len(turns)-1,'trajectory continued after an output violation')
        if not done:
            score = dict(final_conclusion=None,proof=None,complete_content=None)
        elif is_math:
            score = math_content(c,oracle,g['text'],validators.math)
        else:
            score = context_turn(c,oracle,i,g['text'],validators.context)
        score.update(turn_index=i,stop=g['stop'],complete_gate=done,
                     strict_reference=(g['text']==ref) if done else None)
        scores.append(score)
        history.append(dict(role='assistant',content=g['text']))
    last = turns[-1]
    require(last['generation']==raw['generated'] and last['history']==raw['history'], 'terminal raw mismatch')
    complete = len(turns)==expected_n and scores[-1]['complete_gate']
    if rolling:
        require(len(turns)==expected_n or not scores[-1]['complete_gate'], 'unexplained missing turns')
        require(raw['completed_dialogue'] is complete and raw['aborted_on_output_contract_violation'] is (not complete),
                'rolling completion flags disagree')
    whole = all_known([t['complete_content'] for t in scores]) if complete else None
    rec = dict(id=c['id'],panel=c['panel'],scope=c['scope'],family=family,view=c.get('view',c['source_row']['capability']),
               strict_reference=all(t['strict_reference'] for t in scores) if complete else None,
               final_conclusion=scores[-1]['final_conclusion'] if complete else None,
               proof=scores[-1]['proof'] if complete else None,
               complete_content=whole,whole_rolling=whole if rolling else None,rolling=rolling,
               numeric_value=scores[-1].get('numeric_value') if complete else None,
               simplification_correct=scores[-1].get('simplification_correct') if complete else None,
               complete_gate=complete,expected_turns=expected_n,observed_turns=len(scores),turns=scores,
               stop=last['generation']['stop'])
    for key in ('population_metric_weight','full_source_matrix_weight','pair_id'):
        if key in c:
            rec[key]=c[key]
    return rec


def index_rows(rows, key):
    mapping = {r[key]:r for r in rows}
    require(len(mapping)==len(rows),'duplicate IDs')
    return mapping


def require_same_ids(left,right):
    require(left.keys()==right.keys(),'missing or extra case IDs')


def check_turn_files(raw, separate):
    grouped = defaultdict(list)
    for t in separate:
        case_id = t['case_id']
        require(case_id in raw, 'unknown separate turn case ID')
        grouped[case_id].append({k:v for k,v in t.items() if k!='case_id'})
    for cid,r in raw.items():
        require(r.get('rolling_turns',[])==grouped.get(cid,[]),'separate turn file differs from row')


def verify_receipt(summary, model_sha, cases_sha, raw_sha):
    require(summary['status']=='finished' and summary['model_sha256']==model_sha and
            summary['cases_sha256']==cases_sha and summary['raw_sha256']==raw_sha and
            summary['student_updates']==0 and summary['deployment'] is False and summary['semantic_release_gate'] is False,
            'evaluation role, input, raw SHA or completion mismatch')


def buckets(rows, key):
    groups = defaultdict(list)
    for row in rows:
        groups[key(row)].append(row)
    return groups


def tally(rows, field, weight=None):
    counts = Counter()
    mass = defaultdict(list)
    for row in rows:
        state = {True:'true',False:'false',None:'unknown'}[row[field]]
        counts[state] += 1
        mass[state].append(row[weight] if weight else 1)
    weights = {state:math.fsum(mass[state]) for state in ('true','false','unknown')}
    total = math.fsum(weights.values())
    # Bounds use the full cohort. Unknown is never converted into a known incorrect response.
    return dict(n=len(rows),known=counts['true']+counts['false'],counts={k:counts[k] for k in weights},
                weight_basis=weight or 'one_per_row',total_mass=total,mass=weights,
                fraction_bounds=[weights['true']/total,(weights['true']+weights['unknown'])/total] if total else None)


def metrics(rows, weight=None):
    result = {m:tally(rows,m,weight) for m in METRICS}
    proof_rows = [r for r in rows if r['view'] in ('cot','proof')]
    if proof_rows:
        result['question_bound_proof']=tally(proof_rows,'proof',weight)
    math_rows = [r for r in rows if 'population_metric_weight' in r]
    if math_rows:
        result['numeric_value']=tally(math_rows,'numeric_value',weight)
    fractions=[r for r in math_rows if r['family']=='fraction-add']
    if fractions:
        result['simplification_correct']=tally(fractions,'simplification_correct',weight)
    rolling = [r for r in rows if r['rolling']]
    if rolling:
        result['whole_rolling']=tally(rolling,'whole_rolling')
        turns = [t for r in rolling for t in r['turns']]
        result['observed_turns']={m:tally(turns,m) for m in METRICS}
        result['requested_turns']=sum(r['expected_turns'] for r in rolling)
        result['observed_turn_stop_counts']=dict(Counter(t['stop'] for t in turns))
    return result


def summarize(rows):
    result = dict(stops=dict(Counter(r['stop'] for r in rows)),row_count=len(rows),raw=metrics(rows))
    result['by_panel_scope_view_family']={'/'.join(key):metrics(group) for key,group in
        buckets(rows,lambda r:(r['panel'],r['scope'],r['view'],r['family'])).items()}
    if rows and 'population_metric_weight' in rows[0]:
        result['within_panel_population']={}
        for key, group in buckets(rows,lambda r:r['panel']).items():
            require(math.isclose(math.fsum(r['population_metric_weight'] for r in group),1), 'bad panel weight')
            result['within_panel_population'][key] = dict(raw=metrics(group),weighted=metrics(group,'population_metric_weight'),
                by_family={f:metrics(gr,'population_metric_weight') for f,gr in buckets(group,lambda r:r['family']).items()})
        mixed = [r for r in rows if '_common_new_' in r['panel'] or '_seen_low_fit_' in r['panel']]
        result['full_source_mixed_new_and_known']={}
        for view,group in buckets(mixed,lambda r:r['view']).items():
            require(math.isclose(math.fsum(r['full_source_matrix_weight'] for r in group),1),'bad full-source weight')
            result['full_source_mixed_new_and_known'][view]=dict(raw=metrics(group),
                weighted=metrics(group,'full_source_matrix_weight'),
                by_family={f:metrics(gr,'full_source_matrix_weight') for f,gr in buckets(group,lambda r:r['family']).items()})
    else:
        pairs = []
        for (pid,view),group in buckets(rows,lambda r:(r['pair_id'],r['view'])).items():
            require(len(group)==2 and len({r['scope'] for r in group})==2,'missing or duplicated pair arm')
            left,right=group
            require(left['family']==right['family'] and left['panel']==right['panel'],'incompatible pair')
            p = dict(pair_id=pid,view=view,family=left['family'],panel=left['panel'])
            for m in METRICS:
                p[m] = all_known([left[m],right[m]]) if m=='complete_gate' or (left['complete_gate'] and right['complete_gate']) else None
            pairs.append(p)
        result['both_arms_same_pair_same_view']={'/'.join(key):{m:tally(group,m) for m in METRICS}
                for key,group in buckets(pairs,lambda r:(r['panel'],r['view'],r['family'])).items()}
    return result


def model_binding(course, role, manifest):
    if role=='init':
        return manifest['required_init']['sha256'], 'package/manifest.training.json'
    audit = read(course/'reports/completion-audit.json')
    require(audit['deployment'] is False and re.fullmatch('[0-9a-f]{64}',audit['checkpoint_sha256']) and
            audit['checkpoint_sha256']!=manifest['required_init']['sha256'],'invalid candidate completion identity')
    return audit['checkpoint_sha256'], 'reports/completion-audit.json'


def score_panel(course, role, label, manifest, model_sha, validators):
    base = course/'package/evaluation'/label
    run = course/f'{label}-{role}'
    paths = {'cases':base/'cases.jsonl','case_manifest':base/'manifest.json','raw':run/'raw.jsonl',
             'turns_raw':run/'turns.raw.jsonl','original_summary':run/'summary.json'}
    hashes = {k:sha(p) for k,p in paths.items()}
    contract_info = manifest['additional_acceptance'][label]
    desc = read(paths['case_manifest'])
    require(hashes['case_manifest']==contract_info['manifest_sha256'] and
            hashes['cases']==contract_info['cases_sha256']==desc['cases_sha256'], 'panel identity mismatch')
    summary = read(paths['original_summary'])
    verify_receipt(summary,model_sha,hashes['cases'],hashes['raw'])
    idx = course/'reports/evaluation-index.json'
    if idx.exists():
        receipt = read(idx)['evaluations'][f'{label}-{role}']
        for k,actual in [('summary_sha256',hashes['original_summary']),('cases_sha256',hashes['cases']),
                         ('raw_sha256',hashes['raw']),('raw_turns_sha256',hashes['turns_raw']),('model_sha256',model_sha)]:
            require(receipt[k]==actual, f'controller index mismatch {label}-{role}: {k}')
    cases = index_rows(read_lines(paths['cases']),'id')
    raw = index_rows(read_lines(paths['raw']),'id')
    require_same_ids(cases,raw)
    require(len(cases)==desc['rows'],'panel size mismatch')
    check_turn_files(raw,read_lines(paths['turns_raw']))
    scored = [score_case(c,raw[cid],validators) for cid,c in cases.items()]
    require(hashes=={k:sha(p) for k,p in paths.items()},'input changed during rescoring')
    return scored,dict(files={k:dict(path=str(paths[k]),sha256=v) for k,v in hashes.items()},
                       controller_index_verified=idx.exists(),limitations=desc['limitations'],**summarize(scored))


def write_json(path,obj):
    with path.open('x',encoding='utf8') as f:
        json.dump(obj,f,ensure_ascii=False,indent=2,allow_nan=False)
        f.write('\n')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--course',type=Path,required=True)
    ap.add_argument('--role',choices=('init','candidate'),required=True)
    ap.add_argument('--panel',choices=LABELS,action='append',help='One or more completed panels. Defaults to all three.')
    ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args()
    root=a.course.resolve()
    out=a.out.resolve()
    require(not out.is_relative_to(root),'write rescoring outside the frozen course')
    if out.exists():
        raise FileExistsError(out)
    manifest_path=root/'package/manifest.training.json'
    require(sha(manifest_path)==MANIFEST_SHA,'course manifest differs from the approved frozen course')
    manifest=read(manifest_path)
    model_sha,binding=model_binding(root,a.role,manifest)
    selected=a.panel or LABELS
    require(len(set(selected))==len(selected),'duplicate panel selection')
    validators=Verifiers(root)
    report=dict(schema='core-offline-acceptance-v2',role=a.role,model_sha256=model_sha,
                role_identity_source=binding,role_identity_source_sha256=sha(root/binding),
                course_manifest_sha256=MANIFEST_SHA,scorer_sha256=sha(Path(__file__)),
                validator_sha256=dict(math=MATH_SHA,context=CONTEXT_SHA,course_row_contract=CONTRACT_SHA),
                prior_summary_content_status='uncertified; legacy scores not used',
                interpretation='True is certified, False is refuted, null needs review or a completed response. '
                               'compare complete_gate, strict reference and complete content separately. '
                               'Only core_math_common_new measures novel math. Name pairs share the same world.',
                panels={},student_updates=0,deployment=False)
    all_rows={}
    for label in selected:
        all_rows[label],report['panels'][label]=score_panel(root,a.role,label,manifest,model_sha,validators)
    out.mkdir(parents=True,exist_ok=False)
    for label,rows in all_rows.items():
        p=out/(label+'.scored.jsonl')
        with p.open('x',encoding='utf8') as stream:
            for r in rows:
                stream.write(json.dumps(r,ensure_ascii=False,allow_nan=False)+'\n')
        report['panels'][label]['scored_sha256']=sha(p)
    report['finished_at']=datetime.now().astimezone().isoformat()
    write_json(out/'summary.json',report)
    print(json.dumps(dict(role=a.role,model_sha256=model_sha,panels=list(selected),out=str(out)),ensure_ascii=False))


if __name__=='__main__':
    main()
