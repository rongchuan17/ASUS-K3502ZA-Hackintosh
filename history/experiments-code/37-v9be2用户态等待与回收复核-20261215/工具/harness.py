from build import *
import tempfile,sys
versions={'417':current,'424':prev,'425':dst}
def compile_case(tmp,version,case,checked=False,measure=False):
 folder=tmp/(version+'-'+case.stem+('-checked' if checked else ''))
 folder.mkdir()
 src=versions[version]/'source'
 opts=['-DVER='+version]
 if version=='417':opts+=['-DLEGACY']
 else:opts+=['-DNEW','-DEARLY']
 if checked:opts+=['-fsanitize=address,undefined','-fno-sanitize-recover=all']
 if measure:opts+=['-DMEASURE']
 for path in src.glob('*.m'):
  s=path.read_text().replace('__attribute__((constructor))','')
  check('__attribute__((constructor' not in s,'constructor')
  if path.name=='queue-candidate.m' and measure:
   s='static unsigned long long normal_lock,split_lock,notifier,publish;\n'+s
   s=s.replace('os_unfair_lock_lock(&g_eng_lock);','__atomic_fetch_add(&normal_lock,1,__ATOMIC_RELAXED);os_unfair_lock_lock(&g_eng_lock);')
   s=sub(s,'pthread_mutex_lock(&g_split_mtx);\n        __atomic_fetch_add(&g_split_waiters','__atomic_fetch_add(&split_lock,1,__ATOMIC_RELAXED);pthread_mutex_lock(&g_split_mtx);\n        __atomic_fetch_add(&g_split_waiters')
   for key,counter in [('signal_split_waiters_if_any(void)','notifier'),('publish_q_inflight(uint64_t ticket)','publish')]:
    s=sub(s,key+' {',key+' {\n    __atomic_fetch_add(&'+counter+',1,__ATOMIC_RELAXED);')
  (folder/path.name).write_text(s)
 (folder/'driver.m').write_text(case.read_text())
 exe=folder/'run'
 sp.run(['/usr/bin/clang','-O1' if checked else '-O2','-fblocks','-fno-objc-arc','-I',folder,'-framework','Foundation','-framework','Metal','-framework','IOSurface','-framework','CoreFoundation',*opts,folder/'driver.m','-o',exe],check=True)
 return exe
def run(exe,*args):
 return sp.check_output([exe,*args],text=True,timeout=40)
if __name__=='__main__':
 with tempfile.TemporaryDirectory(dir=r) as tmp:
  for ver in versions:
   p=compile_case(Path(tmp),ver,t/'lifecycle.m',measure=True)
   result=run(p);print(ver,result,flush=True);(a/('lifecycle-'+ver+'.log')).write_text(result)
  p=compile_case(Path(tmp),'425',t/'lifecycle.m',checked=True,measure=True)
  (a/'lifecycle-checked.log').write_text(run(p))
