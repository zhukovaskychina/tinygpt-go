"""Verify genuine history flow and that private authoring cards stay private."""
import unittest
from natural import Natural
class Fake(Natural):
    def __init__(self,broken=False):self.state={};self.requests=[];self.result=None;self.error=None;self.broken=broken
    def generate(self,requests,maximum):
        self.requests.extend(requests);out=[]
        for ident,messages in requests:
            user=':user' in ident;turn=int(ident[-1])
            text=('我想接着聊第'+str(turn)+'个小细节。') if user else ('关于这个细节，我有第'+str(turn)+'个简短回应。')
            if self.broken and not user and turn==2:text='【对话】标签泄漏'
            out.append({'raw_text':text,'finish_reason':'eos'})
        return out
    def accept(self,row,messages,extra=None):self.result=messages
    def reject(self,row,error):self.error=str(error)
    def progress(self,*_):pass
def row():return {'id':'fixture','capability':'dialogue','topic':'画画','scene':'画小猫','initial_intent':'分享','constraints':['铅笔','十分钟'],'trajectory_style':'接着聊','fictional_child_grade':3,'turns':4}
class History(unittest.TestCase):
    def test_actor_sees_actual_reply_assistant_sees_no_card(self):
        f=Fake();f.conversations([row()]);self.assertIsNone(f.error)
        self.assertEqual([m['role'] for m in f.result],['user','assistant']*4)
        user2=next(m for ident,m in f.requests if ident.endswith(':user2'))
        self.assertIn('关于这个细节，我有第1个简短回应。',user2[-1]['content'])
        for ident,messages in f.requests:
            if ':assistant' in ident:self.assertFalse(any('虚构场景卡' in m['content'] or '铅笔' in m['content'] for m in messages))
    def test_invalid_reply_never_enters_next_turn(self):
        f=Fake(True);f.conversations([row()]);self.assertIsNone(f.result);self.assertIn('marker',f.error)
        self.assertFalse(any(ident.endswith(':user3') for ident,_ in f.requests))
if __name__=='__main__':unittest.main(verbosity=2)
