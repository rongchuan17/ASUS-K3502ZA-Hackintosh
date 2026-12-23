"""Allow only disk0s10 at the pinned internal UUID, with the exact v9bc config.
Administrator prompt for mount only. All EFI file operations run as the user.
"""
from efiplan import *
import sys,datetime,shlex
uuid='9C84351A-3C37-40DE-897C-8AA97861A58B'
before='2319BD58-50D4-4388-A2A5-0D1AE8EB27C0'
backup=o/'回滚'
def probe():
 d=plistlib.loads(sp.check_output(['/usr/sbin/diskutil','info','-plist',uuid]))
 require(d['DiskUUID'].upper()==uuid and d['Content']=='EFI' and d['Internal'] and d['DeviceIdentifier']=='disk0s10','wrong volume')
 return d.get('MountPoint')
def mount(cmd,prompt):
 a='on run argv\nreturn do shell script (item 1 of argv) with administrator privileges with prompt "'+prompt+'"\nend run'
 sp.run(['/usr/bin/osascript','-e',a,shlex.join(['/usr/sbin/diskutil',*cmd,uuid])],check=True)
def main(action):
 require(action in ('install','rollback'),'choose install/rollback')
 require(os.getuid()!=0,'use ordinary account')
 require(not probe(),'volume must start unmounted')
 if action=='install':
  require(sp.check_output(['/usr/sbin/sysctl','-n','kern.bootsessionuuid'],text=True).strip()==before,'recheck runtime on new boot')
  rehearsal()
  verify(src,B)
  require('differential=50000 passed' in (e/'ring.log').read_text() and 'checks=280770' in (e/'equivalence2.log').read_text() and 'post_reset_first_cb_completion' in (e/'host2.log').read_text(),'offline checks')
  require(not backup.exists(),'backup already exists')
 else:
  old=(backup/'EFI/OC/config.plist').read_bytes();change(old)
 os.umask(0o077)
 mp=Path(tempfile.mkdtemp(prefix='v9be2-',dir='/private/tmp'))
 try:
  mount(['mount','nobrowse','-mountPoint',str(mp)],'挂载内置 EFI 以备份并试装 v9be2' if action=='install' else '挂载内置 EFI 以恢复 v9bc 引导')
  require(probe()==str(mp),'mount')
  oc=mp/'EFI/OC'
  require(oc.resolve()==oc and (oc/'Kexts').is_dir(),'OC directory')
  live=oc/'config.plist';raw=live.read_bytes()
  if action=='install':
   new=change(raw);verify(oc/'Kexts'/A,A);verify(oc/'Kexts'/F,F)
   require(shutil.disk_usage(mp).free>=8*1024*1024 and shutil.disk_usage(o).free>shutil.disk_usage(mp).total+128*1024*1024,'insufficient space')
   require(os.access(oc,os.W_OK) and os.access(oc/'Kexts',os.W_OK),'no user write access')
   manifest=files(mp/'EFI')
   backup.mkdir(mode=0o700)
   shutil.copytree(mp/'EFI',backup/'EFI',copy_function=shutil.copyfile)
   require(manifest==files(backup/'EFI') and manifest==files(mp/'EFI'),'backup changed')
   copyfile(json.dumps(manifest,sort_keys=True,indent=2).encode(),backup/'hashes.json')
   sp.run(['/bin/sync'],check=True)
   print('full EFI backup verified',len(manifest),flush=True)
   require(probe()==str(mp) and raw==live.read_bytes(),'recheck source')
   apply(oc)
   try:
    sp.run(['/bin/sync'],check=True)
    after=files(mp/'EFI')
    require(all(after.get(k)==v for k,v in manifest.items() if k!='OC/config.plist'),'original files changed')
    require(after['OC/config.plist']==digest(new),'new config')
    verify(oc/'Kexts'/B,B)
   except BaseException:
    restore(oc,raw)
    raise
  else:
   require(raw==change(old),'unexpected installed config')
   restore(oc,old);new=old
  print('verified',action,digest(raw),digest(new),flush=True)
 finally:
  if probe()==str(mp):
   sp.run(['/bin/sync'])
   if sp.run(['/usr/sbin/diskutil','unmount',uuid]).returncode:
    mount(['unmount'],'卸载刚才挂载的内置 EFI')
  require(not probe(),'unmount failed')
  if mp.exists():mp.rmdir()
  print('unmounted',True,flush=True)
if __name__=='__main__':main(sys.argv[1])
