import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_core_learning_rate_probe import build_training_argv, stop_after_checkpoint


class LearningRateProbeTests(unittest.TestCase):
    def test_only_optimizer_rate_changes_in_frozen_training_arguments(self):
        previous = dict(manifest='/m', init='/i', persona='/p', out='/old', steps=18526,
                        batch=32, mode='typed-finite-exposure-v1', resume=None, microbatch=32,
                        seed=20261205, max_microbatch_attention=268435456, lr=.0003,
                        answer_aux_weight=.5, stop_aux_weight=.25, critical_aux_weight=.5,
                        log_every=250, save_every=4096, device='cuda', plan_only=False, verify_only=False)
        argv = build_training_argv(previous, Path('/new'))
        options = dict(zip(argv[::2], argv[1::2], strict=True))
        for arg, value in previous.items():
            if arg in ('resume','plan_only','verify_only'):
                self.assertNotIn('--'+arg, options)
            elif arg == 'out':
                self.assertEqual(Path(options['--out']),Path('/new'))
            elif arg == 'lr':
                self.assertEqual(float(options['--lr']),.0001)
            else:
                self.assertEqual(options['--'+arg.replace('_','-')],str(value))
        with self.assertRaises(ValueError):
            build_training_argv(dict(previous,lr=.001), Path('/new'))

    def test_boundary_requests_stop_after_persisted_matching_checkpoint_only(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'course.step4096.json'
            path.write_bytes(b'checkpoint')
            calls = []
            def request():
                calls.append('stop')
            def check(checkpoint, step):
                self.assertEqual((checkpoint,step),(path,4096))
                calls.append('persisted')
            callback = stop_after_checkpoint(check,request)
            with self.assertRaises(ValueError):
                callback(path,4095)
            self.assertEqual(calls,[])
            callback(path,4096)
            self.assertEqual(calls,['persisted','stop'])


if __name__=='__main__':
    unittest.main()
