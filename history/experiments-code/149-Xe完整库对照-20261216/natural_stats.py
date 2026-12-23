import json,sys,collections,statistics as st
def stats(a):
 a=sorted(a)
 return [st.median(a),a[int(.95*len(a))],max(a)] if a else []
ds=[json.load(open(n+'.json')) for n in sys.argv[1:]]
for d in ds:
 assert d['session']==ds[0]['session'] and not d['issues'] and not d['rare']['faultCount']
 print(d['time'],d['gt1']['changed'])
for eng in ['rcs','ccs','bcs']:
 print(eng,[ds[-1]['counters']['q1-'+eng+'-'+k]-ds[0]['counters']['q1-'+eng+'-'+k] for k in ['le1','le3','le5','le50','over50','lost']])
last=0;sel={};ev=[]
for d in ds[1:]:
 p=d['phase'];print(p['events'][0][0],p['events'][-1][0])
 ev.extend(x for x in p['events'] if x[0]>last)
 last=p['events'][-1][0]
 for r in d['q6']['rows']:
  if r[0] in sel:assert r==sel[r[0]]
  sel[r[0]]=r
for eng in ['rcs','ccs','bcs']:
 a=[x for x in ev if x[3]==eng]
 print(eng,len(a),stats([x[1] for x in a]),stats([x[2] for x in a]),sum(x[5] for x in a))
print('Q6',len(sel),collections.Counter((x[2],x[4]) for x in sel.values()),stats([x[6] for x in sel.values() if x[6]!=None]))
