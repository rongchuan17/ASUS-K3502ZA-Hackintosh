"""Exact current-state trial preflight and rescue copy. Never invokes power actions."""
from pathlib import Path
import sys,json,argparse,subprocess,struct,plistlib,os
from datetime import datetime
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/'fb-timing-divguard-v1'))
from host_common import command,digest,files,verify_volume
case=json.loads((ROOT/'case.json').read_text());base=Path(case['baseline'])
assert case['rescue_directory']=='ASUS-SR2-'+case['case_uuid'].replace('-','')[:12]
assert case['rescue_files']=={
    'OC/config.plist':'c8a49f29f174d44e2620e6930a61c540ce2b20a6c272e915500f7f152fb4e4a6',
    'OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen':'c713ad4dc4a366e69804a63de8ba30cf631610c1a979c252f8fc3c3219d2c411'}
parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');opt=parser.parse_args()
verify_volume(case['partition_uuid'])
expected=json.loads((base/'backup-manifest.json').read_text());volume=Path('/Volumes/OC')
assert files(volume/'EFI')==expected,'Current EFI drift; stop without changing files'
assert files(base/'backup/EFI')==expected,'Backup drift'
boot=command(['/usr/sbin/sysctl','-n','kern.bootsessionuuid']).strip()
assert boot==case['baseline_boot_uuid'],'Boot changed; fresh review needed'
assert command(['/usr/sbin/sysctl','-n','kern.uuid']).strip()=='1291D44A-C0CD-3AC7-A9E4-CA2749B33959'
loaded=command(['/usr/bin/kmutil','showloaded','--list-only'])
for bid,uid in [('com.StezzaPilot.NootedGreen','B3665127-95AA-3C4A-8E14-FA46D01A8263'),('com.xxxxx.driver.AppleIntelTGLGraphicsFramebuffer','B96A8448-9D17-3F78-B76D-15A0B359A9A0'),('as.vit9696.Lilu','38ACFA46-F60C-3795-B868-EF32F98C78ED')]:
    matches=[line for line in loaded.splitlines() if bid in line];assert len(matches)==1 and uid in matches[0],bid
guard=struct.unpack('<8I',subprocess.check_output(['/usr/sbin/sysctl','-b','debug.ngreen_asus_timing_guard']))
assert guard==(1,32,1,1,1,1,0,0),'Live guard invalid'
props=command(['/usr/sbin/ioreg','-l','-w0'])
fixes={'asus-bcs-build':'"v9-bcs-legacy-optin"','asus-bcs-legacy-route':'Yes','asus-sleepdiag-nvramfix-state':'"applied"','asus-d13tc2-state':'"applied-21-sites"','asus-ui-timeout-installed':'Yes','asus-ui-timeout-build':'"ui-timeout-v1-on-v9"'}
assert all('"'+k+'" = '+v in props for k,v in fixes.items()),'Original fix marker changed'
cfg=plistlib.loads((volume/'EFI/OC/config.plist').read_bytes());guid='7C436110-AB2A-4BBB-A880-FE41995C9F82'
assert command(['/usr/sbin/sysctl','-n','kern.bootargs']).strip()==cfg['NVRAM']['Add'][guid]['boot-args'].strip()
fan=plistlib.loads(subprocess.check_output(['/usr/sbin/ioreg','-a','-l','-r','-c','AsusK35FanControl']))
def walk(x):
    if isinstance(x,list):
        for item in x:yield from walk(item)
    elif isinstance(x,dict):
        yield x;yield from walk(x.get('IORegistryEntryChildren',[]))
fanstates=[n.get('State',{}) for n in walk(fan) if n.get('IOObjectClass')=='AsusK35FanControl']
assert len(fanstates)==1 and fanstates[0].get('LeaseActive') is False and fanstates[0].get('RecoveryRequired') is False,'Fan lease is active or unknown; no trial'
rescue=volume/case['rescue_directory'];sources=Path(case['rescue_source'])
assert files(sources)==case['rescue_files'],'Local rescue drift'
state={'preflight_local':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'case_uuid':case['case_uuid'],'boot_uuid':boot,'guard':list(guard),'EFI_files':len(expected),'fan_cached_lease_active':False,'rescue_directory':str(rescue),'power_actions':[]}
if not opt.apply:
    state['applied']=False;(ROOT/'preflight.json').write_text(json.dumps(state,indent=2)+'\n');print(json.dumps(state));raise SystemExit(0)
auth=json.loads((ROOT/'authorization.json').read_text())
assert auth['case_uuid']==case['case_uuid'] and auth['single_manual_sleep_authorized'] is True and auth['rescue_copy_authorized'] is True
assert not rescue.exists() and not (ROOT/'armed.json').exists(),'Existing rescue or arm; refuse repeat'
rescue.mkdir()
for relative,expected_hash in case['rescue_files'].items():
    source=sources/relative;assert digest(source)==expected_hash
    target=rescue/relative;target.parent.mkdir(parents=True,exist_ok=True)
    with target.open('xb') as f:f.write(source.read_bytes());f.flush();os.fsync(f.fileno())
assert files(rescue)==case['rescue_files'],'Rescue readback mismatch; do not test'
assert files(volume/'EFI')==expected,'EFI changed; do not test'
assert command(['/usr/sbin/sysctl','-n','kern.bootsessionuuid']).strip()==boot
state['applied']=True;state['rescue_verified']=True;state['existing_EFI_unchanged']=True
state['stats_before']=command(['/usr/bin/pmset','-g','stats'])
state['report_inventory_before']={str(p):p.stat().st_mtime_ns for folder in [Path('/Library/Logs/DiagnosticReports'),Path.home()/'Library/Logs/DiagnosticReports'] if folder.is_dir() for p in folder.glob('*') if p.is_file()}
state['armed_local']=datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
subprocess.run(['/usr/bin/logger','-t','ASUS-SleepCase',f"case={case['case_uuid']} boot={boot} single-manual-test-armed"],check=True)
with (ROOT/'armed.json').open('x') as f:f.write(json.dumps(state,indent=2)+'\n');f.flush();os.fsync(f.fileno())
print(json.dumps({k:v for k,v in state.items() if k!='report_inventory_before'}))
