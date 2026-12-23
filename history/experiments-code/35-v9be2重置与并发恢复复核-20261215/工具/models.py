from prepare import *
import subprocess as sp,tempfile,sys
def extract(tree):
 k=(tree/'source/kern_gen11.cpp').read_text()
 return k[k.index('static inline bool xeSingleElActive('):k.index('static uint64_t xeEvalWait(')]+k[k.index('static uint64_t xeEvalWorkQueues('):k.index('// v9ag (XE-RCS-PRI-SINGLE-EL)')]
verifyref()
for v,d in [('orig',ref),('lab',lab)]:
 (a/(v+'.inc')).write_text(extract(d))
flags=['/usr/bin/clang++','-std=c++17','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-I',a,'-I',ref/'source','-I',lab/'source']
with tempfile.TemporaryDirectory(dir=r) as tmp:
 for name in ('base','rcs'):
  for mode in ['fast','checked']:
   binary=Path(tmp)/name
   opts=['-O2'] if mode=='fast' else ['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all']
   sp.run([*flags,*opts,r/'工具'/(name+'.cpp'),'-o',binary],check=True)
   with (a/(name+'-'+mode+'.log')).open('w') as f:
    sp.run([binary],check=True,stdout=f)
   if name=='rcs' and mode=='fast':
    if 'bench' in sys.argv:
     with (a/'timings.csv').open('w') as f:sp.run([binary,'bench'],check=True,stdout=f)
