"""Build/run policy tests only; never query hardware or install code."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
import subprocess

ROOT = Path(__file__).resolve().parent
sources = ['GGTTZeroArgumentGuard.hpp', 'test-guard.cpp', 'policy-object.cpp',
           'verify_host.py']


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    before = {name: sha(ROOT / name) for name in sources}
    rows = []

    def run(argv):
        p = subprocess.run(argv, capture_output=True, text=True, timeout=60)
        rows.append({'argv': argv, 'returncode': p.returncode,
                     'stdout': p.stdout, 'stderr': p.stderr})
        (ROOT / 'commands.json').write_text(json.dumps(rows, indent=2) + '\n')
        if p.returncode:
            raise RuntimeError(p.stderr or p.stdout)
        return p.stdout

    compiler = run(['/usr/bin/clang++', '--version'])
    exe = ROOT / 'test-guard-asan'
    run(['/usr/bin/clang++', '-std=c++17', '-O2', '-g', '-Wall', '-Wextra',
         '-Werror', '-fsanitize=address,undefined', '-fno-omit-frame-pointer',
         str(ROOT / 'test-guard.cpp'), '-o', str(exe)])
    test = json.loads(run([str(exe)]))
    assert test['pass'] and not test['hardware_io']
    obj = ROOT / 'policy-object.o'
    run(['/usr/bin/clang++', '-std=c++17', '-O2', '-Wall', '-Wextra', '-Werror',
         '-fno-exceptions', '-fno-rtti', '-c', str(ROOT / 'policy-object.cpp'),
         '-o', str(obj)])
    imports = run(['/usr/bin/nm', '-u', str(obj)]).strip()
    assert not imports, imports
    asm = run(['/usr/bin/otool', '-tvV', str(obj)])
    (ROOT / 'policy-object.asm').write_text(asm)
    after = {name: sha(ROOT / name) for name in sources}
    assert before == after
    result = {'recorded_local': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
              'all_passed': True, 'compiler': compiler,
              'sanitizers': ['AddressSanitizer', 'UndefinedBehaviorSanitizer'],
              'test_result': test, 'policy_object_imports': [],
              'source_hashes': before, 'sources_unchanged_during_test': True,
              'binary_sha256': sha(exe), 'policy_object_sha256': sha(obj),
              'original_stub_compiled_and_called': True,
              'original_stub_return_ABI': 'void',
              'hardware_accesses': [], 'kernel_builds': [],
              'snapshot_publication_or_retirement_implemented': False,
              'native_writer_closure_proven': False,
              'hardware_atomicity_or_readiness_proven': False,
              'life_or_PM_binding_proven': False,
              'deployable': False, 'EFI_writes': [], 'power_actions': []}
    (ROOT / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({k: result[k] for k in ['all_passed', 'test_result',
                                           'source_hashes', 'deployable']}))


if __name__ == '__main__':
    main()
