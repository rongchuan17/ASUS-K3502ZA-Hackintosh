#!/usr/bin/env python3
"""Prepare exactly one consented USER-initiated sleep. Never invokes power actions."""
from pathlib import Path
from zoneinfo import ZoneInfo
import datetime,hashlib,json,os,plistlib,re,subprocess

p=Path(__file__).resolve().parent;case=Path((p/'active-pair.txt').read_text().strip())
state=json.loads((case/'test.json').read_text());assert not state['single_attempt_armed'] and not state['sleep_authorized']
tz=ZoneInfo('Asia/Shanghai');now=lambda:datetime.datetime.now(tz)
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def manifest(d):
    files=sorted(d.rglob('*'));assert not any(f.is_symlink() for f in files)
    return {str(f.relative_to(d)):sha(f) for f in files if f.is_file()}
def save(f,x):f.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def run(name,argv):
    r=subprocess.run(argv,capture_output=True,timeout=35)
    (case/('arm-'+name+'.txt')).write_bytes(r.stdout);(case/('arm-'+name+'.stderr')).write_bytes(r.stderr)
    assert r.returncode==0,name+' failed';return r.stdout
expected=json.loads((p/'expected-baseline.json').read_text())
system=run('system',['/usr/sbin/sysctl','kern.bootsessionuuid','kern.boottime','kern.uuid','kern.bootargs']).decode()
assert 'kern.bootsessionuuid: '+state['boot_uuid'] in system,'Boot changed; stop'
assert 'kern.uuid: '+expected['kernel_uuid'] in system
args=[line.split(':',1)[1].split() for line in system.splitlines() if line.startswith('kern.bootargs:')]
assert args==[expected['boot_args']]
loaded=run('loaded',['/usr/bin/kmutil','showloaded','--list-only']).decode()
for bundle,uuid in expected['modules'].items():assert any(bundle in line.split() and uuid in line for line in loaded.splitlines()),bundle+' drift'
assert not any('org.asus.sleep.RTCObserve' in line.split() for line in loaded.splitlines())
root=plistlib.loads(run('root',['/usr/sbin/ioreg','-a','-d1','-p','IOService','-l']));root=root[0] if isinstance(root,list) else root
assert all(root.get(k)==v for k,v in expected['properties'].items())
from qualify_fw import qualify
fw=run('fw-state',['/usr/sbin/sysctl','debug.ngreen_asus_fw_drop','debug.ngreen_asus_fw_route']).decode()
accel=run('accelerator',['/usr/sbin/ioreg','-a','-r','-c','IntelAccelerator','-l'])
fw_result=qualify(fw,plistlib.loads(accel))
assert fw_result['qualified'],fw_result
save(case/'arm-fw-result.json',fw_result)
for mode in ['custom','assertions','batt','sched']:run('pmset-'+mode,['/usr/bin/pmset','-g',mode])
assert "'AC Power'" in (case/'arm-pmset-batt.txt').read_text()
assert re.search(r'^\s*PreventSystemSleep\s+0\s*$',(case/'arm-pmset-assertions.txt').read_text(),re.M)
schedule=(case/'arm-pmset-sched.txt').read_text();wakes=[]
for line in schedule.splitlines():
    if 'wake at ' not in line.lower():continue
    m=re.search(r'\bat (\d\d/\d\d/\d{4} \d\d:\d\d:\d\d)',line)
    assert m,'Unparsed wake schedule; stop'
    dt=datetime.datetime.strptime(m[1],'%m/%d/%Y %H:%M:%S').replace(tzinfo=tz)
    if dt>=now():wakes.append(dt)
