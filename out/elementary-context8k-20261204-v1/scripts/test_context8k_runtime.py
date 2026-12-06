import unittest
from context8k_runtime import ExposureQueue,adaptive_chunks,targeted_encoding
import train_comprehensive_course as core
class RuntimeTests(unittest.TestCase):
    def test_second_pass_never_repeats_a_previously_seen_row(self):
        prior=bytes([1,0,1,0,0]);q=ExposureQueue(5,8,17,prior)
        total=list(prior)
        for i in q.order:total[i]+=1
        self.assertEqual(total,[2,2,2,2,2])
        with self.assertRaises(ValueError):ExposureQueue(5,9,17,prior)
    def test_adaptive_batches_cover_every_row_without_attention_budget_overrun(self):
        class Corpus:
            def length(self,i):return [2,2,4,8,8][i]
        rows=[('a',i) for i in range(5)];chunks=list(adaptive_chunks(rows,{'a':Corpus()},4,64))
        self.assertEqual([s for chunk in chunks for s in chunk],rows)
        self.assertTrue(all(len(c)*max(Corpus().length(i) for _,i in c)**2<=64 for c in chunks))
    def test_long_history_masks_only_requested_target_and_preserves_ids(self):
        row={'messages':[{'role':'user','content':'甲'},{'role':'assistant','content':'乙'},{'role':'user','content':'丙'},{'role':'assistant','content':'丁'}],'answer_spans':[{'message_index':3,'start':0,'end':1}]}
        enc={c:i+2 for i,c in enumerate('问答：\n甲乙丙丁')};original=core.encode_dialog(row,enc,'')
        row['supervised_message_indices']=[3];actual=targeted_encoding(core.encode_dialog,row,enc,'')
        self.assertEqual(actual[0],original[0]);self.assertLess(sum(actual[1]),sum(original[1]));self.assertEqual(sum(actual[1]),3)
        row['supervised_message_indices']=[1]
        with self.assertRaises(ValueError):targeted_encoding(core.encode_dialog,row,enc,'')
    def test_adaptive_weighted_gradient_matches_unpadded_individual_rows(self):
        try:import torch
        except ImportError:self.skipTest('run numerical check in GPU environment')
        import copy,sys
        from pathlib import Path
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
        from torch_gpt import GPT
        class Corpus:
            def __init__(self):
                self.ids=[];self.mask=[];self.aux=[];self.stop=[];self.offsets=[0]
                for n in [2,3,5,9]:
                    self.ids.extend([0]+[2+i%3 for i in range(n-1)]+[1]);self.mask.extend([0]+[1]*n);self.aux.extend([0]*n+[1]);self.stop.extend([0]*n+[1]);self.offsets.append(len(self.ids))
            def length(self,i):return self.offsets[i+1]-self.offsets[i]-1
        torch.manual_seed(7);a=GPT(dict(dim=4,heads=1,layers=1,vocab_size=5,context=12,gelu=True));b=copy.deepcopy(a);corpora={'a':Corpus()};samples=[('a',i) for i in range(4)];plan={'mode':core.POOL_MEAN_MODE,'row_coefficients':{'a':.25}}
        for model,chunks in [(a,[[s] for s in samples]),(b,list(adaptive_chunks(samples,corpora,4,81)))]:
            for chunk in chunks:
                x,y,mask,aux,stop=core.tensors(torch,corpora,chunk,'cpu');objective,_=core.row_objective(torch,model(x),y,mask,aux,stop,.5);core.weighted_objective(torch,objective,chunk,plan).backward()
        for x,y in zip(a.parameters(),b.parameters()):self.assertTrue(torch.allclose(x.grad,y.grad,atol=2e-6,rtol=2e-5))
if __name__=='__main__':unittest.main(verbosity=2)
