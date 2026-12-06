import copy
import json
from pathlib import Path
import tempfile
import unittest
import build_poetry_curriculum as p

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'data/tang300-complete-v1'


class PoetryTests(unittest.TestCase):
    def test_independent_parser_checks_actual_frozen_output_not_builder_oracle(self):
        source={r['poem_id']:r for r in p.read_jsonl(SOURCE/'poems.jsonl')}
        actual=p.read_jsonl(ROOT/'data/poetry-balanced-course-v1/train.jsonl')
        old=p.read_jsonl(SOURCE/'train.jsonl')
        self.assertEqual(p.sha(SOURCE/'poems.jsonl'),'868fbc5042424f4b5beda29a15da1ef61e01611d601aefd80d7c632a52ae2509')
        self.assertEqual(p.sha(SOURCE/'train.jsonl'),'d556d8b07998a4eefe2558a270ee4464a12793b51a5192e4d860acaa9f096fda')
        self.assertEqual(p.sha(ROOT/'data/poetry-balanced-course-v1/train.jsonl'),'bbbd0bc3643059a6c7aa42b9d094da4bab7a9ad52458074f1567fce6e073812e')
        self.assertEqual(len(actual),14064)
        self.assertEqual([r['messages'] for r in actual[:1280]],[r['messages'] for r in old])
        counts={}
        for r in actual:
            poem=source[r['poem_id']]; body=poem['body']; parts=[]; pending=''
            # Independent character scanner, not builder clauses()/oracle().
            for c in body:
                pending+=c
                if c in '，。！？；,?!;':parts.append(pending);pending=''
            if pending:parts.append(pending)
            self.assertEqual(''.join(parts),body)
            spec=r['oracle'];op=spec['operation']
            expected={'recite':body,'author':poem['author'],'title':poem['title']}.get(op)
            if expected is None:expected=parts[spec['target_clause_index']]
            self.assertEqual(r['messages'][1]['content'],expected)
            self.assertEqual(r['answer'],expected)
            if op=='missing':
                index=spec['target_clause_index']
                gap=''.join(parts[:index])+'____'+''.join(parts[index+1:])
                self.assertIn(gap,r['messages'][0]['content'])
            counts[r['poem_id']]=counts.get(r['poem_id'],0)+int(op=='recite')
        self.assertEqual(len(counts),320)
        self.assertEqual(set(counts.values()),{4})

    def test_full_source_preserved_and_every_answer_recomputed(self):
        poems=p.read_jsonl(SOURCE/'poems.jsonl'); old=p.read_jsonl(SOURCE/'train.jsonl')
        rows=p.build_rows(poems,old,p.sha(SOURCE/'poems.jsonl'),p.sha(SOURCE/'train.jsonl'))
        self.assertGreaterEqual(len(rows),9000); self.assertLessEqual(len(rows),15000)
        self.assertEqual([r['messages'] for r in rows[:1280]],[r['messages'] for r in old])
        byid={x['poem_id']:x for x in poems}
        for row in rows:
            self.assertEqual(row['messages'][1]['content'],p.oracle(byid[row['poem_id']],row['oracle']))
            self.assertNotIn('【',row['messages'][0]['content'])
            self.assertFalse(any(c in m['content'] for m in row['messages'] for c in '\r\n'))
            self.assertEqual(row['source_document_id'],row['poem_id'])
        self.assertEqual(len({r['id'] for r in rows}),len(rows))
        self.assertEqual(len({r['source_document_id'] for r in rows}),320)
        self.assertLess(len({r['fact_id'] for r in rows}),len(rows))
        p.validate_rows(rows,poems,old)
        tampered=copy.deepcopy(rows); tampered[1280]['messages'][1]['content']='错'
        with self.assertRaises(ValueError):p.validate_rows(tampered,poems,old)

    def test_clause_boundaries_preserve_source_exactly(self):
        body='君不见，黄河之水天上来。下一句？末句！又一行;最后一句'
        clauses=p.clauses(body)
        self.assertEqual(''.join(clauses),body)
        self.assertEqual(clauses,['君不见，','黄河之水天上来。','下一句？','末句！','又一行;','最后一句'])

    def test_frozen_outputs_budget_and_refuse_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'course'
            report=p.build_course(SOURCE/'poems.jsonl',SOURCE/'train.jsonl',out)
            self.assertEqual(report['unique_poems'],320)
            self.assertEqual(report['original_recitation_rows'],1280)
            self.assertEqual(report['exposure_plan']['visits_at_1500_steps_batch200'],18000)
            self.assertTrue(report['exposure_plan']['1500_steps_feasible'])
            self.assertEqual(p.sha(out/'train.jsonl'),report['files']['train.jsonl']['sha256'])
            self.assertLessEqual(report['max_encoded_tokens_with_persona'],2048)
            with self.assertRaises(FileExistsError):p.build_course(SOURCE/'poems.jsonl',SOURCE/'train.jsonl',out)


if __name__=='__main__':unittest.main()
