import plistlib,hashlib,subprocess as sp,tempfile,os
from pathlib import Path
w=Path(__file__).resolve().parents[1]
os.umask(0o077)
a=(w/'回滚/config.plist').read_bytes()
assert hashlib.sha256(a).hexdigest()=='93ea2309bf7b0ba96f2d4ffddcd55e9d83099bf3884bf9fc7858716caab3e67a'
old=b'NootedGreenK3502ZAV9bf2.kext'
new=b'NootedGreenK3502ZAV9bf2CSB3.kext'
assert a.count(old)==1 and new not in a
b=a.replace(old,new)
x=plistlib.loads(a);y=plistlib.loads(b)
assert [i for i,k in enumerate(x['Kernel']['Add']) if k['Enabled'] and 'NootedGreen' in k['BundlePath']]==[30]
x['Kernel']['Add'][30]['BundlePath']=new.decode()
assert x==y and b.replace(new,old)==a
assert y['Misc']['Security']['Vault']=='Optional'
dst=w/'回滚/CSB3.plist'
if dst.exists():assert dst.read_bytes()==b
else:dst.write_bytes(b)
print('Exact path only; new hash',hashlib.sha256(b).hexdigest())
val=next(w.parent.glob('04-*/02-*/work/asus-sleep-audit-*/capture-channel-audit/reference/oc-*/Utilities/ocvalidate/ocvalidate'))
with tempfile.TemporaryDirectory() as t:
 for name,raw in [('before',a),('after',b)]:
  path=Path(t)/(name+'.plist')
  path.write_bytes(raw);sp.run(['plutil','-lint',path],check=True)
  r=sp.run([val,path],capture_output=True,text=True)
  lines=[z for z in r.stdout.splitlines() if z.startswith('OCS:')]
  assert len(lines)==4 and all('No schema for HideVerbose' in z for z in lines),r.stdout
  if name=='before':prior=lines
  else:assert lines==prior
  print(name,'same warnings',len(lines))
  data=plistlib.loads(raw)
  for d in data['UEFI']['Drivers']:d.pop('HideVerbose',None)
  path.write_bytes(plistlib.dumps(data,sort_keys=False))
  r=sp.run([val,path],capture_output=True,text=True)
  print('1.0.7 compatibility check (disposable copy only)',r.returncode,r.stdout.strip()[-90:])
  assert not r.returncode
