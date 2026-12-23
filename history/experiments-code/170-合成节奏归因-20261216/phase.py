from intervals import *
from pathlib import Path
import bisect,json
def sources():
 for i,names in [(167,['ca0','cb1']),(166,['c0','c1']),(154,['a','b','d'])]:
  for n in names:yield str(next(Path('..').glob(str(i)+'-*'))/n)
def previous(seq,x):
 i=bisect.bisect_right(seq,x)
 return seq[i-1] if i else -1e9
def rows(f):
 d=json.load(open(f+'-after.json'));disp=d['q7']['display']
 assert not disp['excluded'] and not d['issues']
 tests=sorted(t for i,t,k,c in disp['rows'] if k==6)
 vs=[];q=[];aux=[]
 for l in open(f+'.ws'):
  if l.startswith('V '):vs.append(int(l.split()[3])/1000)
  if l.startswith('R '):
   a,b,k,t,g=map(int,l.split()[1:])
   if k==0:q.append((a/1000,b/1000,t/1000,g/1000))
   if k==1:aux.append(t/1000)
 qs=sorted(set(a[2] for a in q));aux=sorted(set(aux))
 changes=[b[1] for a,b in zip(q,q[1:]) if b[3]>a[3]]
 for gap,up,rem,delta,sep,still,t,end in extract(f):
  if not tests[0]+25000<t<end<tests[-1]-1000 or not vs[0]<t<end<vs[-1]:continue
  x=previous(tests,t)
  yield gap,t-x,end-x,t-previous(qs,t),t-previous(changes,t),t-previous(aux,t-1),t-previous(vs,t),end-previous(vs,end),delta,t,end
if __name__=='__main__':
 for f in sources():
  L=list(rows(f))
  for late in (False,True):
   v=[z for z in L if (z[0]>=5000)==late]
   if v:print(f[:3],Path(f).name,late,len(v),*[round(st.median(a)) for a in list(zip(*v))[:9]])
