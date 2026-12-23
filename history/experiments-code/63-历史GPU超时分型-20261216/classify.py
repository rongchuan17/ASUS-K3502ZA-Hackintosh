import re,struct,json
from collections import Counter
from reports import reports,D
from pathlib import Path
hist={a:(b,c,d) for a,b,c,d in map(json.loads,open('history.jsonl'))}
def label(lo,hi):
 if lo&32767==25 and hi==0x3ff8000:return 'S'+str(lo>>15)
 if lo==0x3ff8018 and hi&32767==0:return 'C'+str(hi>>15)
 if lo==0x3ff801c and hi&32767==4:return 'W'+str(hi>>15)
 return '?'
patterns={}
for d,sig,ctx,busy,idx,*_ in reports():
 p=next(D.glob('Kernel_'+d.strftime('%Y-%m-%d-%H%M%S')+'*gpuRestart'))
 mm={}
 for addr,vals in re.findall(r'^0x([a-fA-F0-9]{8})\s+:\s+([^\n]+)',p.read_text(),re.M):
  for i,w in enumerate(re.findall(r'0x(\w+)',vals)):mm[int(addr,16)+4*i]=int(w,16)
 seq=[]
 if idx<6:
  for i in range(idx-5,idx+1):
   seq.append(label(*(mm[0x22370+(i%6)*8+k] for k in (0,4))))
 patterns.setdefault(tuple(seq),[]).append(sig)
 print(d,sig,busy,idx,' '.join(seq))
 if str(d) not in hist:continue
 _,events,owners=hist[str(d)]
 for e in events:
  if e[0] in ['GPURestartDequeued','GPURestartBegin','GPURestartEnd','timeout waiting']:
   ws=owners.get(str(e[1]),[])
   print(' ',e[3][11:26],e[0],e[1],dict(e[4]),'WS both sides',bool(ws and min(ws)<e[2]<max(ws)))
print('4 target vs controls')
for k,v in patterns.items():
 if '2800' in v:print(k,Counter(v))
for path in ['52-*/证据','58-*/现场']:
 b=(next(Path('..').glob(path))/'trace.bin').read_bytes()
 n=struct.unpack_from('<I',b,12)[0]
 raw=[struct.unpack_from('<IIQ6I',b,32+40*((i-1)%4096)) for i in range(n-4095,n+1)]
 a=[label(r[5],r[6]) for r in raw if r[1]==5070 and r[3]==2]
 print(path,'raw last ten',a[-10:])
 for k,v in patterns.items():
  if '2800' in v:
   print('exact pattern and five-event prefix occurrences',sum(tuple(a[i:i+6])==k for i in range(len(a)-5)),sum(tuple(a[i:i+5])==k[:-1] for i in range(len(a)-5)))
 raw=[r for r in raw if r[1]==5070 and r[3]==2]
 for j in range(9,len(a)):
  if a[j-9:j]==a[-10:-1]:
   print('common nine before event',j,'slot',raw[j][4],'result',a[j],'delta us',[(raw[v][2]-raw[v-1][2])/1000 for v in range(j-4,j+1)])
