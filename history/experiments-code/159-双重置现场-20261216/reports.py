import re,hashlib
from decode import *
for code,ctx,seq in [('191553',253,1),('191637',515,3)]:
 f,=Path('/Library/Logs/DiagnosticReports').glob('Kernel_2026-12-16-'+code+'*.gpuRestart')
 raw=f.read_bytes()
 s=raw.decode(errors='replace')
 assert int(re.search(r'hardware context ID\[(\d+)\]',s)[1])==ctx
 r=list(records('ui-timeout',0x31474955,352))[seq-1]
 assert get('<I',r,284)[0]==ctx
 stamps={int(i):(int(a,16),int(b,16)) for i,a,b in re.findall(r'^\s*(\d+):\s+(0x\w+)\s+(0x\w+)',s,re.M)}
 assert stamps[get('<I',r,4)[0]]==get('<II',r,72)
 if seq==3:
  assert stamps[27]==(3331,3329) and stamps[32]==(322353,322352)
 print(code,hashlib.sha256(raw).hexdigest(),re.search(r'Application:\s+(\S+)',s)[1],ctx,{k:v for k,v in stamps.items() if k<36 and v[0]!=v[1]})
