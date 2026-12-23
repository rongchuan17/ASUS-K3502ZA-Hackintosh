from pathlib import Path
import json,sys,re,statistics as st,csv,datetime
e=Path(__file__).resolve().parents[1]/'证据';repo=e.parents[1]
def get(name):return json.loads((e/(name+'.json')).read_text())
def lines(name):return (e/(name+'.log')).read_text().splitlines()
def kv(l):return dict(re.findall(r'(\w+)=(\S+)',l))
def cmp(a,b):return round((b/a-1)*100,3)
for name,timeout in [('rate',180),('realistic',180),('old-suite',300),('size',120)]:
 z=get(name);print(name,z['rc'],z['dt'],timeout);assert not z['rc'] and z['dt']<=timeout
assert sum(l.startswith('SUSTAINED') and 'encoded=1800 errors=0' in l for l in lines('rate'))==2
assert sum(l.startswith('REALISTIC') and 'frames=1800/1800 enc_err=0 dec_frames=1800 dec_err=0' in l and 'result=PASS' in l for l in lines('realistic'))==4
for key in ('score ', 'codec='):
 scores=[kv(l) for l in lines('size') if l.startswith(key)]
 assert len(scores)==20 and all(z['errors']=='0' and z.get('decoded',z.get('encoded'))=='180' for z in scores)
old,=(repo/'07-增量诊断').glob('20261213-v9aw-*/evidence/post-reboot-native/p105-suite-native-frames.csv')
assert old.read_bytes()==(e/'old-suite.csv').read_bytes()
cases=[kv(l) for l in lines('old-suite') if l.startswith('CASE ')]
assert len(cases)==13 and sum(int(z['enc']) for z in cases)==8550 and all(z['enc']==z['dec'] and z['enc_err']==z['dec_err']=='0' and z['pts_ok']=='1' for z in cases)
print('old frame CSV identical',len(cases),8550)
for p in sorted(e.glob('m?-heavy-*.json')):
 x=json.loads(p.read_text())
 print(x['tag'],x['hit_valid_pct'],x['hit_expected_pct'],x['alt_3_1_pairs'],x['dt_p99_ms'],x['gpu_p95_ms'],x['drwait_p95_ms'],x['desktop_before'],x['desktop_after'])
 assert x['worker_full_coverage'] and x['worker_errors']==0 and x['cb_errs']==0
for p in sorted(e.glob('verify-*.json')):
 x=json.loads(p.read_text());v=x['runtime_details']
 assert v['boot_session']=='403C243B-C0D8-4C1F-8DBA-F1221DB40FFF' and v['loaded_uuid']=='CAD26ECB-2B29-3A31-848F-57FB377CAA94'
 counts={k:z for k,z in v['zero_counters'].items() if z}
 print('nonzero',counts,'current',len(v['reports']['current_boot']),'unverified',len(v['reports']['unverified']))
 assert len(v['zero_counters'])==9
 if counts or v['reports']['current_boot'] or x['runtime_status']!='PASS':print('RUNTIME FAILURE',p.name)
 print(p.name,datetime.datetime.fromtimestamp(p.stat().st_mtime),v['wake_epoch'],x['install_status'],x['runtime_status'],len(v['reports']['historical']))
for i in range(3):
 assert 'using_hw=yes' in lines('av'+str(i))[-1] and 'frames=15' in lines('av'+str(i))[-1]
 assert 'VT_V2_V3_SUMMARY fails=0' in lines('vt'+str(i))[-1] and 'WORKER_DONE' in lines('mtl'+str(i))[-1]
 assert 'q1=0' in lines('cold'+str(i))[-1] and 'q2=1 q3=1 q4=1' in lines('cold'+str(i))[-1]
if not (e/'verify-last.json').exists():sys.exit(0)
for name in ['res','all','one']:
 w=[kv(l) for l in lines(name) if l.startswith('window ')]
 print(name,len(w),'pixels',sum(int(z['px']) for z in w),'failed',sum(int(z['failed']) for z in w))
 assert len(w)==(105 if name=='res' else 3)
assert len(list(e.glob('m?-heavy-*.json')))==6
print('extended concurrency after health gate', (e/'loop.json').exists())
g=get('gen');assert len(g)==6
ds=[]
for k in ('p99_ms','elapsed_ms'):
 m=[st.median(x[s][k] for x in g) for s in ('off','on')]
 ds.append([cmp(x['off'][k],x['on'][k]) for x in g])
 print('gen',k,m,cmp(*m),ds[-1])
print('joint',sum(a<=-10 and b<=5 for a,b in zip(*ds)),'waits/timeouts', [sum(x['on'][key] for x in g) for key in ['mq_waits','mq_timeouts','mq_completed_wakes','backoffs']])
for i,x in enumerate(g):
 print('gen pair',i+1,x['order'],[(x[s]['max_ms'],x[s]['errors']) for s in ('off','on')])
print('runtime verdict',get('verify-last')['runtime_status'])
