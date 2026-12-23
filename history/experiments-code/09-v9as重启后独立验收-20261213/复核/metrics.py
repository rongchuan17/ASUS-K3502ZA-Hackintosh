from pathlib import Path
import statistics as st,json
o=Path(__file__).resolve().parents[1]
e=o/'证据'
c=o.parent/'07-增量诊断/20261213-v24-四项核心与性能修复候选'
def load(p):return json.loads(p.read_text())
j=load(c/'post-reboot-verify.json')
keys=list(j['safety_counter_deltas'])
assert len(keys)==18 and not any(j['safety_counter_deltas'].values())
snap=sorted([load(i) for i in [e/'before.json', *e.glob('after-*.json')]],key=lambda v:v['time'])
assert len({i['boot'] for i in snap})==1
audit=[]
for t in snap:
 a=t['gpu']
 audit.append(dict(time=t['time'],ac=t['power'],nonzero={k:a[k] for k in keys if a[k]!=0},max_wait_us=a['xe-fwack-max-wait-us'],hws_skips=a['xe-csb-pointer-hws-skips'],blocked=t['xepm']['rcs_single_el_blocks'],single=t['xepm']['rcs_single_el'],reset=t['trace']['asus-gpu-reset-v1']['next'],ui=t['trace']['asus-ui-timeout-v1']['next'],reports=t['reports_since_boot'],batch=t['trace']['asus-bcs-batch-v8']['next'],frozen=t['trace']['asus-bcs-wake-source-v1']['frozen']))
results={'keys':keys,'samples':audit,'delta':{k:snap[-1]['gpu'][k]-snap[0]['gpu'][k] for k in keys}}
for file,prefix in [('paired','pair'),('long','long'),('limits','limit')]:
 if not (e/(file+'.json')).exists():continue
 r=load(e/(file+'.json'))['rows']
 for i,t in enumerate(r):
  lines=(e/f'{prefix}{i}.csv').read_text().splitlines()
  f=[list(map(float,line.split(',')[2:])) for line in lines if line.startswith('F,')]
  assert len(f)==t['fg_frames'] and t['over16ms']==sum(a[-1]-a[0]>16.67 for a in f)
  assert abs(sorted(a[-1]-a[0] for a in f)[int(.99*len(f))]-t['p99_ms'])<.001
  assert (t['total_submits']-t['fg_frames'])%3==0
  t.update(heavy_shader=t['worker']+(t['total_submits']-t['fg_frames'])/3,background=t['sum']-t['fg_frames'],rate=t['sum']/t['duration'],background_rate=(t['sum']-t['fg_frames'])/t['duration'])
 def mt(n):
  s=[t for t in r if t['pace']==n]
  m={k:round(st.median(t[k] for t in s),3) for k in s[0]}
  m.update(total_timeouts=sum(t['mq_timeouts'] for t in s),total_waits=sum(t['mq_waits'] for t in s),total_errors=sum(t['errors'] for t in s))
  return m
 med={int(v):mt(v) for v in sorted({t['pace'] for t in r})}
 def delta(a,b):
  return {k:round(100*(b[k]/a[k]-1),2) for k in ['sum','worker','background','heavy_shader','rate','background_rate','p50_ms','p99_ms','over_pct']}
 pairs=[]
 for i in range(0,len(r),len(med)):
  block=sorted(r[i:i+len(med)],key=lambda t:t['pace'])
  pairs.append({n:delta(block[0],b) for n,b in enumerate(block) if n})
 results[file]=dict(med=med,relative={n:delta(med[0],b) for n,b in med.items() if n},pairs=pairs)
print(json.dumps(results,indent=2))
