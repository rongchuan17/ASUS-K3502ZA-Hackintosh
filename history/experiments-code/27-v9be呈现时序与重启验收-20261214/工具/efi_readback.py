from lib import j,save,load,session
from trial import probe,mount,uuid,backup
from efiplan import require,digest,files,verify,active,A,B,F,change,src
from pathlib import Path
import os,tempfile,subprocess as sp,datetime
def main():
 require(not probe() and os.getuid()!=0,'expected internal EFI unmounted and normal user')
 old=(backup/'EFI/OC/config.plist').read_bytes()
 expected=change(old)
 require(digest(expected)=='0dda48900a75f1f716a2e6f66c3baf0a2e5b357e31ac8756afc9444d9e75ebac','plan')
 ref=load(backup/'hashes.json')
 require(files(backup/'EFI')==ref and len(ref)==363,'backup check')
 latest=session()
 mp=Path(tempfile.mkdtemp(prefix='be2-ro-',dir='/private/tmp'))
 try:
  mount(['mount','readOnly','nobrowse','-mountPoint',str(mp)],'仅只读核验 v9be2 启动配置、驱动及 v9bc 回退文件，完成即卸载')
  require(probe()==str(mp) and os.statvfs(mp).f_flag & os.ST_RDONLY,'expected read-only mount')
  oc=mp/'EFI/OC'
  live=(oc/'config.plist').read_bytes()
  require(live==expected,'active config changed')
  active(live,B)
  for n in [A,B,F]:verify(oc/'Kexts'/n,n)
  require(files(oc/'Kexts'/B)==files(src),'candidate contents changed')
  require((oc/('v9be2-back-'+digest(old)[:10]+'.plist')).read_bytes()==old,'recovery copy changed')
  current=files(mp/'EFI')
  mismatch=[k for k,v in ref.items() if k!='OC/config.plist' and current.get(k)!=v]
  report=dict(time=datetime.datetime.now().astimezone().isoformat(),read_only=True,boot=latest['runtime_details']['boot_session'],active=B,loaded=latest['runtime_details']['loaded_uuid'],config=digest(live),rollback=digest(old),binary=digest((oc/'Kexts'/B/'Contents/MacOS/NootedGreen').read_bytes()),backup_verified=len(ref),other_original_files_changed=len(mismatch),checked=[A,B,F])
 finally:
  if probe()==str(mp):
   if sp.run(['/usr/sbin/diskutil','unmount',uuid]).returncode:mount(['unmount'],'卸载刚才只读挂载的内置 EFI')
  require(not probe(),'unmount failed')
  if mp.exists():mp.rmdir()
  print('unmounted',True,flush=True)
 report.update(unmounted=True,status='PASS' if not mismatch else 'REVIEW')
 save(j/'efi-readback.json',report)
 print(report['status'],report['other_original_files_changed'])
if __name__=='__main__':main()
