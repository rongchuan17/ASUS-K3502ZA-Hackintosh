from pathlib import Path
import hashlib
src=next(Path('..').glob('72-*/switch.py')).read_text()
assert hashlib.sha256(src.encode()).hexdigest()=='c62317418cfa424180fe6c7b885cb25e5c630b7c9f8caaabea55d077fbeb8f98'
s=src[:src.index('B=Path(')]+src[src.index('xn='):src.index('mo=')]+src[src.index('mn='):src.index('def pre():')]
s=s.replace("W/'回退/rcs1.plist'","find('72-*/回退/rcs1.plist')").replace("W/'回退/config.plist'","find('72-*/回退/config.plist')")
s+=src[src.index('def write('):src.index('def stage(')]+src[src.index("disk='disk0s10'"):src.index('def install(')].replace("prefix='bcs5.'","prefix='ctx1.'")
s+=src[src.index('def cfg('):src.index('def run(')].replace('config.bcs5.stage','config.ctx1.stage')
s+="""
target=find('79-*/候选/ctx/candidate-build/*.kext')
expect=dict(manifest)
expect['Contents/MacOS/NootedGreen']='d1002386d66731372f367b8127667d7ffadbaea62615f8802ab1c06623db8221'
back='config.before-ctx1-20261216.plist'
want=read(W/'ctx1.plist','a31066ab5ec40bc13a21a6f9ff2d8e2493ecc45a8e2fef038b6175ff24e55381')
need((W/'回退/config.plist').read_bytes()==new and new.count(K.name.encode())==1 and new.replace(K.name.encode(),target.name.encode())==want,'configuration mismatch')
d=plistlib.loads(new)
entry=d['Kernel']['Add'][30]
need(entry['BundlePath']==K.name and entry['Enabled'] and entry['ExecutablePath']=='Contents/MacOS/NootedGreen','entry')
entry['BundlePath']=target.name
need(plistlib.loads(want)==d,'other configuration differences')
def local():
 libs(L,M,xn,mn)
 for k,files in [(K,manifest),(target,expect)]:
  need(tree(k)==files,'kext changed');verify(k)
 log('local kexts and system libraries verified',target.name,sha(want))
def validate(oc,config):
 check(oc,config,True)
 need((oc/back).read_bytes()==new,'backup invalid')
 live=oc/'Kexts'/target.name
 need(tree(live)==expect,'CTX1 changed');verify(live)
 log('verified backup',back,sha(new),'and CTX1',expect['Contents/MacOS/NootedGreen'])
def stage(oc):
 check(oc,new,True)
 need(shutil.disk_usage(oc).free>10000000,'space')
 if not (oc/back).exists():write(oc/back,new)
 need((oc/back).read_bytes()==new,'backup')
 dest=oc/'Kexts'/target.name
 if not dest.exists():
  tmp=oc/'Kexts'/'ctx1.staging'
  shutil.copytree(target,tmp,copy_function=shutil.copyfile)
  need(tree(tmp)==expect,'staging');verify(tmp);tmp.rename(dest)
 validate(oc,new)
def apply(oc):
 stage(oc)
 try:
  cfg(oc,new,want);os.sync();validate(oc,want)
 except BaseException:
  if (oc/'config.plist').read_bytes()==want:
   cfg(oc,want,new);os.sync();validate(oc,new)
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
 log('CTX1 verified. BCS5 backup retained. Manual restart pending.')
if __name__=='__main__':
 if sys.argv[1:]==['install']:run()
 else:local()
"""
Path('switch.py').write_text(s)
s=next(Path('..').glob('79-*/guard.py')).read_text().replace("builds={","builds={'bcs5-ctx1':'79-*/候选/ctx',").replace("('rcs-q-',","('ctx1-','rcs-q-',")
s=s.replace(" issues=['missing",''' if variant=='bcs5-ctx1':
  for phase in ('init','slot'):
   prefix='ctx1-'+phase+'-'
   required.extend(prefix+k for k in ('calls','elapsed-ns','flush-ns','repairs','invalid'))
 issues=['missing''')
Path('guard.py').write_text(s)
