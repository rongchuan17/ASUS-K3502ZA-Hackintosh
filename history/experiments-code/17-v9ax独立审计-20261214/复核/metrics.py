import re,json,statistics as st,csv,sys,math
from pathlib import Path
from fractions import Fraction
f=Path(__file__).resolve().parent;e=f.parent/'证据';base=f.parents[1];inc=base/'07-增量诊断'
c,=inc.glob('20261214-v9ax-*');v=c/'evidence';n=v/'post-reboot-native'
def read(p):return json.loads(p.read_text())
def get(key):return read(next(n.glob(key+'-*.json')))
def kv(line):return dict(re.findall(r'(\w+)=([^\s]+)',line))
def rows(path):return list(csv.DictReader(path.open()))
def delta(a,b):return round((b/a-1)*100,3)
def check_metal():
 d=get('02')
 print('metal result count',len(d['results']),d['total_steps'],d['passed_steps'],d['failures'])
 assert all(x['rc']==0 and x['ok'] for x in d['results'])
 log=(n/'02-metal-video-native.log').read_text()
 windows=[kv(l) for l in log.splitlines() if l.startswith('window ')]
 assert len(windows)==105 and len({(x['round'],x['N'],x['idx']) for x in windows})==105
 print('drains min',min(int(x['drains']) for x in windows),'bad',sum(int(x['drains'])<16 for x in windows),'errors',sum(int(x[k]) for x in windows for k in ('px','failed','skips')))
 for name,src in [('stage',v/'full-suite/full-suite-raw.log'),('original',n/'02-metal-video-native.log'),('audit',e/'res.log'),('one_large',e/'one.log'),('all_large',e/'all.log')]:
  if src.is_file():
   w=[kv(l) for l in src.read_text().splitlines() if l.startswith('window ')]
   if w:print(name,len(w),'windows throttled',sum(int(x['throttle'])>0 for x in w),{k:sum(int(x[k]) for x in w) for k in ('throttle','dep_throttle','bypass','drains','skips','ok','px','failed')},'under',sum(int(x['drains'])<16 for x in w))
 px=[kv(l) for l in log.splitlines() if l.startswith('DEPTH distribution')]
 assert len(px)==17 and all(x['good']==x['pixels'] for x in px)
 print('depth+stencil',len(px),sum(int(x['good']) for x in px))
 path=inc/'20261201-AV1硬解适配/05-AV1显示隔离/samples'
 for block in log.split('=== video:')[1:]:
  name=block.split()[0];part=block.split('\n===')[0]
  h=re.findall(r'frame_sha256 pts=(-?\d+/\d+) ([a-f0-9]{64})',part)
  expected=[l.split()[-1] for l in (path/(name+'.software.framehash')).read_text().splitlines() if l.startswith('0,')]
  assert expected and [x[1] for x in sorted(h,key=lambda x:Fraction(x[0]))]==expected
  assert len(set(Fraction(x[0]) for x in h))==len(h) and 'using_hw=yes' in part
  assert all(k+'=0' in part for k in ('callback_errors','hash_errors','submission_errors','finish','wait'))
  print(name,len(h),'match')
