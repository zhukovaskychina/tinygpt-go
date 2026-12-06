"""Regression evidence uses real opened questions with synthetic generations, never student scores."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
import unittest

import score_core_acceptance as s


COURSE = Path(__file__).resolve().parents[1] / 'out/elementary-core-optimization-20261205-v1'
EVIDENCE = {}


def gen(c, text, stop='eos'):
    return dict(text=text, stop=stop, tokens=c['maximum'] if stop=='length_cap' else len(text),
                effective_limit=c['maximum'])


def fixture(c, edits=None):
    edits = edits or {}
    hist, turns = [], []
    for i, q in enumerate(c['messages'][::2]):
        gold = c['messages'][2*i+1]['content']
        hist.append(q)
        out = edits.get(i, gen(c, gold))
        t = dict(turn_index=i, question=q['content'], gold_reference=gold, generation=out, history=hist[:])
        turns.append(t)
        aborted = not s.contract(out)
        if aborted:
            break
        hist.append(dict(role='assistant', content=out['text']))
    row = {k:c[k] for k in ('id','category','scope','panel','source_id','expected')}
    row.update(history=t['history'], generated=out, case_sha256=s.digest(c))
    if c['rolling']:
        row.update(rolling_turns=turns, completed_dialogue=not aborted, aborted_on_output_contract_violation=aborted)
    return row


class CoreScoring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.check = s.Verifiers(COURSE)
        cls.cases = {p.parent.name:s.read_lines(p) for p in (COURSE/'package/evaluation').glob('*/cases.jsonl')}
        cls.math = cls.cases['core-math']
        cls.context = cls.cases['core-context-worlds']

    def score(self, c, row):
        return s.score_case(c, row, self.check)

    def score_text(self, c, text):
        return self.score(c, fixture(c, {0:gen(c,text)}))

    def test_all_gold_and_all_decimal_mutations(self):
        counts = Counter()
        audits = {}
        for label, cases in self.cases.items():
            rows = []
            for c in cases:
                result = self.score(c,fixture(c))
                rows.append(result)
                self.assertIs(result['complete_content'], True, c['id'])
                self.assertIs(result['final_conclusion'], True, c['id'])
                self.assertIs(result['strict_reference'], True, c['id'])
                counts[label] += 1
                if c['family'] == 'decimal-add':
                    head, final = c['expected'].rsplit('；答案：',1)
                    mutated = self.score_text(c, head+'；答案：'+final.replace('.',''))
                    self.assertIs(mutated['final_conclusion'],False, c['id'])
                    self.assertIs(mutated['complete_content'],False)
                    self.assertIs(mutated['strict_reference'],False)
                    counts['decimal_deleted_point_rejected'] += 1
            panel = s.summarize(rows)
            self.assertEqual(panel['raw']['complete_content']['counts']['true'],len(cases))
            if label=='core-math':
                self.assertEqual(len(panel['within_panel_population']),6)
                self.assertEqual(set(panel['full_source_mixed_new_and_known']),{'math','cot'})
            else:
                self.assertEqual(sum(g['complete_content']['n'] for g in panel['both_arms_same_pair_same_view'].values()),600)
            audits[label] = dict(rows=len(rows),requested_turns=sum(r['expected_turns'] for r in rows),
                                 verified_turns=sum(len(r['turns']) for r in rows),complete=panel['raw']['complete_content'],
                                 families=dict(Counter(r['family'] for r in rows)),
                                 source_sha256=s.sha(COURSE/'package/evaluation'/label/'cases.jsonl'))
        self.assertEqual(dict(counts),{'core-math':2052,'core-context-names':1200,'core-context-worlds':1200,
                                       'decimal_deleted_point_rejected':240})
        EVIDENCE.update(synthetic_gold=audits,decimal_final_mutations=dict(counts))

    def test_math_final_and_bound_process(self):
        c = next(c for c in self.math if c['family']=='integer-add' and c['panel'].endswith('cot'))
        head, value = c['expected'].rsplit('；答案：',1)
        self.assertFalse(self.score_text(c,head+'；答案：'+value[:1]+'.'+value[1:])['final_conclusion'])
        wrong = re.sub('进[01]', lambda m:'进'+str(1-int(m[0][-1])), head, count=1)+'；答案：'+value
        scored = self.score_text(c,wrong)
        self.assertIs(scored['final_conclusion'],True)
        self.assertIs(scored['complete_content'],False)
        swapped = re.sub(r'个位：([0-9])',lambda m:'个位：'+str((int(m[1])+1)%10),head,count=1)
        self.assertIsNot(self.score_text(c,swapped+'；答案：'+value)['complete_content'],True)
        self.assertFalse(self.score_text(c,'-'+value)['final_conclusion'])
        self.assertIs(self.score_text(c,value)['complete_content'],False)
        self.assertIsNone(self.score_text(c,'我先凑整再还原；答案：'+value)['complete_content'])
        alternate = self.score_text(c,'这道题我先凑整。答案是'+value)
        self.assertTrue(alternate['final_conclusion'])
        self.assertIsNone(alternate['complete_content'])
        natural = next(c for c in self.math if c['family']=='integer-add' and c['panel'].endswith('math'))
        self.assertTrue(self.score_text(natural,natural['source_row']['answer'])['complete_content'])
        area = next(c for c in self.math if c['family']=='rectangle-area')
        self.assertFalse(self.score_text(area,area['expected'].replace('平方厘米','厘米'))['final_conclusion'])
        frac=next(c for c in self.math if c['family']=='fraction-add' and c['panel'].endswith('math')
                  and '/' in c['source_row']['answer'])
        num,den=map(int,frac['source_row']['answer'].split('/'))
        reduced=self.score_text(frac,f'{2*num}/{2*den}')
        self.assertTrue(reduced['numeric_value'])
        self.assertFalse(reduced['complete_content'])

    def test_literal_codes(self):
        c = next(c for c in self.context if c['family']=='copy' and c['expected'].startswith('0') and
                 re.search('[a-zA-Z]',c['expected']))
        n = len(c['messages'])//2-1
        val=c['expected']
        for broken in [val[:1]+'.'+val[1:],val[1:],val.swapcase()]:
            r=self.score(c,fixture(c,{n:gen(c,broken)}))
            self.assertIs(r['strict_reference'],False)
            self.assertIs(r['complete_content'],False)

    def test_actual_history_only_and_cap(self):
        c=next(c for c in self.context if c['family']=='state' and c['rolling'])
        early_wrong='你的编号是999。'
        r=fixture(c,{0:gen(c,early_wrong)})
        scored=self.score(c,r)
        self.assertIs(scored['final_conclusion'],True)
        self.assertIsNot(scored['whole_rolling'],True)
        r['rolling_turns'][1]['history'][1]=c['messages'][1]
        with self.assertRaises(ValueError):self.score(c,r)
        r=self.score(c,fixture(c,{0:gen(c,c['messages'][1]['content'],'length_cap')}))
        for k in ['whole_rolling','final_conclusion','complete_content','strict_reference']:
            self.assertIsNone(r[k])
        self.assertFalse(r['complete_gate'])
        c=next(c for c in self.context if c['source_id']=='elementary-context-v2:train:state:847:dialogue')
        i=next(i for i,m in enumerate(c['messages'][1:-1:2]) if m['content'].startswith('你在'))
        r=self.score(c,fixture(c,{i:gen(c,'你在食堂。')}))
        self.assertTrue(r['final_conclusion'])
        self.assertIs(r['whole_rolling'],False)
        self.assertIs(r['turns'][i]['complete_content'],False)

    def test_visible_state_paraphrase_and_known_conflict(self):
        count=0
        for c in self.context:
            if c['family']!='state':
                continue
            for i,expected in enumerate(c['messages'][1::2]):
                if expected['content']=='你在教室。':
                    r=self.score(c,fixture(c,{i:gen(c,'你在教室里。')}))
                    self.assertIsNone(r['turns'][i]['complete_content'])
                    self.assertIsNone(r['whole_rolling'])
                    count+=1
        self.assertEqual(count,4)
        EVIDENCE['classroom_paraphrase_pending']=count

    def test_verified_commutative_substeps_and_required_simplest_form(self):
        seen=Counter()
        for c in self.math:
            f=c['family']
            if f not in ('fraction-add','linear-x'):
                continue
            pattern='验算' if f=='linear-x' else '分子相加'
            match=re.search(pattern+r'：([0-9]+)\+([0-9]+)=([0-9]+)',c['expected'])
            if match[1]!=match[2]:
                start,end=match.span(1)[0],match.span(2)[1]
                swapped=c['expected'][:start]+match[2]+'+'+match[1]+c['expected'][end:]
                scored=self.score_text(c,swapped)
                self.assertIs(scored['proof'],True,c['id'])
                self.assertIs(scored['strict_reference'],False)
                broken=swapped.replace(match[2]+'+'+match[1]+'='+match[3],
                                       match[2]+'+'+match[1]+'='+str(int(match[3])+1),1)
                self.assertIs(self.score_text(c,broken)['proof'],False,c['id'])
                seen[f]+=1
            if f=='fraction-add' and c['panel'].endswith('math'):
                x=s.Fraction(c['source_row']['answer'])
                bad=f'{2*x.numerator}/{2*x.denominator}'
                for text in (bad,c['expected'].rsplit('；答案：',1)[0]+'；答案：'+bad+'。'):
                    scored=self.score_text(c,text)
                    self.assertIs(scored['numeric_value'],True)
                    self.assertIs(scored['simplification_correct'],False)
                    self.assertIs(scored['final_conclusion'],False)
                    self.assertIs(scored['complete_content'],False)
                seen['unreduced']+=1
        self.assertEqual(dict(seen),{'linear-x':240,'fraction-add':248,'unreduced':126})
        EVIDENCE['review_mutations']=dict(seen)

    def test_proof_wrong_evidence(self):
        c=next(c for c in self.context if c['family']=='tracking' and c['view']=='proof')
        wrong='依据：太阳从东边升起；答案：'+c['oracle_answer']+'。'
        r=self.score_text(c,wrong)
        self.assertTrue(r['final_conclusion'])
        self.assertIsNot(r['complete_content'],True)
        self.assertFalse(self.score_text(c,c['oracle_answer'])['complete_content'])

    def test_identity_completeness(self):
        c=self.math[0]; row=fixture(c)
        bad=dict(row,case_sha256='0'*64)
        with self.assertRaises(ValueError):self.score(c,bad)
        with self.assertRaises(ValueError):s.index_rows([row,row],'id')
        with self.assertRaises(ValueError):s.require_same_ids({c['id']:c},{})
        summary=dict(status='finished', model_sha256='a'*64, cases_sha256='b'*64,raw_sha256='c'*64,
                     semantic_release_gate=False,deployment=False,student_updates=0)
        for key in ['model_sha256','cases_sha256','raw_sha256']:
            with self.assertRaises(ValueError):
                s.verify_receipt(dict(summary,**{key:'d'*64}),'a'*64,'b'*64,'c'*64)
        with self.assertRaises(ValueError):s.check_turn_files({c['id']:row},[{'case_id':c['id']}])

    def test_panel_end_to_end_fails_closed(self):
        # A synthetic one-row raw file and a frozen real case. Test the actual reader, with no inference.
        c=self.math[0]
        with TemporaryDirectory() as temp:
            root=Path(temp)
            label='core-math'
            base=root/'package/evaluation'/label
            run=root/(label+'-init')
            base.mkdir(parents=True)
            run.mkdir()
            def dump(path,obj):
                path.write_text(json.dumps(obj,ensure_ascii=False)+'\n',encoding='utf8')
            dump(base/'cases.jsonl',c)
            case_sha=s.sha(base/'cases.jsonl')
            dump(base/'manifest.json',dict(rows=1,cases_sha256=case_sha,limitations=[]))
            manifest={'additional_acceptance':{label:dict(manifest_sha256=s.sha(base/'manifest.json'),cases_sha256=case_sha)}}
            model_sha='a'*64
            raw=fixture(c)
            dump(run/'raw.jsonl',raw)
            (run/'turns.raw.jsonl').write_text('',encoding='utf8')
            summary=dict(status='finished',model_sha256=model_sha,cases_sha256=case_sha,
                         raw_sha256=s.sha(run/'raw.jsonl'),semantic_release_gate=False,student_updates=0,deployment=False)
            def invoke():
                return s.score_panel(root,'init',label,manifest,model_sha,self.check)
            for key in ('cases_sha256','raw_sha256','model_sha256'):
                dump(run/'summary.json',dict(summary,**{key:'0'*64}))
                with self.assertRaisesRegex(ValueError,'SHA'):invoke()
            (run/'raw.jsonl').write_text('',encoding='utf8')
            dump(run/'summary.json',dict(summary,raw_sha256=s.sha(run/'raw.jsonl')))
            with self.assertRaisesRegex(ValueError,'case IDs'):invoke()
            dump(run/'raw.jsonl',dict(raw,case_sha256='1'*64))
            dump(run/'summary.json',dict(summary,raw_sha256=s.sha(run/'raw.jsonl')))
            with self.assertRaisesRegex(ValueError,'case digest'):invoke()

    def test_unknowns_keep_weight_and_pair_denominators(self):
        sample=[{'answer':True,'w':0.3},{'answer':None,'w':0.6},{'answer':False,'w':0.1}]
        t=s.tally(sample,'answer','w')
        self.assertEqual((t['n'],t['known']),(3,2))
        self.assertAlmostEqual(t['fraction_bounds'][0],0.3)
        self.assertAlmostEqual(t['fraction_bounds'][1],0.9)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--evidence',type=Path)
    args=ap.parse_args()
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(CoreScoring))
    if result.wasSuccessful() and args.evidence:
        args.evidence.mkdir(exist_ok=False,parents=True)
        s.write_json(args.evidence/'fixture-evidence.json',dict(EVIDENCE,
            method='Synthetic gold and generated-output mutations on frozen fit/opened cases. No model inference.',
            tests=result.testsRun,scorer_sha256=s.sha(s.__file__),test_sha256=s.sha(__file__),
            course_manifest_sha256=s.sha(COURSE/'package/manifest.training.json'),
            negative_controls=['decimal final point removed (240)','integer dot inserted','incorrect carry with correct final',
                               'insufficient proof','incorrect area unit','unverified paraphrase','mixed identifier case/dot/leading zero',
                               'length cap','earlier incorrect state with correct final turn','gold history substitution',
                               'irrelevant evidence','wrong model, raw or case SHA','missing or duplicated IDs','separate turn mismatch',
                               'unknown share retained in weighted interval']))
    sys.exit(0 if result.wasSuccessful() else 1)
