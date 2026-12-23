"""Independent assertions on live samples and result files. Reports negative results rather than replacing them."""
from pathlib import Path
import re,sys,json,statistics as st,csv,datetime as dt
f=Path(__file__).resolve().parent;e=f.parent/'证据'
c,=(f.parents[1]/'07-增量诊断').glob('20261213-v9aw-*')
def load(p):return json.loads(p.read_text())
def lines(name):return [json.loads(x) for x in (e/name).read_text().splitlines()]
def read(s):return load(e/(s+'.json'))
d=read('02-metal-crossstack')
assert len(d['results'])==47 and not d['failures'] and all(x['rc']==0 for x in d['results'])
txt=(e/'02-metal-crossstack.txt').read_text()
assert txt.count('DEPTHFIX layouts=1 states=1 installed=1 guard_failed=0')==19
px=re.findall(r'DEPTH distribution .*?good=(\d+).*?pixels=(\d+)',txt)
assert len(px)>=15 and all(i==j for i,j in px)
print('depth/stencil',len(px),sum(int(x) for x,_ in px))
counts={}
for name in 'edges black red prefill mipcheck managed'.split():
 text=txt.split('=== metal:'+name+' (')[1].split('===',1)[1].split('===')[0].strip()
 rows=list(csv.DictReader(text.splitlines()))
 keys=[key for key in rows[0] if 'bad' in key]
 assert len(keys)==2 and all(int(row[k])==0 for row in rows for k in keys)
 counts[name]=len(rows)
print('pixel rows',counts)
def r15(text):
 rows=[dict((k,int(v)) for k,v in re.findall(r'(\w+)=(\d+)',x)) for x in text.splitlines() if x.startswith('window ')]
 return [len(rows),sum(r['drains']<16 for r in rows),sum(r['failed']+r['px']+r['skips'] for r in rows),sum(r['throttle'] for r in rows)]
print('R15 count under16 errors throttles')
for path in (c/'evidence/post-reboot-native/02-metal-crossstack.txt',e/'02-metal-crossstack.txt',e/'res5.txt'):
 if not path.exists():continue
 print(path.name,r15(path.read_text()),re.findall(r'PART1_BCS_RCS[^\n]*',path.read_text())[:1])
r=read('live-recalc')
print('cadence',sum(z['shown'] for z in r['cadence']),sum(z['dr'] for z in r['cadence']),sum(z['submit'] for z in r['cadence']))
assert len(r['cadence'])==9 and sum(bool(z['work']) for z in r['cadence'])==6
assert all(x[2]==x[3] for x in r['ab']['p99_sample'])
assert len(load(e/'sandbox.txt')['deployment'])==10 and len(load(e/'sandbox.txt')['health'])==5
old=load(c/'evidence/p204-soak-180s.json');print('old soak',dt.datetime.fromtimestamp(old['checkpoints'][0]['wall']),old['total_elapsed_s'],len(old['cycles']),old['delta_zero_ok'],old['new_reports'])
orig=c/'evidence/post-reboot-native'
part=(e/'p105-suite-native-frames.csv').read_bytes().splitlines(keepends=True)
full=(orig/'p105-suite-native-frames.csv').read_bytes().splitlines(keepends=True)
n=sum(x.endswith(b'\n') for x in part)
print('partial rows matching expected',n-1,part[:n]==full[:n],'remainder',part[n:])
print('first hevc trace equal',(e/'hevc-v4-native-trace.csv').read_bytes()==(orig/'hevc-v4-native-trace.csv').read_bytes())
video=e/'video-retest'
if 'hevc' in r:
 print('p105',len(r['hevc']),sum(x['frames'] for x in r['hevc'].values()),'failures',[k for k,z in r['hevc'].items() if not z['ok']])
 print('identical output frame sizes and pts',(video/'p105-suite-native-frames.csv').read_bytes()==(c/'evidence/post-reboot-native/p105-suite-native-frames.csv').read_bytes())
 print('identical hw trace',(video/'hevc-v4-native-trace.csv').read_bytes()==(c/'evidence/post-reboot-native/hevc-v4-native-trace.csv').read_bytes())
if not (e/'last-state-system.txt').exists():sys.exit(0)
states=[]
for p in sorted(e.glob('*.json')):
 a=load(p)
 if isinstance(a,dict) and 'gpu' in a and 'trace' in a:states.append(a)
mix=lines('mixed2-states.jsonl');jobs=lines('mixed2.jsonl')
states=sorted(states+mix,key=lambda x:x['time'])
counters=read('verify-start')['runtime_details']['zero_counters']
assert len(counters)==9
assert len(set(z['boot'] for z in states))==1
print('samples',len(states),'checkpoints',len(mix),'begins',states[0]['time'],'ends',states[-1]['time'])
maxima={k:max(z['gpu'][k] for z in states) for k in list(counters)+['xe-wake-epoch','xe-wake-cross-epoch-timeout-count']}
print('maxima',maxima)
assert not any(maxima.values()) and not any(z['reports_since_boot'] for z in states)
assert all(z['trace'][k]['next']==0 for z in states for k in ['asus-gpu-reset-v1','asus-ui-timeout-v1'])
assert all(read('verify-'+name)['runtime_status']=='PASS' and read('verify-'+name)['install_status']=='PASS' for name in ['start','end','final','close','finish','last'])
a=read('verify-last')['runtime_details']
assert a['boot_session']==read('verify-start')['runtime_details']['boot_session']
assert not a['reports']['current_boot'] and not a['reports']['unverified']
run_sec=float((e/'mix2.log').read_text().splitlines()[-1].split()[-1])
assert run_sec>=180 and len(mix)==len(jobs)+1
for job in jobs:
 rr=job['rows']
 assert len(rr)==5 and all(z['rc']==0 for z in rr)
 assert all(mark in z['output'] for mark,z in zip(['WORKER_DONE','using_hw=yes','VT_V2_V3_SUMMARY fails=0','failedCases=0','RESULT=PASS'],rr))
print('mixed',len(jobs),run_sec,'seconds',len(jobs)*5,'programs')
print('WS range(KiB, %)',[(min(a),max(a)) for a in [[float(x['ws'][0][i]) for x in mix if x['ws']] for i in (1,0)]])
print('3-way',len(read('concurrency')),sum(z['rc']!=0 for z in read('concurrency')))
print('pair readings')
for i in range(4):
 for unit in ('foreground','worker'):
  log=(e/(unit+'-'+str(i)+'.txt')).read_text()
  print(i,unit,*re.findall(r'(?:mq_waits|mq_timeouts|backoffs|wait_max_ns)=(\d+)',log))
pre=load(c/'evidence/post-reboot-native/06-finalize-after.json')
print('original boot',pre['boot_session'])
print('review completed')
