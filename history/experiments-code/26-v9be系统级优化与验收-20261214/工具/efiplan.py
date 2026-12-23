"""Pinned single-entry EFI transaction. No deletion and no modification of old bundles."""
from pathlib import Path
import hashlib,plistlib,shutil,subprocess as sp,json,os,tempfile
o=Path(__file__).resolve().parents[1];e=o/'证据';diag=o.parent/'07-增量诊断'
snap=next(diag.glob('20261214-v9bd-WA*/deploy/backups/snapshots/*pre-v9bd/EFI/OC'))
A='NootedGreenK3502ZAV9bcFullFix.kext';B='NootedGreenK3502ZAV9be2Flow.kext';F='NootedGreenK3502ZAV9amShutdownFixV2.kext'
cfgsha='0a7b56a9cc07206fe627531de11d7fb062e45c2f5f12cfe6a1910c7b23484527'
hashes={A:'961618a9ad83eca9cfd0599b28a7f9d3ad303e89e2fb6ec676bbb1dd2595c232',B:'f7b28ba79b253bd7b9aaf827636ae42b7ce366d4ebccf8b14a4570dad203ff2e',F:'09ec3e77ff299141e2e83e3ee3d6590d2b6d26579191d9215b57b378066ac343'}
cs='6686de10a28a2fe11b36cbb86dcbacc827cfc4ea116b4dabf1845e5aee629e9b'
plist='58e1dcc90e34756f183f95e76a34d83574b0b5355fa560c2f23e87b43129e6f2'
src=o/'候选/kernel-v9be2/candidate-build'/B
def require(b,msg):
 if not b:raise RuntimeError(msg)
def digest(data):return hashlib.sha256(data).hexdigest()
def files(d):
 require(d.is_dir() and not d.is_symlink(),'unexpected path')
 out={}
 for x in sorted(d.rglob('*')):
  require(not x.is_symlink(),'link')
  if x.is_file():out[str(x.relative_to(d))]=digest(x.read_bytes())
 return out
def verify(k,n):
 m=files(k);require(m['Contents/MacOS/NootedGreen']==hashes[n],n)
 if n!=F:
  require(m['Contents/Info.plist']==plist and m['Contents/_CodeSignature/CodeResources']==cs,n+' metadata')
  sp.run(['/usr/bin/codesign','--verify','--deep','--strict',k.resolve()],check=True)
def active(raw,n):
 parsed=plistlib.loads(raw);els=parsed['Kernel']['Add']
 ng=[x for x in els if x['Enabled'] and x['BundlePath'].startswith('NootedGreen')]
 require(len(ng)==1 and ng[0]['BundlePath']==n and ng[0]['ExecutablePath']=='Contents/MacOS/NootedGreen' and ng[0]['PlistPath']=='Contents/Info.plist','bad selection')
 return parsed,ng[0]
def change(raw):
 require(digest(raw)==cfgsha and raw.count(A.encode())==1 and not B.encode() in raw,'config drift')
 a,r=active(raw,A)
 new=raw.replace(A.encode(),B.encode()).replace(b'ASUS K3502ZA v9bc full-fix',b'ASUS K3502ZA v9be2 flow')
 b,t=active(new,B)
 require(t['Comment']=='ASUS K3502ZA v9be2 flow','comment')
 r.update(BundlePath=B,Comment=t['Comment'])
 require(a==b,'unrelated change')
 return new
def copyfile(data,p):
 with p.open('xb') as h:h.write(data);h.flush();os.fsync(h.fileno())
 require(p.read_bytes()==data,'file roundtrip')
def switch(oc,from_bytes,to_bytes,fault=None):
 live=oc/'config.plist'
 require(live.read_bytes()==from_bytes,'precondition changed')
 stage=oc/('v9be2-'+os.urandom(6).hex()+'.tmp')
 back=oc/('v9be2-back-'+digest(from_bytes)[:10]+'.plist')
 if not back.exists():copyfile(from_bytes,back)
 require(back.read_bytes()==from_bytes,'recovery copy')
 copyfile(to_bytes,stage)
 sp.run(['/usr/bin/plutil','-lint',stage],capture_output=True,check=True)
 if fault=='before':raise RuntimeError('before')
 require(live.read_bytes()==from_bytes,'changed during stage')
 os.replace(stage,live)
 try:
  if fault=='after':raise RuntimeError('after')
  require(live.read_bytes()==to_bytes,'readback')
  n= B if digest(from_bytes)==cfgsha else A
  active(live.read_bytes(),n);verify(oc/'Kexts'/n,n)
  verify(oc/'Kexts'/A,A);verify(oc/'Kexts'/F,F)
 except BaseException:
  undo=oc/('v9be2-undo-'+os.urandom(6).hex()+'.tmp')
  copyfile(from_bytes,undo);os.replace(undo,live)
  require(live.read_bytes()==from_bytes,'recovery mismatch')
  raise
def apply(oc,fault=None):
 old=(oc/'config.plist').read_bytes();new=change(old);k=oc/'Kexts'
 for n in (A,F):verify(k/n,n)
 verify(src,B)
 if not (k/B).exists():
  staged=k/('v9be2-'+os.urandom(6).hex()+'.tmp')
  shutil.copytree(src,staged,copy_function=shutil.copyfile)
  require(files(staged)==files(src),'kext stage');os.rename(staged,k/B)
 verify(k/B,B)
 switch(oc,old,new,fault)
 return new
def restore(oc,old):
 new=change(old);verify(oc/'Kexts'/A,A)
 switch(oc,new,old)
def rehearsal():
 old=(snap/'config.plist').read_bytes()
 with tempfile.TemporaryDirectory(dir=e) as td:
  oc=Path(td)/'OC';k=oc/'Kexts';k.mkdir(parents=True)
  for n in (A,F):shutil.copytree(snap/'Kexts'/n,k/n)
  live=oc/'config.plist';copyfile(old,live)
  for f in ('before','after'):
   try:apply(oc,f)
   except RuntimeError as err:require(str(err)==f,str(err))
   else:raise RuntimeError('fault undetected')
   require(live.read_bytes()==old,'rollback '+f);print('rollback fault',f,'PASS')
  try:change(old+b' ')
  except RuntimeError as err:require(str(err)=='config drift','unexpected rejection')
  else:raise RuntimeError('drift accepted')
  print('drift refused')
  new=apply(oc)
  ocv=next(o.parent.glob('04-原始工程快照/02-ChatGPT*/work/asus-sleep-audit-20261030/capture-channel-audit/reference/oc-1.0.7/Utilities/ocvalidate/ocvalidate'))
  def schema():
   res=sp.run([ocv,live],stdout=sp.PIPE,stderr=sp.STDOUT,text=True)
   return [s for s in res.stdout.splitlines() if s.startswith('OCS:')]
  be=schema()
  restore(oc,old);bc=schema()
  require(bc==be and live.read_bytes()==old,'schema drift or restore')
  print('ocvalidate-1.0.7 baseline/candidate',bc,be)
  print('rehearsal PASS',digest(old),digest(new),digest(live.read_bytes()))
if __name__=='__main__':rehearsal()
