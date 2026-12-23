#!/usr/bin/env python3
"""Prepare local backup and one paired acquisition plan. Does not arm/sleep."""
from pathlib import Path
from zoneinfo import ZoneInfo
import datetime,hashlib,json,plistlib,shutil,subprocess

p=Path(__file__).resolve().parent
qualification=p/'collected-20261031-211848'
q=json.loads((qualification/'result.json').read_text());assert q['qualification_checks_pass']
review=json.loads((p/'export-verification.json').read_text())
part=plistlib.loads(subprocess.check_output(['/usr/sbin/diskutil','info','-plist','44850DE5-5A93-43B2-AAC9-C455AF6047E4']))
assert part['DiskUUID']=='44850DE5-5A93-43B2-AAC9-C455AF6047E4' and part['BusProtocol']=='USB'
volume=Path(part['MountPoint']);efi=volume/'EFI'
case=p/'cases'/('nodrop-'+datetime.datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S'));case.mkdir(parents=True)
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def manifest(d):
    files=sorted(d.rglob('*'));assert not any(f.is_symlink() for f in files)
    return {str(f.relative_to(d)):sha(f) for f in files if f.is_file()}
def save(f,x):f.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
statuses={}
def run(name,argv):
    r=subprocess.run(argv,capture_output=True,timeout=35)
    (case/(name+'.txt')).write_bytes(r.stdout);(case/(name+'.stderr')).write_bytes(r.stderr)
    statuses[name]=r.returncode;assert r.returncode==0,name+' failed';return r.stdout
system=run('system',['/usr/sbin/sysctl','kern.bootsessionuuid','kern.boottime','kern.uuid','kern.bootargs']).decode()
assert 'kern.bootsessionuuid: '+q['boot_uuid'] in system,'Boot changed; stop'
run('loaded',['/usr/bin/kmutil','showloaded','--list-only'])
for mode in ['custom','assertions','batt','sched','log']:run('pmset-'+mode,['/usr/bin/pmset','-g',mode])
assert "'AC Power'" in (case/'pmset-batt.txt').read_text(),'AC required; no power setting changes'
assert all((efi/f).is_file() and sha(efi/f)==h for f,h in review['candidate_manifest'].items()),'EFI candidate drift'
before=manifest(efi);save(case/'efi-manifest.json',before)
shutil.copytree(efi,case/'backup/EFI',copy_function=shutil.copyfile)
assert before==manifest(efi)==manifest(case/'backup/EFI')
shutil.copytree(qualification,case/'startup-qualification',copy_function=shutil.copyfile)
reader=volume/'rtc-protocol-reader-v1/AsusRtcRead.efi'
assert sha(reader)=='03a687379f2c3bc870df4ad4c218c013e06764ba2bb6bc0f61339122ac5eaae9'
capture=efi/'ASUS-SleepCapture/capture-failure.nsh'
assert sha(capture)==review['candidate_manifest']['ASUS-SleepCapture/capture-failure.nsh']
old={}
for name,src in [('rtc',volume/'ASUS-RTC-PROTOCOL-READ-v1.bin'),('nvram',efi/'ASUS-SleepCapture/CAP-FAILURE')]:
    if src.is_dir():
        old[name]={'source':str(src),'manifest':manifest(src)}
        shutil.copytree(src,case/'previous-output'/name,copy_function=shutil.copyfile)
        assert manifest(src)==manifest(case/'previous-output'/name)
    elif src.is_file():
        dest=case/'previous-output'/src.name;dest.parent.mkdir(exist_ok=True);shutil.copyfile(src,dest)
        assert sha(src)==sha(dest);old[name]={'source':str(src),'sha256':sha(src)}
save(case/'previous-output.json',old)
reports=[]
for base in [Path('/Library/Logs/DiagnosticReports'),Path.home()/'Library/Logs/DiagnosticReports']:
    for f in base.rglob('*'):
        if f.is_file() and (f.suffix in ['.diag','.panic','.gpuRestart'] or f.name=='.contents.panic'):
            reports.append({'path':str(f),'sha256':sha(f),'bytes':f.stat().st_size,'mtime':f.stat().st_mtime})
save(case/'reports-before.json',reports)
state={'case':case.name,'state':'prepared_locally_waiting_for_fresh_sleep_consent','sleep_authorized':False,
       'single_attempt_armed':False,'boot_uuid':q['boot_uuid'],'startup_qualification':str(qualification.resolve()),
       'daily_functions_user_confirmed':True,'efi_manifest':str((case/'efi-manifest.json').resolve()),
       'partition_uuid':part['DiskUUID'],'reader_sha256':sha(reader),'capture_script_sha256':sha(capture),
       'power_source':'AC','current_startup_raw':q['raw_b0_b7'],'power_actions':[],
       'physical_writes':[],'preparation_commands':statuses,
       'before_test_required':['fresh consent','recheck boot/loaded/config/AC/assertions/scheduled wake','archive old RTC and CAP-FAILURE on USB; verify both new output paths absent','record final ready timestamp'],
       'after_test_order':'failure -> directly UEFI -> AsusRtcRead first -> capture-failure second -> macOS -> current-boot native log collection',
       'protocol':'One user manual sleep. No input 90s; if no reset, one short power-key wake, observe <=60s. No automatic repeat.'}
save(case/'test.json',state);(p/'active-pair.txt').write_text(str(case.resolve())+'\n')
print(json.dumps({'case':str(case.resolve()),'boot_uuid':q['boot_uuid'],'efi_files_backed_up':len(before),'previous_outputs_copied_locally':list(old),'sleep_authorized':False,'physical_writes':[],'power_actions':[]},ensure_ascii=False,indent=2))
