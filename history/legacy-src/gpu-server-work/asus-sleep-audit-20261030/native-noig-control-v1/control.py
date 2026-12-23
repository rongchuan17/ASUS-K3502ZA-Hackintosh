"""One-config staged controller. No automatic power action or system-file writes."""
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
import sys
from s2_decode import decode

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'fb-timing-divguard-v1'))
from host_common import files,verify_volume
ap=argparse.ArgumentParser()
ap.add_argument('operation',choices=['preflight','install','qualify','restore'])
ap.add_argument('--apply',action='store_true')
ap.add_argument('--user-usable-ok',action='store_true')
opt=ap.parse_args()
if opt.operation in ['preflight','qualify']: assert not opt.apply
m=json.loads((HERE/'candidate-manifest.json').read_text())
case=json.loads((HERE/'case.json').read_text())
assert m['case_uuid']==case['case_uuid']
base=json.loads(Path(m['baseline_manifest']).read_text())
candidate=dict(base);candidate.update(m['candidate_files'])
assert len(base)==305 and m['existing_files_to_replace']==['OC/config.plist']
VOLUME=Path('/Volumes/OC');EFI=VOLUME/'EFI'
when=datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S')
out=HERE/(opt.operation+'-'+when);out.mkdir(exist_ok=False)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(n,v): (out/n).write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
for profile,key in [('candidate','candidate_files'),('rollback','rollback_files')]:
    assert files(HERE/'review-package'/profile)==m[key]
assert all(base[k]==v for k,v in m['rollback_files'].items())
verify_volume(m['partition_uuid'])
def run(name,argv):
    p=subprocess.run(argv,capture_output=True,timeout=45)
    (out/(name+'.raw')).write_bytes(p.stdout);(out/(name+'.stderr')).write_bytes(p.stderr)
    assert p.returncode==0,(name,p.returncode)
    return p.stdout
def walk(x):
    if isinstance(x,dict):
        yield x
        for c in x.get('IORegistryEntryChildren',[]):yield from walk(c)
    elif isinstance(x,list):
        for c in x:yield from walk(c)
def args(profile):
    c=plistlib.loads((HERE/'review-package'/profile/'OC/config.plist').read_bytes())
    return c['NVRAM']['Add']['7C436110-AB2A-4BBB-A880-FE41995C9F82']['boot-args'].strip()

# Exact disk rollback is independent of whether a candidate boot qualifies.
# A lost marker or failed probe must never prevent restoration of the original config.
if opt.operation=='restore':
    assert files(EFI)==candidate, 'USB contents drifted; inspect before changing anything'
    state={'case_uuid':case['case_uuid'],'operation':'restore','power_actions':[],
           'changed_existing_files':[],'candidate_305_file_disk_preflight':True}
    save('preflight.json',state)
    if not opt.apply:
        print(json.dumps(state));raise SystemExit(0)
    auth=json.loads((HERE/'authorization.json').read_text())
    assert auth['case_uuid']==case['case_uuid'] and auth['assistant_power_actions_authorized'] is False
    assert auth['post_boot_config_restore_authorized']
    target=EFI/'OC/config.plist';source=HERE/'review-package/rollback/OC/config.plist'
    assert sha(target)==m['candidate_files']['OC/config.plist']
    temp=target.with_name('.config.plist.NI1-45323a7a-tmp')
    with temp.open('xb') as f:f.write(source.read_bytes());f.flush();os.fsync(f.fileno())
    assert sha(temp)==sha(source)
    os.replace(temp,target);assert sha(target)==sha(source)
    state['changed_existing_files']=['OC/config.plist'];save('transaction.json',state)
    assert files(EFI)==base
    state.update(baseline_restored_on_disk=True,all_305_EFI_files_verified=True,NG_binary_unchanged=True)
    save('receipt.json',state)
    (HERE/'restored-receipt.json').write_text(json.dumps(state,indent=2)+'\n')
    print(json.dumps(state));raise SystemExit(0)

