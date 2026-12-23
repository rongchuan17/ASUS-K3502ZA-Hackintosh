"""Read-only startup qualification by default. --apply saves input and restores config, never arms."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import argparse
import hashlib
import json
import os
import plistlib
import re
import struct
import subprocess
import uuid
from host_common import command,digest,files,verify_volume
from decode import HEADER,input_valid,decode_page

ROOT=Path(__file__).resolve().parent;VOLUME=Path('/Volumes/OC')


def raw_command(argv):return subprocess.run(argv,capture_output=True,check=True).stdout


def main():
    p=argparse.ArgumentParser();p.add_argument('--apply',action='store_true');p.add_argument('--functions-confirmed',action='store_true');args=p.parse_args()
    manifest=json.loads((ROOT/'candidate-manifest.json').read_text());case=json.loads((ROOT/'case.json').read_text())
    baseline=json.loads((ROOT/'checks/baseline.json').read_text());verify_volume(manifest['partition_uuid'])
    boot=command(['/usr/sbin/sysctl','-n','kern.bootsessionuuid']).strip()
    if command(['/usr/sbin/sysctl','-n','kern.uuid']).strip()!=manifest['native_kernel_uuid']:raise ValueError('kernel UUID mismatch')
    registry=command(['/usr/sbin/ioreg','-r','-c','ASUSStageJournal','-l','-w0'])
    (ROOT/'checks/latest-startup-registry.txt').write_text(registry)
    def string(key):
        values=re.findall(r'"'+re.escape(key)+r'" = "([^"]*)"',registry)
        if len(values)!=1:raise ValueError('missing/nonunique '+key)
        return values[0]
    if string('Build')!='stage-journal-v3' or string('CaseUUID')!=case['case_uuid'] or string('BootUUID').upper()!=boot.upper():
        raise ValueError('service case/build/boot mismatch')
    if '"PageReady" = Yes' not in registry:raise ValueError('owned page not ready')
    encoded=re.findall(r'"Input" = <([0-9a-fA-F]+)>',registry)
    if len(encoded)!=1:raise ValueError('input absent/nonunique')
    inp=bytes.fromhex(encoded[0]);h=HEADER.unpack(inp[64:])
    identity={'case_uuid':case['case_uuid'],'boot_uuid':boot,'generation_uuid':str(uuid.UUID(bytes=h[5]))}
    physical=input_valid(inp,identity)
    physical_values=re.findall(r'"PhysicalAddress" = (\d+)',registry)
    lengths=re.findall(r'"RawSegmentLength" = (\d+)',registry)
    if physical_values!=[str(physical)] or len(lengths)!=1 or int(lengths[0])<4096:raise ValueError('raw physical metadata mismatch')
    loaded=command(['/usr/bin/kmutil','showloaded','--list-only'])
    for bid,uid in [('org.asus.sleep.StageJournal',manifest['module_uuid']),('com.StezzaPilot.NootedGreen',manifest['baseline_ng_uuid']),
                    ('as.vit9696.Lilu','38ACFA46-F60C-3795-B868-EF32F98C78ED'),('com.apple.driver.AppleRTC','0774141D-5C4D-3358-9664-E597F882147A'),
                    ('com.apple.driver.AppleACPIPlatform','3426DAF3-5DEF-398B-A83C-6CA92D3E1689')]:
        rows=[line for line in loaded.splitlines() if bid in line]
        if len(rows)!=1 or uid not in rows[0]:raise ValueError('loaded module mismatch: '+bid)
    if 'org.asus.sleep.JournalWrite' in loaded:raise ValueError('old qualification writer unexpectedly loaded')
    preflight=command(['/usr/sbin/sysctl','-n','debug.asus_stage_preflight']).strip()
    status_raw=raw_command(['/usr/sbin/sysctl','-b','debug.asus_stage_status'])
    if len(status_raw)!=48:raise ValueError('status layout mismatch')
    keys=['version','bytes','hooks','error','page_ready','mapping_ready','mode','used','records','dropped','writer_fault','mapping_error']
    status=dict(zip(keys,struct.unpack('<12I',status_raw)))
    (ROOT/'checks/latest-startup-status.json').write_text(json.dumps({'preflight':preflight,'status':status},indent=2)+'\n')
    if preflight!='1' or tuple(status[k] for k in keys)!=(3,48,255,0,1,1,0,0,1,0,0,0):raise ValueError('startup route/mapping/one-shot gate not qualified; preserve status')
    page=raw_command(['/usr/sbin/sysctl','-b','debug.asus_stage_journal'])
    decoded=decode_page(page,identity)
    if decoded['records']!=[{'sequence':1,'event':'ready','acpi_state':None,'aux':0}] or page[:80]!=inp[64:] or any(page[160:]):
        raise ValueError('startup journal not pristine/unarmed')
    properties=command(['/usr/sbin/ioreg','-l','-w0'])
    fixes={'asus-bcs-build':'"v9-bcs-legacy-optin"','asus-bcs-legacy-route':'Yes','asus-sleepdiag-nvramfix-state':'"applied"',
           'asus-d13tc2-state':'"applied-21-sites"','asus-ui-timeout-installed':'Yes','asus-ui-timeout-build':'"ui-timeout-v1-on-v9"'}
    if not all(f'"{k}" = {v}' in properties for k,v in fixes.items()):raise ValueError('baseline repair markers changed')
    cfg=VOLUME/'EFI/OC/config.plist'
    if digest(cfg)!=manifest['candidate_config_sha256']:raise ValueError('candidate config drift')
    config_args=plistlib.loads(cfg.read_bytes())['NVRAM']['Add']['7C436110-AB2A-4BBB-A880-FE41995C9F82']['boot-args'].strip()
    if command(['/usr/sbin/sysctl','-n','kern.bootargs']).strip()!=config_args:raise ValueError('actual boot args mismatch')
    expected=dict(baseline['efi_manifest']);expected['OC/config.plist']=manifest['candidate_config_sha256'];expected.update(manifest['new_kext_files'])
    if files(VOLUME/'EFI')!=expected or files(ROOT/'backup/EFI')!=baseline['efi_manifest']:raise ValueError('unexpected EFI or backup change')
    if any((VOLUME/case[key]).exists() for key in ('input_file','read_file')):raise ValueError('case output exists; do not overwrite')
    receipt={**identity,'captured_local':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'status':status,
             'input_sha256':hashlib.sha256(inp).hexdigest(),'module_uuid':manifest['module_uuid'],'repair_markers_match':True,
             'live_mapping_preflight_passed':True,'unarmed':True,'sleep_authorized':False,'applied':False,'power_actions':[]}
    (ROOT/'checks/startup-precheck.json').write_text(json.dumps(receipt,indent=2)+'\n')
    if not args.apply:print(json.dumps(receipt));return
    if not args.functions_confirmed:raise ValueError('current route and daily-function confirmation required')
    out=ROOT/('qualification-'+datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S'))/'startup';out.mkdir(parents=True)
    (out/'registry.txt').write_text(registry);(out/'loaded.txt').write_text(loaded);(out/'unarmed-page.bin').write_bytes(page)
    (out/case['input_file']).write_bytes(inp);(out/'candidate-config-before.plist').write_bytes(cfg.read_bytes())
    original=(ROOT/'backup/EFI/OC/config.plist').read_bytes()
    if hashlib.sha256(original).hexdigest()!=manifest['baseline_config_sha256']:raise ValueError('rollback bytes invalid')
    with (VOLUME/case['input_file']).open('xb') as f:f.write(inp);f.flush();os.fsync(f.fileno())
    if (VOLUME/case['input_file']).read_bytes()!=inp:raise ValueError('USB input readback mismatch')
    temp=cfg.parent/('.ASUS-SJ3-'+case['case_uuid']+'.rollback')
    with temp.open('xb') as f:f.write(original);f.flush();os.fsync(f.fileno())
    os.replace(temp,cfg)
    expected=dict(baseline['efi_manifest']);expected.update(manifest['new_kext_files'])
    if files(VOLUME/'EFI')!=expected:raise ValueError('baseline restoration verification failed; stop before any power test')
    receipt.update({'applied':True,'functions_confirmed':True,'descriptor_saved':str(VOLUME/case['input_file']),
                    'disk_config_restored_to_baseline':True,'module_remains_resident_unarmed':True})
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n');(ROOT/'latest-qualification.txt').write_text(str(out.parent)+'\n')
    print(json.dumps({'startup_qualified':True,'unarmed':True,'baseline_config_restored':True,'result':str(out/'receipt.json'),
                      'next':'separate explicit approval and fresh preflight before any one-shot arming/sleep','power_actions':[]}))


if __name__=='__main__':main()
