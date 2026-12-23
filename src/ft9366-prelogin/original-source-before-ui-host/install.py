#!/usr/bin/env python3
"""Install only the new opt-in prelogin components; do not alter login mechanisms."""
from pathlib import Path
import os, sys, json, hashlib, shutil, plistlib, subprocess, datetime

BASE=Path(__file__).resolve().parent
TARGET=Path('/Library/Application Support/ASUSFingerprintLogin')
HELPER=Path('/Library/PrivilegedHelperTools/org.local.asus.ft9366-prelogin-service')
LAUNCHER=Path('/Library/PrivilegedHelperTools/org.local.asus.ft9366-prelogin-launcher')
DAEMON=Path('/Library/LaunchDaemons/org.local.asus.ft9366-prelogin-service.plist')
AGENT=Path('/Library/LaunchAgents/org.local.asus.ft9366-prelogin-agent.plist')
APP=TARGET/'ASUS指纹登录.app'
cfg=plistlib.loads((BASE/'config.plist').read_bytes())
UID=cfg['UID']

def run(*args):
    subprocess.run([str(x) for x in args],check=True)
def secure_tree(root):
    for path in [root,*root.rglob('*')]:
        if path.is_symlink():raise RuntimeError(f'Unexpected symlink: {path}')
        os.chown(path,0,0)
        os.chmod(path,0o755 if path.is_dir() or path.name=='ASUS指纹登录' else 0o644)
def plist(path,data):
    path.write_bytes(plistlib.dumps(data));os.chown(path,0,0);os.chmod(path,0o644)

if os.geteuid()!=0:sys.exit('Run this installer with administrator authentication.')
os.umask(0o022)
for path in [TARGET,HELPER,LAUNCHER,DAEMON,AGENT]:
    if path.exists() or path.is_symlink():sys.exit(f'Initial-install guard: destination already exists: {path}')
run('/usr/bin/codesign','--verify','--strict',BASE/'build/ASUS指纹登录.app')
run('/usr/bin/codesign','--verify','--strict',BASE/'build/ft9366-prelogin-service')
run('/usr/bin/codesign','--verify','--strict',BASE/'build/ft9366-prelogin-launcher')
TARGET.mkdir(mode=0o755)
shutil.copytree(BASE/'build/ASUS指纹登录.app',APP)
shutil.copy2(BASE/'config.plist',TARGET/'config.plist')
secure_tree(TARGET)
shutil.copy2(BASE/'build/ft9366-prelogin-service',HELPER)
os.chown(HELPER,0,0);os.chmod(HELPER,0o755)
shutil.copy2(BASE/'build/ft9366-prelogin-launcher',LAUNCHER)
os.chown(LAUNCHER,0,0);os.chmod(LAUNCHER,0o755)
for log in ['/var/log/asus-ft9366-prelogin-service.log','/var/log/asus-ft9366-prelogin-agent.log']:
    fd=os.open(log,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600);os.close(fd)
plist(DAEMON,{
    'Label':'org.local.asus.ft9366-prelogin-service','ProgramArguments':[str(HELPER)],
    'RunAtLoad':True,'KeepAlive':True,'ThrottleInterval':5,'ProcessType':'Background',
    'StandardOutPath':'/var/log/asus-ft9366-prelogin-service.log',
    'StandardErrorPath':'/var/log/asus-ft9366-prelogin-service.log',
    'Umask':0o077,
})
plist(AGENT,{
    'Label':'org.local.asus.ft9366-prelogin-agent',
    'ProgramArguments':[str(APP/'Contents/MacOS/ASUS指纹登录'),'--prelogin'],
    'LimitLoadToSessionType':'LoginWindow','RunAtLoad':True,
    'KeepAlive':{'SuccessfulExit':False},'ThrottleInterval':15,
    'StandardOutPath':'/var/log/asus-ft9366-prelogin-agent.log',
    'StandardErrorPath':'/var/log/asus-ft9366-prelogin-agent.log',
    'Umask':0o077,
})
run('/bin/launchctl','bootstrap','system',DAEMON)
paths=[HELPER,LAUNCHER,DAEMON,AGENT,TARGET/'config.plist',APP/'Contents/MacOS/ASUS指纹登录']
receipt={
    'installed_at':datetime.datetime.now().astimezone().isoformat(),
    'account':cfg['Account'],'uid':UID,'version':'1.0.3-direct-entry',
    'files':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
    'previous_components_present':False,
    'credentials_configured':False,'accessibility_verified':False,'prelogin_test':'pending',
    'unchanged':['EFI','system.login.console','original user lock-screen helper','PAM sudo configuration'],
}
receipt_path=BASE/'deployment.json'
receipt_path.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
os.chown(receipt_path,UID,20)
print('Installed root service and next-session LoginWindow agent; native credential configuration is next.')
