"""Archive the completed sleep/reset and subsequent reported boot panic. Read-only live operations."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
import plistlib
import re
import shutil
import subprocess

from control import ROOT, V, load_context, expected_efi, baseline_runtime
from host_common import files, digest


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')


def main():
    now = datetime.now(ZoneInfo('Asia/Shanghai'))
    q = Path((ROOT / 'latest-qualification.txt').read_text().strip())
    ready = json.loads((q / 'sleep-ready.json').read_text())
    power = Path(ready['power_snapshot'])
    start_sec = int(re.search(r'sec = (\d+)', (power / 'boot-time.txt').read_text())[1])
    start_local = datetime.fromtimestamp(start_sec, ZoneInfo('Asia/Shanghai')).strftime('%Y-%m-%d %H:%M:%S')
    out = q / ('after-' + now.strftime('%Y%m%d-%H%M%S'))
    out.mkdir()
    statuses = {}

    def run(name, argv, timeout=35, keep_stdout=True):
        try:
            p = subprocess.run(argv, capture_output=True, timeout=timeout)
            stdout, stderr, code = p.stdout, p.stderr, p.returncode
        except subprocess.TimeoutExpired as error:
            stdout, stderr, code = error.stdout or b'', error.stderr or b'', 'timeout'
        if keep_stdout:
            (out / (name + '.txt')).write_bytes(stdout)
        (out / (name + '.stderr')).write_bytes(stderr)
        statuses[name] = {'argv': argv, 'returncode': code, 'bytes': len(stdout)}
        return stdout

    boot = run('boot-uuid', ['/usr/sbin/sysctl', '-n', 'kern.bootsessionuuid']).decode().strip()
    run('system', ['/usr/sbin/sysctl', 'kern.bootsessionuuid', 'kern.boottime', 'kern.uuid', 'kern.bootargs'])
    run('loaded', ['/usr/bin/kmutil', 'showloaded', '--list-only'])
    run('inspector-status', ['/usr/sbin/sysctl', '-b', 'debug.asus_rtc_trace_status'])
    run('inspector', ['/usr/sbin/ioreg', '-r', '-c', 'ASUSRTCTraceCheck', '-l', '-w0'])
    run('pm-root', ['/usr/sbin/ioreg', '-r', '-c', 'IOPMrootDomain', '-a'])
    run('all-properties', ['/usr/sbin/ioreg', '-l', '-w0'])
    for mode in ('log', 'custom', 'assertions', 'batt', 'sched', 'stats'):
        run('pmset-' + mode, ['/usr/bin/pmset', '-g', mode])
    for node in ('options', 'chosen'):
        run('device-tree-' + node, ['/usr/sbin/ioreg', '-a', '-p', 'IODeviceTree', '-n', node, '-r', '-d', '1'])
    nvraw = run('nvram-selected', ['/usr/sbin/nvram', '-xp'], keep_stdout=False)
    try:
        selected = {k: v for k, v in plistlib.loads(nvraw).items() if any(s in k.lower() for s in ('panic', 'sleepwake', 'failure', 'reset'))}
        (out / 'nvram-selected.plist').write_bytes(plistlib.dumps(selected))
        save(out / 'nvram-selected-index.json', {k: {'type': type(v).__name__, 'bytes': len(v) if isinstance(v, (bytes, str)) else None} for k, v in selected.items()})
    except Exception as error:
        statuses['nvram-parse'] = {'error': repr(error)}
    run('dmesg', ['/usr/bin/sudo', '-n', '/sbin/dmesg'])

    baseline = {}
    try:
        m, b, package = load_context()
        actual = files(V / 'EFI')
        save(out / 'efi-manifest.json', actual)
        baseline.update({'efi_files': len(actual), 'full_efi_baseline_plus_inactive_inspector_match': actual == expected_efi(m, b, False),
                         'disk_config_sha256': digest(V / 'EFI/OC/config.plist'),
                         'rescue_hash_match': digest(V / m['rescue_config_file']) == m['baseline_config_sha256']})
        baseline['runtime_baseline_boot_uuid'] = baseline_runtime(m, package)
        baseline['runtime_baseline_passed'] = True
    except Exception as error:
        baseline.update({'runtime_baseline_passed': False, 'error': repr(error)})
    save(out / 'baseline-verification.json', baseline)

    reports = []
    (out / 'reports').mkdir()
    for base in (Path('/Library/Logs/DiagnosticReports'), Path.home() / 'Library/Logs/DiagnosticReports', Path('/var/db/PanicReporter')):
        for path in sorted(base.rglob('*')):
            if not path.is_file() or not (path.suffix in ('.diag', '.panic', '.gpuRestart', '.ips') or 'panic' in path.name.lower()):
                continue
            try:
                stat = path.stat()
                row = {'path': str(path), 'bytes': stat.st_size, 'mtime': stat.st_mtime}
                if stat.st_mtime >= start_sec - 900 and (any(s in path.name.lower() for s in ('sleep', 'wake', 'panic', 'gpu')) or path.suffix in ('.panic', '.gpuRestart')):
                    target = out / 'reports' / (hashlib.sha256(str(path).encode()).hexdigest()[:8] + '-' + path.name)
                    shutil.copyfile(path, target)
                    row.update({'saved_as': target.name, 'sha256': digest(target)})
                reports.append(row)
            except OSError as error:
                reports.append({'path': str(path), 'error': repr(error)})
    save(out / 'reports-index.json', reports)
    for name in ('SleepWakeFailureString.txt', 'SleepWakeStacks.bin', 'panic.log'):
        path = Path('/var/log') / name
        if path.is_file():
            try:
                shutil.copyfile(path, out / name)
            except OSError as error:
                statuses[name] = {'error': repr(error)}

    predicate = '(process == "kernel" OR process == "powerd") AND (eventMessage CONTAINS[c] "rtc" OR eventMessage CONTAINS[c] "sleep" OR eventMessage CONTAINS[c] "wake" OR eventMessage CONTAINS[c] "panic" OR eventMessage CONTAINS[c] "failure" OR eventMessage CONTAINS[c] "restart" OR eventMessage CONTAINS[c] "ASUS" OR eventMessage CONTAINS[c] "Previous shutdown")'
    run('power-window', ['/usr/bin/log', 'show', '--start', start_local, '--style', 'json', '--predicate', predicate], 45)
    result = {'case_uuid': ready['case_uuid'], 'captured_local': now.isoformat(), 'qualified_trial_boot_uuid': ready['qualified_trial_boot_uuid'],
              'current_boot_uuid': boot, 'new_boot_observed': boot != ready['qualified_trial_boot_uuid'],
              'log_start_local': start_local,
              'user_report': 'sleep automatically restarted; the following boot reportedly kernel-panicked; user manually restarted to recover',
              'second_restart_user_manual_confirmed': True,
              'current_UMaster_route_and_daily_functions_confirmed': True,
              'confirmation_source': 'current reply to call_d3b77e042bf743c4928008ee19da1d28',
              'reported_boot_panic_independently_verified': False,
              'native1F_boundary_interpretation_changed': True,
              'baseline_verification': baseline, 'commands': statuses,
              'saved_reports': [r for r in reports if 'saved_as' in r], 'physical_writes': [], 'power_actions': []}
    save(out / 'collection.json', result)
    (ROOT / 'latest-outcome.txt').write_text(str(out) + '\n')
    print(json.dumps({'out': str(out), 'current_boot_uuid': boot, 'new_boot_observed': result['new_boot_observed'], 'baseline': baseline,
                      'saved_reports': [r.get('saved_as') for r in reports if 'saved_as' in r],
                      'failed_commands': {k: v for k, v in statuses.items() if v.get('returncode', 0) != 0}}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
