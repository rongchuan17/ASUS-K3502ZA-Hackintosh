#!/usr/bin/env python3
"""Read-only handoff evidence. Never exports keychain secrets or templates."""
from pathlib import Path
import os,json,hashlib,subprocess,plistlib,socket,struct,datetime,stat

OUT=Path(__file__).resolve().parent
BASE=OUT.parent
assert os.geteuid()==0
OUT.mkdir(exist_ok=True);os.chmod(OUT,0o700)
def save(name,data):
    p=OUT/name
    p.write_bytes(data if isinstance(data,bytes) else data.encode())
    os.chmod(p,0o600);os.chown(p,501,20)
def command(name,args):
    try:
        p=subprocess.run(args,capture_output=True,timeout=20)
        save(name,p.stdout)
        return {'argv':args,'returncode':p.returncode,'stderr':p.stderr.decode(errors='replace')}
    except subprocess.TimeoutExpired:return {'argv':args,'timeout':True}
metadata={'captured_at':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),'read_only':True,'commands':{}}
for name,args in {
    'os-version.txt':['/usr/bin/sw_vers'],
    'architecture.txt':['/usr/bin/uname','-m'],
    'boot-time.txt':['/usr/sbin/sysctl','kern.boottime'],
    'filevault.txt':['/usr/bin/fdesetup','status'],
    'service-launchctl.txt':['/bin/launchctl','print','system/org.local.asus.ft9366-prelogin-service'],
    'system.login.console.plist':['/usr/bin/security','authorizationdb','read','system.login.console'],
    'app-designated-requirement.txt':['/usr/bin/codesign','-d','-r','-','/Library/Application Support/ASUSFingerprintLogin/ASUS指纹登录.app'],
}.items():metadata['commands'][name]=command(name,args)
for kind in ['agent','service']:
    source=Path(f'/var/log/asus-ft9366-prelogin-{kind}.log')
    save(source.name,source.read_bytes())
for source in [Path('/Library/LaunchAgents/org.local.asus.ft9366-prelogin-agent.plist'),Path('/Library/LaunchDaemons/org.local.asus.ft9366-prelogin-service.plist'),Path('/Library/Application Support/ASUSFingerprintLogin/config.plist')]:
    save(source.name,source.read_bytes())
receipt=json.loads((BASE/'deployment.json').read_text());save('deployment-before-handoff.json',json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
manifest={}
for name,expected in receipt['files'].items():
    p=Path(name);st=p.stat();actual=hashlib.sha256(p.read_bytes()).hexdigest()
    manifest[name]={'sha256':actual,'matches_receipt':actual==expected,'uid':st.st_uid,'gid':st.st_gid,'mode':oct(stat.S_IMODE(st.st_mode))}
save('installed-manifest.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
fingers=Path('/Library/Application Support/ASUSFingerprintLogin/fingers')
st=fingers.stat()
metadata['protected_enrollment']={'directory_uid':st.st_uid,'directory_mode':oct(stat.S_IMODE(st.st_mode)),
    'files':[{'name':p.name,'uid':p.stat().st_uid,'mode':oct(stat.S_IMODE(p.stat().st_mode))} for p in sorted(fingers.glob('*.fttpl'))],
    'contents_copied':False,'contents_hashed':False}
def receive_exact(s,n):
    data=b''
    while len(data)<n:
        chunk=s.recv(n-len(data))
        if not chunk:raise RuntimeError('Truncated response')
        data+=chunk
    return data
try:
    s=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);s.settimeout(5)
    s.connect('/var/run/org.local.asus.ft9366-prelogin.sock')
    s.sendall(struct.pack('!BI',1,0)) # STATUS only, never STORE or VERIFY.
    code,n=struct.unpack('!BI',receive_exact(s,5));assert code==0 and n<1024
    body=receive_exact(s,n).decode();s.close()
    values=dict(token.split('=',1) for token in body.split())
    assert set(values)=={'account','credential','protected_fingers','loginwindow','readable','keychain_status'}
    metadata['broker_status']=values
except Exception as e:metadata['broker_status_error']=type(e).__name__
save('capture-metadata.json',json.dumps(metadata,ensure_ascii=False,indent=2)+'\n')
for p in OUT.iterdir():os.chmod(p,0o600);os.chown(p,501,20)
os.chown(OUT,501,20)
print('Saved read-only handoff logs, configuration and manifest; keychain secrets and template contents were not exported.')
