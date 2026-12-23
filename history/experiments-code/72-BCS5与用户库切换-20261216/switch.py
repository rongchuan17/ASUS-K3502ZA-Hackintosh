from pathlib import Path
import os,sys,ctypes,subprocess as sp,hashlib,json,plistlib,tempfile,shutil
W=Path(__file__).resolve().parent
def find(pattern):
 p,=W.parent.glob(pattern)
 return p
def need(x,msg):
 if not x:raise RuntimeError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p,h):
 b=p.read_bytes();need(sha(b)==h,str(p));return b
def tree(p):
 need(p.is_dir() and not p.is_symlink(),str(p))
 r={}
 for f in p.rglob('*'):
  need(not f.is_symlink(),str(f))
  if f.is_file():r[str(f.relative_to(p))]=sha(f.read_bytes())
 return r
def digest(p):return sha(json.dumps(tree(p),sort_keys=True).encode())
def verify(p):sp.run(['/usr/bin/codesign','--verify','--strict','--deep',p],check=True)
def log(*args):print(*args,flush=True)
G=Path('/Library/GPUBundles')
L=G/'AppleIntelTGLGraphicsMTLDriver.bundle'
M=G/'V9AV1/libv9mtlinitfix.dylib'
B=Path('/Library/Application Support/K3502ZA-BCS5-20261216')
X=B/L.name
Y=B/M.name
xo='aa9690d3c3142b8327adb2c8d4e0d4d50f83e2e7082625b787dbf79e9d5c83dd'
xn='21df62624a68659de8cbf8b2c2f052c63d7c5aabbb443cb1d16053c932c05e0e'
mo='7ad324a68052e4b9a95c3e530dbdd8e456c26073e1550136f79859a5b5ac7557'
mn='302ef075308cc63baf90ccba32956bf587fef29905b35f7a39decdd99e97560c'
K=find('65-*/候选/bcs/candidate-build/*.kext')
baseline=find('56-*/回滚/*.kext')
rcs=find('56-*/候选/rcs/candidate-build/*.kext')
manifest={'Contents/Info.plist':'58e1dcc90e34756f183f95e76a34d83574b0b5355fa560c2f23e87b43129e6f2','Contents/_CodeSignature/CodeResources':'6686de10a28a2fe11b36cbb86dcbacc827cfc4ea116b4dabf1845e5aee629e9b','Contents/MacOS/NootedGreen':'3ae6705f18c3057be8622f447f3b43dd712c4a4ec18976f95e49c98bd317a79d'}
old=read(W/'回退/rcs1.plist','f08f7dcb82be75736976001285b33f7129624cc8a4f6ea52e8ced98f2bdf491c')
base=read(W/'回退/config.plist','93ea2309bf7b0ba96f2d4ffddcd55e9d83099bf3884bf9fc7858716caab3e67a')
new=old.replace(rcs.name.encode(),K.name.encode())
need(sha(new)=='2f0c516b316ed2b5ca7220864d416b9b927a9c65bf0bde7d69aa537bd4bcd057','config')
def libs(x,y,xh,mh):
 need(digest(x)==xh,'bundle '+str(x));read(y,mh)
 verify(x);verify(y)
def pre():
 libs(L,M,xo,mo)
 libs(W/'stage'/L.name,find('67-*/候选/libv9mtlinitfix.dylib'),xn,mn)
 need(tree(K)==manifest,'kext');verify(K)
 need(not B.exists() and not B.is_symlink(),'existing backup')
 for p in (L,M,B.parent):need(p.resolve()==p and p.stat().st_uid==0,str(p))
 log('local preflight OK')
def write(p,b):
 with p.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 need(p.read_bytes()==b,'write '+str(p))
