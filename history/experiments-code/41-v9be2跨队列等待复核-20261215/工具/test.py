from prepare import *
import subprocess as sp,tempfile
def test():
 with tempfile.TemporaryDirectory(dir=w) as tmp:
  tmp=Path(tmp)
  for variant,path in [('old',src),('new',lab)]:
   s=(path/'source/ASUSBcsBatchTrace.hpp').read_text()
   s=sub(s,'namespace ASUSBcsBatchTrace','namespace '+variant.title()).replace('ASUS_BCS_BATCH_TRACE_HPP',variant.upper()+'_GUARD')
   k='        uint32_t sequence=__atomic_load_n(&next,__ATOMIC_RELAXED)+1u;'
   s=sub(s,k,'        freezePoint();\n'+k)
   (tmp/(variant+'.inc')).write_text(s)
  for name in ('race','probe'):
   runs=[]
   for flag,opts in [('fast',['-O2']),('checked',['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all'])]:
    exe=tmp/name
    sp.run(['/usr/bin/clang++','-std=c++17','-Wall','-Wextra','-Werror','-I',tmp,'-I',lab/'source',*opts,t/(name+'.cpp'),'-o',exe],check=True)
    output=sp.check_output([exe],text=True,timeout=35);runs.append(output)
    (a/f'{name}-{flag}.log').write_text(output)
   print(runs[0]);check(runs[0]==runs[1],'mode')
if __name__=='__main__':test()
