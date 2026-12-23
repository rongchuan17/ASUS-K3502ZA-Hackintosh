from pathlib import Path
import json,datetime as dt
def read(f):return json.loads(Path(f+'.json').read_text())
def compare(a,b):
 a,b=read(a),read(b)
 assert a['session']==b['session'] and not(a['issues'] or b['issues'])
 t=(dt.datetime.fromisoformat(b['time'])-dt.datetime.fromisoformat(a['time'])).total_seconds()
 d=lambda k:b['counters'][k]-a['counters'][k]
 return [t,d('perf-rb-submits-rcs'),d('perf-rb-submits-bcs'),sum(d('q1-rcs-'+k) for k in ['le5','le50','over50']),d('q1-rcs-le50'),d('q1-rcs-over50'),d('q1-peerqueued'),d('q1-peerscan')]
for group in ['desk','display','load']:
 if group=='desk':r=[compare('desk%d'%i,'desk%d'%(i+1)) for i in range(3)]
 else:r=[compare(n+'-before',n+'-after') for n in (['8c','9c'] if group=='display' else ['4C','5C','6C','7C'])]
 s=[sum(v) for v in zip(*r)]
 print(group,s,'per second',*[round(v/s[0],2) for v in s[1:]])
