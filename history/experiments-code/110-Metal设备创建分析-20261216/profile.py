import subprocess as sp
from pathlib import Path
for n in ['control','profile']:
 with sp.Popen(['./device'],stdout=sp.PIPE,text=True) as p:
  assert p.stdout.readline().strip()=='ready'
  if n=='profile':
   r=sp.run(['/usr/bin/sample',str(p.pid),'1','1','-file','sample.txt'],timeout=30)
   print('sample',r.returncode)
  s=p.communicate(timeout=10)[0];print(n,s)
  Path(n+'.log').write_text(s)
  assert p.returncode==0
