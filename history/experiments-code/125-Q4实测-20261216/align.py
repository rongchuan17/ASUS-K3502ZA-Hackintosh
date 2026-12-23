import json,statistics as st,sys,collections
for n in sys.argv[1:]:
 d=json.load(open(n+'-end.json'))
 ref=json.load(open(n+'-ready.json'))
 assert not d['issues'] and not d['rare']['faultCount']
 rows=[list(map(int,l.split())) for l in open(n+'.txt')]
 lo,hi=rows[0][1]/1000,rows[-1][7]/1000
 a=[list(map(float,l.split())) for l in open(n+'.panel')]
 v=sorted(set(round(r[5]*1e6) for r in a if r[5]>0))
 waits=d['trace']['intervals_us']
 print(n,lo,hi,'coverage',waits[0][1],d['trace']['snapshot_ns']/1000,'long delta',d['rare']['longCount']-ref['rare']['longCount'])
 assert waits[0][1]<lo<hi<d['trace']['snapshot_ns']/1000
 obs=[]
 for x,y in zip(v,v[1:]):
  if not lo<=x<hi:continue
  # equal exposure for each interval
  hits=[sum(max(0,min(x+8333,b)-max(x,a)) for a,b,k,s in waits if k==e and not s) for e in ('rcs','ccs','bcs')]
  obs.append((int(y-x>12500),*hits,int(any(x<r[7]/1000 and x+8333>r[1]/1000 for r in rows))))
 for i in range(1,5):
  print(i,[(len(z),sum(z)) for b in [True,False] for z in [[r[0] for r in obs if bool(r[i])==b]]])
 for e in ('rcs','ccs','bcs'):
  l=[b-a for a,b,k,s in waits if lo<a<hi and k==e]
  c=[r[2] for r in d['phase']['events'] if lo<r[0]<hi and r[3]==e]
  print(e,len(l),max(l or [0]),len(c),max(c or [0]))
