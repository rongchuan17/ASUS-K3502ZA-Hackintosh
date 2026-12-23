import sys,json,statistics as st,collections
from pathlib import Path
from bisect import bisect_left
def run(n):
 d=json.load(open(n+'-after.json'))
 assert not d['issues'] and not d['rare']['faultCount']
 frames=[list(map(float,l.split())) for l in open(n+'.panel')]
 assert all(r[6]==4 for r in frames)
 disp=d['q7']['display'];assert not disp['excluded']
 rows=sorted((t,k) for _,t,k,c in disp['rows'] if k in (2,6))
 done=[];sub=[];level=0;dep={}
 for t,k in rows:
  level+=1 if k==2 else -1
  if k==6:done.append(t);dep[t]=level
  else:sub.append(t)
 q=d['q6']['rows']
 ext={(t,e):a for t,e,a,c in d['rare']['matches']}
 spans=[(t-ext.get((t,e),a),t) for t,a,c,e,ok,chg in d['phase']['events'] if e=='rcs' and ok and not chg and (a<16383 or (t,e) in ext)]
 for a,b in zip(frames,frames[1:]):
  l,r=[round(x[5]*1e6) for x in (a,b)]
  if not done[0]+40000<l<r<done[-1]-1000:continue
  i=bisect_left(done,l-100);j=bisect_left(done,r-100)
  if j!=i+1 or abs(done[i]-l)>100 or abs(done[j]-r)>100 or done[j+1]<=r+100:continue
  x=done[i];y=done[j]
  if dep[x]!=min(dep.values()):continue
  pending=[t for t in sub if x<=t<y]
  if not pending:continue
  s=pending[0]
  if not spans[0][1]+20000<x<y<spans[-1][1]-1000 or not q[0][1]<x<y<q[-1][1]:continue

  if x+8333>=q[-1][1] or x+8333>=spans[-1][1]:continue
  tier=[t for _,t,lev,bit,*_ in q if x-30000<=t<x+8333 and (lev,bit)==(0,1)]
  picks=[t-x for t in tier if t>=x]
  hits=[]
  for u,v in spans:
   if not x<=u<x+8333:continue
   candidates=[r for r in q if u-150<=r[1]<=u+1]
   if len(candidates)!=1 or candidates[0][2:4]!=[0,1]:continue
   if any(u+1<r[1]<v-5 for r in q):continue
   hits.append((u-x,v-x))
  yield x,(r-l>12500,s-x>=8333),[s-x,len(picks),picks[0] if picks else None,hits]
def main(n):
 q=collections.defaultdict(list)
 for line in open(n+'.ws'):
  if line.startswith('CLIENT '):assert 'WindowServer' in line
  if line.startswith('R '):
   a,b,k,t,g=map(int,line.split()[1:])
   if t>0 and g>=0:q[k].append((a/1000,b/1000,t/1000,g/1000))
 m=max(q,key=lambda k:len(set(x[2] for x in q[k])))
 obs=q[m];t=sorted(set(a[2] for a in obs))
 d=json.load(open(n+'-after.json'))
 picks=d['q6']['rows'];push=d['q7']['push']['rows']
 assert not d['q6']['excluded'] and not d['q7']['push']['excluded']
 sels=[a[1] for a in picks if a[2:4]==[0,1]]
 ts=[a for a in t if sels[0]+5000<a<sels[-1]-5000]
 def near(a,b):return min(abs(a-x) for x in b)
 print(n,m,len(obs),len(ts),'matched WS +/-250',*[sum(near(a+offset,sels)<=250 for a in ts) for offset in (-4000,0,4000)])
 g=collections.defaultdict(list)
 for x,k,v in run(n):
  if v[2]==None:continue
  s=x+v[0]
  selected=[a for a in sels if x<=a<s]
  if len(selected)<2:continue
  l,r=max(zip(selected,selected[1:]),key=lambda z:z[1]-z[0])
  window=[o for o in obs if l-3000<=o[0]<=r+3000]
  if not window or window[0][0]>l-1000 or window[-1][0]<r+1000:continue
  maxgap=max(b[1]-a[0] for a,b in zip(window,window[1:]))
  if maxgap>2500:continue
  inner=[o for o in window if l+250<o[0]<o[1]<r-250]
  busy=(inner[-1][3]-inner[0][3]) if len(inner)>1 else None
  nearest=[a-r for a in t if abs(a-r)<=250]
  prev=[a-r for _,a,_,_ in push if l<a<=r+1]
  for idx,w in q.items():
   if idx==m:continue
   h=[a for a in sorted(set(z[2] for z in w)) if abs(a-l)<=250]
   if len(h)!=1:continue
   earlier=[z for z in w if z[1]<h[0]]
   later=[z for z in w if z[0]>h[0] and z[1]<r]
   done=[z for z in later if earlier and z[3]>earlier[-1][3] and z[2]==h[0]]
   nearR=[z for z in t if abs(z-r)<=750]
   if len(nearR)!=1:continue
   prev=[u for _,u,_,_ in push if l<u<=r+1]
   secondary=[o for o in w if l-3000<=o[0]<=r+3000]
   if not secondary or secondary[0][0]>l-1000 or secondary[-1][0]<r+1000:continue
   if max(b[1]-a[0] for a,b in zip(secondary,secondary[1:]))>2500:continue
   if not done or not earlier:continue
   prior=earlier[-1]
   if h[0]-prior[1]>2000 or prior[2]>=h[0]:continue
   # Require two observations of the new stamp with and without accounting.
   baseline=[z for z in later if z[2]==h[0] and z[3]==prior[3] and z[1]<done[0][0]]
   mid=[z for z in obs if done[0][1]<z[0] and z[1]<r]
   pg=[z for z in obs if l-2500<z[0] and z[1]<l]
   old=[z for z in w if z[1]<h[0] and z[2]==prior[2] and z[3]==prior[3]]
   if not old:continue
   same=bool(mid and pg and mid[-1][2:]==pg[-1][2:])
   g[k].append(dict(start=l,end=r,idx=idx,priorAge=h[0]-prior[2],gap=r-l,delta=done[0][3]-prior[3],updated=done[0][1]-l,remaining=r-done[0][1],separate=bool(baseline),still=same,mid=len(mid),first=nearR[0]-r))
 return g
if __name__=='__main__':
 g=collections.defaultdict(list)
 for n in sys.argv[1:]:
  for k,L in main(n).items():g[k]+=L
 for k,L in sorted(g.items()):
  print(k,len(L),'separate',sum(x['separate'] for x in L),'no primary change',sum(x['still'] for x in L),'readable',sum(x['mid']>0 for x in L))
  for key in ('gap','delta','updated','remaining','first'):
   z=[r[key] for r in L];print(key,*[round(a,2) for a in (min(z),st.median(z),max(z))])
