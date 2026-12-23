#!/usr/bin/env python3
"""Update only the GUI client. Preserve the broker's creator ACL and data."""
from pathlib import Path
import os,json,shutil,hashlib,plistlib,subprocess,datetime
BASE=Path(__file__).resolve().parent
ROOT=Path('/Library/Application Support/ASUSFingerprintLogin')
APP=ROOT/'ASUS指纹登录.app'
assert os.geteuid()==0
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
receipt_path=BASE/'deployment.json';receipt=json.loads(receipt_path.read_text());assert receipt['version']=='1.0.3-direct-entry'
for p,h in receipt['files'].items():assert sha(Path(p))==h,p
backup=BASE/'backup-v103-ui-host';backup.mkdir(exist_ok=False)
shutil.copytree(APP,backup/APP.name);shutil.copy2(receipt_path,backup/'deployment.json')
for name in ['agent','service']:
    src=Path(f'/var/log/asus-ft9366-prelogin-{name}.log');dest=backup/src.name;shutil.copy2(src,dest);os.chmod(dest,0o600)
source=BASE/'build/ASUS指纹登录.app'
subprocess.run(['/usr/bin/codesign','--verify','--strict',str(source)],check=True)
new=ROOT/'ASUS指纹登录.ui-update.app';old=ROOT/'ASUS指纹登录.ui-previous.app'
assert not new.exists() and not old.exists();shutil.copytree(source,new)
for p in [new,*new.rglob('*')]:
    assert not p.is_symlink();os.chown(p,0,0);os.chmod(p,0o755 if p.is_dir() or p.name=='ASUS指纹登录' else 0o644)
APP.rename(old)
try:new.rename(APP)
except Exception:old.rename(APP);raise
shutil.rmtree(old)
subprocess.run(['/usr/bin/codesign','--verify','--strict',str(APP)],check=True)
binary=APP/'Contents/MacOS/ASUS指纹登录'
receipt['files'][str(binary)]=sha(binary)
for p,h in receipt['files'].items():assert sha(Path(p))==h,p
receipt['version']='1.0.4-ui-host'
receipt['updated_at']=datetime.datetime.now().astimezone().isoformat()
receipt['prelogin_test']='1.0.3: real fingerprint match and credential delivery passed; UI lookup found only loginwindow application node. 1.0.4 actual login pending.'
receipt['ui_fix']='Resolve focused/system authentication hosts with Apple signature and strict path/UID verification; traverse AXWindows/focused windows as well as children; require target account, single secure writable field and login action for alternative hosts.'
receipt['accessibility_verified']=False
receipt['ui_regression_checks']=['missing AXChildren with separate AXWindows','duplicate/cyclic AX references bounded','traversal does not query field values','login UI path and UID impostors rejected','main dispatch queue serviced without AppKit by CFRunLoop','local loginwindow/SecurityAgent/helper signatures satisfy anchor apple']
receipt_path.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n');os.chown(receipt_path,501,20)
for p in [backup,*backup.rglob('*')]:os.chown(p,501,20)
print('Updated UI client only; original credential broker and encrypted credential remain unchanged. Refresh existing app AX authorization if root check requires it.')
