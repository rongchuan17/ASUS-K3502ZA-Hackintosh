from symbols import *
from pathlib import Path
import json,statistics as st
p=next(Path('..').glob('171-*'))
d=json.load(open(p/'end.json'))
q=[v for _,v,*_ in d['q7']['push']['rows']]
t=sorted(set(int(l.split()[4])/1000 for l in open(p/'main.ws') if l.startswith('R ') and l.split()[3]=='0'))
assert all(x[0]+1==y[0] for x,y in zip(d['q7']['push']['rows'],d['q7']['push']['rows'][1:]))
spans=[];hdr=collections.Counter()
for th,a,b,s,e,f,l,k in parse(p/'main.spin'):
 if th!=1:break
 for i,z in enumerate(f):
  if 'libv9hdr10sync' in z:hdr[f[i+1].split(' +')[0] if i+1<len(f) else 'self']+=b-a+1
 if not any('IOAccelCommandQueueSubmitCommandBuffers' in x for x in f):continue
 fs=tuple(resolve(x) for x in k if '(AppleIntelTGLGraphics +' in x)
 if not spans or spans[-1][-1][1]+1!=a:spans.append([])
 spans[-1].append((a,b,s/1000,e/1000,fs,l))
print(hdr)
rows=[]
for group in spans:
 start=group[0][2];end=group[-1][3]
 if not t[0]<start<end+1<t[-1]:continue
 # Match first queue update after last observation. Require unique near push.
 j=bisect.bisect_left(t,end)
 matches=[v for v in q if -120<=v-t[j]<=0]
 if len(matches)!=1 or not 0<=matches[0]-end<=1300 or t[j-1]>=start:continue
 w=matches[0]
 ks=[z for *_,fs,l in group for z in fs]
 labels=[int(any(x in z for z in ks)) for x in ('wire','commitRange','prepare','markBlitUsage')]
 rows.append((group[-1][1]-group[0][0]+1,round(end-start),round(w-end),round(t[j]-t[j-1]),*labels,round(w),sum(y-x+1 for x,y,_,_,_,l in group if '(running)' in l)))
for long in (False,True):
 v=[x for x in rows if (x[0]>=3)==long]
 print('>=3',long,len(v),'median span, to push, prior interval',*[st.median(c) for c in list(zip(*v))[1:4]],'wire commitRange prepare markBlitUsage',*[sum(c) for c in list(zip(*v))[4:8]],'samples/run',sum(x[0] for x in v),sum(x[-1] for x in v))
print('spans',len(spans),'unique',len(set(x[-2] for x in rows)))
print('large',*[x for x in rows if x[0]>=4][:4])
