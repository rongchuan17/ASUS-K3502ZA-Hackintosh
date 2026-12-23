"""Exact two-file staged controller. Never executes a power action."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import argparse,hashlib,json,os,plistlib,struct,subprocess,sys

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/'fb-timing-divguard-v1'))
from host_common import files,verify_volume
ap=argparse.ArgumentParser()
ap.add_argument('operation',choices=['preflight','install','qualify','restore'])
ap.add_argument('--apply',action='store_true')
ap.add_argument('--user-daily-ok',action='store_true')
opt=ap.parse_args()
manifest=json.loads((ROOT/'candidate-manifest.json').read_text())
auth=json.loads((ROOT/'authorization.json').read_text())
assert manifest['case_uuid']==auth['case_uuid']=='5fba9f24-4618-4e94-a429-980a6ad1403f'
assert auth['assistant_power_actions_authorized'] is False
when=datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S')
OUT=ROOT/(opt.operation+'-'+when);OUT.mkdir(exist_ok=False)
VOLUME=Path('/Volumes/OC');EFI=VOLUME/'EFI'
CONFIG='OC/config.plist'
NG='OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen'
assert manifest['changed_existing_files']==[CONFIG,NG]
backup=Path((ROOT.parent/'actual-gpu-power-route-20261102/latest-current-baseline.txt').read_text().strip())
base=json.loads((backup/'backup-manifest.json').read_text())
assert len(base)==manifest['baseline_EFI_regular_files']==305
candidate=dict(base);candidate.update(manifest['candidate_files'])
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
for folder,key in [('candidate','candidate_files'),('rollback','rollback_files')]:
    assert files(ROOT/'review-package'/folder)==manifest[key]
assert all(base[k]==v for k,v in manifest['rollback_files'].items())
verify_volume(manifest['partition_uuid'])

def run(name,argv):
    r=subprocess.run(argv,capture_output=True,timeout=45)
    (OUT/(name+'.raw')).write_bytes(r.stdout);(OUT/(name+'.stderr')).write_bytes(r.stderr)
    assert r.returncode==0,(name,r.stderr.decode(errors='replace'))
    return r.stdout

def runtime(candidate_running):
    boot=run('boot',['/usr/sbin/sysctl','-n','kern.bootsessionuuid']).decode().strip()
    kernel=run('kernel',['/usr/sbin/sysctl','-n','kern.uuid']).decode().strip()
    assert kernel=='1291D44A-C0CD-3AC7-A9E4-CA2749B33959'
    loaded=run('loaded',['/usr/bin/kmutil','showloaded','--list-only']).decode()
    uid=manifest['candidate_ng_uuid'] if candidate_running else manifest['baseline_ng_uuid']
    required={'com.StezzaPilot.NootedGreen':uid,
        'com.xxxxx.driver.AppleIntelTGLGraphicsFramebuffer':'B96A8448-9D17-3F78-B76D-15A0B359A9A0',
        'com.xxxxx.driver.AppleIntelTGLGraphics':'BA3AA1C0-FE6B-33B3-9D85-73F848394E3D',
        'as.vit9696.Lilu':'38ACFA46-F60C-3795-B868-EF32F98C78ED',
        'com.apple.driver.AppleRTC':'0774141D-5C4D-3358-9664-E597F882147A'}
    for bid,expected in required.items():
        lines=[l for l in loaded.splitlines() if (bid+' (') in l]
        assert len(lines)==1 and expected in lines[0],bid
    guard=struct.unpack('<8I',run('divide-guard',['/usr/sbin/sysctl','-b','debug.ngreen_asus_timing_guard']))
    assert list(guard)==manifest['existing_timing_guard_expected']
    roots=plistlib.loads(run('root',['/usr/sbin/ioreg','-a','-l','-p','IOService','-d','1']))
    assert isinstance(roots,dict)
    fixes={'asus-bcs-build':'v9-bcs-legacy-optin','asus-bcs-legacy-route':True,
        'asus-sleepdiag-nvramfix-state':'applied','asus-d13tc2-state':'applied-21-sites',
        'asus-ui-timeout-installed':True,'asus-ui-timeout-build':'ui-timeout-v1-on-v9'}
    assert all(roots.get(k)==v for k,v in fixes.items())
    profile='candidate' if candidate_running else 'rollback'
    cfg=plistlib.loads((ROOT/'review-package'/profile/CONFIG).read_bytes())
    expected_args=cfg['NVRAM']['Add']['7C436110-AB2A-4BBB-A880-FE41995C9F82']['boot-args'].strip()
    args=run('args',['/usr/sbin/sysctl','-n','kern.bootargs']).decode().strip()
    assert args==expected_args
    fan=plistlib.loads(run('fan',['/usr/sbin/ioreg','-a','-l','-r','-c','AsusK35FanControl']))
    def walk(x):
        if isinstance(x,dict):
            yield x
            for child in x.get('IORegistryEntryChildren',[]):yield from walk(child)
        elif isinstance(x,list):
            for child in x:yield from walk(child)
    states=[n.get('State',{}) for n in walk(fan) if n.get('IOObjectClass')=='AsusK35FanControl']
    assert len(states)==1 and states[0].get('LeaseActive') is False and states[0].get('RecoveryRequired') is False
    full=None
    if candidate_running:
        full=struct.unpack('<8I',run('fullsleep',['/usr/sbin/sysctl','-b','debug.ngreen_asus_fullsleep']))
        assert list(full)==manifest['candidate_fullsleep_status_expected']
        assert roots.get('asus-fullsleep-state')=='native-sleep0-admitted'
    final_boot=run('end-boot',['/usr/sbin/sysctl','-n','kern.bootsessionuuid']).decode().strip()
    assert final_boot==boot
    return {'boot_uuid':boot,'loaded_ng_uuid':uid,'divide_guard':list(guard),
        'fullsleep_status':list(full) if full else None,'six_original_markers':True,'fan_cached_idle':True}

def save(name,value):
    (OUT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')

state={'case_uuid':manifest['case_uuid'],'operation':opt.operation,'power_actions':[],'changed_existing_files':[]}
state['runtime']=runtime(opt.operation in ['qualify','restore'])
if opt.operation in ['preflight','install']:
    assert state['runtime']['boot_uuid']=='42BDD26E-B699-4CF5-BD50-C397A391CBA2'
    assert files(EFI)==base,'Current EFI drift'
else:
    assert files(EFI)==candidate,'Candidate EFI drift; do not proceed automatically'
save('preflight.json',state)

if opt.operation=='qualify':
    assert not opt.apply
    state['software_qualified']=True;state['user_daily_functions_confirmed']=opt.user_daily_ok
    save('qualification.json',state)
    (ROOT/'latest-qualification.txt').write_text(str((OUT/'qualification.json').resolve())+'\n')
    print(json.dumps(state));raise SystemExit(0)
if opt.operation=='preflight' or not opt.apply:
    print(json.dumps(state));raise SystemExit(0)

def sync_file(f):
    f.flush();os.fsync(f.fileno())

def replace(relative,source,expected_current):
    target=EFI/relative
    assert digest(target)==expected_current
    tmp=target.with_name('.'+target.name+'.FS0-5fba9f244618-tmp')
    with tmp.open('xb') as f:f.write(source.read_bytes());sync_file(f)
    assert digest(tmp)==digest(source)
    os.replace(tmp,target)
    assert digest(target)==digest(source)
    state['changed_existing_files'].append(relative);save('transaction.json',state)

if opt.operation=='install':
    assert auth['two_file_install_authorized'] and auth['USB_rescue_two_file_backup_authorized']
    assert not (ROOT/'installed-receipt.json').exists(),'Already installed once'
    rescue=VOLUME/manifest['rescue_directory']
    if rescue.exists():assert files(rescue)==manifest['rollback_files'],'Unexpected rescue contents'
    else:
        rescue.mkdir()
        for relative,expected_hash in manifest['rollback_files'].items():
            target=rescue/relative;target.parent.mkdir(parents=True,exist_ok=True)
            with target.open('xb') as f:f.write((ROOT/'review-package/rollback'/relative).read_bytes());sync_file(f)
            assert digest(target)==expected_hash
    assert files(rescue)==manifest['rollback_files']
    state['rescue_directory']=str(rescue);state['rescue_readback_verified']=True
    save('transaction.json',state)
    # New code with old config is the tested disabled/default path.
    replace(NG,ROOT/'review-package/candidate'/NG,base[NG])
    replace(CONFIG,ROOT/'review-package/candidate'/CONFIG,base[CONFIG])
    assert files(EFI)==candidate
    state['installed']=True;state['EFI_regular_files']=len(candidate)
    save('receipt.json',state);(ROOT/'installed-receipt.json').write_text(json.dumps(state,indent=2)+'\n')
elif opt.operation=='restore':
    assert auth['post_qualification_disk_baseline_restore_authorized']
    q=json.loads(Path((ROOT/'latest-qualification.txt').read_text().strip()).read_text())
    assert q['software_qualified'] and q['user_daily_functions_confirmed']
    assert q['runtime']['boot_uuid']==state['runtime']['boot_uuid']
    replace(CONFIG,ROOT/'review-package/rollback'/CONFIG,candidate[CONFIG])
    replace(NG,ROOT/'review-package/rollback'/NG,candidate[NG])
    assert files(EFI)==base
    state['baseline_restored_on_disk']=True;state['candidate_still_loaded']=True
    save('receipt.json',state);(ROOT/'restored-receipt.json').write_text(json.dumps(state,indent=2)+'\n')
print(json.dumps(state))
