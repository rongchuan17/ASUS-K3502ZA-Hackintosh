from pathlib import Path
import re,collections
for f in sorted(Path('/Library/Logs/DiagnosticReports').glob('*.gpuRestart')):
 s=f.read_text(errors='replace')
 sig=re.search(r'Signature:\s*(\w+)',s);ctx=re.search(r'context ID\[(\d+)\]',s)
 busy=[int(i) for i,x,y in re.findall(r'^\s*(\d+):\s+0x(\w+)\s+0x(\w+) <- BUSY',s,re.M) if 0<(int(x,16)-int(y,16))%2**32<2**31]
 mm={}
 for addr,vals in re.findall(r'^0x([a-fA-F0-9]{8})\s+:\s+([^\n]+)',s,re.M):
  for i,w in enumerate(re.findall(r'0x(\w+)',vals)):mm[int(addr,16)+4*i]=int(w,16)
 print(f.name[7:22],sig[1] if sig else '-',ctx[1] if ctx else '-',busy,end=' ')
 for base in (0x2000,0x1a000,0x22000):
  idx=mm.get(base+0x3a0,15)&15
  if idx>=6:print('-',end=' ');continue
  a=base+0x370+idx*8
  u=mm.get(a,0);v=mm.get(a+4,0)
  print('%d:%x/%x'%(idx,u,v),end=' ')
 print()
