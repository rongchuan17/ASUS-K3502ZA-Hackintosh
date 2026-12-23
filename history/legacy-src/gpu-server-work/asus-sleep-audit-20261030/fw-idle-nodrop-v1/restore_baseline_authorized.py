#!/usr/bin/env python3
"""Consent-bound two-file UMaster installation. Never performs a power action."""
from pathlib import Path
from zoneinfo import ZoneInfo
import argparse,datetime,hashlib,json,os,plistlib,shutil,subprocess

p=Path(__file__).resolve().parent
ap=argparse.ArgumentParser();ap.add_argument('--apply',action='store_true');args=ap.parse_args()
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def manifest(d):
    files=sorted(d.rglob('*'));assert not any(f.is_symlink() for f in files),'Unexpected symlink'
    return {str(f.relative_to(d)):sha(f) for f in files if f.is_file()}
def save(f,x):f.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def sync(f):
    with f.open('rb') as fp:os.fsync(fp.fileno())
part=plistlib.loads(subprocess.check_output(['/usr/sbin/diskutil','info','-plist','44850DE5-5A93-43B2-AAC9-C455AF6047E4']))
assert part['DiskUUID']=='44850DE5-5A93-43B2-AAC9-C455AF6047E4' and part['BusProtocol']=='USB'
assert not part.get('ReadOnlyVolume',False) and not part.get('ReadOnlyMedia',False)
volume=Path(part['MountPoint']);efi=volume/'EFI';assert efi.is_dir() and not efi.is_symlink()
review=json.loads((p/'export-verification.json').read_text());review['candidate_manifest'],review['rollback_manifest']=review['rollback_manifest'],review['candidate_manifest'];build={'binary_sha256':'c713ad4dc4a366e69804a63de8ba30cf631610c1a979c252f8fc3c3219d2c411','uuid':'784060C7-220C-3635-81E9-9C359651EDD8'}
candidate=p/'export/ASUS-FWIdle-NoDrop-v1-rollback/EFI';rollback=p/'export/ASUS-FWIdle-NoDrop-v1-candidate/EFI'
assert manifest(candidate)==review['candidate_manifest'] and manifest(rollback)==review['rollback_manifest']
assert all((efi/f).is_file() and sha(efi/f)==h for f,h in review['rollback_manifest'].items()),'Current code/config drift; stop'
for name,meta in review['archives'].items():assert sha(p/'export'/name)==meta['sha256']
cfg='OC/config.plist';binary='OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen';kext='OC/Kexts/NootedGreen.kext'
allowed=sorted([cfg,binary]);assert sorted(review['changed_files'])==allowed
assert sha(candidate/binary)==build['binary_sha256']
assert build['uuid']=='784060C7-220C-3635-81E9-9C359651EDD8'
subprocess.run(['/usr/bin/codesign','--verify','--strict',str(candidate/kext)],check=True,capture_output=True)
assert build['uuid'] in subprocess.check_output(['/usr/bin/dwarfdump','--uuid',str(candidate/binary)],text=True)
assert shutil.disk_usage(volume).free>2*(candidate/binary).stat().st_size+2000000
if not args.apply:
    print('PRECHECK PASSED: exact writable UMaster, current code/config, reviewed two-file candidate, signature and recovery space; no writes')
    raise SystemExit(0)

