#!/usr/bin/env python3
"""Offline source/host/object checks. No linkable kext, installer or power action."""
from pathlib import Path
import argparse
from collections import Counter
import difflib
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parent
WORK = AUDIT.parent
SDK = WORK/'asus-upgrade-latest/build/deps/MacKernelSDK'
LILU = WORK/'asus-upgrade-latest/build/deps/Lilu.kext/Contents/Resources'
BASE = AUDIT/'fb-timing-divguard-v1/project/src/NootedGreen'
ap = argparse.ArgumentParser()
ap.add_argument('mode', choices=['asan', 'tsan', 'kernel', 'prepare-integration', 'integration', 'baseline-compare', 'native'])
mode = ap.parse_args().mode


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(argv, name, timeout=50):
    p = subprocess.run([str(x) for x in argv], capture_output=True, text=True, timeout=timeout,
                       env={**os.environ, 'SOURCE_DATE_EPOCH': '1793448000'})
    (HERE/(name+'.json')).write_text(json.dumps({'argv': [str(x) for x in argv], 'returncode': p.returncode,
        'stdout': p.stdout, 'stderr': p.stderr}, indent=2)+'\n')
    assert p.returncode == 0, p.stderr or p.stdout
    return p.stdout


flags = ['-arch', 'x86_64', '-mkernel', '-nostdinc', '-nostdinc++', '-fno-builtin',
         '-fno-common', '-fno-stack-protector', '-mmacosx-version-min=13.0',
         '-DKERNEL', '-DKERNEL_PRIVATE', '-DDRIVER_PRIVATE', '-DAPPLE', '-DNeXT',
         '-DDEBUG=1', '-DAPPLE_KEXT_ASSERTIONS=1', '-isystem', str(SDK/'Headers'),
         '-I'+str(LILU), '-O2', '-g', '-std=gnu++17', '-fno-exceptions', '-fno-rtti',
         '-fapple-kext', '-Wno-deprecated-declarations', '-Wno-inconsistent-missing-override',
         '-Wno-unused-parameter']

if mode in ('asan', 'tsan'):
    sanitizer = 'address,undefined' if mode == 'asan' else 'thread'
    exe = HERE/('test-timer-'+mode)
    run(['/usr/bin/clang++', '-std=c++17', '-O1', '-g', '-pthread',
         '-fsanitize='+sanitizer, '-fno-omit-frame-pointer', HERE/'test-timer.cpp', '-o', exe], mode+'-compile')
    output = run([exe], mode+'-run')
    result = json.loads(output)
    assert result['all_passed'] and result['scenarios'] == 8 and result['pause_resume_cycles'] == 300
    (HERE/(mode+'-result.json')).write_text(json.dumps(result, indent=2)+'\n')
    print(output, end='')
elif mode == 'kernel':
    run(['/usr/bin/clang++', *flags, '-c', HERE/'kernel-compile-check.cpp',
         '-o', HERE/'kernel-compile-check.o'], 'kernel-compile')
    symbols = run(['/usr/bin/nm', '-u', HERE/'kernel-compile-check.o'], 'kernel-undefined')
    assert '_thread_call_allocate_with_options' in symbols and '_thread_call_cancel_wait' in symbols
    assert '_thread_call_free' in symbols and 'NootedGreen_kern_start' not in symbols
    print(json.dumps({'kernel_object_compiled': True, 'linked_or_executed': False}))
