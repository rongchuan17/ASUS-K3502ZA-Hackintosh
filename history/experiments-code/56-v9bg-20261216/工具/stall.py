import struct
from pathlib import Path
for p in sorted(Path('证据/sustained').glob('*frames.bin')):
 a=struct.unpack('<421Q',p.read_bytes()); idx=max(range(210),key=a.__getitem__);t=a[-1]+sum(a[210:210+idx]);stop=t+a[idx]
 r=list(struct.iter_unpack('<6Q',p.with_name(p.name.replace('frames','eight')).read_bytes()))
 print(p.name,idx,round(a[idx]/1e6,2),'ms: commits started, returned, GPU start/end, max common idle gap (ms)')
 for k in (0,1,2,3,4,5):
  z=[t]+sorted(x[k] for x in r if t<x[k]<stop)+[stop]
  print(k,len(z)-2,round(max(y-x for x,y in zip(z,z[1:]))/1e6,2),end=' | ')
 print('GPU timebase offset',round((r[0][4]-r[0][0])/1e6,1))
