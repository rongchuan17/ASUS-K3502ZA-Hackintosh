"""Exact two-file stop-contract with awake watchdog startup qualification. Never changes power state."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import argparse,hashlib,json,os,plistlib,struct,subprocess,sys,time

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/'fb-timing-divguard-v1'))
from host_common import files,verify_volume

CONFIG='OC/config.plist'
NG='OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen'
EFI=Path('/Volumes/OC/EFI')
GUID='7C436110-AB2A-4BBB-A880-FE41995C9F82'
def require(ok,why):
    if not ok:raise RuntimeError(why)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
def run(argv):return subprocess.run(argv,capture_output=True,check=True,timeout=45).stdout
def stamp():return datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S')

def context():
    m=json.loads((ROOT/'candidate-manifest.json').read_text())
    require(digest(ROOT/'control.py')==m['controller_sha256'],'controller changed')
    require(m['changed_existing_files']==[CONFIG,NG],'scope changed')
    require(m['assistant_power_actions_authorized'] is False,'invalid power scope')
    for name in ['candidate','rollback']:
        require(files(ROOT/'review-package'/name)==m[name+'_files'],'package changed: '+name)
    b=json.loads(Path(m['baseline_manifest']).read_text())
    require(len(b)==305 and files(Path(m['baseline_backup']))==b,'baseline backup changed')
    require(all(b[k]==v for k,v in m['rollback_files'].items()),'rollback mismatch')
    verify_volume(m['partition_uuid'])
    target=dict(b);target.update(m['candidate_files'])
    return m,b,target

def runtime(m,candidate):
    boot=run(['/usr/sbin/sysctl','-n','kern.bootsessionuuid']).decode().strip()
    checks={'kernel':run(['/usr/sbin/sysctl','-n','kern.uuid']).decode().strip()==m['kernel_uuid']}
    loaded=run(['/usr/bin/kmutil','showloaded','--list-only']).decode()
    images=dict(m['native_images']);images['com.StezzaPilot.NootedGreen']=m['candidate_ng_uuid'] if candidate else m['preinstall_ng_uuid']
    checks['images']=all(len([l for l in loaded.splitlines() if bid+' (' in l and uid in l])==1 for bid,uid in images.items())
    cfg=plistlib.loads((ROOT/'review-package'/('candidate' if candidate else 'rollback')/CONFIG).read_bytes())
    args=run(['/usr/sbin/sysctl','-n','kern.bootargs']).decode().strip()
    checks['args']=args==(cfg['NVRAM']['Add'][GUID]['boot-args'].strip() if candidate else m['preinstall_bootargs'])
    root=plistlib.loads(run(['/usr/sbin/ioreg','-a','-l','-p','IOService','-d','1']))
    checks['six_repairs']=isinstance(root,dict) and all(root.get(k)==v for k,v in m['original_markers'].items())
    guard=struct.unpack('<8I',run(['/usr/sbin/sysctl','-b','debug.ngreen_asus_timing_guard']))
    checks['timing_guard']=list(guard)==m['timing_guard']
    fan=plistlib.loads(run(['/usr/sbin/ioreg','-a','-l','-r','-c','AsusK35FanControl']))
    def walk(v):
        if isinstance(v,list):
            for n in v:yield from walk(n)
        elif isinstance(v,dict):
            yield v
            yield from walk(v.get('IORegistryEntryChildren',[]))
    states=[n.get('State',{}) for n in walk(fan) if n.get('IOObjectClass')=='AsusK35FanControl']
    checks['fan_passive']=len(states)==1 and states[0].get('LeaseActive') is False and states[0].get('RecoveryRequired') is False
    status=None;fwstatus=None;fwstatus2=None;stats=None;stopstatus=None
    if candidate:
        raw=run(['/usr/sbin/sysctl','-b','debug.ngreen_asus_direct_lrca'])
        require(len(raw)==64,'unexpected direct telemetry size')
        names=['version','bytes','requested','initialized','profile','activeLeases','freeHook','initCalls','withCalls','resetCalls','published','copies','repairs','errors','retired','freeCalls']
        status=dict(zip(names,struct.unpack('<16I',raw)))
        checks['direct_profile']=all(status[k]==v for k,v in {'version':2,'bytes':64,'requested':1,'initialized':1,'profile':1,'freeHook':1,'errors':0}.items())
        checks['direct_nonconditional_paths_seen']=all(status[k]>0 for k in ['initCalls','withCalls','published','copies'])
        checks['native_free_callback_observed']=status['freeCalls']>0
        checks['direct_marker']=root.get('asus-direct-lrca-build')=='direct-cpu-bar2-v1-review' and root.get('asus-direct-lrca-profile') is True
        names=['version','bytes','requested','initialized','phase','errors','timerPhase','inBody','startedNs','closedNs','dispatches','completed','rearms','rejected']
        def fwread():
            raw=run(['/usr/sbin/sysctl','-b','debug.ngreen_asus_fw_awake'])
            require(len(raw)==80,'unexpected awake watchdog telemetry size')
            return dict(zip(names,struct.unpack('<8I6Q',raw)))
        fwstatus=fwread()
        time.sleep(0.35)
        fwstatus2=fwread()
        stats=run(['/usr/bin/pmset','-g','stats']).decode()
        checks['no_full_sleep_yet']='Sleep Count:0' in stats.splitlines()
        checks['watchdog_closed']=all(sample[k]==v for sample in [fwstatus,fwstatus2] for k,v in {'version':1,'bytes':80,'requested':1,'initialized':1,'phase':3,'errors':0,'timerPhase':1,'inBody':0}.items())
        checks['watchdog_completed']=fwstatus2['dispatches']>0 and fwstatus2['dispatches']==fwstatus2['completed']
        checks['awake_cutoff_elapsed']=fwstatus2['startedNs']>0 and fwstatus2['closedNs']>=fwstatus2['startedNs']+60000000000
        checks['watchdog_frozen']=all(fwstatus[k]==fwstatus2[k] for k in ['dispatches','completed','rearms'])
        raw=run(['/usr/sbin/sysctl','-b','debug.ngreen_asus_stop_contract'])
        require(len(raw)==96,'unexpected stop contract telemetry size')
        names=['version','bytes','requested','validated','enabled','error','reserved0','reserved1','entries','poweroff_entries','service_stop_entries','legacy_entries','poweroff_exits','service_stop_exits','native_calls','last_native_result_low8']
        stopstatus=dict(zip(names,struct.unpack('<8I8Q',raw)))
        checks['stop_contract_enabled']=all(stopstatus[k]==v for k,v in {'version':1,'bytes':96,'requested':1,'validated':1,'enabled':1,'error':0,'reserved0':0,'reserved1':0}.items())
        checks['stop_contract_markers']=root.get('asus-stop-contract-state')=='validated-callers' and root.get('asus-stop-contract-build')=='native-stop-contract-v1'
    checks['same_boot']=boot==run(['/usr/sbin/sysctl','-n','kern.bootsessionuuid']).decode().strip()
    return {'boot_uuid':boot,'checks':checks,'all_passed':all(checks.values()),'direct_status':status,'fw_status_first':fwstatus,'fw_status_second':fwstatus2,'pmset_stats':stats,'conditional_direct_repair_exercised':bool(status and status['repairs']),'stop_status':stopstatus,'shutdown_branch_observed':bool(stopstatus and (stopstatus['poweroff_entries'] or stopstatus['service_stop_entries'])),'loaded':loaded,'bootargs':args}

def atomic(relative,data,expected,m):
    path=EFI/relative
    require(digest(path)==expected,'file changed before replacement: '+relative)
    tmp=path.with_name('.'+path.name+'.D1-'+m['case_uuid'].replace('-','')[:12]+'.tmp')
    created=False
    try:
        with tmp.open('xb') as f:created=True;f.write(data);f.flush();os.fsync(f.fileno())
        require(digest(tmp)==hashlib.sha256(data).hexdigest(),'temporary readback failed')
        os.replace(tmp,path)
    finally:
        if created and tmp.exists():tmp.unlink()
    require(digest(path)==hashlib.sha256(data).hexdigest(),'replacement readback failed')

def restore(m,b,target):
    actual=files(EFI)
    require(actual.keys()==b.keys() and all(v in (b[k],target[k]) for k,v in actual.items()),'unknown EFI content; refuse overwrite')
    for relative in [CONFIG,NG]:
        if actual[relative]!=b[relative]:atomic(relative,(ROOT/'review-package/rollback'/relative).read_bytes(),actual[relative],m)
    require(files(EFI)==b,'baseline restoration verification failed')

def main():
    ap=argparse.ArgumentParser();ap.add_argument('action',choices=['preflight','install','qualify','restore']);ap.add_argument('--apply',action='store_true');opt=ap.parse_args()
    require(not opt.apply or opt.action in ['install','restore'],'invalid apply')
    m,b,target=context();out=ROOT/(opt.action+'-'+stamp());out.mkdir(exist_ok=False)
    result={'case_uuid':m['case_uuid'],'action':opt.action,'EFI_writes':[],'power_actions':[],'sleep_qualified':False}
    if opt.action=='restore':
        current=files(EFI)
        require(current.keys()==b.keys() and all(v in (b[k],target[k]) for k,v in current.items()),'unknown EFI content')
        result['would_restore']=[k for k in current if current[k]!=b[k]]
        if opt.apply:
            restore(m,b,target);result['EFI_writes']=result['would_restore'];result['all_305_baseline_restored']=True
        save(out/'receipt.json',result);print(json.dumps(result));return
    current=files(EFI)
    require(current==(target if opt.action=='qualify' else b),'EFI profile drift')
    observed=runtime(m,opt.action=='qualify');save(out/'runtime.json',observed)
    result.update({'runtime':observed,'all_other_EFI_unchanged':True})
    if opt.action=='qualify':
        require(observed['boot_uuid']!=m['preinstall_boot_uuid'],'ordinary restart not observed')
        result['ordinary_startup_software_qualified']=observed['all_passed']
        result['daily_functions_require_user_confirmation']=True
        save(out/'receipt.json',result);(ROOT/'latest-qualification.txt').write_text(str(out)+'\n');print(json.dumps(result));return
    require(observed['all_passed'] and observed['boot_uuid']==m['preinstall_boot_uuid'],'baseline startup changed or checks failed')
    save(out/'before.json',current)
    if opt.action=='preflight' or not opt.apply:
        save(out/'receipt.json',result);print(json.dumps(result));return
    # User's current repair request authorizes this reversible installation;
    # it does not inherit a sleep permission from any historical test case.
    rescue=Path('/Volumes/OC')/m['rescue_directory'];require(not rescue.exists(),'rescue exists')
    rescue.mkdir()
    for relative in [CONFIG,NG]:
        p=rescue/relative;p.parent.mkdir(parents=True,exist_ok=True)
        with p.open('xb') as f:f.write((ROOT/'review-package/rollback'/relative).read_bytes());f.flush();os.fsync(f.fileno())
    require(files(rescue)==m['rollback_files'],'rescue readback failed')
    try:
        for relative in [NG,CONFIG]:
            atomic(relative,(ROOT/'review-package/candidate'/relative).read_bytes(),b[relative],m)
            result['EFI_writes'].append(relative);save(out/'transaction.json',result)
        require(files(EFI)==target,'full EFI readback failed')
        run(['/usr/bin/codesign','--verify','--strict',str(EFI/'OC/Kexts/NootedGreen.kext')])
    except Exception as install_error:
        failure={'install_error':str(install_error),'rescue_directory':str(rescue),'power_actions':[]}
        try:
            restore(m,b,target)
        except Exception as rollback_error:
            failure.update({'all_305_baseline_restored':False,'rollback_error':str(rollback_error)})
            save(out/'rollback-after-error.json',failure)
            raise RuntimeError('Installation and rollback failed; use verified rescue at '+str(rescue)) from install_error
        failure['all_305_baseline_restored']=True
        save(out/'rollback-after-error.json',failure)
        raise
    result.update({'installed':True,'rescue_directory':str(rescue),'startup_qualification_pending':True})
    save(out/'after.json',files(EFI));save(out/'receipt.json',result)
    (ROOT/'latest-installation.txt').write_text(str(out)+'\n');print(json.dumps(result))

if __name__=='__main__':main()
