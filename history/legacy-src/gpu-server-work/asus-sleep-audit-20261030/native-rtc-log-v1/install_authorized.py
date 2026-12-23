#!/usr/bin/env python3
"""Authorized config switch only. No power action or running-kext unload."""
from pathlib import Path
from zoneinfo import ZoneInfo
import argparse,datetime,hashlib,json,os,plistlib,shutil,subprocess

p=Path(__file__).resolve().parent;previous=p.parent/'rtc-start-observer-v1'
ap=argparse.ArgumentParser();ap.add_argument('--apply',action='store_true');args=ap.parse_args()
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def manifest(d):
    files=sorted(d.rglob('*'));assert not any(f.is_symlink() for f in files),'Unexpected symlink'
    return {str(f.relative_to(d)):sha(f) for f in files if f.is_file()}
def save(f,x):f.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def sync(f):
    with f.open('rb') as stream:os.fsync(stream.fileno())

part=plistlib.loads(subprocess.check_output(['/usr/sbin/diskutil','info','-plist','44850DE5-5A93-43B2-AAC9-C455AF6047E4']))
assert part['DiskUUID']=='44850DE5-5A93-43B2-AAC9-C455AF6047E4' and part['BusProtocol']=='USB'
assert not part.get('ReadOnlyVolume',False) and not part.get('ReadOnlyMedia',False)
volume=Path(part['MountPoint']);efi=volume/'EFI'
assert efi.is_dir() and not efi.is_symlink()
new=p/'export/ASUS-NativeRTC-v1-candidate/EFI';clean=p/'export/ASUS-NativeRTC-v1-rollback/EFI'
review=json.loads((p/'verification.json').read_text())
oldreview=json.loads((previous/'export-verification.json').read_text())
assert manifest(new)==review['candidate_manifest'] and manifest(clean)==review['baseline_manifest']
assert all((efi/f).is_file() and sha(efi/f)==h for f,h in oldreview['candidate_manifest'].items()),'Current EFI drift; stop'
for name,meta in review['archives'].items():assert sha(p/'export'/name)==meta['sha256']
assert shutil.disk_usage(volume).free>1000000
cfg='OC/config.plist';plugin='OC/Kexts/ASUSRTCObserve.kext'
assert not (efi/plugin).is_symlink()
assert manifest(efi/plugin)==manifest(previous/'build/ASUSRTCObserve.kext')
if not args.apply:
    print('PRECHECK PASSED: exact writable UMaster, exact installed v1 files, approved native candidate and clean rollback; no writes')
    raise SystemExit(0)

