from pathlib import Path
import statistics as st,json,math,csv
f=Path(__file__).resolve().parent;e=f.parent/'证据';c,=(f.parents[1]/'07-增量诊断').glob('20261213-v9av-*/evidence')
def load(p):return json.loads(p.read_text())
def pct(a):return round(sorted(a)[math.ceil(len(a)*.99)-1],3)
def compare(name,rows,fields):
 a,b=[[r for r in rows if int(r['pace'])==k] for k in (0,1)]
 assert len(a)==len(b) and all(not r.get('errors') for r in rows)
 print(name,len(a),'pairs')
 for key in fields:
  x,y=[st.median([r[key] for r in g]) for g in (a,b)]
  print(key,round(x,4),round(y,4),round(100*(y/x-1),2) if x else None)
 if 'worker' in fields:
  print('timeouts / waits',sum(r['mq_timeouts'] for r in b),sum(r['mq_waits'] for r in b))
 for i in range(0,len(rows),2):
  x,y=sorted(rows[i:i+2],key=lambda r:r['pace'])
  assert x['pace']==0 and y['pace']==1
  k='p99_ms' if 'worker' in fields else 'elapsed_ms'
  print('pair',i//2+1,k,x[k],y[k],round((y[k]/x[k]-1)*100,2))
def analyze(name,rows,fix):
 for i,r in enumerate(rows):
  r['combined']=r['worker']+r['total_submits']
  r['heavy']=r['worker']+(r['total_submits']-r['fg_frames'])/3
  r['late']=r['over16ms']/r['fg_frames']*100
  if name!='live':continue
  samples=[[float(v) for v in l.split(',')[2:]] for l in (e/f'pace-{i}.txt').read_text().splitlines() if l.startswith('F,')]
  assert len(samples)==r['fg_frames']
  for j,k in enumerate(['prep','commit','wait','gpu','callback']):
   r[k]=pct([s[j+1]-s[j] for s in samples])
  r['total99']=pct([s[5]-s[0] for s in samples])
  r['slowest']=round(max(s[5]-s[0] for s in samples),3)
  r['negative_gap']=sum(s[3]<s[2] for s in samples)
  print(i,int(r['pace']),*[r[k] for k in ('prep','commit','wait','gpu','callback','total99','slowest','negative_gap')])
 compare(name,rows,['p99_ms','fg_frames','worker','late','combined','heavy']+(['prep','commit','wait','gpu','callback','total99'] if name=='live' else []))
 if fix:compare(name+' fixed',fix,['elapsed_ms','fg_frames','p99_ms'])
 if name=='live':(e/'latency.json').write_text(json.dumps(rows,indent=2))
d=load(c/'post-reboot-ab-v412.json');analyze('receipt',d['long_rows'],d['fix_rows'])
if (e/'ab-12s-v412.json').exists():
 analyze('live',load(e/'ab-12s-v412.json')['rows'],load(e/'ab-fixed-v412.json')['rows'] if (e/'ab-fixed-v412.json').exists() else [])
if (e/'second-fixed-v412.json').exists():
 a2=load(e/'second-12s-v412.json');b2=load(e/'second-fixed-v412.json')
 analyze('extra',a2['rows'],b2['rows'])
 analyze('pooled',load(e/'ab-12s-v412.json')['rows']+a2['rows'],load(e/'ab-fixed-v412.json')['rows']+b2['rows'])
