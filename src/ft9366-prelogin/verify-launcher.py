#!/usr/bin/env python3
"""Root one-shot checks; no screen locking, capture, credential output or typing."""
from pathlib import Path
import subprocess,plistlib,os,time,json,hashlib
BASE=Path(__file__).resolve().parent
assert os.geteuid()==0
app='/Library/Application Support/ASUSFingerprintLogin/ASUS指纹登录.app/Contents/MacOS/ASUS指纹登录'
launcher='/Library/PrivilegedHelperTools/org.local.asus.ft9366-prelogin-launcher'
results={}
for name,args,expected in [('launcher',[launcher],'user session active'),('permission',[app,'--check'],'accessibility=yes uid=0 daemon=yes')]:
    label=f'org.local.asus.ft9366-fix-check-{name}'
    plist=Path('/Library/LaunchDaemons')/(label+'.plist')
    out=Path('/private/tmp')/(label+'.log')
    assert not plist.exists() and not out.exists()
    fd=os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600);os.close(fd)
    data={'Label':label,'ProgramArguments':args,'RunAtLoad':True,'StandardOutPath':str(out),'StandardErrorPath':str(out)}
    plist.write_bytes(plistlib.dumps(data));os.chown(plist,0,0);os.chmod(plist,0o644)
    try:
        subprocess.run(['/bin/launchctl','bootstrap','system',str(plist)],check=True)
        content=''
        for _ in range(50):
            content=out.read_text()
            if expected in content:break
            time.sleep(.2)
        assert expected in content,content
        if name=='permission':assert 'credential=yes protected_fingers=2' in content,content
        results[name]=content.strip();print(content.strip())
        dest=BASE/f'fix-check-{name}.txt';dest.write_text(content);os.chown(dest,501,20);os.chmod(dest,0o600)
    finally:
        subprocess.run(['/bin/launchctl','bootout',f'system/{label}'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        plist.unlink(missing_ok=True);out.unlink(missing_ok=True)
# Earlier reproduction task is finished; remove its exact temporary entry.
subprocess.run(['/bin/launchctl','bootout','system/org.local.asus.ft9366-prelogin-smoke'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
Path('/Library/LaunchDaemons/org.local.asus.ft9366-prelogin-smoke.plist').unlink(missing_ok=True)
p=BASE/'deployment.json';receipt=json.loads(p.read_text())
for path,expected in receipt['files'].items():assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==expected,path
receipt['launcher_fix_checks']=results
receipt['integration_checks'].append('1.0.1 launcher exits without graphics on active-user session; unchanged root GUI identity remains AX-authorized and broker configured')
p.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n');os.chown(p,501,20)
print('PASS: launcher integration, original root AX authorization, configured broker and all installed hashes; temporary jobs removed.')
