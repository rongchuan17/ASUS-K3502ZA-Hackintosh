from harness import *
from rcs import fast
import re
versions['426']=fast
def save(name,s):
 (a/(name+'.log')).write_text(s);print(name,s.strip().splitlines()[-1],flush=True)
def extra():
 with tempfile.TemporaryDirectory(dir=r) as temp:
  d=Path(temp)
  original=(prev/'source/queue-candidate.m').read_text()
  k=original.index('        bool opposite=',original.index('static void flush_dependency_tail('))
  pred=original[k:original.index('        os_unfair_lock_unlock(',k)]
  program=(t/'lifecycle.m').read_text().split('#ifdef MEASURE')[0]+(t/'guard.m').read_text().replace('ORIGINAL_PREDICATE',pred)
  (d/'extra.m').write_text(program)
  for v in versions:
   save('fault-'+v,run(compile_case(d,v,d/'extra.m')))
  save('fault-checked',run(compile_case(d,'426',d/'extra.m',checked=True)))
  for is_checked in [False,True]:
   save('lifecycle-426'+('-checked' if is_checked else ''),run(compile_case(d,'426',t/'lifecycle.m',checked=is_checked,measure=True)))
  for n in ['group','notify','fixture','matrix']:
   src=(next(r.parent.glob('31-v9be2并发*')) if n=='fixture' else base)/'工具'/(n+'.m')
   if n=='matrix':
    text=(fast/'source/queue-candidate.m').read_text().replace('__attribute__((constructor))','')
    check('__attribute__((constructor' not in text,'ctor')
    text='static unsigned long broad,local,split; static void *target;\n'+text
    for func,line in [('signal_all_pace_stripes_if_any(void)','broad++;'),('signal_pace_stripe_if_any(void *q)','local++;target=q;'),('signal_split_waiters_if_any(void)','split++;')]:
     key='static inline void '+func+' {'
     text=sub(text,key,key+'\n    '+line)
    src2=d/'matrix.m';src2.write_text(src.read_text().replace('#include "queue-candidate.m"',text));src=src2
   save('prior-'+n,run(compile_case(d,'426',src)))
if __name__=='__main__':extra()
