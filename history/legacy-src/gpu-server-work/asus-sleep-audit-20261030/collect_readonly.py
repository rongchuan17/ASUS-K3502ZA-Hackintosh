#!/usr/bin/env python3
"""Bounded read-only audit; writes only to a new directory beside this script.

No mount, NVRAM write, configuration write, driver load/unload or power action.
"""
import datetime
import hashlib
import json
import plistlib
import re
import shutil
import subprocess
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
OUT = ROOT / ('evidence-' + datetime.datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S'))
OUT.mkdir()
results = {}

def run(name, argv, timeout=35):
    try:
        p = subprocess.run(argv, capture_output=True, timeout=timeout)
        out, err, code = p.stdout, p.stderr, p.returncode
    except subprocess.TimeoutExpired as error:
        out, err, code = error.stdout or b'', error.stderr or b'', 'timeout'
    (OUT / (name + '.txt')).write_bytes(out)
    (OUT / (name + '.stderr.txt')).write_bytes(err)
    results[name] = {'argv': argv, 'returncode': code, 'bytes': len(out)}
    return out

run('system', ['/usr/sbin/sysctl', 'kern.boottime', 'kern.bootargs', 'kern.bootsessionuuid', 'hw.model'])
run('os', ['/usr/bin/sw_vers'])
run('loaded', ['/usr/bin/kmutil', 'showloaded', '--list-only'])
for mode in ['custom', 'assertions', 'batt', 'sched', 'log']:
    run('pmset-' + mode, ['/usr/bin/pmset', '-g', mode])
run('disk-list', ['/usr/sbin/diskutil', 'list', '-plist'])
run('mounts', ['/sbin/mount'])
run('dmesg', ['/sbin/dmesg'])
for key in ['debug.swd_panic', 'debug.swd_sleep_timeout', 'debug.swd_wake_timeout', 'debug.swd_timeout']:
    run(key, ['/usr/sbin/sysctl', key])

root = run('ioreg-root', ['/usr/sbin/ioreg', '-a', '-l', '-d', '1', '-p', 'IOService'])
try:
    data = plistlib.loads(root)[0]
except Exception:
    root = run('ioreg-root-fallback', ['/usr/sbin/ioreg', '-rd1', '-c', 'IORegistryEntry', '-l'])
    data = {k: (bytes.fromhex(v[1:-1]) if re.fullmatch(r'<[0-9a-fA-F]*>', v) else v)
            for k, v in re.findall(r'"(asus-[^"]+)" = ([^\n]+)', root.decode(errors='replace'))}
selected = {}
for key, value in data.items():
    if key.startswith(('asus-', 'xe-')):
        selected[key] = {'bytes': len(value), 'sha256': hashlib.sha256(value).hexdigest()} if isinstance(value, bytes) else value
(OUT/'runtime-properties.json').write_text(json.dumps(selected, ensure_ascii=False, indent=2))

for node in ['chosen', 'options']:
    raw = run('device-tree-' + node, ['/usr/sbin/ioreg', '-a', '-p', 'IODeviceTree', '-n', node, '-r', '-d', '1'])
    try:
        items = plistlib.loads(raw)
        reduced = {}
        for item in items:
            for key, value in item.items():
                if key != 'IOProgressBackbuffer' and any(word in key.lower() for word in ['boot', 'opencore', 'path', 'panic', 'sleep', 'wake']):
                    reduced[key] = {'hex': value.hex()} if isinstance(value, bytes) else value
        (OUT/(node+'-selected.json')).write_text(json.dumps(reduced, ensure_ascii=False, indent=2))
    except Exception as error:
        results[node+'-parse'] = str(error)

run('accelerator', ['/usr/sbin/ioreg', '-r', '-c', 'IntelAccelerator', '-l'])
run('framebuffer', ['/usr/sbin/ioreg', '-r', '-c', 'AppleIntelFramebuffer', '-l'])
run('kernel-power-log', ['/usr/bin/log', 'show', '--last', '2h', '--style', 'compact', '--predicate', 'process == "kernel" AND (eventMessage CONTAINS[c] "sleep" OR eventMessage CONTAINS[c] "wake" OR eventMessage CONTAINS[c] "ASUS-SLEEP" OR eventMessage CONTAINS[c] "panic")'], 45)

files = []
for path in [Path('/Library/Preferences/com.apple.PowerManagement.plist'), *Path('/Library/Preferences').glob('com.apple.PowerManagement.*.plist')]:
    try:
        shutil.copy2(path, OUT/path.name)
        files.append({'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
    except OSError as error:
        files.append({'path': str(path), 'error': str(error)})

reports = []
folder = OUT/'reports'
folder.mkdir()
for base in [Path('/Library/Logs/DiagnosticReports'), Path.home()/'Library/Logs/DiagnosticReports']:
    for path in sorted(base.rglob('*')):
        if path.is_file() and (path.suffix in ['.panic', '.gpuRestart', '.diag'] or path.name == '.contents.panic'):
            stat = path.stat()
            row = {'path': str(path), 'bytes': stat.st_size, 'modified': datetime.datetime.fromtimestamp(stat.st_mtime, ZoneInfo('Asia/Shanghai')).isoformat()}
            if 'Sleep' in path.name or path.suffix == '.panic' or path.name == '.contents.panic':
                try:
                    target = folder/(hashlib.sha256(str(path).encode()).hexdigest()[:8]+'-'+path.name)
                    shutil.copy2(path, target)
                    row['saved_as'] = target.name
                    row['sha256'] = hashlib.sha256(target.read_bytes()).hexdigest()
                except OSError as error:
                    row['error'] = str(error)
            reports.append(row)

(OUT/'reports-index.json').write_text(json.dumps(reports, ensure_ascii=False, indent=2))
(OUT/'collection.json').write_text(json.dumps({'captured': datetime.datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(), 'commands': results, 'power_preferences': files, 'power_actions': [], 'efi_writes': []}, ensure_ascii=False, indent=2))
print(OUT)
print(json.dumps({'failed': {k:v for k,v in results.items() if isinstance(v,dict) and v.get('returncode') != 0}, 'reports': len(reports), 'properties': {k:v for k,v in selected.items() if not isinstance(v,dict) and len(str(v)) < 200}}, ensure_ascii=False, indent=2))
