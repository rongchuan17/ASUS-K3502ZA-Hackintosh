"""Read-only identity/worker qualification. Never installs or changes power state."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
import plistlib
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parent


def parse_ioreg_class(stdout, returncode):
    # Empty output is legitimate only after a successful class query.
    if returncode != 0:
        raise RuntimeError(f'ioreg returned {returncode}')
    if stdout == b'':
        return []
    value = plistlib.loads(stdout)  # nonempty corrupt XML must remain an error
    if not isinstance(value, (list, dict)):
        raise ValueError('unexpected ioreg root type')
    return value if isinstance(value, list) else [value]


def walk(value):
    if isinstance(value, list):
        for node in value:
            yield from walk(node)
    elif isinstance(value, dict):
        yield value
        yield from walk(value.get('IORegistryEntryChildren', []))


def capture():
    when = datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S')
    out = HERE / ('readonly-' + when)
    out.mkdir(exist_ok=False)

    def run(name, argv):
        p = subprocess.run(argv, capture_output=True, timeout=45)
        (out / (name + '.raw')).write_bytes(p.stdout)
        (out / (name + '.stderr')).write_bytes(p.stderr)
        (out / (name + '.command.json')).write_text(json.dumps({
            'argv': argv, 'returncode': p.returncode}, indent=2) + '\n')
        if p.returncode:
            raise RuntimeError((name, p.returncode, p.stderr.decode(errors='replace')))
        return p.stdout

    boot = run('boot', ['/usr/sbin/sysctl', '-n', 'kern.bootsessionuuid']).decode().strip()
    kernel = run('kernel', ['/usr/sbin/sysctl', '-n', 'kern.uuid']).decode().strip()
    args = run('args', ['/usr/sbin/sysctl', '-n', 'kern.bootargs']).decode().strip()
    loaded = run('loaded', ['/usr/bin/kmutil', 'showloaded', '--list-only']).decode()
    root = plistlib.loads(run('root', ['/usr/sbin/ioreg', '-a', '-l', '-p', 'IOService', '-d', '1']))
    assert isinstance(root, dict)
    markers = {'asus-bcs-build': 'v9-bcs-legacy-optin', 'asus-bcs-legacy-route': True,
               'asus-sleepdiag-nvramfix-state': 'applied', 'asus-d13tc2-state': 'applied-21-sites',
               'asus-ui-timeout-installed': True, 'asus-ui-timeout-build': 'ui-timeout-v1-on-v9'}
    guard = struct.unpack('<8I', run('guard', ['/usr/sbin/sysctl', '-b', 'debug.ngreen_asus_timing_guard']))
    fan = parse_ioreg_class(run('fan', ['/usr/sbin/ioreg', '-a', '-l', '-r', '-c', 'AsusK35FanControl']), 0)
    fan_states = [n.get('State', {}) for n in walk(fan) if n.get('IOObjectClass') == 'AsusK35FanControl']
    accel = parse_ioreg_class(run('accelerator', ['/usr/sbin/ioreg', '-a', '-l', '-r', '-c', 'IntelAccelerator']), 0)
    selected = []
    for n in accel:
        selected.append({k: v for k, v in n.items() if
                         k in ('IOObjectClass', 'IORegistryEntryID') or
                         k.startswith(('xe-fbt', 'xe-fw', 'asus-worker'))})
    ng = [line for line in loaded.splitlines() if 'com.StezzaPilot.NootedGreen (' in line]
    expected = {
        'com.xxxxx.driver.AppleIntelTGLGraphics': 'BA3AA1C0-FE6B-33B3-9D85-73F848394E3D',
        'com.xxxxx.driver.AppleIntelTGLGraphicsFramebuffer': 'B96A8448-9D17-3F78-B76D-15A0B359A9A0',
        'as.vit9696.Lilu': '38ACFA46-F60C-3795-B868-EF32F98C78ED',
    }
    checks = {
        'kernel': kernel == '1291D44A-C0CD-3AC7-A9E4-CA2749B33959',
        'baseline_NG': len(ng) == 1 and 'B3665127-95AA-3C4A-8E14-FA46D01A8263' in ng[0],
        'native_images': all(len([line for line in loaded.splitlines() if
                                  bid + ' (' in line and uid in line]) == 1 for bid, uid in expected.items()),
        'six_repairs': all(root.get(k) == v for k, v in markers.items()),
        'timing_guard': guard == (1, 32, 1, 1, 1, 1, 0, 0),
        'fan_passive': len(fan_states) == 1 and fan_states[0].get('LeaseActive') is False
                       and fan_states[0].get('RecoveryRequired') is False,
        'no_old_control': '-noig' not in args.split() and '-ngreenasusfullsleep' not in args.split(),
    }
    sys.path.insert(0, str(AUDIT / 'fb-timing-divguard-v1'))
    from host_common import verify_volume, files
    disk = verify_volume('44850DE5-5A93-43B2-AAC9-C455AF6047E4')
    baseline = json.loads((AUDIT / 'actual-gpu-power-route-20261102/current-baseline-content-20261102-150349/backup-manifest.json').read_text())
    actual = files(Path('/Volumes/OC/EFI'))
    (out / 'efi-manifest.json').write_text(json.dumps(actual, indent=2) + '\n')
    checks['EFI_305_baseline'] = len(actual) == 305 and actual == baseline
    end = run('end-boot', ['/usr/sbin/sysctl', '-n', 'kern.bootsessionuuid']).decode().strip()
    checks['same_boot'] = boot == end
    result = {'captured_local': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
              'boot_uuid': boot, 'kernel_uuid': kernel, 'bootargs': args, 'checks': checks,
              'all_passed': all(checks.values()), 'accelerator_selected': selected,
              'repair_markers': {k: root.get(k) for k in markers}, 'fan_states': fan_states,
              'timing_guard': guard, 'UMaster_BSD_identifier_observed': disk,
              'EFI_regular_files': len(actual), 'power_actions': [], 'EFI_writes': [],
              'user_boot_confirmation': 'User confirmation is not collected by this script'}
    (out / 'snapshot.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    (HERE / 'latest-readonly.txt').write_text(str(out) + '\n')
    print(json.dumps({'snapshot': str(out / 'snapshot.json'), 'boot_uuid': boot, 'checks': checks}, ensure_ascii=False))


if __name__ == '__main__':
    if sys.argv[1:] == ['--parser-selftest']:
        assert parse_ioreg_class(b'', 0) == []
        assert parse_ioreg_class(plistlib.dumps([]), 0) == []
        assert parse_ioreg_class(plistlib.dumps({'IOObjectClass': 'X'}), 0) == [{'IOObjectClass': 'X'}]
        for data, rc in [(b'', 1), (b'broken', 0), (b' ', 0), (plistlib.dumps('wrong'), 0)]:
            try:
                parse_ioreg_class(data, rc)
            except (RuntimeError, ValueError, plistlib.InvalidFileException):
                pass
            else:
                raise AssertionError('invalid class query was accepted')
        print('{"parser_cases":7,"all_passed":true}')
    elif not sys.argv[1:]:
        capture()
    else:
        raise SystemExit('only read-only capture or --parser-selftest is supported')
