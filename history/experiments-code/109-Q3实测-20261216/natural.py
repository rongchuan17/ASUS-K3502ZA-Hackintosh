from timeline import describe
import json
for name in ['boot.json','natural.json']:
 a=json.load(open(name))
 p=a['phase'];q=a['trace']
 print(name,a['session'],p['calls'],p['changed'],a['issues'])
 lo=max(min(z[0] for z in p['events']),min(z[1] for z in q['intervals_us']))+500
 hi=min(q['snapshot_ns'],p['snapshot_ns'])/1000-500
 for e in ['rcs','ccs','bcs']:
  pairs=[]
  w=[(x,y) for x,y,k,sat in q['intervals_us'] if lo<y<hi and k==e and not sat]
  for x,y in w:
   v=[(t,age,c) for t,age,c,k,ok,new in p['events'] if k==e and abs(y-t)<=200 and ok and not new and age<16383 and c<4095]
   if len(v)==1:
    t,age,c=v[0];pairs.append((age,c,y-t-c,x-t+age,y-x))
  print(e,len(w),len(pairs))
  for key,data in zip(['submitToCSB','callback','afterReturn','blockedAfterSubmit','wait'],zip(*pairs)):describe(key,data)