def video():
 for source,raw in [(v/'p105/p105-v2-frames.csv',v/'p105/p105-v2-raw.log'),(n/'03-p105-v2-frames.csv',n/'03-p105-native.log')]:
  data=rows(source)
  print('video',source.name,len(data))
  lines=raw.read_text().splitlines()
  cases=[kv(x) for x in lines if x.startswith('CASE ')]
  assert len(cases)==len(set(x['name'] for x in cases))==13
  for x in cases:
   tag=x['name'];a=[z for z in data if z['case']==tag];sec=int(x['secs'])
   assert len(a)==sec*30==int(x['enc']) and int(x['dec'])==(len(a) if x['mode']=='enc_dec' else 0)
   assert x['pts_ok']=='1' and x['enc_err']==x['dec_err']=='0'
   assert all(int(row['frame'])==i and abs(float(row['pts_s'])-i/30)<.0001 and int(row['bytes'])>0 for i,row in enumerate(a))
   kbps=[sum(int(w['bytes']) for w in a[j:j+30])*.008 for j in range(0,len(a),30)]
   avg=st.mean(kbps);steady=st.mean(kbps[10 if sec>=30 else sec//3 if sec>=12 else 0:])
   assert abs(avg-float(x['actual_kbps']))<.006 and abs(steady-float(x['steady_kbps']))<.006
   phases=[st.mean(kbps[j+2:j+10]) for j in (0,10,20)] if tag.startswith('dyn') else []
   ok=all(abs(z/t-1)<=.15 for z,t in (zip(phases,[4000,1500,4000]) if phases else [(avg,float(x['target_kbps'])),(steady,float(x['target_kbps']))]))
   rt=[int(kv(l)['rt_done']) for l in lines if l.startswith('SEG '+tag+' ')] if int(x['rt']) else []
   print(tag,round(avg,3),round(steady,3),ok,'max',round(max(kbps),2),x['tot_fps'],phases,rt)
  assert sum(int(x['enc']) for x in cases)==len(data)
 print('same frame CSV',(v/'p105/p105-v2-frames.csv').read_bytes()==(n/'03-p105-v2-frames.csv').read_bytes())
def pair():
 for x in [read(v/'p104-ab-12pairs.json'),get('04')]:
  print('pairs',x['schema'])
  def calc(data,*keys):
   def val(p,s):
    y=p[s]
    for k in keys:y=y[k]
    return y
   a,b=[st.median(val(p,s) for p in data) for s in ('off','on')]
   ds=[delta(val(p,'off'),val(p,'on')) for p in data]
   print(keys,a,b,delta(a,b),st.median(ds),ds)
   return ds
  aa=x['pair_raw'];ff=x['fixed_raw'];gg=x['gen_summary']['pairs_raw']
  assert len(aa)==len(ff)==12 and len(gg)==6
  for z in ['p50_ms','p95_ms','max_ms']:calc(aa,'fg',z)
  calc(aa,'wk','frames')
  for name,z in [('pair',aa),('gen',gg)]:
   wx=[p['on']['wk'] if name=='pair' else p['on'] for p in z]
   print(name,'wait/timeouts/completed/backoffs',[sum(p[k] for p in wx) for k in ['mq_waits','mq_timeouts','mq_completed_wakes','backoffs']])
   r=calc(z,*(['fg','p99_ms'] if name=='pair' else ['p99_ms']))
   g=calc(ff if name=='pair' else gg,'elapsed_ms')
   print('joint',sum(a<=-10 and b<=5 for a,b in zip(r,g)),'elapsed>5',sum(b>5 for b in g))
def cadence():
 for tag,data,path in [('stage',read(v/'cadence-v4/cadence-v4-results.json')['runs'],v/'cadence-v4'),('native',get('05')['runs'],n),('audit',[read(p) for p in sorted(e.glob('m*-heavy-*.json'))],e)]:
  prints=[]
  for x in data:
   a=rows(path/x['csv']);p=float(x['period_ms'])
   ts=[float(z['presented_t']) for z in a if float(z['presented_t'])>0]
   gaps=[1000*(b-a) for a,b in zip(ts,ts[1:])]
   hits=sum(abs(z-2*p)<=2.2 for z in gaps);valid=sum(z>0 for z in gaps)
   assert len(a)==x['submitted'] and len(ts)==x['shown'] and valid==x['valid_intervals']
   alt=sum((abs(a-3*p)<=2.5 and abs(b-p)<=2.5) or (abs(a-p)<=2.5 and abs(b-3*p)<=2.5) for a,b in zip(gaps,gaps[1:]))
   prints.append((hits/valid*100,hits/(x['expected_60hz']-1)*100,hits/1799*100))
   print(x['tag'],len(a),len(ts),x['expected_60hz'],[round(t,3) for t in prints[-1]],'diffHits,Alt',hits-x['hit_2x'],alt-x['alt_3_1_pairs'],'CB',x['cb_errs'],'worker',x.get('worker_actual_sec'),x.get('worker_errors'),'span',round(ts[-1]-ts[0],3))
  print(tag,len(data),[sum(x>=95 for x in z) for z in zip(*prints)])
def storm():
 for tag in ('con0','con1','con2','four'):
  x=read(e/(tag+'.json'));print(tag,[round(z['dt'],4) for z in x['items']],round(x['all'],4),round(x['firstlast'],4))
 ss=[[kv((e/f'storm-{i}-{k}.log').read_text()) for i in range(6)] for k in (1,0)]
 for i,row in enumerate(ss):
  assert all(z['hevc_frames']=='150' and z['hevc_err']=='0' and int(z['bcs_drains'])>0 and int(z['synctex_drains'])==(int(z['bcs_drains']) if i else 0) for z in row)
 for k in ['hevc_fps','hevc_ms','bg_avg_gpu_ms','bg_avg_wall_ms','bg_frames']:
  a,b=[[float(z[k]) for z in zlist] for zlist in ss];old,new=map(st.median,(a,b));print(k,a,b,old,new,delta(old,new),[delta(x,y) for x,y in zip(a,b)])
for call in sys.argv[1:] or ['check_metal','video','pair','cadence','storm']:globals()[call]()
