"""Run a learning-rate-only prefix of the frozen comprehensive curriculum."""

import array
from collections import Counter
import datetime
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import signal
import struct
import subprocess
import sys
from contextlib import contextmanager


STOP_STEP = 4096
RATE = .0001
COURSE_NAME = 'elementary-core-optimization-20261205-v1'
RUN_NAME = 'elementary-core-learning-rate-probe-20261205-v1'
FREEZE_SHA = '21cc66b7621bbf9d6062f9f40ef4ba61ad553cedcfd65c4edd313a73859f43f2'
PLAN_ORDER_SHA = 'be87a7a8b8c4f039d48d25bf368bacc4311674f25190995f07967a736898e986'
MANIFEST_SHA = '54c14b44e979f0d8d46e8c0c778c4f1c17be7e4499e0a3ac0c4e440fc7b020a2'
CONFIG_SHA = 'bc2d1653e26930a336e19d923c4475f9ad5e3468056f96fb80297fc628ca78e7'


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def write(path, data):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)


def now():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(timespec='seconds')


def build_training_argv(previous, output):
    require(previous['lr'] == .0003 and previous['steps'] == 18526 and previous['batch'] == 32 and
            previous['save_every'] == STOP_STEP and previous['device'] == 'cuda' and
            previous['resume'] is None and not previous['plan_only'] and not previous['verify_only'],
            'the source must be the completed batch-32 comparison')
    changes = dict(previous, lr=RATE, out=str(output))
    argv = []
    for key, value in changes.items():
        if key not in ('resume', 'plan_only', 'verify_only'):
            argv.extend(('--' + key.replace('_','-'), str(value)))
    return argv


def stop_after_checkpoint(check, request_stop):
    def observe(path, step):
        require(step == STOP_STEP and path.name == f'course.step{STOP_STEP}.json' and path.is_file(),
                'stop must follow the saved matched checkpoint')
        check(path, step)
        request_stop()
    return observe


def request_trainer_stop():
    request = signal.getsignal(signal.SIGINT)
    require(callable(request) and getattr(request, '__qualname__', '') == 'StopController.request',
            'trainer stop handler is not installed')
    request(signal.SIGINT, None)


@contextmanager
def bounded_trainer(core, observer):
    train = core.train
    def run(*args, **kwargs):
        previous = core.CHECKPOINT_OBSERVER
        core.CHECKPOINT_OBSERVER = observer
        try:
            return train(*args, **kwargs)
        finally:
            core.CHECKPOINT_OBSERVER = previous
    core.train = run
    try:
        yield
    finally:
        core.train = train


def verify_prefix(training, course, manifest):
    meta = load(training / 'run.meta.json')
    order = training / 'sample-order.u32pairs'
    require(sha(order) == PLAN_ORDER_SHA, 'actual scheduled order differs from the original experiment')
    require(meta['steps'] == STOP_STEP and meta['status'] == 'stopped' and not meta['unsafe_partial_update'],
            'the planned stop did not finish on a safe update boundary')
    source_order = meta['source_order']
    prior_meta = load(course / 'student-training-v1/run.meta.json')
    require(source_order == prior_meta['source_order'], 'source indices differ')
    raw = order.read_bytes()[:STOP_STEP * 32 * 8]
    require(len(raw) == STOP_STEP * 32 * 8, 'schedule prefix incomplete')
    counts = [Counter() for _ in source_order]
    for source, row in struct.iter_unpack('<II', raw):
        counts[source][row] += 1
    total = 0
    masses = {}
    original_snapshot = course / 'student-training-v1/course.step4096.ledger'
    for name, visits in zip(source_order, counts, strict=True):
        size = manifest['pools'][name]['rows']
        require(all(index < size for index in visits), f'course row out of range: {name}')
        expected = bytes(visits[i] for i in range(size))
        filename = f'{name}.exposure.u8'
        require((training/filename).read_bytes() == expected == (original_snapshot/filename).read_bytes(),
                f'committed exposure differs: {name}')
        desc = manifest['prior_exposures'][name]
        prior_path = Path(desc['path'])
        require(sha(prior_path) == desc['sha256'], f'ancestral exposure changed: {name}')
        prior = prior_path.read_bytes()
        cumulative = bytes(a+b for a,b in zip(prior,expected,strict=True))
        require(cumulative == (training/f'{name}.cumulative-exposure.u8').read_bytes() and
                max(cumulative) <= manifest['exposure_policies'][name]['ceiling'], f'cumulative cap failed: {name}')
        spec = manifest['pools'][name]['objective_scales']
        scale_path = Path(spec['path'])
        require(sha(scale_path) == spec['sha256'], f'objective scale changed: {name}')
        scales = array.array('d')
        scales.frombytes(scale_path.read_bytes())
        if sys.byteorder != 'little':
            scales.byteswap()
        mass = math.fsum(visits[i] * scales[i] for i in visits) * meta['plan']['row_coefficients'][name]
        require(math.isclose(mass,meta['pool_statistics'][name]['objective_coefficient_sum'],abs_tol=1e-8),
                f'actual objective coefficient sum differs: {name}')
        total += sum(expected)
        masses[name] = mass
    require(total == 131072, 'prefix visit count differs')
    return dict(steps=STOP_STEP, visits=total, sample_order_sha256=sha(order),
                prefix_sha256=hashlib.sha256(raw).hexdigest(), cumulative_caps_verified=True,
                coefficient_per_source=masses, stopped_at=meta['stopped_at'], started_at=meta['started_at'])


