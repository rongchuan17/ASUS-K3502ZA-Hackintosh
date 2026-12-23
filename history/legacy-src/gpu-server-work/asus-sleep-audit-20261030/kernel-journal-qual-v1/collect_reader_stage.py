"""Archive existing reader files and verify the restored runtime. Never writes USB/power/memory."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
import plistlib
import re
from collect_writer import command, digest, files, verify_volume
from decode_result import REPORT, decode

ROOT = Path(__file__).resolve().parent
VOLUME = Path('/Volumes/OC')


def main():
    case = json.loads((ROOT/'case.json').read_text())
    manifest = json.loads((ROOT/'candidate-manifest.json').read_text())
    baseline = json.loads((ROOT/'checks/baseline.json').read_text())
    qualification = Path((ROOT/'latest-qualification.txt').read_text().strip())
    writer = json.loads((qualification/'writer-stage/result.json').read_text())
    device = verify_volume(manifest['partition_uuid'])
    out = qualification/'read-stage'
    out.mkdir()
    for name in (case['seed_file'], case['read_file']):
        (out/name).write_bytes((VOLUME/name).read_bytes())
    descriptor = (out/case['seed_file']).read_bytes()
    report = (out/case['read_file']).read_bytes()
    if descriptor != (qualification/'writer-stage'/case['seed_file']).read_bytes():
        raise ValueError('descriptor differs from writer preflight')
    if hashlib.sha256(descriptor).hexdigest() != writer['descriptor_sha256']:
        raise ValueError('descriptor differs from writer receipt')
    decoded = decode(report, case['case_uuid'])
    if REPORT.unpack(report)[4] != descriptor:
        raise ValueError('reader used a different descriptor')
    (out/'decoded.json').write_text(json.dumps(decoded, indent=2)+'\n')
    if decoded['outcome'] != 'readback_match' or decoded['flags'] != 15:
        raise ValueError('reader did not qualify; raw report preserved')
    boot = command(['/usr/sbin/sysctl', '-n', 'kern.bootsessionuuid']).strip()
    boot_time = command(['/usr/sbin/sysctl', '-n', 'kern.boottime']).strip()
    kernel_uuid = command(['/usr/sbin/sysctl', '-n', 'kern.uuid']).strip()
    if boot == writer['metadata']['boot_uuid']:
        raise ValueError('current macOS is still writer boot')
    if kernel_uuid != '1291D44A-C0CD-3AC7-A9E4-CA2749B33959':
        raise ValueError('native kernel identity changed')
    loaded = command(['/usr/bin/kmutil', 'showloaded', '--list-only'])
    (out/'loaded.txt').write_text(loaded)
    ng = [line for line in loaded.splitlines() if 'com.StezzaPilot.NootedGreen' in line]
    if len(ng) != 1 or manifest['baseline_ng_uuid'] not in ng[0]:
        raise ValueError('loaded NG identity mismatch')
    if 'org.asus.sleep.JournalWrite' in loaded:
        raise ValueError('writer still loaded after reader')
    registry = command(['/usr/sbin/ioreg', '-r', '-c', 'ASUSJournalWrite', '-l', '-w0'])
    (out/'writer-registry-after.txt').write_text(registry)
    if 'class ASUSJournalWrite' in registry or '"Ready" = Yes' in registry:
        raise ValueError('writer service still present')
    properties = command(['/usr/sbin/ioreg', '-l', '-w0'])
    expected = {'asus-bcs-build':'"v9-bcs-legacy-optin"', 'asus-bcs-legacy-route':'Yes',
                'asus-sleepdiag-nvramfix-state':'"applied"', 'asus-d13tc2-state':'"applied-21-sites"',
                'asus-ui-timeout-installed':'Yes', 'asus-ui-timeout-build':'"ui-timeout-v1-on-v9"'}
    if not all(f'"{k}" = {v}' in properties for k, v in expected.items()):
        raise ValueError('baseline repair markers mismatch')
    markers = {k: sorted(set(re.findall(r'"'+re.escape(k)+r'" = ([^\n]+)', properties))) for k in expected}
    root_domain = command(['/usr/sbin/ioreg', '-r', '-c', 'IOPMrootDomain', '-l', '-w0'])
    provider_boots = re.findall(r'"BootSessionUUID" = "([^"]+)"', root_domain)
    if len(provider_boots) != 1 or provider_boots[0].upper() != boot.upper():
        raise ValueError('IOPMrootDomain boot UUID mismatch')
    config = VOLUME/'EFI/OC/config.plist'
    if digest(config) != manifest['baseline_config_sha256']:
        raise ValueError('baseline disk config mismatch')
    config_args = plistlib.loads(config.read_bytes())['NVRAM']['Add']['7C436110-AB2A-4BBB-A880-FE41995C9F82']['boot-args'].strip()
    live_args = command(['/usr/sbin/sysctl', '-n', 'kern.bootargs']).strip()
    if live_args != config_args or '-asusjournalqual' in live_args.split():
        raise ValueError('actual baseline boot args mismatch')
    actual_efi = files(VOLUME/'EFI')
    expected_efi = dict(baseline['efi_manifest'])
    expected_efi.update(manifest['new_kext_files'])
    if actual_efi != expected_efi or files(ROOT/'backup/EFI') != baseline['efi_manifest']:
        raise ValueError('unexpected EFI change or original backup drift')
    reader = VOLUME/manifest['usb_tools_directory']/'AsusKernelJournalRead.efi'
    if digest(reader) != manifest['package_files']['usb-tools/AsusKernelJournalRead.efi']:
        raise ValueError('reader binary changed')
    runtime = {'captured_local':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
               'boot_uuid':boot, 'boot_time_raw':boot_time, 'kernel_uuid':kernel_uuid,
               'root_domain_boot_uuid':provider_boots[0], 'loaded_ng_uuid':manifest['baseline_ng_uuid'],
               'writer_not_loaded':True, 'writer_service_absent':True, 'actual_boot_args':live_args,
               'boot_args_match':True, 'repair_markers_match':True, 'repair_marker_values':markers,
               'partition_uuid':manifest['partition_uuid'], 'bsd_device':device,
               'baseline_config_sha256':digest(config), 'original_efi_290_files_unchanged':True,
               'unused_new_kext_3_files_retained':True, 'efi_files':len(actual_efi), 'efi_manifest':actual_efi,
               'reader_sha256':digest(reader), 'power_actions':[], 'physical_writes':[]}
    (out/'runtime-after-reader.json').write_text(json.dumps(runtime, indent=2)+'\n')
    result = {'captured_local':runtime['captured_local'], 'case_uuid':case['case_uuid'],
              'writer_macos_boot_uuid':writer['metadata']['boot_uuid'], 'post_reader_observed_boot_uuid':boot,
              'descriptor_matches_writer_preflight':True, 'descriptor_matches_report':True,
              'descriptor_sha256':hashlib.sha256(descriptor).hexdigest(),
              'report_sha256':hashlib.sha256(report).hexdigest(), 'physical_address':decoded['address'],
              'all_4096_bytes_match':True, 'map_claim_read_release_success':True,
              'baseline_runtime_restored':True, 'normal_restart_route_confirmed':False,
              'normal_restart_retention_verified':False, 'failure_reset_retention_verified':False,
              'low_level_mapping_qualified':False, 'sleep_success':False,
              'fat_timestamps_used_for_event_order':False, 'case_closed_single_use':False,
              'scope':'Byte-level kernel-owned page readback and baseline runtime passed; route/function confirmation handled separately.',
              'agent_power_actions':[], 'physical_writes':[]}
    (out/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({'readback_match':True, 'all_4096_bytes_match':True,
                      'baseline_runtime_restored':True, 'writer_not_loaded':True,
                      'current_boot_uuid':boot, 'result':str(out/'result.json')}))


if __name__ == '__main__':
    main()
