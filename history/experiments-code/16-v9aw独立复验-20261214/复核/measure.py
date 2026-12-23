"""Split output correctness from wall time and telemetry. No writes to tested stack."""
from pathlib import Path
import sys,json,re,csv,statistics as st
from datetime import datetime
e=Path(__file__).resolve().parents[1]/'证据'
video=e/'video-retest'
old,=(e.parents[1]/'07-增量诊断').glob('20261213-v9aw-*/evidence/post-reboot-native')
series=[json.loads(t) for t in (e/'observe.jsonl').read_text().splitlines()]
def stat(a):return [min(a),st.median(a),max(a)] if a else None
print('samples',len(series),series[0]['wall'],series[-1]['wall'])
print('AC',set(x['batt'] for x in series),'thermal',set(re.sub(r'\d{4}-\d\d-\d\d [^\n]*','',x['therm']) for x in series))
print('vm', {k:stat([x['vm'][k] for x in series]) for k in series[0]['vm']})
print('gpu', {k:stat([x['xe'][k] for x in series]) for k in series[0]['xe'] if re.search('csb-sem-fix-n|rec-resets|wake-epoch|fwack-max|diag-count|perf-submits-last',k)})
for stage in ['ALL','rate1080_v3','rate1080_realistic','p105_suite','v2_size','v2_qp']:
 t=[x for x in series if stage=='ALL' or stage in x['graphics']]
 if not t:continue
 print(stage,len(t),{k:stat([sum(p[0] for p in x['graphics'][k]) for x in t if k in x['graphics']]) for k in ('WindowServer','com.apple.WebKit.GPU',stage)})
 for k in ['xe-perf-rb-submits-vcs0','xe-perf-rb-submits-rcs']:
  speeds=[(b['xe'][k]-a['xe'][k])/(datetime.fromisoformat(b['wall'])-datetime.fromisoformat(a['wall'])).total_seconds() for a,b in zip(t,t[1:])]
  print(k,stat(speeds))
for path in (e,video):
 raw=path/'hevc-v4-native-trace.csv'
 if raw.exists():
  data=list(csv.DictReader(raw.open()))
  print(path.name,'hw',len(data),sum(int(x['qp'])==51 for x in data),'equal',raw.read_bytes()==(old/raw.name).read_bytes())
for path in [old,video]:
 print(path.name)
 for f in (['03-hevc-native.txt'] if path==old else ['rate1080_v3.txt','rate1080_realistic.txt','p105_suite.txt']):
  if not (path/f).exists():continue
  for l in (path/f).read_text().splitlines():
   if l.startswith(('CASE ','REALISTIC ','SUSTAINED ')):
    d=dict(re.findall(r'(\w+)=([^ ]+)',l))
    print(*[d[k] for k in ['name','codec','target','actual','elapsed','enc_fps','fps','result','enc_err','dec_err','enc','dec','pts_ok'] if k in d])
for name,n in [('av1-1080p-8bit',60),('av1-4k-10bit',15)]:
 for mode in [0,1]:
  p=e/f'file-{name}-{mode}.txt'
  if not p.is_file():continue
  s=p.read_text()
  ref=(e.parents[1]/'15-v9av独立验收-20261213/证据'/f'{name}-1.txt').read_text()
  def frames(s):return [x for x in s.splitlines() if x.startswith('frame_sha256 ')]
  print(name,mode,s.splitlines()[:3],s.splitlines()[-1],len(frames(s)),frames(s)==frames(ref))
  assert len(frames(s))==n and frames(s)==frames(ref) and 'using_hw=yes' in s
  assert all(k+'=0' in s for k in ['callback_errors','hash_errors','submission_errors','finish','wait'])
for key,cnt,n in [('v2_size',20,180),('v2_qp',5,240)]:
 data=(video/(key+'.txt')).read_text().splitlines()
 for pref in ('codec=','score '):
  a=[dict(re.findall(r'(\w+)=(\S+)',l)) for l in data if l.startswith(pref)]
  assert len(a)==cnt and all(z['errors']=='0' for z in a)
  if pref=='codec=':
   assert all(z['hw']=='1' and int(z['encoded'])==n and all(z[k]=='0' for k in ['badPTS','badDur','badNAL','disagree']) for z in a)
  else:assert all(int(z['decoded'])==n for z in a)
  print(key,pref,len(a),n*len(a),'frames OK')
