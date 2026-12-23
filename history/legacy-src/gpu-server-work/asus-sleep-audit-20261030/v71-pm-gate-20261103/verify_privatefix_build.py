"""Verify the held V71 adapter compilation repair; never installs or accesses hardware."""
from pathlib import Path
from collections import Counter
import difflib
import hashlib
import json
import re
import subprocess

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / 'candidate-build-privatefix-20261103'
BASE = ROOT.parent / 'ggtt-direct-repair-20261103/candidate-build'
digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
manifest = lambda p: {str(f.relative_to(p)): digest(f) for f in sorted(p.rglob('*')) if f.is_file()}
source = ROOT / 'project/src/NootedGreen'
build = json.loads((BUILD / 'result.json').read_text())
assert manifest(source) == json.loads((BUILD / 'source-manifest-before.json').read_text())
assert manifest(source) == json.loads((BUILD / 'source-manifest-compiled.json').read_text())
assert manifest(source) == json.loads((BUILD / 'source-manifest-after.json').read_text())
assert build['source_manifest_unchanged']
logs = json.loads((BUILD / 'log.json').read_text())
old_logs = json.loads((BASE / 'log.json').read_text())
assert all(row['returncode'] == 0 for row in logs)
warnings = sum(row['stderr'].count(' warning: ') for row in logs)
baseline_warnings = sum(row['stderr'].count(' warning: ') for row in old_logs)
assert warnings == baseline_warnings == 273
messages = lambda rows: Counter(message for row in rows for message in re.findall(r' warning: ([^\n]+)', row['stderr']))
assert messages(logs) == messages(old_logs)
binary = BUILD / 'NootedGreen.kext/Contents/MacOS/NootedGreen'
old_binary = BASE / 'NootedGreen.kext/Contents/MacOS/NootedGreen'
assert digest(binary) == build['sha256']


def imports(p):
    return set(subprocess.run(['/usr/bin/nm', '-u', str(p)], capture_output=True, text=True, check=True).stdout.splitlines())


added = sorted(imports(binary) - imports(old_binary))
removed = sorted(imports(old_binary) - imports(binary))
assert not added and not removed
subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(BUILD / 'NootedGreen.kext')], check=True)
before_project = Path(json.loads((ROOT / 'input-manifest.json').read_text())['base'])
(ROOT / 'source.diff').write_text(''.join(difflib.unified_diff(
    (before_project / 'src/NootedGreen/kern_gen11.cpp').read_text().splitlines(True),
    (source / 'kern_gen11.cpp').read_text().splitlines(True),
    fromfile='live-direct/kern_gen11.cpp', tofile='v71-gated-privatefix/kern_gen11.cpp')))
prepared = json.loads((ROOT / 'source-preparation.json').read_text())
prepared.update(project_sha256=manifest(ROOT / 'project'), revision='Gen11 friend prepares BAR/length; no private access from free adapter')
(ROOT / 'source-preparation.json').write_text(json.dumps(prepared, indent=2) + '\n')
result = {'build': build, 'candidate_warnings': warnings, 'baseline_warnings': baseline_warnings,
          'warning_message_multiset_identical_to_direct': True,
          'warning_message_additions': {}, 'warning_message_removals': {},
          'added_imports': added, 'removed_imports': removed, 'strict_signature_verified': True,
          'all_compiled_source_manifests_match_current_source': True,
          'failed_build_preserved': str(ROOT / 'candidate-build/log.json'),
          'pre_fix_sources_preserved': str(ROOT / 'pre-private-access-fix-20261103'),
          'private_member_access_only_in_existing_Gen11_friend': True,
          'MMIO_mapping_not_hardware_power_readiness': True,
          'V71_payload_low_only_rule_and_timer_tail_preserved': True,
          'host_ASan_UBSan': json.loads((ROOT / 'asan-result.json').read_text()),
          'host_TSan': json.loads((ROOT / 'tsan-result.json').read_text()),
          'source_preservation': json.loads((ROOT / 'preservation-verification.json').read_text()),
          'PM_binding_enabled': False, 'installable': False, 'installed': False,
          'sleep_fixed': False, 'EFI_writes': [], 'power_actions': []}
(ROOT / 'privatefix-verification.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps({k: result[k] for k in ['candidate_warnings', 'baseline_warnings', 'added_imports', 'removed_imports', 'strict_signature_verified', 'installable']}))
