"""After an approved writer boot: validate metadata; optionally save descriptor and restore baseline config.
No kernel/physical memory reads, power operations, RTC/NVRAM calls, or PM arming.
"""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import argparse
import hashlib
import json
import os
import plistlib
import re
import subprocess
from decode_result import DESC, pattern, committed
import uuid
import zlib

ROOT=Path(__file__).resolve().parent
VOLUME=Path('/Volumes/OC')

def command(args):return subprocess.run(args,capture_output=True,text=True,check=True).stdout
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def files(path):return {str(p.relative_to(path)):digest(p) for p in sorted(path.rglob('*')) if p.is_file()}

def parse_metadata(text,case_id,boot_uuid):
    def string(key):
        values=re.findall(r'"'+re.escape(key)+r'" = "([^"]*)"',text)
        if len(values)!=1:raise ValueError('missing/nonunique '+key)
        return values[0]
    def scalar(key):
        values=re.findall(r'"'+re.escape(key)+r'" = ([^\n]+)',text)
        if len(values)!=1:raise ValueError('missing/nonunique '+key)
        return values[0].strip()
    if string('CaseUUID')!=case_id or string('BootUUID').upper()!=boot_uuid.upper():
        raise ValueError('case/boot identity mismatch')
    if string('Build')!='kernel-owned-startup-v1' or scalar('Ready')!='Yes' or scalar('PMHooksInstalled')!='No':
        raise ValueError('writer not qualified/unsupported build')
    encoded=re.findall(r'"Descriptor" = <([0-9a-fA-F]+)>',text)
    if len(encoded)!=1:raise ValueError('descriptor not unique')
    data=bytes.fromhex(encoded[0])
    if len(data)!=64 or not committed(data):raise ValueError('bad descriptor length/commit')
    m,v,n,identity,address,page_size,line,page_crc,reserved,_,_=DESC.unpack(data)
    if (m,v,n,identity,page_size,reserved)!=(b'ASJQSD01',1,64,uuid.UUID(case_id).bytes,4096,0):
        raise ValueError('descriptor identity/layout')
    if not (0x1000000<=address<=0x100000000-4096 and address%4096==0 and 16<=line<=256 and line&(line-1)==0):
        raise ValueError('descriptor range/cache line')
    if page_crc!=zlib.crc32(pattern(case_id)):raise ValueError('wrong kernel proof pattern')
    if int(scalar('PhysicalAddress'),0)!=address or int(scalar('RawSegmentLength'),0)<4096:
        raise ValueError('raw physical metadata mismatch')
    return data,{'case_uuid':case_id,'boot_uuid':boot_uuid,'physical_address':hex(address),'cache_line':line,
                 'expected_page_crc':hex(page_crc),'ready':True,'pm_hooks_installed':False}

