#!/usr/bin/env python3
"""Install the unified no-console-user fix, preserving the existing keychain."""
from pathlib import Path
import os,sys,shutil,json,hashlib,subprocess,datetime,time,plistlib
BASE=Path(__file__).resolve().parent
ROOT=Path('/Library/Application Support/ASUSFingerprintLogin')
APP=ROOT/'ASUS指纹登录.app'
SERVICE=Path('/Library/PrivilegedHelperTools/org.local.asus.ft9366-prelogin-service')
LAUNCHER=Path('/Library/PrivilegedHelperTools/org.local.asus.ft9366-prelogin-launcher')
LABEL='org.local.asus.ft9366-prelogin-service'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
if os.geteuid()!=0:sys.exit('Administrator authentication required.')
receipt_path=BASE/'deployment.json';receipt=json.loads(receipt_path.read_text())
assert receipt['version']=='1.0.1-launcher','Unexpected deployed version'
for p,h in receipt['files'].items():assert sha(Path(p))==h,p
backup=BASE/'backup-1.0.1-installed';backup.mkdir(exist_ok=False)
for src,name in [(APP,'ASUS指纹登录.app'),(SERVICE,SERVICE.name),(LAUNCHER,LAUNCHER.name)]:
    if src.is_dir():shutil.copytree(src,backup/name)
    else:shutil.copy2(src,backup/name)
shutil.copy2(receipt_path,backup/'deployment.json')
for name in ['agent','service']:
    src=Path(f'/var/log/asus-ft9366-prelogin-{name}.log');dst=backup/src.name
    shutil.copy2(src,dst);os.chmod(dst,0o600)
for src in [BASE/'build/ASUS指纹登录.app',BASE/'build/ft9366-prelogin-service',BASE/'build/ft9366-prelogin-launcher']:
    subprocess.run(['/usr/bin/codesign','--verify','--strict',str(src)],check=True)
newapp=ROOT/'ASUS指纹登录.update.app';assert not newapp.exists()
shutil.copytree(BASE/'build/ASUS指纹登录.app',newapp)
for p in [newapp,*newapp.rglob('*')]:
    assert not p.is_symlink()
    os.chown(p,0,0);os.chmod(p,0o755 if p.is_dir() or p.name=='ASUS指纹登录' else 0o644)
subprocess.run(['/bin/launchctl','bootout',f'system/{LABEL}'],check=True)
try:
    for target,name in [(SERVICE,'ft9366-prelogin-service'),(LAUNCHER,'ft9366-prelogin-launcher')]:
        temp=target.with_suffix('.new');assert not temp.exists()
        shutil.copy2(BASE/'build'/name,temp);os.chown(temp,0,0);os.chmod(temp,0o755);os.replace(temp,target)
    oldapp=ROOT/'ASUS指纹登录.previous.app';assert not oldapp.exists()
    APP.rename(oldapp);newapp.rename(APP);shutil.rmtree(oldapp)
except Exception:
    shutil.copy2(backup/SERVICE.name,SERVICE)
    shutil.copy2(backup/LAUNCHER.name,LAUNCHER)
    if APP.exists():shutil.rmtree(APP)
    shutil.copytree(backup/'ASUS指纹登录.app',APP)
    raise
finally:
    subprocess.run(['/bin/launchctl','bootstrap','system',f'/Library/LaunchDaemons/{LABEL}.plist'],check=True)
for p in [SERVICE,LAUNCHER,APP]:subprocess.run(['/usr/bin/codesign','--verify','--strict',str(p)],check=True)
receipt['files'].update({str(p):sha(p) for p in [SERVICE,LAUNCHER,APP/'Contents/MacOS/ASUS指纹登录']})
receipt['version']='1.0.2'
receipt['prelogin_test']='1.0.1 failed: NULL console user blocked all stages; 1.0.2 retest pending'
receipt['updated_at']=datetime.datetime.now().astimezone().isoformat()
receipt['accessibility_verified']=False
receipt['credential_readability_verified']=False
receipt['unified_login_state']='No named console user is accepted only with root-owned /dev/console and a live root system loginwindow; normal users, root login and missing state rejected.'
receipt_path.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n');os.chown(receipt_path,501,20)
for p in [backup,*backup.rglob('*')]:os.chown(p,501,20)
print('Installed 1.0.2 launcher, headless login agent and broker; existing encrypted credential and enrollment preserved. Native permission/readability check next.')
