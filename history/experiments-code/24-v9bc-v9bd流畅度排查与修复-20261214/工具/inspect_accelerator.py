from pathlib import Path
import subprocess as sp,json,plistlib,collections
e=Path(__file__).resolve().parents[1]/'证据'
t=plistlib.loads(sp.check_output(['ioreg','-a','-r','-l','-n','IntelAccelerator']))[0]
print('perf',list(t['PerformanceStatistics']))
q=t.get('IORegistryEntryChildren',[]);print('classes',collections.Counter(u.get('IOObjectClass') for u in q))
for c in set(i.get('IOObjectClass') for i in q):
 u=next(i for i in q if i.get('IOObjectClass')==c);print(c,list(u)[:20])
print('render',[(k,v) for k,v in t.items() if k.startswith(('xe-perf','xe-fw-grace','xe-gpu-freq','xe-gt-freq')) and isinstance(v,int)][:45])
print('top')
for line in sp.check_output(['ps','-Aro','pid,pcpu,comm'],text=True).splitlines()[:15]:print(line.split()[0],line.split()[1],Path(line.split(None,2)[2]).name)
import finalcheck