def main():
    root = Path(__file__).resolve().parent
    require(root.name == RUN_NAME, 'run from the private experiment directory')
    course = root.parent / COURSE_NAME
    report = root/'reports'
    report.mkdir(exist_ok=False)
    training = root/'student-training-v1'
    phase = 'validating'
    print(f'started_at={now()} phase={phase}', flush=True)

    def state(status, **extra):
        temporary = report/'status.partial'
        temporary.write_text(json.dumps(dict(status=status, phase=phase, observed_at=now(), deployment=False, **extra)),encoding='utf-8')
        temporary.replace(report/'status.json')

    def stage(name, command, required_file):
        nonlocal phase
        phase = name
        state('running')
        print(f'stage_started={name} at={now()}', flush=True)
        with (report/f'{name}.log').open('xb') as stream:
            subprocess.run(command, cwd=root, stdout=stream, stderr=subprocess.STDOUT, check=True)
        require(required_file.is_file(), f'{name} did not emit its completion record')
        write(report/f'{name}.finished.json',dict(finished_at=now(),artifact_sha256=sha(required_file)))

    state('running')
    try:
        frozen_path = course/'frozen-inputs.training.json'
        manifest_path = course/'package/manifest.training.json'
        require(sha(frozen_path) == FREEZE_SHA and sha(manifest_path) == MANIFEST_SHA, 'wrong frozen source')
        frozen = load(frozen_path)['files']
        require(len(frozen) == 324, 'unexpected input inventory')
        for name, digest in frozen.items():
            require(sha(Path(name)) == digest, f'frozen input changed: {name}')
        spec = importlib.util.spec_from_file_location('frozen_core_controller',course/'source/run_core_optimization.py')
        controller = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(controller)
        manifest = load(manifest_path)
        legacy, planning = controller.collect_legacy_inputs({})
        panels = controller.validate_additional_cases({},manifest['additional_acceptance'])
        original_meta = course/'student-training-v1/frozen.json'
        require(sha(original_meta) == CONFIG_SHA, 'original training configuration changed')
        configuration = load(original_meta)['configuration']
        require(Path(configuration['manifest']) == manifest_path and configuration['init'] == manifest['required_init']['path'],
                'configuration is from a different course or initialization')
        write(report/'input.json',dict(reference_frozen_sha256=sha(frozen_path), manifest_sha256=sha(manifest_path),
                                       original_configuration_sha256=sha(original_meta), entry_sha256=sha(Path(__file__)),
                                       previous_lr=configuration['lr'], lr=RATE, stop_step=STOP_STEP,
                                       deployment=False, unchanged_adam_and_data_order=True))
        controller.require_idle_gpu()
        phase = 'training'
        state('running')
        import train_comprehensive_course as core
        import train_learning_units
        argv = sys.argv[:]
        sys.argv = [train_learning_units.__file__, *build_training_argv(configuration, training)]

        def check_boundary(checkpoint, step):
            saved = load(Path(str(checkpoint)+'.meta.json'))
            require(saved['steps'] == step and saved['checkpoint_sha256'] == sha(checkpoint) and
                    saved['sample_order_sha256'] == PLAN_ORDER_SHA, 'saved boundary identity differs')
            write(report/'boundary.json',dict(checkpoint_sha256=saved['checkpoint_sha256'],step=step,observed_at=now()))

        try:
            with bounded_trainer(core,stop_after_checkpoint(check_boundary,request_trainer_stop)):
                train_learning_units.main()
        finally:
            sys.argv = argv
        audit = verify_prefix(training, course, manifest)
        checkpoint = training/'course.step4096.json'
        digest = sha(checkpoint)
        require(digest == sha(training/'course.stopped.step4096.json'), 'identical stopped weights required')
        stamp = datetime.datetime.fromisoformat(audit['stopped_at']).strftime('%Y-%m-%d-%H%M%S')
        formal = training / f'mixed-{stamp}-core-early-rate1e4-sameprefix.json'
        os.link(checkpoint, formal)
        formal_meta = load(Path(str(checkpoint)+'.meta.json'))
        formal_meta.update(audit, status='stopped_at_planned_budget', description='Comprehensive rate-only matched prefix',
                           batch=32, lr=RATE, finished_at=audit['stopped_at'], deployment=False, evals={'status':'pending'})
        write(Path(str(formal)+'.meta.json'),formal_meta)
        write(report/'completion-audit.json',dict(audit, checkpoint=str(formal),checkpoint_sha256=digest,deployment=False))
        # Release the training allocator before running the inference processes.
        import gc, torch
        gc.collect()
        torch.cuda.empty_cache()
        controller.ROOT = root
        partial = formal.with_suffix('.json.xz.partial')
        archive = formal.with_suffix('.json.xz')
        with partial.open('xb') as stream:
            compressor = subprocess.Popen(['xz','-T2','-6','-c',str(formal)],stdout=stream)
            try:
                index = controller.run_legacy(stage,legacy,planning,formal,digest)
                index.update(controller.run_additional(stage,panels,formal,digest,'candidate'))
            finally:
                status = compressor.wait()
            require(status == 0, 'weight compression failed')
            partial.replace(archive)
        controller.finish_candidate(formal,status,frozen,index,clock=now)
        phase = 'finished'
        state('finished_pending_content_review',checkpoint_sha256=digest)
        print(f'finished_at={now()} status=finished_pending_content_review',flush=True)
    except BaseException as error:
        state('failed',error=str(error))
        print(f'finished_at={now()} status=failed phase={phase}',flush=True)
        raise


if __name__ == '__main__':
    main()
