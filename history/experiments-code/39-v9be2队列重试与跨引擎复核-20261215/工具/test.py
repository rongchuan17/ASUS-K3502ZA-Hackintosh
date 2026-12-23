from prepare import *
import tempfile
def methods(d):
 s=(d/'source/kern_gen11.cpp').read_text()
 start=s.index('static inline bool xeSingleElActive(')
 j=s.index('static uint64_t xeEvalWait(',start)
 k=s.index('static uint64_t xeEvalWorkQueues(',j)
 l=s.index('// v9ag (XE-RCS-PRI-SINGLE-EL)',k)
 return s[start:k],s[start:j]+s[k:l]
def cases():
 verifyref()
 for path,tag,name in [(ref,'before','orig'),(lab,'after','lab')]:
  w,b=methods(path)
  (a/(tag+'-wait.inc')).write_text(w);(a/(name+'.inc')).write_text(b)
 check((a/'lab.inc').read_text()==methods(mask)[1],'mask35')
 flags=['/usr/bin/clang++','-std=c++17','-Wall','-Wextra','-Wno-unused-parameter','-I',a]
 with tempfile.TemporaryDirectory(dir=r) as tmp:
  out=Path(tmp);bin=out/'host'
  def test(name,src,includes,bench=False):
   for tag,opts in [('fast',['-O2']),('checked',['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all'])]:
    sp.run([*flags,*opts,*includes,src,'-o',bin],check=True)
    txt=sp.check_output([bin],text=True,timeout=60)
    (a/(name+'-'+tag+'.log')).write_text(txt);print(tag,name,txt.strip().splitlines()[-1],flush=True)
    if bench and tag=='fast' and 'time' in sys.argv:
     with (a/'timings.csv').open('w') as file:sp.run([bin,'bench'],stdout=file,check=True,timeout=120)
  test('wait',t/'wait.cpp',['-I',lab/'source'])
  test('base',prev/'工具/base.cpp',[])
  test('ring',ref.parents[1]/'证据/ring.cpp',['-I',lab/'source'])
  src=(prev/'工具/rcs.cpp').read_text()
  src=sub(src,'../候选/kernel-sched/source/ASUSRcsPriSched.hpp',str(lab/'source/ASUSRcsPriSched.hpp'))
  src=sub(src,'(ARGS,&m.n);','(ARGS,&m.n,&m.wait);')
  (out/'rcs.cpp').write_text(src)
  test('rcs',out/'rcs.cpp',['-I',ref/'source'],True)
if __name__=='__main__':cases()
