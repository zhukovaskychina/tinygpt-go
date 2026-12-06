import math
import unittest
import torch
from course_structured_loss import row_objective


class StructuredLossTests(unittest.TestCase):
    def test_independent_scalar_ce_and_gradient_with_padding_and_each_auxiliary(self):
        logits=torch.tensor([[[2.,0.,-1.],[0.,2.,1.],[1.,0.,2.],[9.,0.,0.]]],requires_grad=True,dtype=torch.float64)
        targets=torch.tensor([[0,2,2,0]])
        mask=torch.tensor([[1,1,1,0]],dtype=torch.bool)
        answer=torch.tensor([[0,0,1,0]],dtype=torch.bool)
        critical=torch.tensor([[0,1,0,0]],dtype=torch.bool)
        stop=torch.tensor([[1,0,0,0]],dtype=torch.bool)
        loss,metrics=row_objective(torch,logits,targets,mask,answer,stop,.5,critical=critical,critical_weight=.5,stop_weight=.25)
        scalar=[]
        for values,label in zip(logits.detach().tolist()[0],targets.tolist()[0]):scalar.append(math.log(sum(math.exp(v) for v in values))-values[label])
        expected=(sum(scalar[:3])/3+.5*scalar[2]+.5*scalar[1]+.25*scalar[0])/2.25
        self.assertAlmostEqual(loss.item(),expected,places=10)
        loss.sum().backward()
        for pos,weight in enumerate([(1/3+.25)/2.25,(1/3+.5)/2.25,(1/3+.5)/2.25,0.]):
            values=logits.detach().tolist()[0][pos];den=sum(math.exp(v) for v in values)
            for col,value in enumerate(values):
                gradient=weight*(math.exp(value)/den-int(col==targets[0,pos]))
                self.assertAlmostEqual(logits.grad[0,pos,col].item(),gradient,places=10)

    def test_legacy_disabled_is_exact_original_convex_objective(self):
        torch.manual_seed(7);z=torch.randn(2,5,4);y=torch.randint(4,(2,5));m=torch.ones((2,5),dtype=torch.bool);a=m.clone();a[1]=False;s=m.clone();s[:,:-1]=False
        loss,metrics=row_objective(torch,z,y,m,a,s,.5,stop_weight=0,critical_weight=0)
        ce=torch.nn.functional.cross_entropy(z.transpose(1,2),y,reduction='none').mean(1)
        torch.testing.assert_close(loss,ce,rtol=0,atol=0)

    def test_user_padding_or_invalid_weight_cannot_receive_aux_supervision(self):
        z=torch.zeros((1,3,4));y=torch.zeros((1,3),dtype=torch.long);m=torch.tensor([[1,0,0]],dtype=torch.bool);empty=torch.zeros_like(m);bad=~m
        with self.assertRaises(ValueError):row_objective(torch,z,y,m,empty,bad,.5)
        with self.assertRaises(ValueError):row_objective(torch,z,y,m,empty,empty,.5,stop_weight=-1)

    def test_microbatch_partition_preserves_weighted_parameter_gradient(self):
        torch.manual_seed(19)
        features=torch.randn(4,6,3,dtype=torch.float64)
        initial=torch.randn(3,5,dtype=torch.float64)
        targets=torch.randint(5,(4,6));mask=torch.zeros((4,6),dtype=torch.bool)
        for i,length in enumerate([6,2,5,3]):mask[i,:length]=True
        stop=torch.zeros_like(mask)
        for i,length in enumerate([6,2,5,3]):stop[i,length-1]=True
        critical=torch.zeros_like(mask);critical[:,0]=True
        coefficients=torch.tensor([.2,.1,.3,.4],dtype=torch.float64)
        results=[]
        for chunk in [1,3,4]:
            parameter=initial.clone().requires_grad_()
            total=0.
            for begin in range(0,4,chunk):
                end=min(begin+chunk,4)
                objective,_=row_objective(torch,features[begin:end]@parameter,targets[begin:end],mask[begin:end],stop[begin:end],stop[begin:end],.5,critical=critical[begin:end],critical_weight=.5,stop_weight=.25)
                loss=(objective*coefficients[begin:end]).sum();loss.backward();total+=loss.item()
            results.append((total,parameter.grad.clone()))
        for total,gradient in results[1:]:
            self.assertAlmostEqual(total,results[0][0],places=12)
            torch.testing.assert_close(gradient,results[0][1],rtol=1e-12,atol=1e-12)


if __name__=='__main__':unittest.main()