elif mode == 'prepare-integration':
    cpp = BASE/'kern_gen11.cpp'
    assert sha(cpp) == '544f3c2229b8de74a92a956641252c9189f710076e08a0bb51bbaace63fbbce4'
    out = HERE/'integration/src/NootedGreen'
    assert not out.exists(), 'Do not overwrite an existing review copy'
    shutil.copytree(BASE, out)
    before = cpp.read_text()
    after = before
    anchor = '#include "kern_gen11.hpp"\n'
    assert after.count(anchor) == 1
    after = after.replace(anchor, anchor + '#include "PeriodicThreadCall.hpp"\n'
        '#include "KernelThreadCallRuntime.hpp"\n'
        'using V71Timer = PeriodicThreadCall<KernelThreadCallRuntime>;\n'
        'static KernelThreadCallRuntime gV71Runtime;\n'
        'static V71Timer gV71Timer{gV71Runtime};\n')
    start = after.index('\t\t\t\tauto *emrSvc = static_cast<IOService *>(that);')
    end = after.index('\n\t\t\t}', start)
    old_start = after[start:end]
    assert old_start.count('thread_call_allocate') == 1 and old_start.count('emrSvc->retain()') == 1
    new_start = '''\t\t\t\tauto *emrSvc = static_cast<IOService *>(that);
\t\t\t\t// Offline ownership integration only: no PM entry calls pause/resume yet.
\t\t\t\tconst bool ready = gV71Timer.initialize(emrSvc,
\t\t\t\t    [](void *ctx, const V71Timer &owner) -> bool {
\t\t\t\t        if (!owner.enabled() || !NGreen::callback || !NGreen::callback->mmioValid()) return false;
\t\t\t\t        v71EmrEnforcer(ctx, nullptr);
\t\t\t\t        return NGreen::callback && NGreen::callback->mmioValid();
\t\t\t\t    }, 50);
\t\t\t\tif (ready && gV71Timer.resume())
\t\t\t\t    SYSLOG("ngreen", "V71: owned GGTT enforcer armed, 50 ms");'''
    after = after[:start]+new_start+after[end:]
    function = 'void Gen11::v71EmrEnforcer(thread_call_param_t param0, thread_call_param_t param1) {\n'
    assert after.count(function) == 1
    after = after.replace(function, function+'\tif (!NGreen::callback || !NGreen::callback->mmioValid()) return;\n')
    start = after.index('\t// V74: Re-arm FOREVER — never stop. 50ms interval.', after.index(function))
    end = after.index('\n}\n', start)
    old_tail = after[start:end]
    assert old_tail.count('thread_call_allocate') == 1 and old_tail.count('emrSvc->release()') == 2
    after = after[:start]+'\t// The single owner handles rearm, retain, cancellation and shutdown.\n'+after[end:]
    (out/'kern_gen11.cpp').write_text(after)
    for name in ['PeriodicThreadCall.hpp', 'KernelThreadCallRuntime.hpp']:
        shutil.copyfile(HERE/name, out/name)

    def ggtt(text):
        a = text.index('\tif (v116DummyPhys) {', text.index(function))
        return text[a:text.index('\n\t}', a)+3]
    assert ggtt(before) == ggtt(after)
    original = {str(p.relative_to(BASE)): sha(p) for p in BASE.rglob('*') if p.is_file()}
    modified = {str(p.relative_to(out)): sha(p) for p in out.rglob('*') if p.is_file()}
    changed = sorted(k for k in original if original[k] != modified.get(k))
    assert changed == ['kern_gen11.cpp']
    assert sorted(modified.keys()-original.keys()) == ['KernelThreadCallRuntime.hpp', 'PeriodicThreadCall.hpp']
    diff = ''.join(difflib.unified_diff(before.splitlines(True), after.splitlines(True),
                                      fromfile='B366/kern_gen11.cpp', tofile='offline/kern_gen11.cpp'))
    (HERE/'source.diff').write_text(diff)
    result = {'baseline_source': str(BASE), 'source_cpp_sha256': sha(cpp),
        'derived_tree': str(out), 'changed_original_files': changed,
        'added_files': sorted(modified.keys()-original.keys()),
        'GGTT_protection_body_unchanged': True, 'GGTT_body_sha256': hashlib.sha256(ggtt(before).encode()).hexdigest(),
        'original_source_unmodified': sha(cpp) == original['kern_gen11.cpp'],
        'derived_files': modified, 'PM_hooks_connected': False,
        'driver_teardown_owner_connected': False, 'kext_linked': False, 'installable': False}
    (HERE/'integration-source-verification.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({'offline_copy_prepared': True, 'GGTT_body_unchanged': True, 'installable': False}))
elif mode == 'integration':
    src = HERE/'integration/src/NootedGreen/kern_gen11.cpp'
    d = json.loads((HERE/'integration-source-verification.json').read_text())
    for name, expected in d['derived_files'].items():
        assert sha(src.parent/name) == expected
    run(['/usr/bin/clang++', *flags, '-DPRODUCT_NAME=NootedGreen', '-DMODULE_VERSION=1.0.0',
         '-c', src, '-o', HERE/'kern_gen11-integration.o'], 'integration-compile')
    print(json.dumps({'integration_translation_unit_compiled': True, 'kext_linked': False}))
elif mode == 'baseline-compare':
    baseline = HERE/'kern_gen11-baseline-check.o'
    run(['/usr/bin/clang++', *flags, '-DPRODUCT_NAME=NootedGreen', '-DMODULE_VERSION=1.0.0',
         '-c', BASE/'kern_gen11.cpp', '-o', baseline], 'baseline-compile')
    def warnings(name):
        stderr = json.loads((HERE/name).read_text())['stderr']
        return Counter(re.findall(r'warning: (.*)', stderr))
    old = warnings('baseline-compile.json')
    new = warnings('integration-compile.json')
    added = new-old
    assert not added, dict(added)
    oldnm = run(['/usr/bin/nm', str(baseline)], 'baseline-symbols')
    newnm = run(['/usr/bin/nm', str(HERE/'kern_gen11-integration.o')], 'integration-symbols')
    def constructors(text):
        return set(l.split()[-1] for l in text.splitlines()
                   if '_GLOBAL__sub_I_' in l or '__cxx_global_var_init' in l)
    assert not constructors(newnm)-constructors(oldnm)
    result = {'baseline_warning_count': sum(old.values()), 'integration_warning_count': sum(new.values()),
        'added_warning_messages': dict(added), 'new_dynamic_global_initializers': sorted(constructors(newnm)-constructors(oldnm)),
        'object_only': True}
    (HERE/'baseline-comparison.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result))
elif mode == 'native':
    source = Path('/System/Library/KernelCollections/BootKernelExtensions.kc')
    b = source.read_bytes()
    assert hashlib.sha256(b).hexdigest() == '21d6da1c4c3e7b72dddf5144da8a4c4b48e294249a16018a5006b61bb2155ccc'
    at = 32; segments = []
    for _ in range(struct.unpack_from('<I', b, 16)[0]):
        cmd, size = struct.unpack_from('<II', b, at)
        if cmd == 0x19: segments.append(struct.unpack_from('<4Q', b, at+24))
        at += size
    def offset(va, n):
        matches = [s for s in segments if s[0] <= va and va+n <= s[0]+s[3]]
        assert len(matches) == 1
        vm, _, fileoff, _ = matches[0]
        return fileoff+va-vm
    checks = [
        (0x3be861, '4489f183e10241f6c6038d0ccd21020000ba010200000f45d166895840c740440100000066895042', 'options1 yields flags0x221; options0 yields0x201; allocated refcount1'),
        (0x3bf5e2, '0fb7734240f6c62075288845d784c07442', 'ONCE bit0x20 branches before ordinary pending-cancel success shortcut'),
        (0x3bf614, '4889df4489e689c3e8cff7ffff89d9', 'ONCE branch calls waiting helper regardless of cancellation boolean'),
        (0x3bee61, 'f6c308745689d883c8026641894642', 'helper tests running flag0x8 and registers waiter'),
        (0x3bebbd, '48837b280075350fb74342a840752d', 'free rejects queued or rescheduled calls'),
        (0x3bf574, '9c58a9000200000f84f8020000', 'cancel_wait rejects interrupts disabled'),
        (0x3bf59f, '483958080f84f2020000', 'cancel_wait checks own current call'),
    ]
    rows = []
    for low, expected, meaning in checks:
        va = 0xffffff8000000000+low; raw = bytes.fromhex(expected); p = offset(va, len(raw))
        assert b[p:p+len(raw)] == raw
        rows.append({'va': hex(va), 'bytes': expected, 'meaning': meaning, 'passed': True})
    result = {'source': str(source), 'source_sha256': hashlib.sha256(b).hexdigest(),
        'kernel_uuid': '1291D44A-C0CD-3AC7-A9E4-CA2749B33959', 'instruction_checks': rows,
        'ONCE_allocated_supported': True, 'ordinary_cancel_wait_true_is_not_drainage_proof': True,
        'new_self_rearm_after_cancel_still_requires_admission_gate': True,
        'no_target_code_executed': True, 'live_execution_attested': False}
    (HERE/'native-verification.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({'native_checks': len(rows), 'passed': True}))
