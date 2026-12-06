import copy
import json
from pathlib import Path
import unittest

import repair_user_state_controls as repair

PERSONA={'name':'乌拉尔的野兔','city':'上海','grade':'三年级','father':'zhukovasky'}


def original_row(scene_id):
    with (repair.DEFAULT_STATE/'dev.jsonl').open(encoding='utf8') as f:
        return next(json.loads(line) for line in f if json.loads(line)['scene_id']==scene_id)


def fixture(texts,actor,slot,value,pronoun=False):
    messages=[{'role':'user' if i%2==0 else 'assistant','content':text} for i,text in enumerate(texts)]
    proof=repair.ORACLE.replay_messages(messages,PERSONA)
    return {'id':'fixture','scene_id':'fixture','split':'dev','capability':'chat','subject':'user_state','category':'fixture','history_condition':'history','messages':messages,'events':proof['events'],'queries':proof['queries'],'target_state':{'actor':actor,'slot':slot,'value':value,'dual':False,'pronoun':pronoun},'turns':len(messages)//2,'turn_bucket':'3','deployment':False}


class RepairControlTests(unittest.TestCase):
    def test_activity_jump_rope_does_not_rewrite_a_held_object(self):
        source=original_row('us-dev-topic_return-9-12-0000001')
        swapped=repair.repair_group(source,PERSONA)[2]
        self.assertIn('陆清月替我保管的东西只有跳绳。',swapped['messages'][10]['content'])
        self.assertNotIn('保管的东西只有画画',swapped['messages'][10]['content'])

    def test_swimming_preference_does_not_change_swimming_pool_location(self):
        source=original_row('us-dev-third_preference-2-0000014')
        swapped=repair.repair_group(source,PERSONA)[2]
        self.assertIn('程子晴刚去了游泳馆。',swapped['messages'][0]['content'])
        self.assertNotIn('画画馆',swapped['messages'][0]['content'])

    def test_other_actor_same_preference_is_untouched(self):
        source=original_row('us-dev-third_preference-4-8-0000000')
        swapped=repair.repair_group(source,PERSONA)[2]
        old=[e for e in source['events'] if e['actor']=='user' and e['slot']=='preference']
        new=[e for e in swapped['events'] if e['actor']=='user' and e['slot']=='preference']
        self.assertEqual(old,new)

    def test_name_and_pet_substring_or_identical_alias_stay_separate(self):
        for pet in ('小明豆豆','小明'):
            source=fixture(['我叫小明。我的小狗叫'+pet+'。','记住了。','我的小狗叫什么名字？','你的小狗叫'+pet+'。','那我叫什么名字？','你叫小明。'],'user','name','小明')
            group=repair.repair_group(source,PERSONA)
            swapped=group[2]
            self.assertIn('我的小狗叫'+pet+'。',swapped['messages'][0]['content'])
            self.assertEqual(swapped['messages'][3]['content'],'你的小狗叫'+pet+'。')
            self.assertNotEqual(swapped['messages'][-1]['content'],'你叫小明。')
            repair.validate_group(source,group,PERSONA)

    def test_ordinary_slot_domains_reject_original_semantic_bad_controls(self):
        ids={'us-dev-topic_return-9-12-0000001-swapped','us-dev-third_preference-2-0000014-swapped'}
        found=0
        for row in repair.iter_rows(repair.DEFAULT_STATE/'controlled-dev.jsonl'):
            if row['id'] not in ids:continue
            repair.ORACLE.validate_row(row,PERSONA,check_encoding=False)
            with self.assertRaisesRegex(ValueError,'slot domain'):
                repair.validate_natural(row,PERSONA,check_encoding=False)
            found+=1
        self.assertEqual(found,2)

    def test_a_valid_but_unrelated_fact_change_is_rejected(self):
        source=fixture(['我叫小明。小红最喜欢跳绳。我最喜欢跳绳。','记住了。','小红喜欢什么？','小红最喜欢跳绳。'],'小红','preference','跳绳')
        group=repair.repair_group(source,PERSONA)
        swapped=group[2]
        swapped['messages'][0]['content']=swapped['messages'][0]['content'].replace('我最喜欢跳绳。','我最喜欢游泳。')
        for event in swapped['events']:
            if event['actor']=='user' and event['slot']=='preference':event['value']='游泳'
        # Each standalone dialogue remains internally valid. Only comparison to
        # the original target evidence catches the extra intervention.
        repair.validate_natural(swapped,PERSONA)
        with self.assertRaisesRegex(ValueError,'unrelated event'):
            repair.validate_group(source,group,PERSONA)

    def test_same_desk_antecedent_gender_and_removed_unknown(self):
        source=fixture(['我的同桌是小红。他现在在游泳馆。小刚现在在公园。','记住了。','说回我的同桌，他现在在哪里？','你的同桌在游泳馆。'],'小红','location','游泳馆',True)
        group=repair.repair_group(source,PERSONA)
        self.assertIn('我的同桌是小红。',group[1]['messages'][0]['content'])
        self.assertEqual(group[1]['messages'][-1]['content'],'目前还不能确定。')
        self.assertIn('小刚现在在公园。',group[2]['messages'][0]['content'])
        bad=copy.deepcopy(group[2]);bad['messages'][-2]['content']='说回我的同桌，她现在在哪里？'
        with self.assertRaisesRegex(ValueError,'gender'):repair.validate_natural(bad,PERSONA)

    def test_unknown_withdrawal_is_not_counted_as_changed_control(self):
        source=original_row('us-dev-withdrawal-9-12-0000001')
        self.assertEqual(repair.repair_group(source,PERSONA),[])

    def test_swap_must_change_gold_and_removed_must_remove_evidence(self):
        source=original_row('us-dev-user_name-2-0000000')
        group=repair.repair_group(source,PERSONA)
        group[2]=copy.deepcopy(group[0]);group[2]['history_condition']='swapped'
        with self.assertRaisesRegex(ValueError,'must change'):repair.validate_group(source,group,PERSONA)
        group=repair.repair_group(source,PERSONA)
        group[1]=copy.deepcopy(group[0]);group[1]['history_condition']='removed'
        with self.assertRaises(ValueError):repair.validate_group(source,group,PERSONA)

    def test_fixed_name_pet_panels_remain_three_turns_in_every_condition(self):
        rows=repair.fixed_cases(PERSONA)
        self.assertEqual(len(rows),6)
        self.assertTrue(all(row['turns']==3 for row in rows))
        for i in (0,3):
            history,removed,swapped=rows[i:i+3]
            self.assertEqual(history['messages'][0]['content'],'我叫小明，我的小狗叫豆豆。你能记住吗？')
            self.assertEqual(removed['target_state']['value'],None)
            self.assertNotEqual(history['messages'][-1]['content'],swapped['messages'][-1]['content'])
            self.assertTrue(all(m['content']=='目前还不能确定。' for m in removed['messages'][1::2]))
            repair.validate_group(history,rows[i:i+3],PERSONA)

    def test_frozen_destination_is_never_overwritten(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileExistsError):repair.build_dataset(repair.DEFAULT_STATE,Path(tmp))


if __name__=='__main__':unittest.main()
