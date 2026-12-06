"""Mutation checks for data admission, not teacher/student accuracy tests."""
import unittest
from run import check_math,check_memory,execute

class Oracles(unittest.TestCase):
    def test_arithmetic_corruption(self):
        row={'expected':8,'unit':'元'}
        check_math(row,'3×4=12\n20-12=8\n答案：8元')
        with self.assertRaises(ValueError):check_math(row,'3×4=13\n20-12=8\n答案：8元')
        with self.assertRaises(ValueError):check_math(row,'3×4=12\n答案：9元')
    def test_memory_update(self):
        row={'checks':{'1':{'include':['团团'],'exclude':['豆豆']}}}
        check_memory(row,[{'role':'assistant','content':'现在叫团团。'}])
        with self.assertRaises(ValueError):check_memory(row,[{'role':'assistant','content':'现在叫豆豆。'}])
    def test_tool_dependencies_and_arguments(self):
        row={'names':{'multiply':'times','subtract':'minus'},'schemas':[{'name':'times'},{'name':'minus'}],'keys':['a','b']}
        ops=[{'kind':'multiply','values':[3,4]},{'kind':'subtract','values':[20,12]}]
        call=lambda name,a,b:{'call_id':'c1','name':name,'arguments':{'a':a,'b':b}}
        with self.assertRaises(ValueError):execute(row,call('minus',20,12),list(ops))
        with self.assertRaises(ValueError):execute(row,call('times',3,5),list(ops))
        remaining=list(ops)
        self.assertEqual(execute(row,call('times',4,3),remaining),{'value':12})
        self.assertEqual(execute(row,call('minus',20,12),remaining),{'value':8})
        self.assertEqual(remaining,[])
    def test_failure_is_actual_result(self):
        row={'names':{'lookup':'price'},'schemas':[{'name':'price'}],'keys':['a','b']}
        remaining=[{'kind':'lookup','item':'练习本'}]
        self.assertEqual(execute(row,{'call_id':'c1','name':'price','arguments':{'item':'练习本'}},remaining),{'ok':False,'error':'service_unavailable'})
        self.assertFalse(remaining)

if __name__=='__main__':unittest.main(verbosity=2)
