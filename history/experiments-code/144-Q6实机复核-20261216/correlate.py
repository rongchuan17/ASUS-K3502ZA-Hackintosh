import json,sys,collections,statistics as st
rows={};events={}
for f in sys.argv[1:]:
 d=json.load(open(f+'.json'))
 assert d['session']==json.load(open('boot.json'))['session'] and not d['issues'] and not d['rare']['faultCount']
 for x in d['q6']['rows']:rows[x[0]]=x
 for t,u,c,h,v,o in d['phase']['events']:
  if h=='rcs' and v and not o and u<16383 and c<4095:events[t]=(u,c)
for i,x in sorted(rows.items()):
 if x[4]!='no_credit_unprobed' or i+1 not in rows:continue
 y=rows[i+1];delta=y[1]-x[1]
 if delta<1000:continue
 e=[(t-u-x[1],u,c,y[1]-t) for t,(u,c) in events.items() if -5<=t-u-x[1]<150 and t<=y[1]+5]
 print(i,x[1],x[3],y[4],delta,e)