control_running=opt.operation=='qualify'
boot=run('boot',['/usr/sbin/sysctl','-n','kern.bootsessionuuid']).decode().strip()
kernel=run('kernel',['/usr/sbin/sysctl','-n','kern.uuid']).decode().strip()
loaded=run('loaded',['/usr/bin/kmutil','showloaded','--list-only']).decode()
bootargs=run('args',['/usr/sbin/sysctl','-n','kern.bootargs']).decode().strip()
guard=struct.unpack('<8I',run('guard',['/usr/sbin/sysctl','-b','debug.ngreen_asus_timing_guard']))
root=plistlib.loads(run('root',['/usr/sbin/ioreg','-a','-l','-p','IOService','-d','1']))
fan=list(walk(plistlib.loads(run('fan',['/usr/sbin/ioreg','-a','-l','-r','-c','AsusK35FanControl']))))
states=[n.get('State',{}) for n in fan if n.get('IOObjectClass')=='AsusK35FanControl']
fixes={'asus-bcs-build':'v9-bcs-legacy-optin','asus-bcs-legacy-route':True,
    'asus-sleepdiag-nvramfix-state':'applied','asus-d13tc2-state':'applied-21-sites',
    'asus-ui-timeout-installed':True,'asus-ui-timeout-build':'ui-timeout-v1-on-v9'}
required={'com.StezzaPilot.NootedGreen':m['NG_uuid_unchanged'],
    'com.xxxxx.driver.AppleIntelTGLGraphicsFramebuffer':'B96A8448-9D17-3F78-B76D-15A0B359A9A0',
    'as.vit9696.Lilu':'38ACFA46-F60C-3795-B868-EF32F98C78ED',
    'com.apple.driver.AppleRTC':'0774141D-5C4D-3358-9664-E597F882147A'}
checks={'kernel_UUID':kernel=='1291D44A-C0CD-3AC7-A9E4-CA2749B33959',
    'required_loaded_UUIDs':all(len([l for l in loaded.splitlines() if (bid+' (') in l and uid in l])==1 for bid,uid in required.items()),
    'NG_disk_original':sha(EFI/'OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen')==m['NG_sha256_unchanged'],
    'bootargs':bootargs==args('candidate' if control_running else 'rollback'),
    'divide_guard':guard==(1,32,1,1,1,1,0,0),
    'six_repair_markers':all(root.get(k)==v for k,v in fixes.items()),
    'fan_idle':len(states)==1 and states[0].get('LeaseActive') is False and states[0].get('RecoveryRequired') is False,
    'EFI_305_files':files(EFI)==(candidate if control_running else base)}
gfx=[l for l in loaded.splitlines() if 'com.xxxxx.driver.AppleIntelTGLGraphics (' in l]
checks['GFX_UUID_if_loaded']=not gfx or (len(gfx)==1 and 'BA3AA1C0-FE6B-33B3-9D85-73F848394E3D' in gfx[0])
save('runtime-checks.json',{'boot_uuid':boot,'checks':checks})
assert all(checks.values()),checks
state={'case_uuid':case['case_uuid'],'operation':opt.operation,'boot_uuid':boot,'checks':checks,
       'control_running':control_running,'power_actions':[],'changed_existing_files':[]}

