#!/usr/bin/env python3
"""Install an isolated creator-owned credential slot, keeping old ciphertext."""
from pathlib import Path
import os,json,hashlib,subprocess,shutil,signal
BASE=Path(__file__).resolve().parent
ROOT=Path('/Library/Application Support/ASUSFingerprintLogin')
APP=ROOT/'ASUS指纹登录.app'
SERVICE=Path('/Library/PrivilegedHelperTools/org.local.asus.ft9366-prelogin-service')
LABEL='org.local.asus.ft9366-prelogin-service'
assert os.geteuid()==0
receipt_path=BASE/'deployment.json';receipt=json.loads(receipt_path.read_text());assert receipt['version']=='1.0.2'
for p,h in receipt['files'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
backup=BASE/'backup-v102-keychain-retry';backup.mkdir(exist_ok=False)
shutil.copy2(SERVICE,backup/SERVICE.name);shutil.copytree(APP,backup/APP.name);shutil.copy2(receipt_path,backup/'deployment.json')
for target in [BASE/'build/ft9366-prelogin-service',BASE/'build/ASUS指纹登录.app']:
    subprocess.run(['/usr/bin/codesign','--verify','--strict',str(target)],check=True)
# Close only this configuration app's failed native alert, not the existing lock helper.
lines=subprocess.check_output(['/bin/ps','-axo','pid=,uid=,comm='],text=True).splitlines()
for line in lines:
    parts=line.split(None,2)
    if len(parts)==3 and parts[1]=='501' and parts[2]==str(APP/'Contents/MacOS/ASUS指纹登录'):
        try:os.kill(int(parts[0]),signal.SIGTERM)
        except ProcessLookupError:pass
newapp=ROOT/'ASUS指纹登录.update.app';assert not newapp.exists();shutil.copytree(BASE/'build/ASUS指纹登录.app',newapp)
for p in [newapp,*newapp.rglob('*')]:
    assert not p.is_symlink();os.chown(p,0,0);os.chmod(p,0o755 if p.is_dir() or p.name=='ASUS指纹登录' else 0o644)
subprocess.run(['/bin/launchctl','bootout','system/'+LABEL],check=True)
temp=SERVICE.with_suffix('.new');assert not temp.exists()
shutil.copy2(BASE/'build/ft9366-prelogin-service',temp);os.chown(temp,0,0);os.chmod(temp,0o755);os.replace(temp,SERVICE)
oldapp=ROOT/'ASUS指纹登录.previous.app';assert not oldapp.exists();APP.rename(oldapp);newapp.rename(APP);shutil.rmtree(oldapp)
subprocess.run(['/bin/launchctl','bootstrap','system',f'/Library/LaunchDaemons/{LABEL}.plist'],check=True)
for p in [SERVICE,APP/'Contents/MacOS/ASUS指纹登录']:receipt['files'][str(p)]=hashlib.sha256(p.read_bytes()).hexdigest()
receipt['credential_service']='org.local.asus.ft9366-prelogin.v2'
receipt['legacy_credential']='Original v1 encrypted item retained for rollback; unused by new service.'
receipt['credentials_configured']=False;receipt['credential_readability_verified']=False;receipt['accessibility_verified']=False
receipt_path.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n');os.chown(receipt_path,501,20)
for p in [backup,*backup.rglob('*')]:os.chown(p,501,20)
print('Installed v2 credential slot and native setup lifecycle fix. Original encrypted item preserved; native setup required.')
