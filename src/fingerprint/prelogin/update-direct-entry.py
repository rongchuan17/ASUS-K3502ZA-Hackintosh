#!/usr/bin/env python3
"""Use the already-authorized app as launchd's initial image, not an exec stub."""
from pathlib import Path
import os,sys,json,plistlib,shutil,hashlib,datetime,subprocess
BASE=Path(__file__).resolve().parent
AGENT=Path('/Library/LaunchAgents/org.local.asus.ft9366-prelogin-agent.plist')
APP=Path('/Library/Application Support/ASUSFingerprintLogin/ASUS指纹登录.app/Contents/MacOS/ASUS指纹登录')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
if os.geteuid()!=0:sys.exit('Administrator authentication required.')
p=BASE/'deployment.json';receipt=json.loads(p.read_text());assert receipt['version']=='1.0.2'
for path,expected in receipt['files'].items():assert sha(Path(path))==expected,path
backup=BASE/'backup-v102-direct-entry';backup.mkdir(exist_ok=False)
shutil.copy2(p,backup/'deployment.json');shutil.copy2(AGENT,backup/AGENT.name)
for name in ['agent','service']:
    src=Path(f'/var/log/asus-ft9366-prelogin-{name}.log');dest=backup/src.name
    shutil.copy2(src,dest);os.chmod(dest,0o600)
cfg=plistlib.loads(AGENT.read_bytes())
assert cfg['ProgramArguments']==['/Library/PrivilegedHelperTools/org.local.asus.ft9366-prelogin-launcher']
cfg['ProgramArguments']=[str(APP),'--prelogin']
temp=AGENT.with_suffix('.new');assert not temp.exists()
with temp.open('xb') as f:f.write(plistlib.dumps(cfg));f.flush();os.fsync(f.fileno())
os.chown(temp,0,0);os.chmod(temp,0o644);os.replace(temp,AGENT)
subprocess.run(['/usr/bin/plutil','-lint',str(AGENT)],check=True)
receipt['files'][str(AGENT)]=sha(AGENT)
for path,expected in receipt['files'].items():assert sha(Path(path))==expected,path
receipt['version']='1.0.3-direct-entry'
receipt['entry_fix_at']=datetime.datetime.now().astimezone().isoformat()
receipt['prelogin_test']='1.0.2 failed: TCC responsible process was launcher; direct authorized app entry installed, actual login pending'
receipt['launch_identity_fix']='Launchd starts the already-authorized app --prelogin directly; no intermediate executable and no prelogin AppKit initialization.'
receipt['tcc_evidence']='v102-prelogin-tcc.log: AUTHREQ_SUBJECT was /Library/PrivilegedHelperTools/org.local.asus.ft9366-prelogin-launcher despite accessing app identity.'
receipt['previous_ax_checks_scope']='Direct root diagnostics passed; previous wrapped LoginWindow entry failed. Historical permission checks alone were not a complete prelogin test.'
p.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n');os.chown(p,501,20)
for f in [backup,*backup.iterdir()]:os.chown(f,501,20)
print('Changed only LoginWindow launch arguments to the trusted app. Installed app, service, keychain and enrollment unchanged.')