if opt.operation=='qualify':
    fb=plistlib.loads(run('framebuffers',['/usr/sbin/ioreg','-a','-l','-r','-c','AppleIntelFramebuffer']))
    tops=fb if isinstance(fb,list) else [fb]
    native_fb=[n for n in tops if n.get('IOObjectClass') in ['AppleIntelFramebufferDiags','AppleIntelFramebuffer']]
    panel=[n for n in native_fb if n.get('IOFBDependentIndex')==0]
    power=list(walk(plistlib.loads(run('powerplane',['/usr/sbin/ioreg','-a','-l','-p','IOPower']))))
    powerids={n.get('IORegistryEntryID') for n in power}
    resources=list(walk(plistlib.loads(run('resources',['/usr/sbin/ioreg','-a','-l','-r','-n','IOResources']))))
    triage=[n.get('Triage','') for n in resources if n.get('IORegistryEntryName')=='IOResources']
    triage_ok=False
    for t in triage:
        match=re.fullmatch(r'3D Debug Info: ([0-9a-fA-F]+)((?: [0-9a-fA-F]+)+)',t)
        if match:
            reasons=[int(w,16) for w in match[2].split()]
            triage_ok |= int(match[1],16)==len(reasons) and 0x101 in reasons
    q={'native_FB_three_nodes':len(native_fb)==3 and {n.get('IOFBDependentIndex') for n in native_fb}=={0,1,2},
       'internal_FB_has_real_mode':len(panel)==1 and panel[0].get('IOFBCurrentPixelClock',0)>0 and panel[0].get('IOFBCurrentPixelCount',0)>0,
       'native_FB_in_IOPower':len(panel)==1 and panel[0].get('IORegistryEntryID') is not None and panel[0]['IORegistryEntryID'] in powerids,
       'native_noig_reason101':triage_ok}
    for cls,key in [('IntelAccelerator','no_IntelAccelerator'),('IOGraphicsAccelerator2','no_graphics_accelerator'),('IONDRVFramebuffer','no_IONDRVFramebuffer')]:
        nodes=plistlib.loads(run(key,['/usr/sbin/ioreg','-a','-l','-r','-c',cls]))
        q[key]=not nodes
    assertions=run('assertions',['/usr/bin/pmset','-g','assertions']).decode()
    match=re.search(r'^\s*PreventSystemSleep\s+(\d+)\s*$',assertions,re.M)
    q['no_PreventSystemSleep_assertion']=match is not None and int(match[1])==0
    q['no_software_FB_sleep_blocker']=not re.search(r'IONDRVFramebuffer|\.Display_boot',assertions)
    first=decode(root['asus-sleepdiag-trace-s2'])
    second=plistlib.loads(run('root-second',['/usr/sbin/ioreg','-a','-l','-p','IOService','-d','1']))
    trace=decode(second['asus-sleepdiag-trace-s2'])
    q['stable_complete_S2']=first['sha256']==trace['sha256'] and not trace['rejected_slots'] and not trace['missing_committed_sequences']
    run('stats',['/usr/bin/pmset','-g','stats'])
    state.update(qualification=q,triage=triage,S2=trace,software_qualified=all(q.values()),
        user_basic_usability_confirmed=opt.user_usable_ok,Metal_expected=False,
        scope='Accelerator probe/start and the dependent custom startup workers; framebuffer and kext-load callbacks remain')
    state['checks']['same_boot_at_end']=boot==run('end-boot',['/usr/sbin/sysctl','-n','kern.bootsessionuuid']).decode().strip()
    state['software_qualified'] &= state['checks']['same_boot_at_end']
    save('qualification.json',state)
    (HERE/'latest-qualification.txt').write_text(str(out/'qualification.json')+'\n')
    print(json.dumps(state));raise SystemExit(0 if state['software_qualified'] else 3)

checks['same_boot_at_end']=boot==run('end-boot',['/usr/sbin/sysctl','-n','kern.bootsessionuuid']).decode().strip()
assert all(checks.values()),checks
save('preflight.json',state)
if opt.operation=='preflight' or not opt.apply:
    print(json.dumps(state));raise SystemExit(0)

auth=json.loads((HERE/'authorization.json').read_text())
assert auth['case_uuid']==case['case_uuid'] and auth['assistant_power_actions_authorized'] is False
def write_file(target,data):
    with target.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
if opt.operation=='install':
    assert auth['one_config_install_authorized'] and auth['USB_rescue_backup_authorized']
    assert boot==m['baseline_boot_uuid'], 'Boot changed after package review; recheck before installing'
    assert not (HERE/'installed-receipt.json').exists()
    rescue=VOLUME/m['rescue_directory'];assert not rescue.exists();rescue.mkdir()
    for relative in ['OC/config.plist','OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen']:
        dest=rescue/relative;dest.parent.mkdir(parents=True,exist_ok=True)
        write_file(dest,(EFI/relative).read_bytes());assert sha(dest)==base[relative]
    state['rescue_directory']=str(rescue)
    source=HERE/'review-package/candidate/OC/config.plist';expected=base['OC/config.plist']
else: raise AssertionError('Unexpected mutation operation')
target=EFI/'OC/config.plist';assert sha(target)==expected
temp=target.with_name('.config.plist.NI1-45323a7a-tmp')
write_file(temp,source.read_bytes());assert sha(temp)==sha(source)
os.replace(temp,target);assert sha(target)==sha(source)
state['changed_existing_files']=['OC/config.plist']
save('transaction.json',state)
assert files(EFI)==candidate
state['all_305_EFI_files_verified']=True
state['NG_binary_unchanged']=True
state['baseline_restored_on_disk']=False
save('receipt.json',state)
(HERE/('installed-receipt.json' if opt.operation=='install' else 'restored-receipt.json')).write_text(json.dumps(state,indent=2)+'\n')
print(json.dumps(state))
