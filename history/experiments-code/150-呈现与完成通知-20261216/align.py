from wake_decode import *
from bisect import bisect_left,bisect_right
extended={}
def between(seq,a,b):
 return seq[bisect_left(seq,a):bisect_right(seq,b)]
paths=glob.glob('../149-*/*wake-source-v1.bin')+glob.glob('*wake-source-v1.bin')
events=set(); raw={}; boot=json.load(open('boot.json'))
for p in paths:
 d=json.load(open(p[:-19]+'.json'))
 assert d['session']==boot['session'] and not d['issues'] and not d['rare']['faultCount']
 for t,e,us,c in d['rare']['matches']:
  assert extended.setdefault((t,e),us)==us
 for r in d['phase']['events']:
  if r[4]:events.add(tuple(r))
 rows=parse(p)
 for prev,r in zip(rows,rows[1:]):
  if r[1]==5071 and r[5]==24 and r[3]<3 and prev[1]==5070 and prev[0]+1==r[0] and prev[3:5]==r[3:5]:
   assert raw.setdefault(r[0],r)==r
def stats(v):
 v=sorted(v)
 return (len(v),st.median(v),v[int(.95*len(v))],max(v)) if v else ()
timesByEngine={e:sorted(t for t,_,_,f,_,_ in events if f==e) for e in ("rcs","ccs")}
for i,e in enumerate(('rcs','ccs','bcs')):
 times=sorted(r[2]//1000 for r in raw.values() if r[3]==i)
 matches=[];controls=[];paired=[]
 for t,age,c,eng,_,_ in sorted(events):
  if eng!=e or not times or not times[0]<=t<=times[-1]:continue
  cand=[t-s for s in between(times,t-250,t)]
  if len(cand)==1:
   matches.append((t,age,cand[0]))
   if i<2 and between(timesByEngine[('ccs','rcs')[i]],t-100,t+100):paired.append(cand[0])
  controls.append(bool(between(times,t-1250,t-1000)))
 print(e,'decode',len(times),'matched delta us',stats([x[2] for x in matches]),'age>=8333',stats([x[2] for x in matches if x[1]>=8333]),'paired',stats(paired),'control',sum(controls))