def verify_volume(expected):
    mount=re.search(r'^/dev/(\S+) on /Volumes/OC \(',command(['/sbin/mount']),re.M)
    if not mount:raise ValueError('expected volume absent')
    blocks=[b for b in command(['/usr/sbin/ioreg','-r','-c','IOMedia','-l','-w0']).split('+-o ') if f'"BSD Name" = "{mount[1]}"' in b]
    if len(blocks)!=1 or f'"UUID" = "{expected}"' not in blocks[0]:raise ValueError('partition UUID mismatch')
    entry=re.search(r'id (0x[0-9a-f]+),',blocks[0])[1];stack=[];chain=[]
    for line in command(['/usr/sbin/ioreg','-p','IOService','-w0']).splitlines():
        if '+-o ' not in line:continue
        depth=line.index('+-o ')
        while stack and stack[-1][0]>=depth:stack.pop()
        stack.append((depth,line[depth+4:]))
        if f'id {entry},' in line:chain=[value for _,value in stack];break
    if not any('UMaster' in value and 'IOUSBHostDevice' in value for value in chain):raise ValueError('USB ancestry mismatch')
    return mount[1]

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');parser.add_argument('--functions-confirmed',action='store_true');args=parser.parse_args()
    manifest=json.loads((ROOT/'candidate-manifest.json').read_text());case=json.loads((ROOT/'case.json').read_text())
    verify_volume(manifest['partition_uuid'])
    boot=command(['/usr/sbin/sysctl','-n','kern.bootsessionuuid']).strip()
    raw=command(['/usr/sbin/ioreg','-r','-c','ASUSJournalWrite','-l','-w0'])
    data,metadata=parse_metadata(raw,case['case_uuid'],boot)
    loaded=command(['/usr/bin/kmutil','showloaded','--list-only'])
    for bid,expected_uuid in [('org.asus.sleep.JournalWrite',manifest['writer_uuid']),('com.StezzaPilot.NootedGreen',manifest['baseline_ng_uuid'])]:
        matches=[line for line in loaded.splitlines() if bid in line]
        if len(matches)!=1 or expected_uuid not in matches[0]:raise ValueError('loaded UUID mismatch: '+bid)
    baseline=json.loads((ROOT/'checks/baseline.json').read_text())
    props=command(['/usr/sbin/ioreg','-l','-w0'])
    expected={'asus-bcs-build':'"v9-bcs-legacy-optin"','asus-bcs-legacy-route':'Yes','asus-sleepdiag-nvramfix-state':'"applied"',
              'asus-d13tc2-state':'"applied-21-sites"','asus-ui-timeout-installed':'Yes','asus-ui-timeout-build':'"ui-timeout-v1-on-v9"'}
    if not all(f'"{k}" = {v}' in props for k,v in expected.items()):raise ValueError('baseline repair markers mismatch')
    cfg=VOLUME/'EFI/OC/config.plist'
    if digest(cfg)!=manifest['candidate_config_sha256']:raise ValueError('candidate disk config drifted')
    live_args=command(['/usr/sbin/sysctl','-n','kern.bootargs']).strip()
    config=plistlib.loads(cfg.read_bytes());candidate_args=config['NVRAM']['Add']['7C436110-AB2A-4BBB-A880-FE41995C9F82']['boot-args'].strip()
    if live_args!=candidate_args:raise ValueError('loaded boot args mismatch')
    expected_efi=dict(baseline['efi_manifest']);expected_efi['OC/config.plist']=manifest['candidate_config_sha256'];expected_efi.update(manifest['new_kext_files'])
    if files(VOLUME/'EFI')!=expected_efi:raise ValueError('unexpected existing EFI change')
    for name in (case['seed_file'],case['read_file']):
        if (VOLUME/name).exists():raise ValueError('case output exists; preserve and stop')
    receipt={'captured_local':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'metadata':metadata,'loaded_writer_uuid':manifest['writer_uuid'],
             'descriptor_sha256':hashlib.sha256(data).hexdigest(),'repair_markers_match':True,'applied':False,'power_actions':[]}
    if not args.apply:
        (ROOT/'checks/writer-precheck.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt));return
    if not args.functions_confirmed:raise ValueError('obtain current user daily-function confirmation before apply')
    out=ROOT/('qualification-'+datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S'))/'writer-stage';out.mkdir(parents=True)
    (out/'registry.txt').write_text(raw);(out/case['seed_file']).write_bytes(data);(out/'candidate-config-before.plist').write_bytes(cfg.read_bytes())
    original=(ROOT/'backup/EFI/OC/config.plist').read_bytes()
    if hashlib.sha256(original).hexdigest()!=manifest['baseline_config_sha256']:raise ValueError('rollback config corrupt')
    with (VOLUME/case['seed_file']).open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
    if (VOLUME/case['seed_file']).read_bytes()!=data:raise ValueError('descriptor save mismatch')
    temporary=cfg.parent/('.ASUS-KJ-'+case['case_uuid']+'.rollback')
    with temporary.open('xb') as f:f.write(original);f.flush();os.fsync(f.fileno())
    os.replace(temporary,cfg)
    after_expected=dict(baseline['efi_manifest']);after_expected.update(manifest['new_kext_files'])
    if files(VOLUME/'EFI')!=after_expected:raise ValueError('rollback/config verification failed; stop before restart')
    receipt.update({'applied':True,'user_functions_confirmed':True,'disk_config_restored_to_baseline':True,
                    'descriptor_saved':str(VOLUME/case['seed_file']),'kernel_page_owner_unchanged_until_reset':True,
                    'existing_efi_changes':['OC/config.plist restored to baseline'],'scope':'Metadata verified only; kernel bytes have not yet been read after reset.'})
    (out/'result.json').write_text(json.dumps(receipt,indent=2)+'\n');(ROOT/'latest-qualification.txt').write_text(str(out.parent)+'\n')
    print(json.dumps({'descriptor_saved':True,'baseline_config_restored':True,'next':'one user-manual normal restart directly to UEFI reader','power_actions':[],'result':str(out/'result.json')}))

if __name__=='__main__':main()
