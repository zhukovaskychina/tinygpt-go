import copy
import unittest
from score_gelu_control import validate_activation

class GELUScoringConfig(unittest.TestCase):
    def fixture(self,activation):
        config=dict(vocab_size=649,context=4096,dim=64,heads=4,layers=3,fused=True)
        if activation=='gelu':config['gelu']=True
        return config,dict(version=4 if activation=='gelu' else 1,config=copy.deepcopy(config))
    def test_both_explicit_activations(self):
        for activation in ('relu','gelu'):
            cfg,record=self.fixture(activation)
            validate_activation(cfg,record,activation)
    def test_raw_config_cannot_mask_model_activation(self):
        relu,_=self.fixture('relu');gelu,record=self.fixture('gelu')
        with self.assertRaises(ValueError):validate_activation(relu,record,'relu')
        with self.assertRaises(ValueError):validate_activation(gelu,record,'relu')
        with self.assertRaises(ValueError):validate_activation(relu,record,'gelu')
    def test_invalid_versions_or_other_architectures_rejected(self):
        for activation in ('relu','gelu'):
            cfg,record=self.fixture(activation);record['version']=3
            with self.assertRaises(ValueError):validate_activation(cfg,record,activation)
            cfg,record=self.fixture(activation);cfg['alibi']=True
            with self.assertRaises(ValueError):validate_activation(cfg,record,activation)
            cfg,record=self.fixture(activation);record['config']['dim']=96
            with self.assertRaises(ValueError):validate_activation(cfg,record,activation)
            cfg,record=self.fixture(activation);record['byte_fallback']=True
            with self.assertRaises(ValueError):validate_activation(cfg,record,activation)
            cfg,record=self.fixture(activation);cfg['future_architecture']=True
            with self.assertRaises(ValueError):validate_activation(cfg,record,activation)
    def test_schema_types_and_incompatible_fallback_version(self):
        cfg,record=self.fixture('relu');record['version']=True
        with self.assertRaises(ValueError):validate_activation(cfg,record,'relu')
        cfg,record=self.fixture('relu');record['version']=2
        with self.assertRaises(ValueError):validate_activation(cfg,record,'relu')
        for field,value in [('fused',1),('dim',64.0)]:
            cfg,record=self.fixture('relu');cfg[field]=value
            with self.assertRaises(ValueError):validate_activation(cfg,record,'relu')

if __name__=='__main__':unittest.main()
