#!/usr/bin/env python3
"""Install this approved observer only; no reboot/sleep/NVRAM/process control."""
from pathlib import Path
from zoneinfo import ZoneInfo
import argparse,datetime,hashlib,json,os,plistlib,shutil,subprocess
p=Path(__file__).resolve().parent
ap=argparse.ArgumentParser();ap.add_argument('--apply',action='store_true');args=ap.parse_args()
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
def manifest(folder):return {str(f.relative_to(folder)):sha(f) for f in sorted(folder.rglob('*')) if f.is_file()}
def save(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
part=plistlib.loads(subprocess.check_output(['/usr/sbin/diskutil','info','-plist','44850DE5-5A93-43B2-AAC9-C455AF6047E4']))
assert part['DiskUUID']=='44850DE5-5A93-43B2-AAC9-C455AF6047E4' and part['BusProtocol']=='USB'
assert not part.get('ReadOnlyVolume',False) and not part.get('ReadOnlyMedia',False)
efi=Path(part['MountPoint'])/'EFI';assert efi.is_dir() and not efi.is_symlink()
review=json.loads((p/'export-verification.json').read_text());identity=json.loads((p/'verification.json').read_text());expected=json.loads((p/'expected-baseline.json').read_text())
candidate=p/'export/ASUS-RTCStart-v1-candidate/EFI';assert manifest(candidate)==review['candidate_manifest']
assert all((efi/f).is_file() and sha(efi/f)==h for f,h in review['baseline_manifest'].items()),'Baseline drift; stop'
assert sha(p/'export/ASUS-RTCStart-v1-candidate.zip')==identity['candidate_zip']['sha256']
plugin=Path('OC/Kexts/ASUSRTCObserve.kext');config=Path('OC/config.plist');assert not (efi/plugin).exists()
assert sha(candidate/plugin/'Contents/MacOS/ASUSRTCObserve')==identity['plugin_sha256']
assert identity['plugin_uuid']=='16B3FEDE-14A3-30A6-9CAB-F1AAFCBF9A68'
subprocess.run(['/usr/bin/codesign','--verify','--strict',str(candidate/plugin)],check=True,capture_output=True)
assert identity['plugin_uuid'] in subprocess.check_output(['/usr/bin/dwarfdump','--uuid',str(candidate/plugin/'Contents/MacOS/ASUSRTCObserve')],text=True)
assert part.get('VolumeFreeSpace',10000000)>2*sum(f.stat().st_size for f in (candidate/plugin).rglob('*') if f.is_file())+1000000
if not args.apply:
 print('PRECHECK PASSED: exact UMaster, approved candidate, reviewed baseline, signature; no writes')
 raise SystemExit(0)
run=p/('install-'+datetime.datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S'));run.mkdir()
(run/'partition.plist').write_bytes(plistlib.dumps(part))
system=subprocess.check_output(['/usr/sbin/sysctl','kern.bootsessionuuid','kern.boottime','kern.uuid','kern.bootargs'],text=True)
loaded=subprocess.check_output(['/usr/bin/kmutil','showloaded','--list-only'],text=True)
(run/'system-before.txt').write_text(system);(run/'loaded-before.txt').write_text(loaded)
assert 'kern.uuid: '+expected['kernel_uuid'] in system
for bundle,uuid in expected['modules'].items():
 if bundle=='org.asus.sleep.RTCObserve':assert not any(bundle in line.split() for line in loaded.splitlines())
 else:assert any(bundle in line.split() and uuid in line for line in loaded.splitlines()),'Runtime identity drift: '+bundle
runtimeargs=[s.split(':',1)[1].split() for s in system.splitlines() if s.startswith('kern.bootargs:')]
assert runtimeargs==[expected['boot_args'][:-1]],'Runtime boot-args drift'
before=manifest(efi);save(run/'manifest-before.json',before)
backup=run/'backup/EFI';shutil.copytree(efi,backup,copy_function=shutil.copyfile)
assert manifest(efi)==before==manifest(backup),'Backup/source changed; stop'
plan={'authorized_by':'user 同意 to install independent RTC startup observer and manual ordinary boot qualification; NO sleep authorization','partition_uuid':part['DiskUUID'],'efi':str(efi),'backup':str(backup.resolve()),'candidate_plugin_uuid':identity['plugin_uuid'],'candidate_plugin_sha256':identity['plugin_sha256'],'config_before_sha256':before[str(config)],'config_after_sha256':sha(candidate/config),'power_actions':[],'only_changes':[str(plugin),str(config)]}
save(run/'plan.json',plan)
# Stage on the same FAT volume before exposing any enabled configuration.
staged=efi/'OC/Kexts'/('.ASUSRTCObserve-staged-'+run.name)
configtmp=(efi/config).with_name('.config-rtc-observer-'+run.name+'.plist')
assert not staged.exists() and not configtmp.exists()
installed=False
try:
 assert manifest(efi)==before,'EFI changed after backup'
 shutil.copytree(candidate/plugin,staged,copy_function=shutil.copyfile)
 assert manifest(staged)==manifest(candidate/plugin)
 for f in staged.rglob('*'):
  if f.is_file():
   with f.open('rb') as fp:os.fsync(fp.fileno())
 os.replace(staged,efi/plugin);installed=True
 shutil.copyfile(candidate/config,configtmp);assert sha(configtmp)==sha(candidate/config)
 with configtmp.open('rb') as fp:os.fsync(fp.fileno())
 # Verify every prior file is still untouched immediately before the commit.
 assert all((efi/f).is_file() and sha(efi/f)==h for f,h in before.items())
 os.replace(configtmp,efi/config)
 with (efi/config).open('rb') as fp:os.fsync(fp.fileno())
 after=manifest(efi)
 changed=[f for f in before if after.get(f)!=before[f]];added=[f for f in after if f not in before]
 assert changed==[str(config)] and added and all(f.startswith(str(plugin)+'/') for f in added)
 assert all((efi/f).is_file() and sha(efi/f)==h for f,h in review['candidate_manifest'].items())
 save(run/'manifest-after.json',after)
 result={**plan,'success':True,'changed_existing_files':changed,'added_files':added,'baseline_other_files_unchanged':True,'installed_disk_only':True,'runtime_qualified':False,'sleep_authorized':False,'rollback':'Restore backup/EFI/OC/config.plist and remove only OC/Kexts/ASUSRTCObserve.kext; then user manual boot; no NootedGreen replacement.'}
 save(run/'installation.json',result);(p/'latest-install.txt').write_text(str(run.resolve())+'\n')
 print(json.dumps({'installed':True,'efi':str(efi),'backup':str(backup.resolve()),'plugin_uuid':identity['plugin_uuid'],'changed_existing_files':changed,'new_files':len(added),'power_actions':[]},ensure_ascii=False,indent=2))
except Exception as err:
 failures=[]
 try:
  now=sha(efi/config)
  if now!=before[str(config)]:
   assert now==sha(candidate/config),'Unrelated config mutation; preserve and report'
   shutil.copyfile(backup/config,configtmp);os.replace(configtmp,efi/config)
  if installed and (efi/plugin).exists():
   assert manifest(efi/plugin)==manifest(candidate/plugin),'Unexpected plugin mutation; preserve and report'
   shutil.rmtree(efi/plugin)
  if staged.exists():shutil.rmtree(staged)
  if configtmp.exists():configtmp.unlink()
  assert manifest(efi)==before,'EFI not identical after rollback'
 except Exception as rollback_error:failures.append(str(rollback_error))
 save(run/'installation-failed.json',{'error':str(err),'rollback_errors':failures,'power_actions':[]})
 raise
