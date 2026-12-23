#!/usr/bin/env python3
import datetime,hashlib,json,os,pathlib,shutil
r=pathlib.Path(__file__).resolve().parent;o=pathlib.Path('/Volumes/OC/EFI/OC');sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
ids=json.loads((r/'config-identity.json').read_text());build=json.loads((r/'build-identity.json').read_text())
k=o/'Kexts/NootedGreen.kext';s=o/'Kexts/NootedGreen-S1-before-S2.kext';cfg=o/'config.plist'
assert sha(cfg) in [ids['normal_sha256'],ids['control_sha256'],ids.get('native_framebuffer_sha256')],'Inspect changed config'
assert sha(k/'Contents/MacOS/NootedGreen')==build['binary_sha256'],'Expected installed S2'
assert sha(s/'Contents/MacOS/NootedGreen')=='0d293fb8fc84c8ad61e43f1860f938875364bd5216a835685830f597f864b6e9','Expected preserved S1'
normal=r/'config-normal-v10.plist';assert sha(normal)==ids['normal_sha256']
preserved=o/('Kexts/NootedGreen-S2-rollback-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'.kext');assert not preserved.exists()
staged=o/'Kexts/NootedGreen-S1-restore-staged.kext';assert not staged.exists();shutil.copytree(s,staged,copy_function=shutil.copyfile)
assert sha(staged/'Contents/MacOS/NootedGreen')==sha(s/'Contents/MacOS/NootedGreen')
cstaged=o/'config-S1-restore-staged.plist';assert not cstaged.exists();cstaged.write_bytes(normal.read_bytes());assert sha(cstaged)==ids['normal_sha256']
os.rename(k,preserved);os.rename(staged,k);os.replace(cstaged,cfg);os.sync()
print('Restored S1 and normal accelerated config. pmset unchanged. Restart manually after saving work.')
