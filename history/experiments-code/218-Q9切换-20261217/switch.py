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
xn='21df62624a68659de8cbf8b2c2f052c63d7c5aabbb443cb1d16053c932c05e0e'
mn='302ef075308cc63baf90ccba32956bf587fef29905b35f7a39decdd99e97560c'
K=find('65-*/候选/bcs/candidate-build/*.kext')
baseline=find('56-*/回滚/*.kext')
rcs=find('56-*/候选/rcs/candidate-build/*.kext')
manifest={'Contents/Info.plist':'58e1dcc90e34756f183f95e76a34d83574b0b5355fa560c2f23e87b43129e6f2','Contents/_CodeSignature/CodeResources':'6686de10a28a2fe11b36cbb86dcbacc827cfc4ea116b4dabf1845e5aee629e9b','Contents/MacOS/NootedGreen':'3ae6705f18c3057be8622f447f3b43dd712c4a4ec18976f95e49c98bd317a79d'}
old=read(find('72-*/回退/rcs1.plist'),'f08f7dcb82be75736976001285b33f7129624cc8a4f6ea52e8ced98f2bdf491c')
base=read(find('72-*/回退/config.plist'),'93ea2309bf7b0ba96f2d4ffddcd55e9d83099bf3884bf9fc7858716caab3e67a')
new=old.replace(rcs.name.encode(),K.name.encode())
need(sha(new)=='2f0c516b316ed2b5ca7220864d416b9b927a9c65bf0bde7d69aa537bd4bcd057','config')
def libs(x,y,xh,mh):
 need(digest(x)==xh,'bundle '+str(x));read(y,mh)
 verify(x);verify(y)
def write(p,b):
 with p.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
 need(p.read_bytes()==b,'write '+str(p))
disk='disk0s10'
def info():
 d=plistlib.loads(sp.check_output(['/usr/sbin/diskutil','info','-plist',disk]))
 need(d['DiskUUID'].upper()=='9C84351A-3C37-40DE-897C-8AA97861A58B' and d['Content']=='EFI' and d['Internal'] and d['DeviceIdentifier']==disk,'incorrect disk')
 return d
def mount(ro):
 need(not info().get('MountPoint'),'already mounted')
 p=Path(tempfile.mkdtemp(prefix='q9.',dir='/private/tmp'))
 sp.run(['/usr/sbin/diskutil','mount']+(['readOnly'] if ro else [])+['-mountPoint',p,disk],check=True)
 need(info()['MountPoint']==str(p) and p.is_mount(),'unexpected mount')
 return p/'EFI/OC'
def umount(oc):
 import time
 for attempt in range(10):
  try:
   sp.run(['/usr/sbin/diskutil','unmount',disk],check=True)
   break
  except sp.CalledProcessError:
   if attempt==9:raise
   time.sleep(3)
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
def cfg(oc,was,want):
 temp=oc/'config.q9.stage'
 write(temp,want)
 need((oc/'config.plist').read_bytes()==was,'config changed')
 os.replace(temp,oc/'config.plist')

target=find('79-*/候选/ctx/candidate-build/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='d1002386d66731372f367b8127667d7ffadbaea62615f8802ab1c06623db8221'
back='config.before-ctx1-20261216.plist'
want=read(find('108-*')/'回退/ctx1.plist','a31066ab5ec40bc13a21a6f9ff2d8e2493ecc45a8e2fef038b6175ff24e55381')
need(new.count(K.name.encode())==1 and new.replace(K.name.encode(),target.name.encode())==want,'configuration mismatch')
d=plistlib.loads(new)
entry=d['Kernel']['Add'][30]
need(entry['BundlePath']==K.name and entry['Enabled'] and entry['ExecutablePath']=='Contents/MacOS/NootedGreen','entry')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'other configuration differences')