run=p/('restore-baseline-'+datetime.datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S'));run.mkdir()
(run/'partition.plist').write_bytes(plistlib.dumps(part))
system=subprocess.check_output(['/usr/sbin/sysctl','kern.bootsessionuuid','kern.boottime','kern.uuid','kern.bootargs'],text=True)
loaded=subprocess.check_output(['/usr/bin/kmutil','showloaded','--list-only'],text=True)
(run/'system-before.txt').write_text(system);(run/'loaded-before.txt').write_text(loaded)
expected=json.loads((p/'expected-baseline.json').read_text())
assert 'kern.uuid: '+expected['kernel_uuid'] in system
for bundle,uuid in expected['modules'].items():assert any(bundle in line.split() and uuid in line for line in loaded.splitlines()),'Loaded identity drift: '+bundle
runtimeargs=[line.split(':',1)[1].split() for line in system.splitlines() if line.startswith('kern.bootargs:')]
assert runtimeargs==[expected['boot_args']],'Runtime boot args drift'
roots=plistlib.loads(subprocess.check_output(['/usr/sbin/ioreg','-a','-d1','-p','IOService','-l']));roots=roots[0] if isinstance(roots,list) else roots
assert all(roots.get(k)==v for k,v in expected['properties'].items()),'BCS/UI property drift'
before=manifest(efi);save(run/'manifest-before.json',before)
backup=run/'backup/EFI';shutil.copytree(efi,backup,copy_function=shutil.copyfile)
assert manifest(efi)==before==manifest(backup),'EFI changed during backup'
for f in backup.rglob('*'):
    if f.is_file():sync(f)
emergency=volume/('FWIdle-before-baseline-restore-'+run.name);assert not emergency.exists();emergency.mkdir()
for src,dest in [(backup/cfg,emergency/'config.plist'),(backup/binary,emergency/'NootedGreen')]:
    shutil.copyfile(src,dest);sync(dest);assert sha(src)==sha(dest)
(emergency/'ROLLBACK.txt').write_text('Emergency undo of baseline restoration: restores the failed NoDrop diagnostic candidate, NOT the adopted baseline.\nUEFI Shell: identify UMaster fsX, then run both commands:\ncp fsX:\\'+emergency.name+'\\NootedGreen fsX:\\EFI\\OC\\Kexts\\NootedGreen.kext\\Contents\\MacOS\\NootedGreen\ncp fsX:\\'+emergency.name+'\\config.plist fsX:\\EFI\\OC\\config.plist\nConfirm overwrite; exit and boot manually. No NVRAM reset.\nThe running kext cannot be changed by copying these files; user manual boot completes rollback.\n')
sync(emergency/'ROLLBACK.txt')
plan={'authorized_by':'Fresh user consent REQUIRED before --apply: restore adopted UI+BCSv9 + rtc=2 after NoDrop failure; NO power action or sleep authorization',
      'partition_uuid':part['DiskUUID'],'efi':str(efi),'backup':str(backup.resolve()),'usb_emergency_rollback':str(emergency),
      'candidate_uuid':build['uuid'],'candidate_binary_sha256':build['binary_sha256'],
      'rollback_uuid':'E2EDFE4B-DFDC-33DD-9F67-B352893D4B3D','rollback_binary_sha256':before[binary],
      'config_before_sha256':before[cfg],'config_after_sha256':sha(candidate/cfg),
      'power_actions':[],'sleep_authorized':False,'runtime_qualified':False}
save(run/'plan.json',plan)
stages={rel:(efi/rel).with_name('.'+Path(rel).name+'-'+run.name) for rel in [binary,cfg]}
assert all(not f.exists() for f in stages.values())
try:
    assert manifest(efi)==before,'EFI changed after backup'
    for rel,stage in stages.items():
        shutil.copyfile(candidate/rel,stage);assert sha(stage)==sha(candidate/rel);sync(stage)
    assert all((efi/f).is_file() and sha(efi/f)==h for f,h in before.items())
    # The instrumented binary retains normal behaviour without the new arg.
    # Thus the intermediate binary-first/config-second state is boot-compatible.
    for rel in [binary,cfg]:os.replace(stages[rel],efi/rel);sync(efi/rel)
    after=manifest(efi);assert set(after)==set(before)
    changed=sorted(f for f in before if before[f]!=after[f]);assert changed==allowed
    assert all((efi/f).is_file() and sha(efi/f)==h for f,h in review['candidate_manifest'].items())
    subprocess.run(['/usr/bin/codesign','--verify','--strict',str(efi/kext)],check=True,capture_output=True)
    save(run/'manifest-after.json',after)
    result={**plan,'success':True,'changed_files':changed,'all_other_EFI_files_unchanged':True,
            'system_driver_writes':[],'BCS_UI_GGTT_function_source_unchanged':True,'pending_user_manual_normal_boot':True,
            'emergency_files_verified':True,'running_kext_unload_attempted':False}
    save(run/'installation.json',result);(p/'latest-baseline-restoration.txt').write_text(str(run.resolve())+'\n')
    print(json.dumps(result,ensure_ascii=False,indent=2))
except Exception as err:
    failures=[]
    try:
        for rel in [binary,cfg]:
            current=sha(efi/rel)
            if current!=before[rel]:
                assert current==sha(candidate/rel),'Unrelated mutation; preserve and report'
                shutil.copyfile(backup/rel,stages[rel]);sync(stages[rel]);os.replace(stages[rel],efi/rel);sync(efi/rel)
        for stage in stages.values():
            if stage.exists():stage.unlink()
        assert manifest(efi)==before,'Not identical after transaction rollback'
    except Exception as rollback_error:failures.append(str(rollback_error))
    save(run/'installation-failed.json',{'error':str(err),'rollback_errors':failures,'power_actions':[]})
    raise
