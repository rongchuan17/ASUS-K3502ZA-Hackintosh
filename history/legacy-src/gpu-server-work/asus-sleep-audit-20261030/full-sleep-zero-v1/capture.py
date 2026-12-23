"""Read-only before/after capture for case 5fba9f24. No power actions."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import argparse
import json
import plistlib
import struct
import subprocess
import sys
from s2_decode import decode

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'fb-timing-divguard-v1'))
from host_common import files, verify_volume

ap = argparse.ArgumentParser()
ap.add_argument('mode', choices=['before', 'after'])
opt = ap.parse_args()
now = datetime.now(ZoneInfo('Asia/Shanghai'))
out = HERE/(opt.mode+'-'+now.strftime('%Y%m%d-%H%M%S'))
out.mkdir(exist_ok=False)
manifest = json.loads((HERE/'candidate-manifest.json').read_text())
qualified = json.loads(Path((HERE/'latest-qualification.txt').read_text().strip()).read_text())
restored = json.loads((HERE/'restored-receipt.json').read_text())
assert qualified['software_qualified'] and qualified['user_daily_functions_confirmed']
assert restored['baseline_restored_on_disk']
assert restored['runtime']['boot_uuid'] == qualified['runtime']['boot_uuid']
if opt.mode == 'before':
    assert not (HERE/'latest-before.txt').exists(), 'Do not replace an existing trial baseline'

def run(name, argv):
    p = subprocess.run(argv, capture_output=True, timeout=45)
    (out/(name+'.raw')).write_bytes(p.stdout)
    (out/(name+'.stderr')).write_bytes(p.stderr)
    assert p.returncode == 0, (name, p.returncode)
    return p.stdout

def config_args(profile):
    c = plistlib.loads((HERE/'review-package'/profile/'OC/config.plist').read_bytes())
    return c['NVRAM']['Add']['7C436110-AB2A-4BBB-A880-FE41995C9F82']['boot-args'].strip()

def walk(x):
    if isinstance(x, dict):
        yield x
        for child in x.get('IORegistryEntryChildren', []): yield from walk(child)
    elif isinstance(x, list):
        for child in x: yield from walk(child)

boot = run('boot', ['/usr/sbin/sysctl', '-n', 'kern.bootsessionuuid']).decode().strip()
same_qualified_boot = boot == qualified['runtime']['boot_uuid']
if opt.mode == 'before': assert same_qualified_boot
uid = manifest['candidate_ng_uuid'] if same_qualified_boot else manifest['baseline_ng_uuid']
profile = 'candidate' if same_qualified_boot else 'rollback'
kernel = run('kernel', ['/usr/sbin/sysctl', '-n', 'kern.uuid']).decode().strip()
args = run('args', ['/usr/sbin/sysctl', '-n', 'kern.bootargs']).decode().strip()
loaded = run('loaded', ['/usr/bin/kmutil', 'showloaded', '--list-only']).decode()
guard = struct.unpack('<8I', run('guard', ['/usr/sbin/sysctl', '-b', 'debug.ngreen_asus_timing_guard']))
full = struct.unpack('<8I', run('fullsleep', ['/usr/sbin/sysctl', '-b', 'debug.ngreen_asus_fullsleep'])) if same_qualified_boot else None
stats = run('stats', ['/usr/bin/pmset', '-g', 'stats']).decode()
run('assertions', ['/usr/bin/pmset', '-g', 'assertions'])
traces = []
roots = []
for name in ['root-a', 'root-b']:
    root = plistlib.loads(run(name, ['/usr/sbin/ioreg', '-a', '-l', '-p', 'IOService', '-d', '1']))
    assert isinstance(root, dict)
    roots.append(root)
    traces.append(decode(root['asus-sleepdiag-trace-s2']))
fan = list(walk(plistlib.loads(run('fan', ['/usr/sbin/ioreg', '-a', '-l', '-r', '-c', 'AsusK35FanControl']))))
fan_states = [n.get('State', {}) for n in fan if n.get('IOObjectClass') == 'AsusK35FanControl']
fixes = {'asus-bcs-build': 'v9-bcs-legacy-optin', 'asus-bcs-legacy-route': True,
         'asus-sleepdiag-nvramfix-state': 'applied', 'asus-d13tc2-state': 'applied-21-sites',
         'asus-ui-timeout-installed': True, 'asus-ui-timeout-build': 'ui-timeout-v1-on-v9'}
identities = {'com.StezzaPilot.NootedGreen': uid,
              'com.xxxxx.driver.AppleIntelTGLGraphicsFramebuffer': 'B96A8448-9D17-3F78-B76D-15A0B359A9A0',
              'com.xxxxx.driver.AppleIntelTGLGraphics': 'BA3AA1C0-FE6B-33B3-9D85-73F848394E3D',
              'as.vit9696.Lilu': '38ACFA46-F60C-3795-B868-EF32F98C78ED',
              'com.apple.driver.AppleRTC': '0774141D-5C4D-3358-9664-E597F882147A'}
ids_ok = all(len([line for line in loaded.splitlines() if (bid+' (') in line and expected in line]) == 1 for bid, expected in identities.items())
verify_volume(manifest['partition_uuid'])
backup = Path((HERE.parent/'actual-gpu-power-route-20261102/latest-current-baseline.txt').read_text().strip())
expected = json.loads((backup/'backup-manifest.json').read_text())
actual = files(Path('/Volumes/OC/EFI'))
stable = traces[0]['sha256'] == traces[1]['sha256'] and not traces[-1]['rejected_slots'] and not traces[-1]['missing_committed_sequences']
checks = {'kernel_uuid': kernel == '1291D44A-C0CD-3AC7-A9E4-CA2749B33959',
          'expected_loaded_identities': ids_ok, 'runtime_bootargs_match_expected_profile': args == config_args(profile),
          'live_divide_guard': list(guard) == manifest['existing_timing_guard_expected'],
          'six_repair_markers': all(roots[-1].get(k) == v for k, v in fixes.items()),
          'fan_cached_idle': len(fan_states) == 1 and fan_states[0].get('LeaseActive') is False and fan_states[0].get('RecoveryRequired') is False,
          'stable_committed_S2': stable, 'EFI_matches_305_file_baseline': actual == expected,
          'boot_stable': boot == run('end-boot', ['/usr/sbin/sysctl', '-n', 'kern.bootsessionuuid']).decode().strip()}
if same_qualified_boot:
    checks['live_fullsleep_candidate'] = list(full) == manifest['candidate_fullsleep_status_expected'] and roots[-1].get('asus-fullsleep-state') == 'native-sleep0-admitted'
report_paths = []
for directory in [Path('/Library/Logs/DiagnosticReports'), Path.home()/'Library/Logs/DiagnosticReports']:
    if directory.is_dir():
        report_paths.extend(f for f in directory.iterdir() if f.is_file() and (f.name.startswith('Sleep Wake Failure') or ('panic' in f.name.lower() and f.suffix in {'.ips', '.panic'})))
result = {'case_uuid': manifest['case_uuid'], 'captured_local': now.isoformat(), 'mode': opt.mode,
          'boot_uuid': boot, 'same_qualified_boot': same_qualified_boot, 'loaded_ng_uuid': uid,
          'checks': checks, 'all_checks_passed': all(checks.values()), 'stats': stats,
          'trace': traces[-1], 'guard': list(guard), 'fullsleep': list(full) if full else None,
          'repair_markers': {k: roots[-1].get(k) for k in fixes},
          'report_inventory': {str(f): {'mtime_ns': f.stat().st_mtime_ns, 'bytes': f.stat().st_size} for f in report_paths},
          'power_actions': [], 'physical_EFI_writes': [], 'sleep_success_proven': False}
if opt.mode == 'after':
    before_path = Path((HERE/'latest-before.txt').read_text().strip())
    before = json.loads((before_path/'snapshot.json').read_text())
    result['before'] = str(before_path)
    result['same_boot'] = before['boot_uuid'] == boot
    delta = traces[-1]['next'] - before['trace']['next']
    result['trace_window_complete'] = result['same_boot'] and stable and 0 <= delta <= 128
    result['new_events'] = [e for e in traces[-1]['events'] if e['sequence'] > before['trace']['next']] if result['trace_window_complete'] else []
    result['cross_reset_trace_inference_permitted'] = False
    result['new_reports'] = []
    for f in report_paths:
        if result['report_inventory'][str(f)] == before['report_inventory'].get(str(f)): continue
        if f.stat().st_size > 2*1024*1024:
            result['new_reports'].append({'source': str(f), 'copied': False, 'reason': 'size limit'})
            continue
        destination = out/'reports'/f.name
        destination.parent.mkdir(exist_ok=True)
        destination.write_bytes(f.read_bytes())
        result['new_reports'].append({'source': str(f), 'copy': str(destination), 'copied': True})
(out/'snapshot.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
(HERE/('latest-'+opt.mode+'.txt')).write_text(str(out)+'\n')
print(json.dumps({'snapshot': str(out), 'boot_uuid': boot, 'checks': checks, 'S2_next': traces[-1]['next'], 'power_actions': []}))
if opt.mode == 'before': assert all(checks.values()), 'Baseline not ready; no sleep guidance'
