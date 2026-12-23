"""Archive an existing single-use report after a separately approved capture. No USB or power writes."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
import plistlib
from host_common import command,files,digest,verify_volume
from decode import decode_report

ROOT=Path(__file__).resolve().parent;VOLUME=Path('/Volumes/OC')
def main():
    m=json.loads((ROOT/'candidate-manifest.json').read_text());case=json.loads((ROOT/'case.json').read_text())
    b=json.loads((ROOT/'checks/baseline.json').read_text());verify_volume(m['partition_uuid'])
    q=Path((ROOT/'latest-qualification.txt').read_text().strip());receipt=json.loads((q/'startup/receipt.json').read_text())
    out=q/'reader';out.mkdir()
    for key in ('input_file','read_file'):(out/case[key]).write_bytes((VOLUME/case[key]).read_bytes())
    inp=(out/case['input_file']).read_bytes();raw=(out/case['read_file']).read_bytes()
    if inp!=(q/'startup'/case['input_file']).read_bytes() or hashlib.sha256(inp).hexdigest()!=receipt['input_sha256']:
        raise ValueError('input changed since startup receipt; raw files preserved')
    decoded=decode_report(raw,receipt,inp);(out/'decoded.json').write_text(json.dumps(decoded,indent=2)+'\n')
    current_boot=command(['/usr/sbin/sysctl','-n','kern.bootsessionuuid']).strip()
    if current_boot.upper()==receipt['boot_uuid'].upper():raise ValueError('current macOS is still writing boot')
    if command(['/usr/sbin/sysctl','-n','kern.uuid']).strip()!=m['native_kernel_uuid']:raise ValueError('native kernel changed')
    loaded=command(['/usr/bin/kmutil','showloaded','--list-only']);(out/'loaded.txt').write_text(loaded)
    if 'org.asus.sleep.StageJournal' in loaded or 'org.asus.sleep.JournalWrite' in loaded:raise ValueError('diagnostic writer unexpectedly loaded')
    ng=[line for line in loaded.splitlines() if 'com.StezzaPilot.NootedGreen' in line]
    if len(ng)!=1 or m['baseline_ng_uuid'] not in ng[0]:raise ValueError('loaded baseline NG changed')
    cfg=VOLUME/'EFI/OC/config.plist';expected=dict(b['efi_manifest']);expected.update(m['new_kext_files'])
    if files(VOLUME/'EFI')!=expected or digest(cfg)!=m['baseline_config_sha256']:raise ValueError('disk baseline not restored')
    config_args=plistlib.loads(cfg.read_bytes())['NVRAM']['Add']['7C436110-AB2A-4BBB-A880-FE41995C9F82']['boot-args'].strip()
    if command(['/usr/sbin/sysctl','-n','kern.bootargs']).strip()!=config_args:raise ValueError('actual baseline args changed')
    properties=command(['/usr/sbin/ioreg','-l','-w0'])
    markers={'asus-bcs-build':'"v9-bcs-legacy-optin"','asus-bcs-legacy-route':'Yes','asus-sleepdiag-nvramfix-state':'"applied"',
             'asus-d13tc2-state':'"applied-21-sites"','asus-ui-timeout-installed':'Yes','asus-ui-timeout-build':'"ui-timeout-v1-on-v9"'}
    if not all(f'"{k}" = {v}' in properties for k,v in markers.items()):raise ValueError('repair markers changed')
    result={'captured_local':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'case_uuid':case['case_uuid'],
            'writer_boot_uuid':receipt['boot_uuid'],'generation_uuid':receipt['generation_uuid'],'post_reader_observed_boot_uuid':current_boot,
            'input_sha256':hashlib.sha256(inp).hexdigest(),'report_sha256':hashlib.sha256(raw).hexdigest(),
            'baseline_runtime_restored':True,'decoded':decoded,'user_route_confirmation_pending':True,'user_functions_confirmation_pending':True,
            'sleep_success':False,'failure_reset_retention_verified':False,'case_closed_single_use':False,
            'power_actions':[],'physical_writes':[],'fat_timestamps_used_for_event_order':False,
            'scope':'Raw byte and baseline checks only. Route, actual sleep/reset outcome and daily functions require separate user confirmation. Missing or corrupt events do not establish a hang boundary.'}
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({'archived':True,'outcome':decoded['outcome'],'result':str(out/'result.json')}))
if __name__=='__main__':main()
