#!/usr/bin/env python3
"""Use the installed launch arguments verbatim, then check broker status.

This verifies the initial executable and trusted identity with an active user;
it does not claim that the separate LoginWindow-session login test has passed.
"""
from pathlib import Path
import os,plistlib,subprocess,time,json,hashlib
BASE=Path(__file__).resolve().parent
assert os.geteuid()==0
cfg=plistlib.loads(Path('/Library/LaunchAgents/org.local.asus.ft9366-prelogin-agent.plist').read_bytes())
args=cfg['ProgramArguments']
app='/Library/Application Support/ASUSFingerprintLogin/ASUS指纹登录.app/Contents/MacOS/ASUS指纹登录'
assert args==[app,'--prelogin'] and cfg.get('Program',args[0])==app
assert cfg['LimitLoadToSessionType']=='LoginWindow'
receipt_path=BASE/'deployment.json';receipt=json.loads(receipt_path.read_text());assert receipt['version'] in ['1.0.3-direct-entry','1.0.4-ui-host','1.0.5-ui-diagnostics','1.0.6-ui-confirm']
results={}
for name,program,needles in [('installed-entry',args,['accessibility=yes','user session active; prelogin agent exiting']),('status',[app,'--check'],['accessibility=yes uid=0 daemon=yes','credential=yes protected_fingers=2','readable=yes keychain_status=0'])]:
    label='org.local.asus.ft9366-direct-check-'+name
    path=Path('/Library/LaunchDaemons')/(label+'.plist');log=Path('/private/tmp')/(label+'.log')
    assert not path.exists() and not log.exists()
    fd=os.open(log,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600);os.close(fd)
    job={'Label':label,'ProgramArguments':program,'RunAtLoad':True,'StandardOutPath':str(log),'StandardErrorPath':str(log)}
    path.write_bytes(plistlib.dumps(job));os.chown(path,0,0);os.chmod(path,0o644)
    try:
        subprocess.run(['/bin/launchctl','bootstrap','system',str(path)],check=True)
        data=''
        for _ in range(50):
            data=log.read_text()
            if all(n in data for n in needles):break
            time.sleep(.2)
        assert all(n in data for n in needles),data
        results[name]=data.strip();print(data.strip())
        dest=BASE/f'direct-check-{name}.txt';dest.write_text(data);os.chown(dest,501,20);os.chmod(dest,0o600)
    finally:
        subprocess.run(['/bin/launchctl','bootout','system/'+label],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        path.unlink(missing_ok=True);log.unlink(missing_ok=True)
for p,h in receipt['files'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
receipt['direct_entry_checks']=results
receipt['accessibility_verified']=True
if receipt['version']=='1.0.5-ui-diagnostics':
    receipt['validation_scope']='Read-only client startup and root trust verified in system launchd with a signed-in user; actual LoginWindow UI capture remains pending.'
else:
    receipt['validation_scope']='Installed initial executable/arguments and root trust verified in system launchd with a signed-in user; actual LoginWindow-session fingerprint login remains pending.'
receipt_path.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n');os.chown(receipt_path,501,20)
print('PASS: installed direct entry, trusted root identity, broker credential readability and file hashes. Actual prelogin test pending.')
