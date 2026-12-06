import unittest

from prepare_core_tool_chain_scales import double_chain_mass


class ToolChainScaleTests(unittest.TestCase):
    def test_chain_change_preserves_total_and_ineligible_rows(self):
        base=[1.,0.,1.,1.,1.,1.]
        scales=double_chain_mass(base,[False,True,False,True,False,False])
        self.assertAlmostEqual(sum(scales),5.)
        self.assertEqual(scales[1],0.)
        self.assertEqual(scales[3],2.)
        self.assertEqual(scales[0],.75)

    def test_no_chain_preserves_source_and_invalid_shift_fails(self):
        self.assertEqual(double_chain_mass([1.,1.],[False,False]),[1.,1.])
        with self.assertRaises(ValueError):
            double_chain_mass([1.,1.],[True,True])


if __name__=='__main__':
    unittest.main()