assert not any((t-now()).total_seconds()<300 for t in wakes),'Scheduled wake within test window; stop without cancelling it'
part=plistlib.loads(run('partition',['/usr/sbin/diskutil','info','-plist','44850DE5-5A93-43B2-AAC9-C455AF6047E4']))
assert part['DiskUUID']==state['partition_uuid'] and part['BusProtocol']=='USB'
volume=Path(part['MountPoint']);efi=volume/'EFI'
before=json.loads((case/'efi-manifest.json').read_text());assert manifest(efi)==before,'EFI changed after backup'
assert sha(volume/'rtc-protocol-reader-v1/AsusRtcRead.efi')==state['reader_sha256']
assert sha(efi/'ASUS-SleepCapture/capture-failure.nsh')==state['capture_script_sha256']
old=json.loads((case/'previous-output.json').read_text())
rtc=volume/'ASUS-RTC-PROTOCOL-READ-v1.bin';nvram=efi/'ASUS-SleepCapture/CAP-FAILURE'
assert 'rtc' in old and 'nvram' in old and sha(rtc)==old['rtc']['sha256'] and manifest(nvram)==old['nvram']['manifest']
# Refresh report identities before sleep so ordinary-boot reports stay excluded.
reports=[]
for base in [Path('/Library/Logs/DiagnosticReports'),Path.home()/'Library/Logs/DiagnosticReports']:
    for f in base.rglob('*'):
        if f.is_file() and (f.suffix in ['.diag','.panic','.gpuRestart'] or f.name=='.contents.panic'):
            reports.append({'path':str(f),'sha256':sha(f),'bytes':f.stat().st_size,'mtime':f.stat().st_mtime})
save(case/'reports-final-before.json',reports)
archive=volume/('FWIdle-'+case.name+'-previous');assert not archive.exists()
archive.mkdir();moved=[]
try:
    os.replace(rtc,archive/rtc.name);moved.append((rtc,archive/rtc.name))
    os.replace(nvram,archive/'CAP-FAILURE');moved.append((nvram,archive/'CAP-FAILURE'))
    assert not rtc.exists() and not nvram.exists()
    assert sha(archive/rtc.name)==old['rtc']['sha256']
    assert manifest(archive/'CAP-FAILURE')==old['nvram']['manifest']
    after=manifest(efi)
    removed={k:v for k,v in before.items() if not k.startswith('ASUS-SleepCapture/CAP-FAILURE/')}
    assert after==removed,'Unexpected EFI delta'
    save(case/'efi-manifest-armed.json',after)
except Exception:
    for src,dest in reversed(moved):
        if dest.exists() and not src.exists():os.replace(dest,src)
    raise
ready=now();valid_until=ready+datetime.timedelta(minutes=5)
if wakes:valid_until=min(valid_until,min(wakes)-datetime.timedelta(minutes=5))
assert valid_until>ready,'Test window expired; no sleep permitted'
state.update(state='armed_for_one_user_manual_sleep',sleep_authorized=True,single_attempt_armed=True,
             authorized_by='User 同意 to one paired sleep acquisition in current turn',
             ready_local=ready.isoformat(),start_before_local=valid_until.isoformat(),
             scheduled_wakes=[x.isoformat() for x in wakes],previous_outputs_archive=str(archive),
             rtc_output_before_exists=False,nvram_output_before_exists=False,
             physical_writes=['same-volume archive of old RTC/CAP-FAILURE outputs only; no EFI code/config writes'])
save(case/'test.json',state)
subprocess.run(['/usr/bin/logger','-t','ASUS-SLEEP-PAIR',case.name+' READY boot='+state['boot_uuid']+' local='+ready.isoformat()+' USER_MANUAL_ONE_ATTEMPT'],capture_output=True,timeout=10)
f=p.parent/'current-status.json';s=json.loads(f.read_text());s.update(updated_local=ready.isoformat(),active_pair_case=str(case),sleep_test_authorized=True,single_attempt_authorization=True,pair_start_before_local=valid_until.isoformat(),next='User performs exactly one consented manual sleep before case deadline, then follows RTC-first direct UEFI capture on failure. No assistant power actions.');f.write_text(json.dumps(s,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'case':str(case),'ready_local':ready.isoformat(),'start_before_local':valid_until.isoformat(),'boot_uuid':state['boot_uuid'],'old_outputs_archived':str(archive),'both_output_paths_empty':True,'efi_code_config_unchanged':True,'sleep_authorized_one_user_attempt':True,'assistant_power_actions':[]},ensure_ascii=False,indent=2))
