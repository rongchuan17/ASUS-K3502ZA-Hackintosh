from pathlib import Path
import csv,json,statistics as st,re,math
f=Path(__file__).resolve().parent;e=f.parent/'证据'
src,=(f.parents[1]/'07-增量诊断').glob('20261213-v9aw-*/evidence/post-reboot-native')
def load(p):return json.loads(p.read_text())
def pct(a,q):return sorted(a)[math.floor(q*(len(a)-1))]
def ab(p):
 d=load(p);r=d['long_rows'];g=d['fix_rows'];n=d['pairs']
 assert len(r)==len(g)==n*2 and not any(x['errors'] for x in r+g) and all(x['bg_draws']==7350 for x in g)
 def compare(a,key):
  x,y=[[next(row[key] for row in a if row['pair']==pair and row['pace']==k) for pair in range(n)] for k in (0,1)]
  v,w=st.median(x),st.median(y)
  pairs=[(b/a-1)*100 for a,b in zip(x,y)]
  return {'off':round(v,4),'on':round(w,4),'change':round(100*(w/v-1),4),'pairs':[round(z,4) for z in pairs],'paired':round(st.median(pairs),4)}
 q={k:compare(r,k) for k in ['p50_ms','p95_ms','p99_ms','fg_frames','worker_frames','over16ms']}
 q['fixed']=compare(g,'elapsed_ms')
 q['fixed_fg99']=compare(g,'p99_ms')
 q['joint']=sum(x<=-10 and y<=5 for x,y in zip(q['p99_ms']['pairs'],q['fixed']['pairs']))
 q['defaults']={k:sum(row[k] for row in r if row['pace']) if all(k in row for row in r) else None for k in ('mq_waits','mq_timeouts','mq_backoffs')}
 if p.parent==e:
  samples=[]
  for i,row in enumerate(r):
   a=[[float(x) for x in l.split(',')[2:]] for l in (e/('raw-pace-%02d.txt'%i)).read_text().splitlines() if l.startswith('F,')]
   assert len(a)==row['fg_frames']
   s=sorted(a,key=lambda x:x[-1]-x[0])[int(.99*len(a))]
   samples.append([i,row['pace'],row['p99_ms'],round(s[-1]-s[0],3)]+[round(y-x,3) for x,y in zip(s,s[1:])])
  q['p99_sample']=samples
 print(p.name,q['p99_ms'],q['fixed'],q['joint'])
 return q
def cadence(p):
 d=load(p);res=[]
 for v in d['runs']:
  raw=list(csv.DictReader((p.parent/'cadence'/(v['tag']+'.csv')).open()))
  assert len(raw)==v['submitted'] and v['cb_errs']==0
  show=[r for r in raw if float(r['presented_t'])>0]
  assert len(show)==v['shown']
  gaps=[(float(b['presented_t'])-float(a['presented_t']))*1000 for a,b in zip(show,show[1:])]
  tick=[(float(a['presented_t'])-float(a['host_t']))*1000 for a in show]
  nonpositive=sum(x<=0 for x in gaps)
  gaps=[x for x in gaps if x>0]
  assert abs(len(gaps)-v['intervals'])<=1
  pct2=100*sum(abs(g-2*v['period_ms'])<=2.2 for g in gaps)/len(gaps)
  assert abs(pct2-v['hit_pct'])<.07
  hist=[round(g/v['period_ms']) for g in gaps]
  r=dict(tag=v['tag'],hit=v['hit_pct'],shown=len(show),nonpositive=nonpositive,submit=len(raw),dr=v['unsubmitted_or_dropped'],expect=round(v['sec']*60),p99=v['dt_p99_ms'],lag50=v['lag_p50_ms'],tick50=round(st.median(tick),3),tick95=round(pct(tick,.95),3),fps=round(len(show)/v['sec'],2),wait=v['drwait_p95_ms'],pre=v['pregpu_p95_ms'],one=hist.count(1),three=hist.count(3),slip=sum((a,b)==(3,1) for a,b in zip(hist,hist[1:])),four=sum(h>=4 for h in hist),work=v.get('worker_full_coverage'),worker_sec=v.get('worker_actual_sec'),batches=v.get('worker_batches'))
  print(r['tag'],*[r[k] for k in 'hit shown dr p99 lag50 tick50 one three slip four work'.split()])
  res.append(r)
 return res
def rate(p):
 out={}
 lines=(p/'03-hevc-native.txt').read_text().splitlines()
 reports={x.split()[1].split('=')[1]:dict(re.findall(r'(\w+)=([^ ]+)',x)) for x in lines if x.startswith('CASE ')}
 rows=list(csv.DictReader((p/'p105-suite-native-frames.csv').open()))
 for name,v in reports.items():
  a=[r for r in rows if r['case']==name]
  sec=int(v['secs']);target=float(v['target_kbps'])
  assert len(a)==int(v['enc'])==int(v['dec'])==sec*30
  assert [int(r['frame']) for r in a]==list(range(len(a)))
  assert all(abs(float(r['pts_s'])-i/30)<.0001 for i,r in enumerate(a))
  assert v['enc_err']==v['dec_err']=='0' and v['pts_ok']=='1'
  rates=[sum(int(r['bytes']) for r in a[i:i+30])*.008 for i in range(0,len(a),30)]
  start=10 if sec>=30 else (sec//3 if sec>=12 else 0)
  avg,steady=st.mean(rates),st.mean(rates[start:])
  assert abs(float(v['actual_kbps'])-avg)<.006 and abs(float(v['steady_kbps'])-steady)<.006
  phases=[st.mean(rates[i+2:i+10]) for i in [0,10,20]] if name.startswith('dyn') else []
  ok=all(abs(val/t-1)<=.15 for val,t in (zip(phases,[4000,1500,4000]) if phases else [(avg,target),(steady,target)]))
  z=dict(frames=len(a),avg=round(avg,3),steady=round(steady,3),max=round(max(rates),3),min=round(min(rates),3),over=sum(r>target*1.15 for r in rates),PSNR=v['psnr_avg'],minPSNR=v['psnr_min'],phases=[round(v,3) for v in phases],ok=ok)
  print(name,z)
  out[name]=z
 assert len(out)==13
 return out
for tag,folder in [('receipt',src),('live',e)]:
 d={}
 for p in (sorted(folder.glob('04*.json')) if tag=='receipt' else [e/'ab.json']):
  if p.is_file():d[p.stem]=ab(p)
 if (folder/'05-cadence-native.json').exists():d['cadence']=cadence(folder/'05-cadence-native.json')
 video=folder/'video-retest' if (folder/'video-retest/03-hevc-native.json').is_file() else folder
 if (video/'03-hevc-native.json').exists():d['hevc']=rate(video)
 (e/(tag+'-recalc.json')).write_text(json.dumps(d,indent=2))