def stage():
 B.mkdir(mode=0o700)
 sp.run(['/usr/bin/ditto',L,X],check=True)
 src=W/'stage'/L.name
 for k in ['Contents/MacOS/libxedrv.dylib','Contents/MacOS/AppleIntelTGLGraphicsMTLDriver','Contents/_CodeSignature/CodeResources']:
  (X/k).write_bytes((src/k).read_bytes())
 write(Y,read(find('67-*/候选/libv9mtlinitfix.dylib'),mn))
 Y.chmod(0o755);os.chown(Y,0,0)
 libs(X,Y,xn,mn)
 need(X.stat().st_dev==L.stat().st_dev and Y.stat().st_dev==M.stat().st_dev,'different filesystem')
 log('system stages validated')
def swap(a,b):
 fn=ctypes.CDLL(None,use_errno=True).renamex_np
 if fn(os.fsencode(a),os.fsencode(b),2):raise OSError(ctypes.get_errno(),str(a))
 log('exchanged',a)
disk='disk0s10'
def info():
 d=plistlib.loads(sp.check_output(['/usr/sbin/diskutil','info','-plist',disk]))
 need(d['DiskUUID'].upper()=='9C84351A-3C37-40DE-897C-8AA97861A58B' and d['Content']=='EFI' and d['Internal'] and d['DeviceIdentifier']==disk,'incorrect disk')
 return d
def mount(ro):
 need(not info().get('MountPoint'),'already mounted')
 p=Path(tempfile.mkdtemp(prefix='bcs5.',dir='/private/tmp'))
 sp.run(['/usr/sbin/diskutil','mount']+(['readOnly'] if ro else [])+['-mountPoint',p,disk],check=True)
 need(info()['MountPoint']==str(p) and p.is_mount(),'unexpected mount')
 return p/'EFI/OC'
def umount(oc):
 sp.run(['/usr/sbin/diskutil','unmount',disk],check=True)
 if oc.parents[1].is_dir():oc.parents[1].rmdir()
def check(oc,want,staged):
 need((oc/'config.plist').read_bytes()==want,'config drift')
 need((oc/'config.before-rcs1-20261216.plist').read_bytes()==base,'baseline backup')
 for k in [baseline,rcs]:
  live=oc/'Kexts'/k.name
  need(tree(live)==tree(k),'rollback '+k.name);verify(live)
 if staged:
  need((oc/'config.before-bcs5-20261216.plist').read_bytes()==old,'backup')
  dest=oc/'Kexts'/K.name
  need(tree(dest)==manifest,'BCS5');verify(dest)
 log('config verified',sha(want),'staged',staged)
def install(oc):
 check(oc,old,False)
 need(shutil.disk_usage(oc).free>10000000,'space')
 dest=oc/'Kexts'/K.name
 if not dest.exists():
  tmp=oc/'Kexts'/'BCS5.staging'
  shutil.copytree(K,tmp,copy_function=shutil.copyfile)
  need(tree(tmp)==manifest,'staging');verify(tmp);tmp.rename(dest)
 backup=oc/'config.before-bcs5-20261216.plist'
 if not backup.exists():write(backup,old)
 check(oc,old,True)
def cfg(oc,was,want):
 temp=oc/'config.bcs5.stage'
 write(temp,want)
 need((oc/'config.plist').read_bytes()==was,'config changed')
 os.replace(temp,oc/'config.plist')
def run():
 pre()
 need(os.getuid()==0,'admin')
 oc=mount(False)
 swaps=[]
 try:
  install(oc);stage()
  libs(L,M,xo,mo)
  for a,b in [(L,X),(M,Y)]:
   swap(a,b);swaps.append((a,b))
  libs(L,M,xn,mn);libs(X,Y,xo,mo)
  cfg(oc,old,new);os.sync();check(oc,new,True)
 except BaseException:
  try:
   if swaps and (oc/'config.plist').read_bytes()==new:cfg(oc,new,old)
  finally:
   for a,b in reversed(swaps):swap(a,b)
   os.sync()
  raise
 finally:umount(oc)
 oc=mount(True)
 try:check(oc,new,True);libs(L,M,xn,mn);libs(X,Y,xo,mo)
 finally:umount(oc)
 log('VERIFIED: BCS5 + v4.34 + Xe v25. Reboot pending.')
if __name__=='__main__':
 if sys.argv[1:]==['install']:run()
 else:pre()
