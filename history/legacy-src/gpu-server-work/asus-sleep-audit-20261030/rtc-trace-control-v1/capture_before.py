"""Read-only pre-sleep snapshot for the exact already-qualified boot."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import json
import plistlib
import re
import subprocess

ROOT = Path(__file__).resolve().parent
TZ = ZoneInfo('Asia/Shanghai')


def main():
    q = Path((ROOT / 'latest-qualification.txt').read_text().strip())
    receipt = json.loads((q / 'receipt.json').read_text())
    auth = json.loads((ROOT / 'authorization.json').read_text())
    assert auth['case_uuid'] == receipt['case_uuid']
    assert auth['conditional_manual_sleep_once_authorized'] and auth['sleep_actions_consumed'] == 0
    out = q / ('power-before-' + datetime.now(TZ).strftime('%Y%m%d-%H%M%S'))
    out.mkdir()
    results = {}

    def run(name, args, timeout=35):
        p = subprocess.run(args, capture_output=True, timeout=timeout)
        (out / (name + '.txt')).write_bytes(p.stdout)
        (out / (name + '.stderr')).write_bytes(p.stderr)
        results[name] = {'command': args, 'returncode': p.returncode, 'bytes': len(p.stdout)}
        assert p.returncode == 0 and p.stdout, (name, p.returncode, p.stderr)
        return p.stdout

    for name, args in {
        'current': ['/usr/bin/pmset', '-g'],
        'custom': ['/usr/bin/pmset', '-g', 'custom'],
        'assertions': ['/usr/bin/pmset', '-g', 'assertions'],
        'battery': ['/usr/bin/pmset', '-g', 'batt'],
        'scheduled': ['/usr/bin/pmset', '-g', 'sched'],
        'statistics': ['/usr/bin/pmset', '-g', 'stats'],
        'boot-time': ['/usr/sbin/sysctl', '-n', 'kern.boottime'],
        'boot-uuid': ['/usr/sbin/sysctl', '-n', 'kern.bootsessionuuid'],
        'pm-root': ['/usr/sbin/ioreg', '-r', '-c', 'IOPMrootDomain', '-a'],
        'power-log': ['/usr/bin/pmset', '-g', 'log'],
    }.items():
        run(name, args)
    boot = (out / 'boot-uuid.txt').read_text().strip()
    assert boot == receipt['boot_uuid']
    seconds = int(re.search(r'sec = (\d+)', (out / 'boot-time.txt').read_text())[1])
    start = datetime.fromtimestamp(seconds, TZ).strftime('%Y-%m-%d %H:%M:%S')
    native_raw = run('rtc-startup', ['/usr/bin/log', 'show', '--start', start, '--style', 'json', '--predicate',
        'process == "kernel" AND eventMessage CONTAINS[c] "registered tracepoint handler"'])
    native = [e for e in json.loads(native_raw) if e.get('bootUUID') == boot
              and e.get('processID') == 0
              and e.get('processImageUUID') == '1291D44A-C0CD-3AC7-A9E4-CA2749B33959'
              and e.get('senderImageUUID') == '0774141D-5C4D-3358-9664-E597F882147A']
    root = plistlib.loads((out / 'pm-root.txt').read_bytes())[0]
    assertions = (out / 'assertions.txt').read_text()
    system_sleep = re.search(r'^\s*PreventSystemSleep\s+(\d+)', assertions, re.M)
    assert system_sleep and int(system_sleep[1]) == 0
    assert 'Internal failure' not in (out / 'statistics.txt').read_text()
    now = datetime.now(TZ)
    wake_times = [datetime.strptime(t, '%m/%d/%Y %H:%M:%S').replace(tzinfo=TZ)
                  for t in re.findall(r'\bwake(?:orpoweron)? at (\d\d/\d\d/\d{4} \d\d:\d\d:\d\d)', (out / 'scheduled.txt').read_text())]
    near_wakes = [t.isoformat() for t in wake_times if 0 <= (t - now).total_seconds() <= 90]
    assert not near_wakes, near_wakes
    review = {'case_uuid': receipt['case_uuid'], 'captured_local': now.isoformat(), 'boot_uuid': boot,
              'commands': results, 'root_PMStatusCode_before': root.get('PMStatusCode'),
              'native_saved_status_at_this_boot': [{k: e.get(k) for k in ('timestamp', 'bootUUID', 'processID', 'processImageUUID', 'senderImageUUID', 'eventMessage')} for e in native],
              'PreventSystemSleep': 0, 'scheduled_wake_within_90_seconds': near_wakes,
              'schedule_after_capture': [t.isoformat() for t in wake_times if t >= now],
              'existing_idle_and_USB_assertions_retained': True, 'settings_changed': False,
              'candidate_changes_1F_boundary_meaning': True,
              'physical_writes': [], 'power_actions': []}
    (out / 'capture.json').write_text(json.dumps(review, ensure_ascii=False, indent=2) + '\n')
    (ROOT / 'latest-power-before.txt').write_text(str(out) + '\n')
    print(json.dumps({'out': str(out), 'boot_uuid': boot, 'root_PMStatusCode_before': review['root_PMStatusCode_before'],
                      'native_saved_status': [e['eventMessage'] for e in native],
                      'PreventSystemSleep': 0, 'scheduled_wake_within_90_seconds': near_wakes,
                      'future_scheduled_wakes': review['schedule_after_capture'], 'power_actions': []}))
    for name in ('battery', 'statistics', 'scheduled'):
        print(name + ':\n' + (out / (name + '.txt')).read_text())


if __name__ == '__main__':
    main()
