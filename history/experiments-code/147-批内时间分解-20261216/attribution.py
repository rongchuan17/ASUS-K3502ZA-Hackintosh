import subprocess as sp,re
from pathlib import Path
for pid in ['953','1009']:
 if not sp.check_output(['ps','-p',pid,'-o','comm='],text=True).strip().endswith('/MTLCompilerService'):continue
 p=sp.run(['/usr/bin/sample',pid,'1','5','-file','/dev/stdout'],capture_output=True,text=True,timeout=18)
 print(pid,p.returncode,p.stderr[:200])
 if not p.returncode:
  lines=p.stdout.splitlines()
  out=[l for l in lines if l.startswith(('Process:', 'Parent Process:', 'Responsible:', 'Coalition:', 'Launch Time:'))]
  active=False
  for l in lines:
   if l.startswith('Binary Images:'):break
   if 'Sort by top of stack' in l:active=True
   if active and len(out)<26:out.append(l[:190])
  Path(pid+'.summary').write_text('\n'.join(out)+'\n')
  print(*out[:10],sep='\n')
