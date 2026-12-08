"""CPU-only numerical checks of the conditional attention training intervention."""
import math
import unittest

import torch

from query_name_qk_loss import Anchor,align_question,row_sum


class CharacterEncoder:
    def encode(self,text):
        return list(map(ord,text))


class ObjectiveTest(unittest.TestCase):
    def setUp(self):
        torch.set_num_threads(1)

    def test_full_identity_and_causal_character_offsets(self):
        q="请根据已知信息回答。云秋比轻云秋大。云秋比墨山桥南小。轻云秋比云秋大吗？"
        prefix="角色：云秋。\n"
        enc=CharacterEncoder()
        ids=[0]+enc.encode(prefix+"问："+q+"\n答：答案：是。")
        ta=align_question(q,prefix,enc,ids)
        self.assertEqual([ids[a.query] for a in ta],[ord("秋"),ord("秋")])
        self.assertNotEqual(ta[0].entity,ta[1].entity)
        counts=[len(a.mentions[a.entity]) for a in ta]
        self.assertEqual(counts,[1,2])
        offset=1+len(prefix+"问：")
        self.assertEqual(ta[1].mentions[ta[1].entity],(offset+q.index("云秋")+1,offset+q.rindex("。云秋比墨")+2))
        self.assertTrue(all(p<t.query for t in ta for hits in t.mentions for p in hits))

    def test_closed_form_and_gradient_go_to_selected_native_head(self):
        q=torch.zeros((1,7,4),dtype=torch.float64)
        k=torch.zeros_like(q)
        q[0,5,2]=2
        k[0,1,2]=0.8
        k[0,2,2]=-0.4
        k[0,0,2]=0.1
        q.requires_grad_()
        k.requires_grad_()
        target=[(Anchor(5,0,((1,2),(0,))),)]
        loss,stats=row_sum(q,k,1,2,target)
        z=[2*v/math.sqrt(2) for v in (.8,-.4,.1)]
        target_e=(math.exp(z[0])+math.exp(z[1]))/2
        expected=math.log1p(math.exp(z[2])/target_e)
        self.assertAlmostEqual(loss.item(),expected,12)
        loss.backward()
        self.assertEqual(int(stats["queries"]),1)
        self.assertTrue(all(k.grad[0,p,2]<0 for p in (1,2)))
        self.assertGreater(k.grad[0,0,2],0)
        self.assertEqual(float(k.grad[:,:,:2].abs().max()),0)
        self.assertEqual(float(q.grad[0,:5,:].abs().max()),0)
        self.assertTrue(torch.autograd.gradcheck(lambda qq,kk:row_sum(qq,kk,1,2,target)[0],(q,k),eps=1e-6))

    def test_each_entity_counts_once_and_each_row_has_unit_weight(self):
        q=torch.ones((2,8,1),dtype=torch.float64)
        k=torch.zeros_like(q)
        k[:,0:4]=0.7
        k[:,4]=-0.3
        few=((0,),(4,))
        many=((0,1,2,3),(4,))
        a=Anchor(6,0,few)
        b=Anchor(7,0,many)
        loss,_=row_sum(q,k,0,1,[(a,),(a,b)])
        self.assertAlmostEqual(loss.item(),2*math.log1p(math.exp(-1)),12)
        parts=sum(row_sum(q[i:i+1],k[i:i+1],0,1,[x])[0] for i,x in enumerate([(a,),(a,b)]))
        self.assertAlmostEqual(loss.item(),parts.item(),12)

    def test_future_self_padding_missing_and_single_candidate(self):
        q=torch.ones((1,9,1),dtype=torch.float64,requires_grad=True)
        k=torch.arange(9.,dtype=torch.float64).view(1,9,1).requires_grad_()
        valid=torch.ones(1,9,dtype=torch.bool)
        valid[0,3]=False
        targets=[(Anchor(5,0,((0,3,5,6),(2,))),
                  Anchor(5,-1,((0,),(2,))),Anchor(5,0,((0,),(6,))),Anchor(3,0,((0,),(2,))))]
        loss,stats=row_sum(q,k,0,1,targets,valid)
        self.assertAlmostEqual(loss.item(),math.log1p(math.exp(2)),12)
        self.assertEqual({k:int(v) for k,v in stats.items()},dict(rows=1,queries=1,missing=1,no_competitor=1,invalid_query=1))
        loss.backward()
        self.assertEqual(k.grad[0,[1,3,4,5,6,7,8],0].abs().sum(),0.)

    def test_empty_or_all_invalid_is_finite_differentiable_zero(self):
        for targets in ([()],[(Anchor(2,-1,()),)],[(Anchor(-1,0,((0,),(1,))),)]):
            q=torch.ones((1,4,1),requires_grad=True)
            k=torch.ones_like(q,requires_grad=True)
            loss,stats=row_sum(q,k,0,1,targets)
            loss.backward()
            self.assertEqual(loss.item(),0.)
            self.assertEqual(q.grad.abs().sum()+k.grad.abs().sum(),0.)
            self.assertEqual(int(stats["queries"]),0)


if __name__=="__main__":
    unittest.main(verbosity=2)