run=p/('install-'+datetime.datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S'));run.mkdir()
(run/'partition.plist').write_bytes(plistlib.dumps(part))
system=subprocess.check_output(['/usr/sbin/sysctl','kern.bootsessionuuid','kern.boottime','kern.uuid','kern.bootargs'],text=True)
loaded=subprocess.check_output(['/usr/bin/kmutil','showloaded','--list-only'],text=True)
root=plistlib.loads(subprocess.check_output(['/usr/sbin/ioreg','-a','-d1','-p','IOService','-l']));root=root[0] if isinstance(root,list) else root
(run/'system-before.txt').write_text(system);(run/'loaded-before.txt').write_text(loaded)
expected=json.loads((previous/'expected-baseline.json').read_text())
assert 'kern.uuid: '+expected['kernel_uuid'] in system
for bundle,uuid in expected['modules'].items():assert any(bundle in line.split() and uuid in line for line in loaded.splitlines()),'Loaded UUID drift: '+bundle
runtimeargs=[line.split(':',1)[1].split() for line in system.splitlines() if line.startswith('kern.bootargs:')]
assert runtimeargs==[expected['boot_args']],'Boot args drift'
assert all(root.get(k)==v for k,v in expected['properties'].items()),'BCS/UI baseline property drift'
before=manifest(efi);save(run/'manifest-before.json',before)
backup=run/'backup/EFI';shutil.copytree(efi,backup,copy_function=shutil.copyfile)
assert manifest(efi)==before==manifest(backup),'Backup/source changed; stop'
for f in backup.rglob('*'):
    if f.is_file():sync(f)
# Recovery goes to the clean UI+BCSv9 config, not the failed observer config.
emergency=volume/('NativeRTC-v1-rollback-'+run.name.removeprefix('install-'))
assert not emergency.exists();emergency.mkdir()
shutil.copyfile(clean/cfg,emergency/'config.plist');sync(emergency/'config.plist')
assert sha(emergency/'config.plist')==review['baseline_manifest'][cfg]
(emergency/'ROLLBACK.txt').write_text('Native RTC log rollback: restore the clean UI+BCSv9 configuration.\nUEFI Shell: identify UMaster filesystem fsX first, then run:\ncp fsX:\\'+emergency.name+'\\config.plist fsX:\\EFI\\OC\\config.plist\nConfirm overwrite; exit and boot manually. No NVRAM reset.\nThis config has neither rtc=2 nor ASUSRTCObserve. Existing NootedGreen/BCS remain unchanged.\n')
sync(emergency/'ROLLBACK.txt')
withdrawn=emergency/'withdrawn-ASUSRTCObserve.kext'
plan={'authorized_by':'User 同意 to native rtc=2 configuration switch and user manual ordinary boot qualification only; NO sleep authorization',
      'partition_uuid':part['DiskUUID'],'efi':str(efi),'backup':str(backup.resolve()),
      'config_before_sha256':before[cfg],'config_after_sha256':sha(new/cfg),
      'emergency_clean_rollback':str(emergency),'emergency_config_sha256':sha(emergency/'config.plist'),
      'withdrawn_plugin_archive':str(withdrawn),'power_actions':[],'sleep_authorized':False}
save(run/'plan.json',plan)
tmp=(efi/cfg).with_name('.config-native-rtc-'+run.name+'.plist')
assert not tmp.exists()
try:
    assert manifest(efi)==before,'EFI changed after backup'
    shutil.copyfile(new/cfg,tmp);assert sha(tmp)==sha(new/cfg);sync(tmp)
    assert all((efi/f).is_file() and sha(efi/f)==h for f,h in before.items())
    os.replace(tmp,efi/cfg);sync(efi/cfg)
    # Config now excludes the observer, so a power interruption before this
    # same-volume rename still leaves a bootable, unreferenced plugin file.
    os.replace(efi/plugin,withdrawn)
    assert manifest(withdrawn)==manifest(backup/plugin)
    after=manifest(efi)
    removed=[f for f in before if f not in after]
    changed=[f for f in before if f in after and after[f]!=before[f]]
    added=[f for f in after if f not in before]
    expected_removed=[f for f in before if f.startswith(plugin+'/')]
    assert removed==expected_removed and changed==[cfg] and not added
    assert all((efi/f).is_file() and sha(efi/f)==h for f,h in review['candidate_manifest'].items())
    save(run/'manifest-after.json',after)
    result={**plan,'success':True,'changed_existing_files':changed,'removed_files':removed,'added_files':added,
            'all_other_files_unchanged':True,'NootedGreen_BCS_unchanged':True,'runtime_qualified':False,
            'pending_user_manual_normal_boot':True,'running_observer_unload_attempted':False}
    save(run/'installation.json',result);(p/'latest-install.txt').write_text(str(run.resolve())+'\n')
    print(json.dumps(result,ensure_ascii=False,indent=2))
except Exception as err:
    failures=[]
    try:
        if withdrawn.exists():
            assert not (efi/plugin).exists() and manifest(withdrawn)==manifest(backup/plugin)
            os.replace(withdrawn,efi/plugin)
        if sha(efi/cfg)!=before[cfg]:
            assert sha(efi/cfg)==sha(new/cfg),'Unrelated config mutation; preserve and report'
            shutil.copyfile(backup/cfg,tmp);sync(tmp);os.replace(tmp,efi/cfg);sync(efi/cfg)
        if tmp.exists():tmp.unlink()
        assert manifest(efi)==before,'EFI not identical after transaction rollback'
    except Exception as rollback_error:failures.append(str(rollback_error))
    save(run/'installation-failed.json',{'error':str(err),'rollback_errors':failures,'power_actions':[]})
    raise