prev,previousManifest,was,oldback=target,expect,want,back
target=find('82-*/候选/ctx2/candidate-build/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='e60eaaf0b31f41f1052faaef126845444c519df71119724a2b520fb413824016'
back='config.before-ctx2-20261216.plist'
want=read(find('108-*')/'回退/ctx2.plist','c65758eb5bc92dbe3b0accfdd5d248b0ecd4c298bbf69de9b993f56915fc4aa8')
need(was.count(prev.name.encode())==1 and was.replace(prev.name.encode(),target.name.encode())==want,'config mismatch')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'config diff')
def current(oc,config):
 check(oc,config,True)
 need((oc/oldback).read_bytes()==new,'BCS5 rollback')
 live=oc/'Kexts'/prev.name
 need(tree(live)==previousManifest,'CTX1 rollback');verify(live)

ctx2,ctx2Manifest,ctx1config,ctx1back,was=target,expect,was,back,want
target=find('87-*/候选/q1/candidate-build/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='f6dfef370b61086e489357176e06a30780d783607091e0438cc5e25f0771bd81'
back='config.before-q1-20261216.plist'
want=read(find('108-*')/'回退/q1.plist','ed994b4fd9c8d1efd4193d096d69656e1a2baa81f4e4be898c2be986a418092e')
need(was.count(ctx2.name.encode())==1 and was.replace(ctx2.name.encode(),target.name.encode())==want,'Q1 config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'Q1 diff')
def checkCtx2(oc,config):
 current(oc,config)
 need((oc/ctx1back).read_bytes()==ctx1config,'CTX1 backup')
 live=oc/'Kexts'/ctx2.name
 need(tree(live)==ctx2Manifest,'CTX2 rollback');verify(live)

q1,q1Manifest,ctx2config,ctx2back,was=target,expect,was,back,want
target=find('93-*/候选/slot1/candidate-build/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='96d4e75b41fc8d05ecf22d6478b10a2a25c2556d2f6a7a632d0847eaaa23c733'
back='config.before-slot1-20261216.plist'
want=read(find('108-*')/'回退/slot1.plist','8eb6c795f83844b672ed47a5097c9286a430d6b3f907f135aae59a6122f10c15')
need(was.count(q1.name.encode())==1 and was.replace(q1.name.encode(),target.name.encode())==want,'slot config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'slot diff')
def checkQ1(oc,config):
 checkCtx2(oc,config)
 need((oc/ctx2back).read_bytes()==ctx2config,'CTX2 backup')
 live=oc/'Kexts'/q1.name
 need(tree(live)==q1Manifest,'Q1 rollback');verify(live)

slot1,slot1Manifest,q1config,q1back,was=target,expect,was,back,want
target=find('96-*/候选/slot2/candidate-build/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='37abac7bea98b8061602e4d4448e08d2f33dc203ff4061cbf60360e9df1265b2'
back='config.before-slot2-20261216.plist'
want=read(find('108-*')/'回退/slot2.plist','cd470be6f684ee9d469d3490d602c0e0a4d2cfff147fdc35372e6f452be4c529')
need(was.count(slot1.name.encode())==1 and was.replace(slot1.name.encode(),target.name.encode())==want,'slot2 config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'slot2 diff')
def checkSlot1(oc,config):
 checkQ1(oc,config)
 need((oc/q1back).read_bytes()==q1config,'Q1 backup')
 live=oc/'Kexts'/slot1.name
 need(tree(live)==slot1Manifest,'SLOT1 rollback');verify(live)

slot2,slot2Manifest,slot1config,slot1back,was=target,expect,was,back,want
target=find('99-*/候选/slot3/candidate-build/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='1f09b97260edf34eddf7688b419fe5295fb469585d29df2129b69299b6b84841'
back='config.before-slot3-20261216.plist'
want=read(find('108-*')/'回退/slot3.plist','dbad3190d14c97061769619d0c25731284ded007cad25df55ebe23b837f8f591')
need(was.count(slot2.name.encode())==1 and was.replace(slot2.name.encode(),target.name.encode())==want,'slot3 config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'slot3 diff')
def checkSlot2(oc,config):
 checkSlot1(oc,config)
 need((oc/slot1back).read_bytes()==slot1config,'SLOT1 backup')
 live=oc/'Kexts'/slot2.name
 need(tree(live)==slot2Manifest,'SLOT2 rollback');verify(live)

slot3,slot3Manifest,slot2config,slot2back,was=target,expect,was,back,want
target=find('102-*/候选/q2/candidate-build/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='3ec2af0f89b7a7b1c8962b344f119670bff6ff75bc36e68750fa0beeb6bd9e0d'
back='config.before-q2-20261216.plist'
want=read(find('108-*')/'回退/config.plist','cb3da6d550a57e0fc150807b466b873e56ee558740a093304382b5e39c7892b9')
need(was.count(slot3.name.encode())==1 and was.replace(slot3.name.encode(),target.name.encode())==want,'q2 config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'q2 diff')
def checkSlot3(oc,config):
 checkSlot2(oc,config)
 need((oc/slot2back).read_bytes()==slot2config,'SLOT2 backup')
 live=oc/'Kexts'/slot3.name
 need(tree(live)==slot3Manifest,'SLOT3 rollback');verify(live)

q2,q2Manifest,slot3config,slot3back,was=target,expect,was,back,want
target=find('107-*/候选/q3/candidate-build/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='052a64b78249b64e98effba0edf61dfce59e75ac8b30172a1a8baa52edbcb6ff'
back='config.before-q3-20261216.plist'
want=read(find('124-*')/'回退/config.plist','f4393e5de925e7720812f95fd52fc49bb5ceb09b7b71f0e035e9aac585ea1f85')
need(was.count(q2.name.encode())==1 and was.replace(q2.name.encode(),target.name.encode())==want,'q3 config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'q3 diff')
def checkQ2(oc,config):
 checkSlot3(oc,config)
 need((oc/slot3back).read_bytes()==slot3config,'SLOT3 backup')
 live=oc/'Kexts'/q2.name
 need(tree(live)==q2Manifest,'Q2 rollback');verify(live)

q3,q3Manifest,q2config,q2back,was=target,expect,was,back,want
target=find('123-*/候选/q4/candidate-build/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='0abb7e37f721816097f9073d124fcf2912dd70d5044b590f545a2737f0f3dd79'
back='config.before-q4-20261216.plist'
want=read(find('130-*')/'回退/config.plist','cbf5bb7754b08a6c2334e11ea26e8ff8b0ff3520161e90db4dd12b658ff64ea9')
need(was.count(q3.name.encode())==1 and was.replace(q3.name.encode(),target.name.encode())==want,'q4 config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'q4 diff')
def checkQ3(oc,config):
 checkQ2(oc,config)
 need((oc/q2back).read_bytes()==q2config,'Q2 backup')
 live=oc/'Kexts'/q3.name
 need(tree(live)==q3Manifest,'Q3 rollback');verify(live)

q4,q4Manifest,q3config,q3back,was=target,expect,was,back,want
target=find('129-*/候选/q5/candidate-build/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='e01d1eed1721f2bfbec6994a4aacf2de1cc810f05660cbbba8923570fd8e45e0'
back='config.before-q5-20261216.plist'
want=read(find('135-*')/'回退/config.plist','f4fa848509fe55005ed6adedbcdf564919452d104f885658b601253724a4c5ee')
need(was.count(q4.name.encode())==1 and was.replace(q4.name.encode(),target.name.encode())==want,'q5 config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'q5 diff')
def checkQ4(oc,config):
 checkQ3(oc,config)
 need((oc/q3back).read_bytes()==q3config,'Q3 backup')
 live=oc/'Kexts'/q4.name
 need(tree(live)==q4Manifest,'Q4 rollback');verify(live)

q5,q5Manifest,q4config,q4back,was=target,expect,was,back,want
target=find('134-*/候选/gt1/candidate-build/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='5fc2e9b2ad44b97d9df3b4cc5da40f4e657ff055894fc5bd5cdd21e47005c41b'
back='config.before-gt1-20261216.plist'
want=read(find('143-*')/'回退/config.plist','23e4fc2e68f75a757556fde98378b552808ad2f4b41d93894bdd69ad7ce20a85')
need(was.count(q5.name.encode())==1 and was.replace(q5.name.encode(),target.name.encode())==want,'gt1 config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'gt1 diff')
def checkQ5(oc,config):
 checkQ4(oc,config)
 need((oc/q4back).read_bytes()==q4config,'Q4 backup')
 live=oc/'Kexts'/q5.name
 need(tree(live)==q5Manifest,'Q5 rollback');verify(live)

gt1,gt1Manifest,q5config,q5back,was=target,expect,was,back,want
target=find('142-*/候选/q6/candidate-build/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='87ee6c297e598ea0099bd2e9c7d614dc4907648affe815fc63ff688e101e0623'
back='config.before-q6-20261216.plist'
want=read(find('153-*')/'回退/config.plist','8d3a63f003471d627ed521b9fa5719613953e5ae7b92451a80936a5d95331286')
need(was.count(gt1.name.encode())==1 and was.replace(gt1.name.encode(),target.name.encode())==want,'q6 config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'q6 diff')
def checkGT1(oc,config):
 checkQ5(oc,config)
 need((oc/q5back).read_bytes()==q5config,'Q5 backup')
 live=oc/'Kexts'/gt1.name
 need(tree(live)==gt1Manifest,'GT1 rollback');verify(live)

q6,q6Manifest,gt1config,gt1back,was=target,expect,was,back,want
target=find('152-*/候选/q7/candidate-build/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='7633dbada7a1b532c645332ed7a8ef7c3b20dc1332720907f9640e5d1594e189'
back='config.before-q7-20261216.plist'
want=read(find('161-*')/'回退/config.plist','6a55ada583e3cd7eaece7473e4519a43c4151afb405b7733cbd535293b143122')
need(was.count(q6.name.encode())==1 and was.replace(q6.name.encode(),target.name.encode())==want,'q7 config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'q7 diff')
def checkQ6(oc,config):
 checkGT1(oc,config)
 need((oc/gt1back).read_bytes()==gt1config,'GT1 backup')
 live=oc/'Kexts'/q6.name
 need(tree(live)==q6Manifest,'Q6 rollback');verify(live)

q7,q7Manifest,q6config,q6back,was=target,expect,was,back,want
target=find('160-*/候选/w1/checked/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='e59c9a29bcd5cbe2965204690b113e901d27dc9bee6595e624dff47f6e51d8c9'
back='config.before-w1-20261216.plist'
want=read(find('182-*')/'回退/config.plist','bb8f1cb0be65bceb2a2e4beb0d7ee445041844bbf868e076e124e194b76f8ab8')
need(was.count(q7.name.encode())==1 and was.replace(q7.name.encode(),target.name.encode())==want,'w1 config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'w1 diff')
def checkQ7(oc,config):
 checkQ6(oc,config)
 need((oc/q6back).read_bytes()==q6config,'Q6 backup')
 live=oc/'Kexts'/q7.name
 need(tree(live)==q7Manifest,'Q7 rollback');verify(live)

w1,w1Manifest,q7config,q7back,was=target,expect,was,back,want
target=find('181-*/候选/q8/checked/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='47cf8aeb8b51a6c29d7d34640ef8b8b2253fd723ade150bbc412d67685c7b878'
back='config.before-q8-20261216.plist'
want=read(find('200-*')/'回退/config.plist','ab9617e61f393fe8354120339ef16db8df58bebe811aa2ab79584b2118a2bc27')
need(was.count(w1.name.encode())==1 and was.replace(w1.name.encode(),target.name.encode())==want,'q8 config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'q8 diff')
def checkW1(oc,config):
 checkQ7(oc,config)
 need((oc/q7back).read_bytes()==q7config,'Q7 backup')
 live=oc/'Kexts'/w1.name
 need(tree(live)==w1Manifest,'W1 rollback');verify(live)

q8,q8Manifest,w1config,w1back,was=target,expect,was,back,want
target=find('199-*/候选/w2/checked/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='90c223aa21e7783fc33eeecdc0d427df90233b997737fe527fd9a016c3dfad6f'
back='config.before-w2-20261216.plist'
want=read(W/'回退/config.plist','d690f7ab0f2503cc778e5ec74a964d217fc728861bce76e302d89c0327661fc3')
need(was.count(q8.name.encode())==1 and was.replace(q8.name.encode(),target.name.encode())==want,'w2 config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'w2 diff')
def checkQ8(oc,config):
 checkW1(oc,config)
 need((oc/w1back).read_bytes()==w1config,'W1 backup')
 live=oc/'Kexts'/q8.name
 need(tree(live)==q8Manifest,'Q8 rollback');verify(live)

w2,w2Manifest,q8config,q8back,was=target,expect,was,back,want
target=find('217-*/候选/q9/checked/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='f244565900869d400af937ab34ab19c994328c68c9f9af5720a7076972b851ef'
back='config.before-q9-20261217.plist'
want=read(W/'q9.plist','1aa17edf297f33d59275c6ee7c3b8a55e135f48e21f3c3242f543d4f17ef5a59')
need(was.count(w2.name.encode())==1 and was.replace(w2.name.encode(),target.name.encode())==want,'q9 config')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d and entry['Enabled'],'q9 diff')
def checkW2(oc,config):
 checkQ8(oc,config)
 need((oc/q8back).read_bytes()==q8config,'Q8 backup')
 live=oc/'Kexts'/w2.name
 need(tree(live)==w2Manifest,'W2 rollback');verify(live)
def local():
 libs(L,M,xn,mn)
 read(G/'V9AV1/libv9hdr10sync.dylib','3697ec4761196fa1e4b7942763bf1878b4c34036e52352bea353490c11b92c83')
 need(tree(W/'回退'/w2.name)==w2Manifest,'local rollback')
 for k,files in [(K,manifest),(prev,previousManifest),(ctx2,ctx2Manifest),(q1,q1Manifest),(slot1,slot1Manifest),(slot2,slot2Manifest),(slot3,slot3Manifest),(q2,q2Manifest),(q3,q3Manifest),(q4,q4Manifest),(q5,q5Manifest),(gt1,gt1Manifest),(q6,q6Manifest),(q7,q7Manifest),(w1,w1Manifest),(q8,q8Manifest),(w2,w2Manifest),(target,expect)]:
  need(tree(k)==files,'kext changed');verify(k)
 log('local kexts and system libraries verified',target.name,sha(want))
def validate(oc,config):
 checkW2(oc,config)
 need((oc/back).read_bytes()==was,'backup invalid')
 live=oc/'Kexts'/target.name
 need(tree(live)==expect,'Q9 changed');verify(live)
 log('verified backup',back,sha(was),'and Q9',expect['Contents/MacOS/NootedGreen'])
def stage(oc):
 checkW2(oc,was)
 need(shutil.disk_usage(oc).free>10000000,'space')
 if not (oc/back).exists():write(oc/back,was)
 need((oc/back).read_bytes()==was,'backup')
 dest=oc/'Kexts'/target.name
 if not dest.exists():
  tmp=oc/'Kexts'/'q9.staging'
  shutil.copytree(target,tmp,copy_function=shutil.copyfile)
  need(tree(tmp)==expect,'staging');verify(tmp);tmp.rename(dest)
 validate(oc,was)
def apply(oc):
 stage(oc)
 try:
  cfg(oc,was,want);os.sync();validate(oc,want)
 except BaseException:
  if (oc/'config.plist').read_bytes()==want:
   cfg(oc,want,was);os.sync();validate(oc,was)
  raise
def run():
 local()
 need(os.getuid()==0,'admin')
 oc=mount(False)
 try:apply(oc)
 finally:umount(oc)
 oc=mount(True)
 try:
  validate(oc,want)
  log('read only remount verified',oc)
 finally:umount(oc)
 need(not info().get('MountPoint'),'still mounted')
 local()
 log('Q9 verified. W2 backup retained. Manual restart pending.')
if __name__=='__main__':
 if sys.argv[1:]==['install']:run()
 else:local()
