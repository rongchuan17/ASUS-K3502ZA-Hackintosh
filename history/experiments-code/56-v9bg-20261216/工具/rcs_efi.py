from pathlib import Path
import os,sys,subprocess as sp,hashlib,plistlib,shutil,tempfile
w=Path(__file__).resolve().parents[1]
uuid='9C84351A-3C37-40DE-897C-8AA97861A58B'
old='NootedGreenK3502ZAV9bf2.kext'
new='NootedGreenK3502ZAV9bf2Rcs1.kext'
oldcfg=(w/'回滚/config.plist').read_bytes()
newcfg=(w/'回滚/rcs1.plist').read_bytes()
before=w/'回滚'/old
after=w/'候选/rcs/candidate-build'/new
def sha(b):return hashlib.sha256(b).hexdigest()
def need(cond,msg):
 if not cond:raise RuntimeError(msg)
def manifest(p):
 return {str(f.relative_to(p)):sha(f.read_bytes()) for f in p.rglob('*') if f.is_file()}
def tree(p,k):
 need(not p.is_symlink() and p.is_dir(),str(p))
 m=manifest(p)
 need(len(m)==3 and m==manifest(k),'bundle mismatch '+str(p))
 sp.run(['/usr/bin/codesign','--verify','--strict','--deep',p],check=True)
 return m['Contents/MacOS/NootedGreen']
def on_disk():
 info=plistlib.loads(sp.check_output(['/usr/sbin/diskutil','info','-plist',uuid]))
 need(info['DiskUUID'].upper()==uuid and info['DeviceIdentifier']=='disk0s10' and info['Internal'] and info['Content']=='EFI','incorrect EFI')
 p=Path(info['MountPoint'])
 need(p.is_mount() and p.resolve()==p and p!=Path('/'),'not separate mount')
 return p/'EFI/OC'
def write(p,b):
 with p.open('xb') as f:
  f.write(b);f.flush();os.fsync(f.fileno())
 need(p.read_bytes()==b,'write mismatch')
def switch(oc,was,want):
 config=oc/'config.plist'
 tmp=oc/'config.rcs1.stage'
 write(tmp,want)
 need(config.read_bytes()==was,'config drift')
 os.replace(tmp,config)
 os.sync()
 need(config.read_bytes()==want,'config readback')
def verify(oc,active):
 cfg=(oc/'config.plist').read_bytes()
 need(cfg==(newcfg if active else oldcfg),'unexpected config')
 need((oc/'config.before-rcs1-20261216.plist').read_bytes()==oldcfg,'backup')
 need(tree(oc/'Kexts'/old,before)==oldhash,'old kext')
 if active:need(tree(oc/'Kexts'/new,after)==newhash,'new kext')
 print('verified',sha(cfg),plistlib.loads(cfg)['Kernel']['Add'][30]['BundlePath'],flush=True)
def deploy(oc):
 need((oc/'config.plist').read_bytes()==oldcfg,'not original config')
 need(tree(oc/'Kexts'/old,before)==oldhash,'baseline drift')
 need(shutil.disk_usage(oc).free>10000000,'space')
 dest=oc/'Kexts'/new
 backup=oc/'config.before-rcs1-20261216.plist'
 if not backup.exists():write(backup,oldcfg)
 need(backup.read_bytes()==oldcfg,'preserve other backup')
 if not dest.exists():
  stage=oc/'Kexts'/'rcs1.staging'
  shutil.copytree(after,stage,copy_function=shutil.copyfile)
  need(tree(stage,after)==newhash,'staging')
  stage.rename(dest)
 need(tree(dest,after)==newhash,'staged verification')
 os.sync()
 try:
  switch(oc,oldcfg,newcfg)
  verify(oc,True)
 except Exception:
  if (oc/'config.plist').read_bytes()==newcfg:
   switch(oc,newcfg,oldcfg)
   verify(oc,False)
  raise
def rollback(oc):
 need(tree(oc/'Kexts'/old,before)==oldhash,'baseline mismatch')
 need((oc/'config.before-rcs1-20261216.plist').read_bytes()==oldcfg,'unexpected rollback data')
 switch(oc,newcfg,oldcfg)
 verify(oc,False)
need(sha(oldcfg)=='93ea2309bf7b0ba96f2d4ffddcd55e9d83099bf3884bf9fc7858716caab3e67a','old hash')
need(sha(newcfg)=='f08f7dcb82be75736976001285b33f7129624cc8a4f6ea52e8ced98f2bdf491c' and oldcfg.replace(old.encode(),new.encode())==newcfg,'new hash')
oldhash=tree(before,before);newhash=tree(after,after)
need(oldhash=='7f16280687b5f16e2f93df5ae22146e556bc736212232c64280f718544fa4054','old module')
need(newhash=='760e0929135c9c386e55d92c85b65e27fefc92076581f5c9dc3065a92a26d83f','new module')
mode=sys.argv[1]
if mode=='simulate':
 with tempfile.TemporaryDirectory() as t:
  oc=Path(t)
  shutil.copytree(before,oc/'Kexts'/old)
  write(oc/'config.plist',oldcfg)
  deploy(oc);rollback(oc);deploy(oc)
elif mode=='deploy':
 need((w/'证据/fair.log').read_text().count('ALL v9bf3 offline tests PASSED')==2 and (w/'证据/full.log').read_text().count('PASS 24 cycles')==2 and (w/'证据/index.log').read_text().count('drained')==2,'tests not complete')
 deploy(on_disk())
elif mode=='rollback':rollback(on_disk())
elif mode=='verify':verify(on_disk(),True)
else:raise ValueError(mode)
