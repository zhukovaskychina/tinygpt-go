"""Contract tests use hand-written text, not generator metadata as oracle."""
import copy
import random
import unittest

from validate_rule_expansion import validate_row


def row(prompt, output, capability="math"):
    return {"id": "fixture", "capability": capability,
            "subject": "mathematics" if capability == "math" else "reasoning",
            "category": "fixture", "scene_id": "fixture", "split": "train",
            "answer": output.split("答案：")[-1], "metadata": {},
            "messages": [{"role": "user", "content": prompt},
                         {"role": "assistant", "content": output}]}


class RuleContractTests(unittest.TestCase):
    def test_integer_and_trace(self):
        validate_row(row("请计算：999+1。只给结果。", "1000"))
        validate_row(row("求出(25×4)+7的值。请列出每一步算式，最后写答案。",
                         "25×4=100；100+7=107；答案：107"))

    def test_exact_rational(self):
        validate_row(row("请计算：0.1+0.2。只给结果。", "0.3"))
        validate_row(row("求出1/3+1/6的值。只给结果。", "1/2"))

    def test_remainder(self):
        validate_row(row("把37个球平均装进5个袋子，每袋装几个，还剩几个？只给商和余数，格式为商q，余数r。",
                         "商7，余数2"))

    def test_distinct_division_facts(self):
        a=validate_row(row("请计算：100÷10。只给结果。", "10"))
        b=validate_row(row("请计算：200÷20。只给结果。", "10"))
        self.assertNotEqual(a["fact"], b["fact"])

    def test_irrelevant_true_trace_rejected(self):
        with self.assertRaises(ValueError):
            validate_row(row("请计算：199+1。请列出每一步算式，最后写答案。", "9+1=10；答案：200"))

    def test_closure_not_metadata(self):
        r = row("已知：甲比乙大；丙比乙小。问题：甲比丙大吗？只回答是、否或无法确定。", "是", "reasoning")
        r["metadata"] = {"edges": [["丙", "甲"]], "answer": "否"}
        validate_row(r)
        r["messages"][0]["content"] = r["messages"][0]["content"].replace("丙比乙小", "丙比乙大")
        with self.assertRaises(ValueError):
            validate_row(r)

    def test_mutations_rejected(self):
        fixtures = [row("请计算：92-18。只给结果。", "74"),
                    row("求出(25×4)+7的值。请列出每一步算式，最后写答案。", "25×4=100；100+7=107；答案：107"),
                    row("比较9/10和4/5，前者是大于、小于还是等于后者？只回答关系。", "大于")]
        for original in fixtures:
            wrong_answer = copy.deepcopy(original)
            wrong_answer["messages"][-1]["content"] = "0"
            wrong_answer["answer"] = "0"
            with self.assertRaises(ValueError):
                validate_row(wrong_answer)
        r = copy.deepcopy(fixtures[1])
        r["messages"][-1]["content"] = "25×4=99；100+7=107；答案：107"
        with self.assertRaises(ValueError):
            validate_row(r)

    def test_every_generator_family_wrong_output_rejected(self):
        from build_rule_expansion import FAMILIES, make_math
        rng=random.Random(91)
        for family in FAMILIES:
            prompt,output,_,_,_=make_math(rng,family,"train",0)
            original=row(prompt,output)
            validate_row(original)
            bad=copy.deepcopy(original)
            bad["messages"][-1]["content"]="987654321"
            bad["answer"]="987654321"
            with self.subTest(family=family), self.assertRaises(ValueError): validate_row(bad)

    def test_story_operand_and_proof_edge_mutations(self):
        good=row("盒里原有125支铅笔，又放入27支。桌上另有8块橡皮，橡皮不放入盒里。现在盒里有几支铅笔？只给结果。", "152")
        validate_row(good)
        good["messages"][0]["content"]=good["messages"][0]["content"].replace("27支", "28支")
        with self.assertRaises(ValueError): validate_row(good)
        good=row("已知：甲比乙大；乙比丙大。问题：甲比丙大吗？请给出一条依据，最后写答案。", "依据：甲>乙>丙；答案：是", "reasoning")
        validate_row(good)
        good["messages"][-1]["content"]="依据：甲>丙；答案：是"
        with self.assertRaises(ValueError): validate_row(good)
        r = row("请计算：92-19。只给结果。", "74")
        with self.assertRaises(ValueError):
            validate_row(r)


if __name__ == "__main__":
    unittest.main()
