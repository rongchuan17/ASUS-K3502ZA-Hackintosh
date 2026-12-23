from intervals import extract
import json,sys,collections,statistics as st
for n in sys.argv[1:]:
 d=json.load(open(n+'-after.json'))
 q=d['q6']['rows'];assert not d['q6']['excluded'] and not d['q7']['push']['excluded']
 g=collections.defaultdict(list)
 for length,updated,rem,delta,separate,still,t,end in extract(n):
  u=t+updated;v=end-750
  if u<q[0][1] or end>q[-1][1] or u>=v:continue
  sel=[(tier,b,reason) for _,a,tier,b,reason,*_ in q if u<a<v]
  wait=[(a,b) for a,b,e,s in d['trace']['intervals_us'] if e=='rcs' and b>u and a<v]
  p=[a for _,a,_,_ in d['q7']['push']['rows'] if u<a<v]
  g[length>=5000].append([v-u,len(sel),sum(b==1 and tier==0 for tier,b,_ in sel),sum(reason=='empty' for _,_,reason in sel),len(p),len(wait),still,separate])
 for k,L in sorted(g.items()):
  print(n,k,len(L),'medians',[round(st.median(c),2) for c in list(zip(*L))[:6]],'any',[sum(bool(v) for v in c) for c in list(zip(*L))[1:]])
