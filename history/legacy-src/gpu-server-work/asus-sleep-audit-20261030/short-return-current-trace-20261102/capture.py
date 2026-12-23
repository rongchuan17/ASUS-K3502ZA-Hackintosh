#!/usr/bin/env python3
"""Read-only snapshots for ONE user-manual early-return observation; no power calls."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import argparse
import hashlib
import json
import plistlib
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parent
sys.path.insert(0, str(AUDIT/'fb-timing-divguard-v1'))
from host_common import files, verify_volume


def decode(data):
    if not isinstance(data, bytes) or len(data) != 5152:
        raise ValueError('S2 size/type mismatch')
    magic, version, capacity, sequence, stride, *reserved = struct.unpack_from('<8I', data)
    if (magic, version, capacity, stride) != (0x32505341, 2, 128, 40) or any(reserved):
        raise ValueError('S2 header mismatch')
    if sequence >= 0xfffffe00:
        raise ValueError('S2 sequence near wrap; no across-wrap inference')
    events = []
    rejected = []
    for slot in range(capacity):
        begin, event, ns, fb, power, life, detail, end, reserved = struct.unpack_from('<IIQ6I', data, 32+slot*40)
        if not begin and not end:
            continue
        if begin != end or not begin or begin > sequence or sequence-begin >= capacity or (begin-1) % capacity != slot or reserved:
            rejected.append(slot)
            continue
        events.append({'sequence': begin, 'event': event, 'uptime_ns': ns,
                       'fb_index': fb, 'power': power, 'lifecycle': life, 'detail': detail})
    events.sort(key=lambda e: e['sequence'])
    if len({e['sequence'] for e in events}) != len(events):
        raise ValueError('duplicate committed sequence')
    present = {e['sequence'] for e in events}
    missing = [s for s in range(max(1, sequence-capacity+1), sequence+1) if s not in present]
    return {'next': sequence, 'events': events, 'rejected_slots': rejected,
            'missing_committed_sequences': missing,
            'sha256': hashlib.sha256(data).hexdigest()}


def walk(x):
    if isinstance(x, dict):
        yield x
        for child in x.get('IORegistryEntryChildren', []):
            yield from walk(child)
    elif isinstance(x, list):
        for child in x:
            yield from walk(child)


ap = argparse.ArgumentParser()
ap.add_argument('mode', choices=['before', 'after'])
opt = ap.parse_args()
now = datetime.now(ZoneInfo('Asia/Shanghai'))
out = HERE/(opt.mode+'-'+now.strftime('%Y%m%d-%H%M%S'))
out.mkdir(parents=True, exist_ok=False)


def run(name, argv):
    p = subprocess.run(argv, capture_output=True, timeout=45)
    (out/(name+'.raw')).write_bytes(p.stdout)
    (out/(name+'.stderr')).write_bytes(p.stderr)
    if p.returncode:
        raise RuntimeError(f'{name}: command failed ({p.returncode})')
    return p.stdout


boot = run('boot', ['/usr/sbin/sysctl', '-n', 'kern.bootsessionuuid']).decode().strip()
kernel = run('kernel', ['/usr/sbin/sysctl', '-n', 'kern.uuid']).decode().strip()
args = run('args', ['/usr/sbin/sysctl', '-n', 'kern.bootargs']).decode().strip()
loaded = run('loaded', ['/usr/bin/kmutil', 'showloaded', '--list-only']).decode()
guard = struct.unpack('<8I', run('guard', ['/usr/sbin/sysctl', '-b', 'debug.ngreen_asus_timing_guard']))
stats = run('stats', ['/usr/bin/pmset', '-g', 'stats']).decode()
root = []
traces = []
for n in ['root-a', 'root-b']:
    nodes = list(walk(plistlib.loads(run(n, ['/usr/sbin/ioreg', '-a', '-l', '-p', 'IOService', '-d', '1']))))
    matched = [node for node in nodes if 'asus-sleepdiag-trace-s2' in node]
    if len(matched) != 1:
        raise ValueError('Expected exactly one S2 root')
    root.append(matched[0]); traces.append(decode(matched[0]['asus-sleepdiag-trace-s2']))
fan = list(walk(plistlib.loads(run('fan', ['/usr/sbin/ioreg', '-a', '-l', '-r', '-c', 'AsusK35FanControl']))))
fan_states = [n.get('State', {}) for n in fan if n.get('IOObjectClass') == 'AsusK35FanControl']
fan_idle = len(fan_states) == 1 and fan_states[0].get('LeaseActive') is False and fan_states[0].get('RecoveryRequired') is False
fixes = {'asus-bcs-build': 'v9-bcs-legacy-optin', 'asus-bcs-legacy-route': True,
         'asus-sleepdiag-nvramfix-state': 'applied', 'asus-d13tc2-state': 'applied-21-sites',
         'asus-ui-timeout-installed': True, 'asus-ui-timeout-build': 'ui-timeout-v1-on-v9'}
fixed = all(root[-1].get(k) == v for k, v in fixes.items())
identities = {
    'com.StezzaPilot.NootedGreen': 'B3665127-95AA-3C4A-8E14-FA46D01A8263',
    'com.xxxxx.driver.AppleIntelTGLGraphicsFramebuffer': 'B96A8448-9D17-3F78-B76D-15A0B359A9A0',
    'as.vit9696.Lilu': '38ACFA46-F60C-3795-B868-EF32F98C78ED',
}
ids_ok = all(len([l for l in loaded.splitlines() if bid in l and uid in l]) == 1 for bid, uid in identities.items())
verify_volume('44850DE5-5A93-43B2-AAC9-C455AF6047E4')
back = Path((AUDIT/'actual-gpu-power-route-20261102/latest-current-baseline.txt').read_text().strip())
expected = json.loads((back/'backup-manifest.json').read_text())
actual = files(Path('/Volumes/OC/EFI'))
cfg = plistlib.loads(Path('/Volumes/OC/EFI/OC/config.plist').read_bytes())
disk_args = cfg['NVRAM']['Add']['7C436110-AB2A-4BBB-A880-FE41995C9F82']['boot-args'].strip()
stable = (traces[0]['sha256'] == traces[1]['sha256'] and
          not traces[-1]['rejected_slots'] and not traces[-1]['missing_committed_sequences'])
confirmation_path = HERE/'user-boot-confirmation.json'
confirmed_boot = json.loads(confirmation_path.read_text())['boot_uuid'] if confirmation_path.exists() else '47CFFB84-6C31-4E1D-8980-1AD29D654E7C'
checks = {'kernel_uuid': kernel == '1291D44A-C0CD-3AC7-A9E4-CA2749B33959',
          'previously_confirmed_boot': boot == confirmed_boot,
          'loaded_identities': ids_ok, 'live_divide_guard': guard == (1,32,1,1,1,1,0,0),
          'six_repair_markers': fixed, 'fan_cached_idle': fan_idle,
          'stable_committed_S2': stable, 'EFI_matches_305_file_backup': actual == expected,
          'bootargs_match_current_disk': args == disk_args}
end_boot = run('end-boot', ['/usr/sbin/sysctl', '-n', 'kern.bootsessionuuid']).decode().strip()
checks['boot_stable'] = end_boot == boot
result = {'captured_local': now.isoformat(), 'boot_uuid': boot, 'mode': opt.mode,
          'checks': checks, 'ready_for_manual_observation_if_separately_authorized': all(checks.values()),
          'guard': list(guard), 'stats': stats, 'repair_markers': {k: root[-1].get(k) for k in fixes},
          'trace': traces[-1], 'fan_cached_idle': fan_idle, 'EFI_regular_files': len(actual),
          'power_actions': [], 'physical_EFI_writes': [], 'authorization_granted_by_capture': False}
report_paths = []
for directory in [Path('/Library/Logs/DiagnosticReports'), Path.home()/'Library/Logs/DiagnosticReports']:
    if not directory.is_dir():
        continue
    for f in directory.iterdir():
        if f.is_file() and (f.name.startswith('Sleep Wake Failure') or
                           ('panic' in f.name.lower() and f.suffix in {'.ips', '.panic'})):
            report_paths.append(f)
result['report_inventory'] = {str(f): {'mtime_ns': f.stat().st_mtime_ns, 'bytes': f.stat().st_size}
                              for f in report_paths}
if opt.mode == 'after':
    before_path = Path((HERE/'latest-before.txt').read_text().strip())
    before = json.loads((before_path/'snapshot.json').read_text())
    same = before['boot_uuid'] == boot
    result['before'] = str(before_path)
    result['same_boot'] = same
    if same and stable and traces[-1]['next'] >= before['trace']['next']:
        delta = traces[-1]['next']-before['trace']['next']
        result['trace_window_complete'] = delta <= 128
        result['new_events'] = [e for e in traces[-1]['events'] if e['sequence'] > before['trace']['next']]
    else:
        result['trace_window_complete'] = False
        result['new_events'] = []
        result['limitation'] = 'No cross-reset trace inference; retain the baseline as a different boot.'
    result['full_S3_success_proven'] = False
    previous_reports = before.get('report_inventory', {})
    result['new_reports'] = []
    for f in report_paths:
        if result['report_inventory'][str(f)] == previous_reports.get(str(f)):
            continue
        if f.stat().st_size > 2*1024*1024:
            result['new_reports'].append({'source': str(f), 'copied': False, 'reason': 'size limit'})
            continue
        destination = out/'reports'/f.name
        destination.parent.mkdir(exist_ok=True)
        destination.write_bytes(f.read_bytes())
        result['new_reports'].append({'source': str(f), 'copy': str(destination), 'copied': True})
(out/'snapshot.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
(HERE/('latest-'+opt.mode+'.txt')).write_text(str(out.resolve())+'\n')
print(json.dumps({'snapshot': str(out.resolve()), 'boot_uuid': boot, 'checks': checks,
                  'S2_next': traces[-1]['next'], 'ready': all(checks.values()), 'power_actions': []}, ensure_ascii=False))
