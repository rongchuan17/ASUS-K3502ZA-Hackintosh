import statistics as st,json,collections,sys
from pathlib import Path
for n in sys.argv[1:]:
 d=json.load(open(n+'-after.json'))
 a=json.load(open(n+'-before.json'))
 data=[list(map(int,l.split())) for l in Path(n+'.txt').read_text().splitlines()]
 assert d['phase']['events'][0][0]*1e3<data[0][2]
 print(n,[y-x for x,y in zip(a['phase']['calls'],d['phase']['calls'])],'changed',[y-x for x,y in zip(a['phase']['changed'],d['phase']['changed'])])
 for i,mode,t,m,r,a,b,c,f,gs,ls,ms in data:
  if mode!=2:continue
  events={}
  for eng,done in [('rcs',a),('ccs',b)]:
   cand=[(y-age,y) for y,age,cost,k,ok,new in d['phase']['events'] if k==eng and ok and not new and t/1000<=y-age and abs(done/1e3-y)<1000 and age<16383 and cost<4095]
   if len(cand)==1:events[eng]=cand[0]
  print(i,'relative us',round((a-t)/1000),round((b-t)/1000),round((c-t)/1000),events)
  if len(events)==2:
   lo=max(x[0] for x in events.values());hi=min(x[1] for x in events.values())
   print('overlap',i,hi-lo)
