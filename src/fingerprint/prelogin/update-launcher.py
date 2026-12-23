#!/usr/bin/env python3
"""Fix early WindowServer startup without modifying the trusted GUI app/broker."""
from pathlib import Path
import os,sys,shutil,hashlib,json,plistlib,subprocess,datetime
BASE=Path(__file__).resolve().parent
AGENT=Path('/Library/LaunchAgents/org.local.asus.ft9366-prelogin-agent.plist')
LAUNCHER=Path('/Library/PrivilegedHelperTools/org.local.asus.ft9366-prelogin-launcher')
APP=Path('/Library/Application Support/ASUSFingerprintLogin/ASUS指纹登录.app/Contents/MacOS/ASUS指纹登录')
HELPER=Path('/Library/PrivilegedHelperTools/org.local.asus.ft9366-prelogin-service')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
if os.geteuid()!=0:sys.exit('Administrator authentication required.')
receipt_path=BASE/'deployment.json';receipt=json.loads(receipt_path.read_text())
for p in [AGENT,APP,HELPER]:
    if sha(p)!=receipt['files'][str(p)]:sys.exit(f'Unexpected installed change: {p}')
if LAUNCHER.exists():sys.exit('Launcher already installed; refusing blind overwrite.')
subprocess.run(['/usr/bin/codesign','--verify','--strict',str(BASE/'build/ft9366-prelogin-launcher')],check=True)
backup=BASE/'backup-launcher-fix-20261121';backup.mkdir(exist_ok=True)
shutil.copy2(receipt_path,backup/'deployment-before.json')
shutil.copy2(AGENT,backup/AGENT.name)
for name in ['service','agent']:
    src=Path(f'/var/log/asus-ft9366-prelogin-{name}.log')
    dest=backup/src.name;shutil.copy2(src,dest);os.chown(dest,501,20);os.chmod(dest,0o600)
shutil.copy2(BASE/'build/ft9366-prelogin-launcher',LAUNCHER)
os.chown(LAUNCHER,0,0);os.chmod(LAUNCHER,0o755)
cfg=plistlib.loads(AGENT.read_bytes());cfg['ProgramArguments']=[str(LAUNCHER)]
temporary=AGENT.with_suffix('.plist.new')
with temporary.open('xb') as f:
    f.write(plistlib.dumps(cfg));f.flush();os.fsync(f.fileno())
os.chown(temporary,0,0);os.chmod(temporary,0o644);os.replace(temporary,AGENT)
assert sha(APP)==receipt['files'][str(APP)]
assert sha(HELPER)==receipt['files'][str(HELPER)]
receipt['version']='1.0.1-launcher'
receipt['prelogin_test']='1.0.0 failed: no response; WindowServer unavailable before AppKit; 1.0.1 retest pending'
receipt['launcher_fix_at']=datetime.datetime.now().astimezone().isoformat()
receipt['files'].update({str(p):sha(p) for p in [AGENT,LAUNCHER]})
receipt['startup_fix']='Wait for console loginwindow and CGSession readiness before exec of unchanged trusted GUI agent.'
receipt_path.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n');os.chown(receipt_path,501,20)
for p in backup.iterdir():os.chown(p,501,20)
os.chown(backup,501,20)
print('Installed readiness launcher; GUI app, credentials broker, keychain and enrollment untouched. Next LoginWindow session uses it.')
