from phase import *
def collect(f):
 ws=[list(map(int,l.split()[1:])) for l in open(f+'.ws') if l.startswith('V ')]
 ticks=[a/1000 for a,b,c in ws]
 frames=[list(map(float,l.split())) for l in open(f+'.panel')]
 act=[r[0]*1e6 for r in frames]
 observed=[list(map(int,l.split()[1:])) for l in open(f+'.ws') if l.startswith('R ')]
 rr=[(a/1000,(b-a)/1000) for a,b,i,t,g in observed if i==0]
 p=json.load(open(f+'-after.json'))['q7']['push']['rows']
 for gap,phase,endphase,pq,pg,aux,sv,ev,delta,t,end in rows(f):
  if not (act[2]+16667<t<end<act[-2]-16667 and t>p[0][1]+16667 and end<p[-1][1]):continue
  def around(v):
   i=bisect.bisect_left(v,t+1000)
   return v[i]-v[i-1]
  i=bisect.bisect_left(act,t+1000)
  z=frames[i]
  samples=[(a,c) for a,c in rr if t-3000<a<t+5333]
  if len(samples)<2:continue
  yield [gap,phase,pq,pg,aux,around(ticks),around(act),(z[1]-z[0])*1e6,(z[7]-z[1])*1e6,max(c for a,c in samples),max(b[0]-a[0] for a,b in zip(samples,samples[1:])),sum(t<a<t+5000 for _,a,_,_ in p)]
if __name__=='__main__':
 for f in sources():
  if '167-' not in f:continue
  L=list(collect(f))
  for late in (False,True):
   v=[z for z in L if (z[0]>=5000)==late]
   if v:
    print(Path(f).name,late,len(v),*[round(st.median(a)) for a in zip(*v)])
    if late:
     for r in v:print(*map(round,r))
