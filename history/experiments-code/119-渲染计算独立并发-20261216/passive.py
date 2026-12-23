import json,contextlib,time,subprocess as sp,os
from late_run import temp,main
for i in range(5):
 if i:time.sleep(6)
 p='passive'+str(i)
 with open(p+'.json','x') as f,contextlib.redirect_stdout(f):rc=main('bcs5-ctx2-q3-slot3')
 d=json.load(open(p+'.json'))
 assert not rc and not d['issues']
 top=[]
 for line in sp.check_output(['/bin/ps','-A','-o','pcpu=,comm='],text=True).splitlines():
  x,exe=line.strip().split(None,1)
  n=os.path.basename(exe)
  if n in ['MTLCompilerService','WindowServer']:top.append((float(x),n))
 print(p,d['time'],temp(),d['counters']['perf-rb-submits-ccs'],top,flush=True)
