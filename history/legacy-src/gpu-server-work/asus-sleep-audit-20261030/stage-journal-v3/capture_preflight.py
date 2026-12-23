"""Read-only readiness check after startup qualification/config restoration. Never arms."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
import plistlib
import re
import struct
import subprocess
from host_common import command, digest, files, verify_volume
from decode import decode_page, input_valid

ROOT = Path(__file__).resolve().parent
VOLUME = Path('/Volumes/OC')
KEYS = ['version', 'bytes', 'hooks', 'error', 'page_ready', 'mapping_ready',
        'mode', 'used', 'records', 'dropped', 'writer_fault', 'mapping_error']


def require(condition, message):
    if not condition:
        raise ValueError(message)


def binary(name):
    return subprocess.run(['/usr/sbin/sysctl', '-b', name], capture_output=True, check=True).stdout


def main():
    manifest = json.loads((ROOT / 'candidate-manifest.json').read_text())
    case = json.loads((ROOT / 'case.json').read_text())
    baseline = json.loads((ROOT / 'checks/baseline.json').read_text())
    qualification = Path((ROOT / 'latest-qualification.txt').read_text().strip())
    receipt = json.loads((qualification / 'startup/receipt.json').read_text())
    require(receipt['applied'] and receipt['functions_confirmed'] and
            receipt['disk_config_restored_to_baseline'], 'startup qualification incomplete')
    verify_volume(manifest['partition_uuid'])
    boot = command(['/usr/sbin/sysctl', '-n', 'kern.bootsessionuuid']).strip()
    require(boot.upper() == receipt['boot_uuid'].upper(), 'writer boot changed; do not arm')
    require(command(['/usr/sbin/sysctl', '-n', 'kern.uuid']).strip() == manifest['native_kernel_uuid'], 'kernel changed')
    loaded = command(['/usr/bin/kmutil', 'showloaded', '--list-only'])
    identities = [('org.asus.sleep.StageJournal', manifest['module_uuid']),
                  ('com.StezzaPilot.NootedGreen', manifest['baseline_ng_uuid']),
                  ('as.vit9696.Lilu', '38ACFA46-F60C-3795-B868-EF32F98C78ED'),
                  ('com.apple.driver.AppleRTC', '0774141D-5C4D-3358-9664-E597F882147A'),
                  ('com.apple.driver.AppleACPIPlatform', '3426DAF3-5DEF-398B-A83C-6CA92D3E1689')]
    for bundle, uid in identities:
        rows = [line for line in loaded.splitlines() if bundle in line]
        require(len(rows) == 1 and uid in rows[0], 'loaded module changed: ' + bundle)
    require('org.asus.sleep.JournalWrite' not in loaded, 'old writer loaded')
    inp = (VOLUME / case['input_file']).read_bytes()
    require(inp == (qualification / 'startup' / case['input_file']).read_bytes() and
            hashlib.sha256(inp).hexdigest() == receipt['input_sha256'], 'saved input changed')
    input_valid(inp, receipt)
    require(not (VOLUME / case['read_file']).exists(), 'single-use report already exists')
    registry = command(['/usr/sbin/ioreg', '-r', '-c', 'ASUSStageJournal', '-l', '-w0'])
    enc = re.findall(r'"Input" = <([0-9a-fA-F]+)>', registry)
    require(len(enc) == 1 and bytes.fromhex(enc[0]) == inp and '"PageReady" = Yes' in registry,
            'live page identity/readiness changed')
    expected = dict(baseline['efi_manifest'])
    expected.update(manifest['new_kext_files'])
    require(files(VOLUME / 'EFI') == expected, 'EFI changed from restored baseline plus unused stage files')
    require(files(ROOT / 'backup/EFI') == baseline['efi_manifest'], 'baseline backup changed')
    require(digest(VOLUME / manifest['rescue_config_file']) == manifest['baseline_config_sha256'], 'rescue config changed')
    require(files(VOLUME / manifest['usb_tools_directory']) == files(Path(manifest['package']) / 'usb-tools'), 'USB reader tools changed')
    require(digest(VOLUME / manifest['usb_tools_directory'] / 'AsusStageJournalRead.efi') == manifest['reader_sha256'], 'reader changed')
    candidate = plistlib.loads((qualification / 'startup/candidate-config-before.plist').read_bytes())
    runtime_args = candidate['NVRAM']['Add']['7C436110-AB2A-4BBB-A880-FE41995C9F82']['boot-args'].strip()
    require(command(['/usr/sbin/sysctl', '-n', 'kern.bootargs']).strip() == runtime_args, 'runtime boot args changed')
    properties = command(['/usr/sbin/ioreg', '-l', '-w0'])
    fixes = {'asus-bcs-build': '"v9-bcs-legacy-optin"', 'asus-bcs-legacy-route': 'Yes',
             'asus-sleepdiag-nvramfix-state': '"applied"', 'asus-d13tc2-state': '"applied-21-sites"',
             'asus-ui-timeout-installed': 'Yes', 'asus-ui-timeout-build': '"ui-timeout-v1-on-v9"'}
    require(all(f'"{key}" = {value}' in properties for key, value in fixes.items()), 'repair markers changed')
    require(command(['/usr/sbin/sysctl', '-n', 'debug.asus_stage_preflight']).strip() == '1', 'mapping preflight failed')
    raw = binary('debug.asus_stage_status')
    require(len(raw) == 48 and struct.unpack('<12I', raw) == (3, 48, 255, 0, 1, 1, 0, 0, 1, 0, 0, 0),
            'not pristine, unused, unarmed, fully qualified state')
    page = binary('debug.asus_stage_journal')
    decoded = decode_page(page, receipt)
    require(decoded['records'] == [{'sequence': 1, 'event': 'ready', 'acpi_state': None, 'aux': 0}]
            and page[:80] == inp[64:] and not any(page[160:]), 'journal changed')
    out = qualification / ('capture-preflight-' + datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S'))
    out.mkdir()
    (out / 'status.bin').write_bytes(raw)
    (out / 'unarmed-page.bin').write_bytes(page)
    (out / 'loaded.txt').write_text(loaded)
    (out / 'registry.txt').write_text(registry)
    for name, argv in [('pmset-current.txt', ['/usr/bin/pmset', '-g']),
                       ('pmset-custom.txt', ['/usr/bin/pmset', '-g', 'custom']),
                       ('pmset-assertions.txt', ['/usr/bin/pmset', '-g', 'assertions']),
                       ('pmset-scheduled.txt', ['/usr/bin/pmset', '-g', 'sched'])]:
        (out / name).write_text(command(argv))
    result = {key: receipt[key] for key in ('case_uuid', 'boot_uuid', 'generation_uuid', 'input_sha256')}
    result.update({'captured_local': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
                   'checks_passed': True, 'unarmed': True, 'status': dict(zip(KEYS, struct.unpack('<12I', raw))),
                   'arm_actions': [], 'power_actions': [], 'physical_writes': [],
                   'authorization': 'Not granted by this readiness check. Fresh explicit capture consent required.'})
    (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'ready_for_separate_capture_consent': True, 'unarmed': True, 'result': str(out / 'result.json')}))


if __name__ == '__main__':
    main()
