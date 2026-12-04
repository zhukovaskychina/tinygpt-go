"""Offline exhaustive basic facts; supplementary coverage, not a full math course."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

SYMBOLS = {'add': '+', 'subtract': '-', 'multiply': '×', 'divide': '÷'}


def validate_fact(fact):
    a, b, answer, operation = (fact[k] for k in ('a', 'b', 'answer', 'operation'))
    valid = {'add': lambda: answer == a+b,
             'subtract': lambda: a >= b and answer == a-b,
             'multiply': lambda: answer == a*b,
             'divide': lambda: b > 0 and answer*b == a}
    if operation not in valid or not valid[operation]():
        raise ValueError(f'bad arithmetic gold: {fact}')


def facts():
    pools = [('add', a, b, a+b) for a in range(21) for b in range(21)]
    pools += [('subtract', a, b, a-b) for a in range(21) for b in range(a+1)]
    pools += [('multiply', a, b, a*b) for a in range(10) for b in range(10)]
    pools += [('divide', q*b, b, q) for q in range(10) for b in range(1, 10)]
    for operation, a, b, answer in pools:
        fact = dict(operation=operation, a=a, b=b, answer=answer)
        validate_fact(fact)
        yield fact


def row(fact, mode):
    operation, a, b, answer = (fact[k] for k in ('operation', 'a', 'b', 'answer'))
    expression = f'{a}{SYMBOLS[operation]}{b}'
    if mode == 'direct':
        question, response = f'请计算{expression}，只给结果。', f'{answer}。'
    elif mode == 'trace':
        question = f'请计算{expression}，写出简短的计算说明和结果。'
        if operation == 'add':
            explanation = f'把{a}和{b}合起来'
        elif operation == 'subtract':
            explanation = f'从{a}中去掉{b}'
        elif operation == 'multiply':
            explanation = f'{a}个{b}相加'
        else:
            explanation = f'因为{b}×{answer}={a}，所以{expression}={answer}'
        response = f'{explanation}，结果是{answer}。'
    else:
        question, response = f'{expression}的结果是多少？请只回答数值。', str(answer)
    return {'capability':'math', 'category':'elementary_core_math',
            'core_fact':f'{operation}:{a}:{b}', 'operation':operation,
            'operands':[a,b], 'answer':answer, 'format':mode,
            'messages':[{'role':'user','content':question}, {'role':'assistant','content':response}]}


def build_course(out):
    out = Path(out)
    if out.exists(): raise FileExistsError(out)
    out.mkdir(parents=True)
    all_facts = list(facts())
    training = [row(fact, mode) for fact in all_facts for mode in ('direct','trace')]
    evaluation = [dict(row(fact, 'new_wording'), evaluation_kind='seen_fact_new_wording_memory') for fact in all_facts]
    files = {}
    for name, values in [('train.jsonl',training), ('eval.basic-memory.jsonl',evaluation)]:
        path = out/name
        path.write_text(''.join(json.dumps(value, ensure_ascii=False)+'\n' for value in values), encoding='utf-8', newline='\n')
        files[name] = {'sha256':hashlib.sha256(path.read_bytes()).hexdigest(), 'rows':len(values)}
    manifest = {'version':'elementary-core-math-v1','rows':len(training),'unique_facts':len(all_facts),
                'facts_by_operation':dict(Counter(f['operation'] for f in all_facts)),
                'coverage':{'add':'all ordered operands 0..20', 'subtract':'0 <= b <= a <= 20',
                            'multiply':'all ordered operands 0..9, including all 81 九九 facts',
                            'divide':'divisor 1..9, quotient 0..9; exact only'},
                'validation':'Every fact checked independently by its arithmetic identity before writing.',
                'exposure':'2 instruction modes per fact; planned epochs not selected; no duplicated rows for scale.',
                'evaluation':'Known facts with unseen wording: memory/instruction diagnostic, NOT unseen arithmetic generalization.',
                'limitations':['Not a complete elementary math course.', 'No proof of learned ability; no training performed.',
                               'Carry/borrow, multi-digit algorithms, fractions, decimals, applications need separate curricula and independent evaluation.'],
                'deployment':False, 'files':files}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=Path('data/elementary-core-math-v1'))
    print(json.dumps(build_course(parser.parse_args().out),ensure_ascii=False,indent=2))
