import sys
import io
from types import SimpleNamespace
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_units_contract as e


class ContractEvaluationTests(unittest.TestCase):
    def test_math_gate_uses_independent_value_units_equations_and_observed_stop(self):
        row = {'messages': [{'role': 'user', 'content': '小明有一本2元的书，买了3本，一共多少元？'},
                            {'role': 'assistant', 'content': '6'}]}
        class Encoder:
            def encode(self, text): return list(map(ord, text))
        answers = [{'text': '答案：6元。', 'stop': 'eos', 'tokens': 6, 'effective_limit': 96},
                   {'text': '6', 'stop': 'newline', 'tokens': 1, 'effective_limit': 96},
                   {'text': '3×2=7；答案：6元。', 'stop': 'eos', 'tokens': 13, 'effective_limit': 96},
                   {'text': '6元', 'stop': 'length_cap', 'tokens': 2, 'effective_limit': 2},
                   {'text': '可能6或者7', 'stop': 'eos', 'tokens': 6, 'effective_limit': 96}]
        raw = io.StringIO()
        with mock.patch.object(e, 'CAPS', ('math',)), mock.patch.object(e, 'load', return_value=[row] * 100), \
                mock.patch.object(e, 'generate_with_stops', return_value=answers * 20), mock.patch('builtins.print'):
            result = e.evaluate_six(None, None, None, Encoder(), '', '.', 'cpu', 100, raw, SimpleNamespace())['math']
        self.assertIsNone(result['gate_score'])
        self.assertEqual(result['known_unit_complete_with_stop_correct'], 20)
        self.assertEqual(result['missing_unit_rows'], 20)
        self.assertEqual(result['unscorable_review'], 20)
        import json
        actual = [json.loads(line) for line in raw.getvalue().splitlines()]
        self.assertTrue(actual[0]['semantic_score']['unit_complete_correct'])
        self.assertFalse(actual[2]['semantic_score']['equations_correct'])
        self.assertFalse(actual[3]['semantic_score']['strict_stop'])

    def test_complete_math_panel_can_pass_semantics_without_reference_wording(self):
        row = {'messages': [{'role': 'user', 'content': '请计算2加3。'},
                            {'role': 'assistant', 'content': '答案：5。'}]}
        result, scores = e.score_math_observations([row], [[{'text': '2+3=5。', 'stop': 'newline',
                                                          'tokens': 6, 'effective_limit': 96}]])
        self.assertEqual(result['gate_score'], 1)
        self.assertFalse(scores[0]['strict_reference_exact'])
        unsupported, _ = e.score_math_observations([{'messages': [
            {'role': 'user', 'content': '这是几只小猫？'}, {'role': 'assistant', 'content': '5'}]}],
            [[{'text': '5', 'stop': 'eos', 'tokens': 1, 'effective_limit': 96}]])
        self.assertIsNone(unsupported['gate_score'])

    def test_legacy_tool_match_and_cot_exact_cannot_approve_content(self):
        row = {'messages': [{'role': 'user', 'content': '问题'}, {'role': 'assistant', 'content': '答案'}]}
        class Encoder:
            def encode(self, text): return list(map(ord, text))
        with mock.patch.object(e, 'CAPS', ('tools', 'cot')), mock.patch.object(e, 'load', return_value=[row] * 100), \
                mock.patch.object(e, 'generate_with_stops', return_value=[{'text': '答案', 'stop': 'eos', 'tokens': 2}] * 100), \
                mock.patch('builtins.print'):
            result = e.evaluate_six(None, None, None, Encoder(), '', '.', 'cpu', 100, io.StringIO(),
                                    SimpleNamespace(score_tools=lambda *a, **k: {'full_correct': 100}))
        self.assertIsNone(result['tools']['gate_score'])
        self.assertIsNone(result['cot']['gate_score'])
        self.assertEqual(result['tools']['legacy_diagnostic_score'], 100)
        self.assertEqual(result['cot']['legacy_diagnostic_score'], 100)

    def test_reasoning_reference_exact_does_not_certify_derivation_or_group_gates(self):
        row = {'messages': [{'role': 'user', 'content': '没有给出甲和乙的关系。甲比乙大吗？'},
                            {'role': 'assistant', 'content': '推导：已知甲比乙大；答案：是。'}]}
        class Encoder:
            def encode(self, text): return list(map(ord, text))
        with mock.patch.object(e, 'CAPS', ('reasoning',)), \
                mock.patch.object(e, 'load', return_value=[row] * 100), \
                mock.patch.object(e, 'generate_with_stops', return_value=[
                    {'text': row['messages'][-1]['content'], 'stop': 'eos', 'tokens': 20}] * 100), \
                mock.patch('builtins.print'):
            result = e.evaluate_six(None, None, None, Encoder(), '', '.', 'cpu', 100,
                                    io.StringIO(), SimpleNamespace())['reasoning']
        self.assertEqual(result['exact'], 100)
        self.assertEqual(result['legacy_diagnostic_score'], 100)
        self.assertIsNone(result['gate_score'])
        self.assertIn('conditional answer CE', result['gate_status'])
        self.assertIn('group', result['gate_status'])

    def test_six_rolling_pipeline_strips_all_users_without_hidden_task_routing(self):
        row = {'messages': [{'role': 'user', 'content': '【对话】第一问'},
                            {'role': 'assistant', 'content': '原答案'},
                            {'role': 'user', 'content': '【工具】第二问'},
                            {'role': 'assistant', 'content': '原答案二'}]}
        class Encoder:
            def encode(self, text):
                return list(map(ord, text))
        ref = SimpleNamespace(score_chat=lambda rows, outputs: {'exact': 0},
                              score_tools=lambda rows, outputs, mode: {'full_correct': 0})
        for policy in ('strip', 'keep'):
            captured = []
            def generate(torch, tg, model, enc, prompts, maximum, device, batch_size):
                captured.extend(''.join(map(chr, prompt[1:])) for prompt in prompts)
                return [{'text': '【推导】生成内容', 'stop': 'newline', 'tokens': 8} for _ in prompts]
            raw = io.StringIO()
            with mock.patch.object(e, 'CAPS', ('chat', 'tools')), \
                    mock.patch.object(e, 'load', return_value=[row] * 100), \
                    mock.patch.object(e, 'generate_with_stops', side_effect=generate), \
                    mock.patch('builtins.print'):
                result = e.evaluate_six(None, None, None, Encoder(), '', '.', 'cpu', 32, raw, ref, task_labels=policy)
            self.assertIn('【推导】生成内容', raw.getvalue())
            if policy == 'strip':
                self.assertEqual(len(captured), 200)
                self.assertTrue(all(not any(marker in text for marker in e.prompt_contract.TASK_LABELS) for text in captured))
                self.assertEqual(result['chat']['contract_violation_rows'], 100)
                self.assertEqual(result['chat']['skipped_polluted_history_turns'], 100)
            else:
                self.assertEqual(len(captured), 400)
                self.assertTrue(all('【对话】' in text for text in captured))
                self.assertTrue(any('【工具】' in text for text in captured))
                self.assertTrue(any('答：【推导】生成内容\n问：' in text for text in captured))
            self.assertEqual(result['chat']['task_labels'], policy)
        self.assertEqual(row['messages'][0]['content'], '【对话】第一问')

    def test_cli_defaults_to_strip_with_explicit_historical_keep(self):
        args = ['--model', 'm', '--tools', 't', '--reference-evaluator', 'r', '--persona', 'p', '--out', 'o']
        self.assertEqual(e.parse_args(args).task_labels, 'strip')
        self.assertEqual(e.parse_args(args + ['--task-labels', 'keep']).task_labels, 'keep')

    def test_rolling_history_strips_every_user_turn_and_preserves_assistant(self):
        messages = [{'role': 'user', 'content': '【对话】第一问'},
                    {'role': 'assistant', 'content': '旧金标'},
                    {'role': 'user', 'content': '【工具】【推理】第二问'},
                    {'role': 'assistant', 'content': '第二轮金标'}]
        with self.assertRaisesRegex(ValueError, 'task markers remain'):
            e.history_for_turn(messages, ['【推导】模型一'], 1)
        self.assertEqual(e.history_for_turn(messages, ['模型一'], 1),
                         '问：第一问\n答：模型一\n问：第二问\n答：')
        self.assertEqual(e.history_for_turn(messages, ['模型一'], 1, task_labels='keep'),
                         '问：【对话】第一问\n答：模型一\n问：【工具】【推理】第二问\n答：')
        self.assertEqual(messages[0]['content'], '【对话】第一问')

    def test_units_generation_and_answer_ce_receive_same_normalized_contract(self):
        row = {'format': 'direct', 'answer_value': 2, 'output_unit': '米',
               'messages': [{'role': 'user', 'content': '【解题】换算问题'},
                            {'role': 'assistant', 'content': '答案：2米。'}]}
        class Encoder:
            def encode(self, text):
                return list(map(ord, text))
        for policy, expected in [('strip', '换算问题'), ('keep', '【解题】换算问题')]:
            captured = {}
            def generate(torch, tg, model, enc, prompts, maximum, device, batch_size):
                captured['prompt'] = ''.join(map(chr, prompts[0][1:]))
                return [{'text': '答案：2米。', 'stop': 'eos', 'tokens': 6}]
            def ce(torch, model, enc, prefix, rows, device, batch_size, task_labels='strip'):
                captured['ce_user'] = rows[0]['messages'][0]['content']
                return [0.5]
            with mock.patch.object(e, 'load', return_value=[row]), \
                    mock.patch.object(e, 'generate_with_stops', side_effect=generate), \
                    mock.patch.object(e, 'answer_ce', side_effect=ce):
                e.evaluate_units(None, None, None, Encoder(), '', 'units.jsonl', 'cpu', 1, io.StringIO(), task_labels=policy)
            self.assertEqual(captured, {'prompt': '问：' + expected + '\n答：', 'ce_user': expected})
        self.assertEqual(row['messages'][0]['content'], '【解题】换算问题')

    def test_final_field_is_unique_terminal_and_unit_aware(self):
        self.assertEqual(e.final_quantity('推导：2×1000=2000米；答案：2000米。'), (2000, '米'))
        self.assertEqual(e.final_quantity('答案：2公里。'), (2, '千米'))
        for bad in ['答案：2000米。后面还有文字', '答案：2000米；答案：2000米。',
                    '推导：2000米。', '答案：2000。', '答案：2000千。']:
            self.assertIsNone(e.final_quantity(bad), bad)

    def test_final_correct_does_not_make_false_derivation_correct(self):
        row = {'format': 'trace', 'answer_value': 2000, 'output_unit': '米',
               'messages': [{'role': 'user', 'content': '2千米等于多少米？写出计算过程。'},
                            {'role': 'assistant', 'content': '推导：1千米=1000米；2×1000=2000米；答案：2000米。'}]}
        scored = e.score_unit(row, '推导：2×1000=1000米；答案：2000米。', 'eos')
        self.assertTrue(scored['final_correct'])
        self.assertFalse(scored['strict_exact'])
        self.assertTrue(scored['explicit_arithmetic_false'])
        self.assertFalse(scored['trace_exact'])

    def test_stop_is_independent_from_correct_text(self):
        row = {'format': 'direct', 'answer_value': 2, 'output_unit': '千米',
               'messages': [{'role': 'user', 'content': '2000米是多少千米？只给答案。'},
                            {'role': 'assistant', 'content': '答案：2千米。'}]}
        scored = e.score_unit(row, '答案：2千米。', 'length_cap')
        self.assertTrue(scored['strict_exact'])
        self.assertFalse(scored['strict_with_stop'])
        spaced = e.score_unit(row, '答 案：2 千米。', 'eos')
        self.assertFalse(spaced['strict_exact'])

    def test_answer_mask_uses_final_field_only(self):
        text = '推导：2×1000=2000米；答案：2000米。'
        a, b = e.answer_span(text)
        self.assertEqual(text[a:b], '2000米')
        self.assertIsNone(e.answer_span('答案：2米；答案：2米。'))

    def test_rolling_history_uses_generated_assistant(self):
        messages = [{'role': 'user', 'content': '第一问'}, {'role': 'assistant', 'content': '金标一'},
                    {'role': 'user', 'content': '第二问'}, {'role': 'assistant', 'content': '金标二'}]
        history = e.history_for_turn(messages, ['模型一'], 1)
        self.assertEqual(history, '问：第一问\n答：模型一\n问：第二问\n答：')
        self.assertNotIn('金标一', history)

    def test_group_all_requires_multiple_members(self):
        rows = [{'group': 'a'}, {'group': 'a'}, {'group': 'b'}]
        self.assertEqual(e.group_all(rows, [True, False, True]), {'groups': 1, 'all_correct': 0, 'singleton_groups': 1})

    def test_stop_summary_counts_actual_events_and_dialogues_separately(self):
        actual = e.observed_stops([['eos'], ['length_cap', 'newline']])
        self.assertEqual(actual['stops'], {'eos': 1, 'length_cap': 1, 'newline': 1})
        self.assertEqual(actual['length_cap_rows'], 1)


if __name__ == '__main__':
    unittest.main()
