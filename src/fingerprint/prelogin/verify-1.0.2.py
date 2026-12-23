#!/usr/bin/env python3
"""Check updated agent entry and keychain/AX status without taking fingerprint."""
from pathlib import Path
import os,json,time,subprocess,plistlib,hashlib
BASE=Path(__file__).resolve().parent
assert os.geteuid()==0
app='/Library/Application Support/ASUSFingerprintLogin/ASUS指纹登录.app/Contents/MacOS/ASUS指纹登录'
launcher='/Library/PrivilegedHelperTools/org.local.asus.ft9366-prelogin-launcher'
receipt_path=BASE/'deployment.json';receipt=json.loads(receipt_path.read_text());assert receipt['version']=='1.0.2'
results={}
for name,args,needle in [('launcher',[launcher],'user session active'),('agent',[app,'--prelogin'],'prelogin agent exiting'),('status',[app,'--check'],'daemon=yes')]:
    label='org.local.asus.ft9366-v102-check-'+name
    config=Path('/Library/LaunchDaemons')/(label+'.plist')
    logfile=Path('/private/tmp')/(label+'.log')
    assert not config.exists() and not logfile.exists()
    fd=os.open(logfile,os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_WRONLY,0o600);os.close(fd)
    job={'Label':label,'ProgramArguments':args,'RunAtLoad':True,'StandardOutPath':str(logfile),'StandardErrorPath':str(logfile)}
    config.write_bytes(plistlib.dumps(job));os.chmod(config,0o644);os.chown(config,0,0)
    try:
        subprocess.run(['/bin/launchctl','bootstrap','system',str(config)],check=True)
        text=''
        for _ in range(50):
            text=logfile.read_text()
            if needle in text:break
            time.sleep(.2)
        assert needle in text,text
        results[name]=text.strip()
        target=BASE/f'v102-check-{name}.txt';target.write_text(text);os.chown(target,501,20);os.chmod(target,0o600)
        print(text.strip())
    finally:
        subprocess.run(['/bin/launchctl','bootout','system/'+label],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        config.unlink(missing_ok=True);logfile.unlink(missing_ok=True)
for path,expected in receipt['files'].items():assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==expected,path
receipt['v102_checks']=results
receipt['accessibility_verified']='accessibility=yes' in results['status']
receipt['credential_readability_verified']='readable=yes' in results['status']
receipt['credentials_configured']='credential=yes' in results['status']
receipt_path.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n');os.chown(receipt_path,501,20)
print('Checked 1.0.2 launcher/worker entry, root identity, broker status and installed hashes; temporary jobs removed.')
