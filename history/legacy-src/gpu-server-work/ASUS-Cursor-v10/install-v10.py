#!/usr/bin/env python3
import datetime,hashlib,json,os,pathlib,plistlib,shutil,sys
root=pathlib.Path(__file__).resolve().parent
oc=pathlib.Path('/Volumes/OC/EFI/OC')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
binary=pathlib.Path('Contents/MacOS/NootedGreen')
old=oc/'Kexts/NootedGreen.kext';new=root/'NootedGreen.kext'
assert sha(old/binary)=='d69bd5e6c01e446140da754d18596afe61100afecae8ef6d10c053589eafef51','Active kext differs from inspected v9'
assert sha(pathlib.Path('/Library/Extensions/AppleIntelTGLGraphicsFramebuffer.kext/Contents/MacOS/AppleIntelTGLGraphicsFramebuffer'))=='285ee7a9c3d6c9a9647013f44fb40f312b1cb42879974ef0542544cf049442b5','Native framebuffer changed'
for line in (root/'SHA256SUMS.txt').read_text().splitlines():
 digest,name=line.split('  ',1);assert sha(root/name)==digest,name
config=oc/'config.plist';before=config.read_bytes();d=plistlib.loads(before)
args=d['NVRAM']['Add']['7C436110-AB2A-4BBB-A880-FE41995C9F82']['boot-args']
assert '-ngreenasuscursordiag' in args.split()
assert not set(args.split()) & {'-ngreenasuscursor256','-ngreenasuscursorpad','-ngreenasusswcursor','-ngreenasuslinearcursor'}
d['NVRAM']['Add']['7C436110-AB2A-4BBB-A880-FE41995C9F82']['boot-args']=args.rstrip()+' -ngreenasuslinearcursor'
after=plistlib.dumps(d,sort_keys=False)
check=plistlib.loads(after);check['NVRAM']['Add']['7C436110-AB2A-4BBB-A880-FE41995C9F82']['boot-args']=args
assert check==plistlib.loads(before),'Unexpected config changes'
preserved=oc/'Kexts/NootedGreen-v9-preserved.kext';stage=oc/'Kexts/NootedGreen-v10-staged.kext';cfgstage=oc/'config-v10-staged.plist'
assert not any(p.exists() for p in [preserved,stage,cfgstage]),'Staging paths already exist'
stamp=datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
backup=root/'backups'/('EFI-before-v10-'+stamp)
backup.parent.mkdir(exist_ok=True)
shutil.copytree(oc.parent,backup,copy_function=shutil.copyfile,symlinks=True)
for p in oc.parent.rglob('*'):
 q=backup/p.relative_to(oc.parent)
 if p.is_symlink():assert q.readlink()==p.readlink(),str(p)
 elif p.is_file():assert sha(p)==sha(q),str(p)
shutil.copytree(new,stage,copy_function=shutil.copy2)
assert sha(stage/binary)==sha(new/binary)
cfgstage.write_bytes(after);assert plistlib.loads(cfgstage.read_bytes())==d
receipt=dict(boot_oc=str(oc),backup=str(backup),previous_uuid='935D8FF5-CB00-3584-AE81-CD548CA359A9',
 new_uuid='3784A38D-4E76-360E-AC99-5FDD9D8CA040',previous_binary_sha256=sha(old/binary),new_binary_sha256=sha(new/binary),
 previous_config_sha256=hashlib.sha256(before).hexdigest(),new_config_sha256=hashlib.sha256(after).hexdigest(),rebooted=False)
old.rename(preserved)
try:
 stage.rename(old)
 os.replace(cfgstage,config)
except BaseException:
 if old.exists():old.rename(stage)
 preserved.rename(old)
 raise
(root/'installation-status.json').write_text(json.dumps(receipt,indent=2)+'\n')
os.sync()
print('Installed v10. Appended only -ngreenasuslinearcursor.')
print('Verified full EFI backup:',backup)
print('Expected loaded UUID:',receipt['new_uuid'])
print('Save work and restart manually. Roll back with python3',root/'rollback-v10.py')
