#!/usr/bin/env python3
import datetime,hashlib,json,os,pathlib,plistlib,shutil,subprocess
ROOT=pathlib.Path(__file__).resolve().parent;CASE=ROOT.parent;EFI=pathlib.Path('/Volumes/OC/EFI');OC=EFI/'OC';CFG=OC/'config.plist';KEXT=OC/'Kexts/NootedGreen.kext'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
ids=json.loads((ROOT/'config-identity.json').read_text());identity=json.loads((ROOT/'build-identity.json').read_text())
assert sha(CFG) in [ids['normal_sha256'],ids['control_sha256']],'Inspect changed EFI before installing'
assert sha(KEXT/'Contents/MacOS/NootedGreen')=='0d293fb8fc84c8ad61e43f1860f938875364bd5216a835685830f597f864b6e9','Expected S1 driver'
assert sha(ROOT/'NootedGreen.kext/Contents/MacOS/NootedGreen')==identity['binary_sha256']
normal=ROOT/'config-normal-v10.plist';assert sha(normal)==ids['normal_sha256'];plistlib.loads(normal.read_bytes())
subprocess.run(['/usr/bin/codesign','--verify','--deep','--strict',str(ROOT/'NootedGreen.kext')],check=True)
backup=ROOT/'backups'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S');backup.mkdir(parents=True)
pmset=subprocess.check_output(['/usr/bin/pmset','-g','custom']);(backup/'pmset-custom.txt').write_bytes(pmset)
shutil.copytree(EFI,backup/'EFI-before-S2',copy_function=shutil.copyfile,symlinks=True)
manifest={str(p.relative_to(EFI)):sha(p) for p in EFI.rglob('*') if p.is_file()}
for rel,digest in manifest.items():assert sha(backup/'EFI-before-S2'/rel)==digest
(backup/'efi-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
preserved=OC/'Kexts/NootedGreen-S1-before-S2.kext';assert not preserved.exists()
staged=OC/'Kexts/NootedGreen-S2-staged.kext';assert not staged.exists()
shutil.copytree(ROOT/'NootedGreen.kext',staged,copy_function=shutil.copyfile)
assert sha(staged/'Contents/MacOS/NootedGreen')==identity['binary_sha256']
configstage=OC/'config-S2-staged.plist';assert not configstage.exists();configstage.write_bytes(normal.read_bytes());assert sha(configstage)==ids['normal_sha256']
os.rename(KEXT,preserved);os.rename(staged,KEXT);os.replace(configstage,CFG);os.sync()
assert sha(KEXT/'Contents/MacOS/NootedGreen')==identity['binary_sha256'];assert sha(CFG)==ids['normal_sha256']
assert subprocess.check_output(['/usr/bin/pmset','-g','custom'])==pmset
(ROOT/'installation-status.json').write_text(json.dumps(dict(backup=str(backup),driver=identity,config_sha256=sha(CFG),pmset_unchanged=True,rebooted=False,sleep_requested=False),indent=2)+'\n')
print('Installed S2; restored normal accelerated config. Full EFI backup verified. pmset unchanged. Restart manually after saving work.')
