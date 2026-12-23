from pathlib import Path
import plistlib,subprocess as sp,hashlib,json,tempfile
from flow import flow
root=Path('..')
def find(q):
 p,=root.glob(q)
 return p
def digest(data):return hashlib.sha256(data).hexdigest()
def run(*args):return sp.check_output(args,text=True)
def files(p):return {f.relative_to(p):digest(f.read_bytes()) for f in p.rglob('*') if f.is_file()}
def check(p,expected):
 assert len(files(p))==3
 sp.run(['codesign','--verify','--strict','--deep',p],check=True)
 exe=p/'Contents/MacOS/NootedGreen'
 assert digest(exe.read_bytes())==expected
 assert 'x86_64' in run('file',exe)
 return sorted(run('nm','-uj',exe).splitlines())
back=find('56-*/回滚')
old=next(back.glob('*.kext'))
assert files(old)==files(find('44-*/候选/kernel-v9bf/candidate-build-v2/*.kext'))
refs=check(old,'7f16280687b5f16e2f93df5ae22146e556bc736212232c64280f718544fa4054')
rcs=find('56-*/候选/rcs/candidate-build/*.kext')
assert check(rcs,'760e0929135c9c386e55d92c85b65e27fefc92076581f5c9dc3065a92a26d83f')==refs
base=(back/'config.plist').read_bytes()
snap=(back/'rcs1.plist').read_bytes()
assert digest(base)=='93ea2309bf7b0ba96f2d4ffddcd55e9d83099bf3884bf9fc7858716caab3e67a'
assert digest(snap)=='f08f7dcb82be75736976001285b33f7129624cc8a4f6ea52e8ced98f2bdf491c'
assert snap.count(rcs.name.encode())==1
assert snap.replace(rcs.name.encode(),old.name.encode())==base
print('rollback bundle identical, config hashes verified, imports',len(refs))
validator=find('04-*/02-*/work/asus-sleep-audit-20261030/capture-channel-audit/reference/oc-1.0.7/Utilities/ocvalidate/ocvalidate')
def validate(data,compat=False):
 with tempfile.NamedTemporaryFile(suffix='.plist',dir='.') as f:
  f.write(data);f.flush()
  r=sp.run([validator,f.name],capture_output=True,text=True)
  print('ocvalidate',r.returncode,'diagnostic lines',len(r.stdout.splitlines()))
  if compat:
   assert r.returncode==0 and 'No issues found' in r.stdout
  else:
   assert r.returncode==1 and r.stdout.count('No schema for HideVerbose')==4 and 'Found 4 issues' in r.stdout
   print('four original HideVerbose diagnostics. temporary compatibility copy follows')
   d=plistlib.loads(data)
   drivers=d['UEFI']['Drivers']
   assert sum('HideVerbose' in x for x in drivers)==4
   for x in drivers:x.pop('HideVerbose',None)
   validate(plistlib.dumps(d,sort_keys=False),True)
  return r.returncode
validate(base);validate(snap)
for q in ['65-*/候选/bcs','66-*/候选/Control','66-*/候选/Rotate']:
 p=find(q+'/candidate-build/*.kext')
 meta=json.loads((p.parent/'result.json').read_text())
 assert check(p,meta['sha256'])==refs
 assert meta['module_uuid'] in run('dwarfdump','-u',p/'Contents/MacOS/NootedGreen')
 assert (p/'Contents/Info.plist').read_bytes()==(old/'Contents/Info.plist').read_bytes()
 cfg=snap.replace(rcs.name.encode(),p.name.encode())
 d=plistlib.loads(cfg)
 addons=d['Kernel']['Add']
 assert [i for i,x in enumerate(addons) if x['Enabled'] and x['ExecutablePath']=='Contents/MacOS/NootedGreen']==[30]
 assert addons[30]['BundlePath']==p.name and addons[0]['BundlePath']=='Lilu.kext' and addons[0]['Enabled']
 addons[30]['BundlePath']=old.name
 assert d==plistlib.loads(base)
 assert cfg.replace(p.name.encode(),old.name.encode())==base and cfg.replace(p.name.encode(),rcs.name.encode())==snap
 print(p.name,meta['module_uuid'],'config preview',digest(cfg))
 validate(cfg)
 flow(p/'Contents/MacOS/NootedGreen')
