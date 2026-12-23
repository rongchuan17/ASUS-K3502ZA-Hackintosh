from intervals import *
from math import ceil
import json
def vals(v):
 return [round(sorted(v)[ceil(p*len(v))-1],3) for p in (.5,.95,.99)]
def analyze(n):
 d=json.load(open(n+'-after.json'));assert not d['issues'] and not d['rare']['faultCount']
 f=[list(map(float,l.split())) for l in open(n+'.panel')]
 assert all(x[6]==4 for x in f)
 q=[list(map(float,l.split()[1:])) for l in open(n+'.display') if l.startswith('T ')]
 assert all(b>=a for a,b in q)
 # Common 3s slice measured from first CV callback.
 lo=q[0][0]+.55;hi=lo+3
 sel=[a for a in f if lo<=a[5]<hi]
 t=sorted(set(a[5] for a in sel))
 assert len(t)>100 and t[0]<lo+.06 and t[-1]>hi-.06
 g=[(b-a)*1e3 for a,b in zip(t,t[1:])]
 latency=[(b-a)*1e3 for a,b in q if lo<=a<hi]
 app=[(a[5]-a[0])*1000 for a in sel]
 acquire=[(a[7]-a[1])*1000 for a in sel]
 submit=[(a[2]-a[7])*1000 for a in sel]
 assert min(app+acquire+submit)>=0
 print(n,'fps',round(len(t)/3,1),'gaps',len(g),sum(x>12.5 for x in g),sum(x>25.1 for x in g),vals(g),'main',vals(latency),sum(x>8.333 for x in latency),'tick-shown',vals(app),'acquire',vals(acquire),'submit',vals(submit))
 ws=[r for r in extract(n) if lo<=r[-2]/1e6<hi]
 print(n,'WS',len(ws),sum(r[0]>=5000 for r in ws))
 return [g,latency,app,acquire,submit]
if __name__=='__main__':
 groups=defaultdict(list)
 for n in sys.argv[1:]:groups[n[0]].append(analyze(n))
 for k,z in groups.items():
  g,main,*rest=[sum(x,[]) for x in zip(*z)]
  print(k,len(g),sum(x>12.5 for x in g),vals(g),len(main),sum(x>8.333 for x in main),vals(main),*[vals(r) for r in rest])
