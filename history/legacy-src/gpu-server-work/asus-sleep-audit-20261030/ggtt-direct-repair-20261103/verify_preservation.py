"""Audit original-source preservation. Reads candidate; writes local proof only.

This does not test kernel execution or authorize installation. Added direct-route
files are identified and hashed, not certified correct by this audit.
"""
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import difflib
import hashlib
import json
import re
import subprocess

HERE = Path(__file__).resolve().parent
BASE_PROJECT = HERE.parent / 'fb-timing-divguard-v1/project'
REVIEW_PROJECT = HERE / 'project'
PREFIX = 'src/NootedGreen/'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def files(path):
    return {str(f.relative_to(path)): sha(f) for f in path.rglob('*') if f.is_file()}


def remove_exact(source, addition):
    assert source.count(addition) == 1, ('missing/duplicate allowed addition', addition)
    return source.replace(addition, '')


def warning_counts(path):
    result = Counter()
    for row in json.loads(path.read_text()):
        for line in row['stderr'].splitlines():
            if ': warning:' in line:
                result[line.split(': warning:', 1)[1].strip()] += 1
    return result


def main():
    before = files(BASE_PROJECT)
    after = files(REVIEW_PROJECT)
    manifest = json.loads((HERE / 'input-manifest.json').read_text())
    assert before == manifest['input_source_sha256'], 'base source drift'
    assert before[PREFIX + 'kern_gen11.cpp'] == '544f3c2229b8de74a92a956641252c9189f710076e08a0bb51bbaace63fbbce4'
    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    changed = sorted(k for k in before if after.get(k) != before[k])
    expected_added = sorted(PREFIX + name for name in (
        'ASUSDirectLrca.hpp', 'DirectLrcaRuntime.inc',
        'DirectLrcaTransactions.hpp', 'RetainedBufferSlot.hpp'))
    assert added == expected_added, added
    assert not removed, removed
    assert changed == [PREFIX + 'kern_gen11.cpp', PREFIX + 'kern_gen11.hpp'], changed
    overlays_match = {name: after[PREFIX + name] == sha(HERE / name)
                      for name in (Path(p).name for p in added)}

    cpp_path = PREFIX + 'kern_gen11.cpp'
    old_cpp = (BASE_PROJECT / cpp_path).read_text()
    cpp = (REVIEW_PROJECT / cpp_path).read_text()
    normalized = cpp
    allowed_cpp_additions = (
        '#include "RetainedBufferSlot.hpp"\n#include "ASUSDirectLrca.hpp"\n#include "DirectLrcaTransactions.hpp"\nstatic void initDirectLrca();\n',
        '    initDirectLrca();\n',
        '#include "DirectLrcaRuntime.inc"\n',
        '            installDirectProfile(patcher,index,address,size);\n',
        '    if (gDirectRequested) { directLrcaReset(); return; }\n',
        '    if (gDirectRequested) { directLrcaInit(that); return ret; }\n',
        '    if (gDirectRequested) { directLrcaWith(ctx); return ctx; }\n',
    )
    for addition in allowed_cpp_additions:
        normalized = remove_exact(normalized, addition)
    assert normalized == old_cpp, 'unexpected original cpp edit'
    assert cpp.count('gDirectRequested') == 3
    assert old_cpp.count('thread_call_allocate') == cpp.count('thread_call_allocate')
    assert old_cpp.count('thread_call_enter') == cpp.count('thread_call_enter')
    assert not re.search(r'PeriodicThreadCall|KernelThreadCallRuntime', cpp)

    hpp_path = PREFIX + 'kern_gen11.hpp'
    old_hpp = (BASE_PROJECT / hpp_path).read_text()
    hpp = (REVIEW_PROJECT / hpp_path).read_text()
    # Declarations are confined to the new direct-route methods; bodies live in
    # the four added files and are outside this original-payload audit.
    declarations = (
        '    static volatile uint32_t *directLrcaSource(void *buffer);\n',
        '    static bool directLrcaContext(void *ctx,void *&buffer);\n',
        '    static void directLrcaInit(void *ctx);\n',
        '    static void directLrcaCopy(void *buffer,uint64_t ticket);\n',
        '    static void directLrcaWith(void *ctx);\n',
        '    static void directLrcaReset();\n',
    )
    for declaration in declarations:
        hpp = remove_exact(hpp, declaration)
    assert hpp == old_hpp, 'unexpected original header edit'

    v116_start = '\t// V116: Re-enforce GGTT[0]'
    v116_end = '\t// V74: Re-arm FOREVER'
    v116_original = old_cpp.split(v116_start, 1)[1].split(v116_end, 1)[0]
    v116_candidate = cpp.split(v116_start, 1)[1].split(v116_end, 1)[0]
    assert v116_original == v116_candidate
    # All original cpp bytes are preserved, including original routes for the
    # six IORegistry markers, cursor, AUX, NVRAM, D13, timing guard and BCS.
    protected_headers = [p for p in before if Path(p).name.startswith('ASUS')]
    assert all(before[p] == after[p] for p in protected_headers)

    build = json.loads((HERE / 'candidate-build/result.json').read_text())
    binary = HERE / 'candidate-build/NootedGreen.kext/Contents/MacOS/NootedGreen'
    binary_sha_matches = sha(binary) == build['sha256']
    assert binary_sha_matches
    uid = subprocess.run(['/usr/bin/dwarfdump', '--uuid', str(binary)],
                         capture_output=True, text=True, check=True).stdout
    assert 'UUID: ' + build['module_uuid'] in uid
    subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(binary.parents[2])],
                   capture_output=True, check=True)
    log = json.loads((HERE / 'candidate-build/log.json').read_text())
    assert all(row['returncode'] == 0 for row in log)
    baseline_warnings = warning_counts(HERE.parent / 'worker-pm-repair-20261103/baseline-build/log.json')
    warnings = warning_counts(HERE / 'candidate-build/log.json')
    warning_delta = dict(warnings - baseline_warnings)
    assert not warning_delta, warning_delta
    cpp_row = [row for row in log if any(str(v).endswith('/kern_gen11.cpp') for v in row['argv'])]
    assert len(cpp_row) == 1
    compiled_object = HERE / 'candidate-build/objects/kern_gen11.o'
    build_fresh_by_mtime = all(p.stat().st_mtime_ns <= compiled_object.stat().st_mtime_ns
                              for p in (REVIEW_PROJECT / PREFIX).iterdir() if p.is_file())
    # Old review builds predate source manifests. New build.py requires equality
    # before compilation, after compilation and after signing; each is saved.
    manifest_available = 'source_manifest_unchanged' in build
    manifest_matches_current = None
    if manifest_available:
        assert build['source_manifest_unchanged']
        source_manifests = [json.loads((HERE / 'candidate-build' / name).read_text())
                            for name in build['source_manifests']]
        assert len(source_manifests) == 3 and all(v == source_manifests[0] for v in source_manifests)
        digest = hashlib.sha256(json.dumps(source_manifests[0], sort_keys=True,
                                          separators=(',', ':')).encode()).hexdigest()
        assert digest == build['source_manifest_sha256']
        current_src = {p[len(PREFIX):]: value for p, value in after.items() if p.startswith(PREFIX)}
        manifest_matches_current = source_manifests[0] == current_src
    proof = {
        'captured_local': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
        'scope': 'source preservation and recorded build integrity; added-file correctness excluded',
        'baseline': str(BASE_PROJECT), 'candidate': str(REVIEW_PROJECT),
        'baseline_source_sha256': before, 'candidate_source_sha256': after,
        'added': added, 'removed': removed, 'changed': changed,
        'candidate_overlay_matches_root': overlays_match,
        'allowed_cpp_insertion_groups': len(allowed_cpp_additions),
        'allowed_new_method_declarations': len(declarations),
        'normalized_original_cpp_identical': True,
        'normalized_original_header_identical': True,
        'original_ASUS_headers_identical': protected_headers,
        'all_original_timers_unchanged': True,
        'V116_GGTT_worker_payload_byte_identical': True,
        'original_BCS_source_preserved': True,
        'six_original_marker_routes_preserved': True,
        'cursor_AUX_NVRAM_D13_timing_guard_source_preserved': True,
        'six_markers_runtime_verified_by_this_audit': False,
        'build_sha256_matches_result': binary_sha_matches,
        'recorded_build': build,
        'full_build_commands_all_succeeded': True,
        'full_kext_signature_verified': True,
        'baseline_warning_count': sum(baseline_warnings.values()),
        'candidate_warning_count': sum(warnings.values()),
        'new_warning_messages': warning_delta,
        'build_not_older_than_current_project_sources_by_mtime': build_fresh_by_mtime,
        'compilation_time_source_hash_manifest_available': manifest_available,
        'compiled_source_manifest_matches_current_project': manifest_matches_current,
        'installed': False, 'sleep_fixed': False, 'power_actions': [], 'EFI_writes': [],
    }
    (HERE / 'preservation-verification.json').write_text(json.dumps(proof, ensure_ascii=False, indent=2) + '\n')
    diff = ''.join(difflib.unified_diff(old_cpp.splitlines(True), cpp.splitlines(True),
                                     fromfile='B366/kern_gen11.cpp', tofile='direct/kern_gen11.cpp'))
    diff += ''.join(difflib.unified_diff(old_hpp.splitlines(True),
                                       (REVIEW_PROJECT / hpp_path).read_text().splitlines(True),
                                       fromfile='B366/kern_gen11.hpp', tofile='direct/kern_gen11.hpp'))
    (HERE / 'preservation-source.diff').write_text(diff)
    print(json.dumps({k: proof[k] for k in (
        'normalized_original_cpp_identical', 'normalized_original_header_identical',
        'all_original_timers_unchanged', 'V116_GGTT_worker_payload_byte_identical',
        'candidate_overlay_matches_root', 'baseline_warning_count', 'candidate_warning_count',
        'new_warning_messages', 'build_not_older_than_current_project_sources_by_mtime')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
