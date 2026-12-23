"""Read local package and test controller file primitives on temporary fake EFI.

Never calls controller.main/context/runtime/verify_volume. No physical EFI,
machine queries or power operations. Not a crash/power-loss durability proof.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime
from zoneinfo import ZoneInfo
import ast
import hashlib
import importlib.util
import json
import plistlib

ROOT = Path(__file__).resolve().parent
CONFIG = 'OC/config.plist'
NG = 'OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def filemap(path):
    return {str(p.relative_to(path)): digest(p) for p in sorted(path.rglob('*')) if p.is_file()}


def rejected(action):
    try:
        action()
    except (RuntimeError, FileExistsError, OSError):
        return
    raise AssertionError('operation was unexpectedly accepted')


def main():
    m = json.loads((ROOT / 'candidate-manifest.json').read_text())
    spec = importlib.util.spec_from_file_location('direct_operator_under_test', ROOT / 'control.py')
    ctl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ctl)
    # Only pure local file primitives below are invoked. The run() function
    # becomes a trap so any accidental live-machine command fails immediately.
    def no_commands(*args, **kwargs):
        raise AssertionError('machine/subprocess command attempted')
    ctl.run = no_commands
    ctl.verify_volume = no_commands
    package = ROOT / 'review-package'
    base = json.loads(Path(m['baseline_manifest']).read_text())
    assert len(base) == 305
    assert filemap(Path(m['baseline_backup'])) == base
    assert digest(ROOT / 'control.py') == m['controller_sha256']
    assert m['changed_existing_files'] == [CONFIG, NG]
    assert m['assistant_power_actions_authorized'] is False
    assert m['sleep_test_ready'] is False and m['sleep_fixed'] is False
    for profile in ('candidate', 'rollback'):
        assert filemap(package / profile) == m[profile + '_files']
        assert set(m[profile + '_files']) == {CONFIG, NG}
    assert all(base[k] == value for k, value in m['rollback_files'].items())
    candidate_config = plistlib.loads((package / 'candidate' / CONFIG).read_bytes())
    rollback_config = plistlib.loads((package / 'rollback' / CONFIG).read_bytes())
    guid = '7C436110-AB2A-4BBB-A880-FE41995C9F82'
    old_args = rollback_config['NVRAM']['Add'][guid]['boot-args']
    assert candidate_config['NVRAM']['Add'][guid]['boot-args'] == old_args.rstrip() + ' -ngreenasusdirectlrca'
    candidate_config['NVRAM']['Add'][guid]['boot-args'] = old_args
    assert candidate_config == rollback_config
    assert digest(package / 'candidate' / NG) == m['candidate_ng_sha256']
    # Review the actual mutation loop order. This complements the fault tests,
    # which exercise atomic/restore but never execute the live install branch.
    controller_source = (ROOT / 'control.py').read_text()
    tree = ast.parse(controller_source)
    loop_lists = []
    for n in ast.walk(tree):
        if isinstance(n, ast.For) and isinstance(n.iter, ast.List):
            loop_lists.append([e.id if isinstance(e, ast.Name) else None for e in n.iter.elts])
    assert ['NG', 'CONFIG'] in loop_lists
    assert ['CONFIG', 'NG'] in loop_lists
    assert "except Exception as install_error:" in controller_source
    assert "except Exception as rollback_error:" in controller_source
    assert "failure.update({'all_305_baseline_restored':False,'rollback_error':str(rollback_error)})" in controller_source
    assert controller_source.count("save(out/'rollback-after-error.json',failure)") == 2
    literal_commands = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'run':
            if n.args and isinstance(n.args[0], ast.List) and isinstance(n.args[0].elts[0], ast.Constant):
                literal_commands.append(n.args[0].elts[0].value)
    assert set(literal_commands) <= {'/usr/sbin/sysctl', '/usr/bin/kmutil', '/usr/sbin/ioreg', '/usr/bin/codesign'}

    passed = []
    original_root, original_efi = ctl.ROOT, ctl.EFI
    with TemporaryDirectory(prefix='asus-operator-audit-', dir='/tmp') as td:
        temp = Path(td)
        fake_package = temp / 'review-package' / 'rollback'
        rollback = {CONFIG: b'baseline-config', NG: b'baseline-driver', 'unrelated.bin': b'keep'}
        candidate = {CONFIG: b'candidate-config', NG: b'candidate-driver', 'unrelated.bin': b'keep'}
        for relative in (CONFIG, NG):
            p = fake_package / relative
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(rollback[relative])
        ctl.ROOT = temp
        test_case = {'case_uuid': '12345678-1234-1234-1234-123456789abc'}
        def setup(name, contents):
            ctl.EFI = temp / name
            for relative, content in contents.items():
                p = ctl.EFI / relative
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(content)
            return filemap(ctl.EFI)
        b = {k: hashlib.sha256(v).hexdigest() for k, v in rollback.items()}
        target = {k: hashlib.sha256(v).hexdigest() for k, v in candidate.items()}
        setup('atomic-good', rollback)
        ctl.atomic(NG, candidate[NG], b[NG], test_case)
        assert filemap(ctl.EFI) == {**b, NG: target[NG]}
        passed.append('atomic replacement preserves unrelated files')
        before = filemap(ctl.EFI)
        rejected(lambda: ctl.atomic(NG, rollback[NG], b[NG], test_case))
        assert filemap(ctl.EFI) == before
        passed.append('wrong expected input rejected without mutation')
        setup('atomic-collision', rollback)
        tmp = (ctl.EFI / NG).with_name('.NootedGreen.D1-123456781234.tmp')
        tmp.write_bytes(b'preexisting')
        rejected(lambda: ctl.atomic(NG, candidate[NG], b[NG], test_case))
        assert tmp.read_bytes() == b'preexisting' and digest(ctl.EFI / NG) == b[NG]
        passed.append('existing temporary file preserved and replacement refused')
        setup('atomic-replace-failure', rollback)
        original_replace = ctl.os.replace
        def fail_replace(*args, **kwargs):
            raise OSError('injected rename failure')
        ctl.os.replace = fail_replace
        try:
            rejected(lambda: ctl.atomic(NG, candidate[NG], b[NG], test_case))
        finally:
            ctl.os.replace = original_replace
        assert filemap(ctl.EFI) == b
        passed.append('rename failure leaves active EFI unchanged and cleans owned temporary')
        for number, mixed in enumerate((rollback, candidate,
                                      {**rollback, CONFIG: candidate[CONFIG]},
                                      {**rollback, NG: candidate[NG]})):
            setup('restore-state-' + str(number), mixed)
            ctl.restore(test_case, b, target)
            assert filemap(ctl.EFI) == b
        passed.append('restore handles baseline, candidate and both partial two-file states')
        for name, unknown in (
            ('restore-unknown-key', {**candidate, 'unknown.bin': b'unknown'}),
            ('restore-unknown-target-content', {**candidate, CONFIG: b'unknown'}),
            ('restore-unknown-unrelated-content', {**candidate, 'unrelated.bin': b'unknown'}),
        ):
            before = setup(name, unknown)
            rejected(lambda: ctl.restore(test_case, b, target))
            assert filemap(ctl.EFI) == before
            passed.append(name + ' rejected without mutation')
        setup('restore-second-write-failure', candidate)
        original_atomic = ctl.atomic
        order = []
        def fail_driver(relative, data, expected, case):
            order.append(relative)
            if relative == NG:
                raise OSError('injected second restore write failure')
            return original_atomic(relative, data, expected, case)
        ctl.atomic = fail_driver
        try:
            rejected(lambda: ctl.restore(test_case, b, target))
        finally:
            ctl.atomic = original_atomic
        assert order == [CONFIG, NG]
        assert filemap(ctl.EFI) == {**b, NG: target[NG]}
        ctl.restore(test_case, b, target)
        assert filemap(ctl.EFI) == b
        passed.append('partial restore removes opt-in config before driver and is retryable')
    ctl.ROOT, ctl.EFI = original_root, original_efi
    proof = {
        'captured_local': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
        'controller_sha256': digest(ROOT / 'control.py'),
        'package_preparer_sha256': digest(ROOT / 'prepare_package.py'),
        'candidate_manifest_sha256': digest(ROOT / 'candidate-manifest.json'),
        'reviewed_candidate_uuid': m['candidate_ng_uuid'],
        'reviewed_candidate_sha256': m['candidate_ng_sha256'],
        'local_package_exact_two_files_per_profile': True,
        'rollback_matches_original_305_file_backup': True,
        'config_only_semantic_change_is_opt_in_flag': True,
        'install_order': [NG, CONFIG], 'restore_order': [CONFIG, NG],
        'volume_identity_guard': 'partition UUID and UMaster USB ancestry before action',
        'no_power_command_in_controller': True,
        'literal_command_executables': sorted(set(literal_commands)),
        'offline_fault_scenarios': passed,
        'all_offline_fault_scenarios_passed': True,
        'installation_and_rollback_error_receipts_statically_reviewed': True,
        'blocking_findings': [],
        'limitations': [
            'Review and temporary-filesystem tests do not qualify actual hardware or full sleep.',
            'Controller install main branch and live volume verification were not executed by this reviewer.',
            'Two-file replacement is sequential. Abrupt termination may leave a mixed state; restore accepts only known baseline/candidate states.',
            'Both installation and rollback errors now have a separate failure receipt; that new main-branch error reporting was statically reviewed only.',
            'Partial rescue creation before mutation can leave an incomplete rescue directory; active EFI is unchanged and a subsequent install refuses to reuse it.',
            'Abrupt termination during temporary-file creation can leave an extra file. Generic restore refuses unknown files until they are inspected.',
            'No crash/power-loss or removable-volume persistence guarantee is established by local fsync/readback tests.',
        ],
        'installed_by_review': False, 'machine_queries_by_review': [],
        'physical_EFI_writes_by_review': [], 'power_actions_by_review': [],
    }
    (ROOT / 'operator-review.json').write_text(json.dumps(proof, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'candidate_uuid': m['candidate_ng_uuid'],
                      'blocking_findings': [], 'offline_scenario_groups': len(passed),
                      'all_passed': True, 'physical_EFI_writes': []}))


if __name__ == '__main__':
    main()
