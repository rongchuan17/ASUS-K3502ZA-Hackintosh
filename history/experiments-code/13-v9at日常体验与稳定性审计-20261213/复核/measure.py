import statistics as st,datetime as dt, json,csv,math,collections
from pathlib import Path
e=Path(__file__).resolve().parents[1]/'证据'
def read(file):return (e/file).read_text()
def lines(file):return [json.loads(s) for s in read(file+'.jsonl').splitlines()]
def tab(file):return list(csv.reader(read(file+'.csv').splitlines()))
def pct(v,q):return round(sorted(v)[math.ceil(len(v)*q)-1],3)
def stats(v):return [pct(v,q) for q in [.50,.95,.99,1]]
def bins(x):return dict(n=len(x),ms=stats(x),late60=sum(v>1000/60 for v in x),late30=sum(v>1000/30 for v in x))
def times(t):return dt.datetime.fromisoformat(t['when']).timestamp()
res={}
for file in ['desktop','quiet','stats']:
 a=lines(file)
 duration=times(a[-1])-times(a[0])
 p=next(i for i,b in a[0]['proc'].items() if b[0]=='WindowServer')
 c=[r['proc'][p] for r in a]
 r=dict(count=len(c),seconds=round(duration,3),pid=p,cpu_seconds=round(c[-1][1]-c[0][1],3),cpu_pct=round(100*(c[-1][1]-c[0][1])/duration,2),rss_kib=[c[0][2],min(i[2] for i in c),max(i[2] for i in c),c[-1][2]])
 if file!='quiet':
  u=[k for k in a[0]['stats'] if 'Utilization' in k]
  assert len(u)==8
  r.update(util_counts=collections.Counter(s['stats'][k] for s in a for k in u),el_blocks_delta=a[-1]['xe']['xe-rcs-single-el-blocks']-a[0]['xe']['xe-rcs-single-el-blocks'],sample_ms=stats([s['sample_ms'] for s in a]))
 res[file]=r
data=list(csv.DictReader(read('load.csv').splitlines()))
for p in ['1','2']:
 rows=[{k:float(v) for k,v in t.items()} for t in data if t['phase']==p]
 assert all(x['gpu_end']>=x['gpu_start']>0 and x['finish']>x['submit']>0 and 0<=x['x']<1 for x in rows)
 spans=[(x['gpu_end']-x['gpu_start'])*1000 for x in rows]
 r=dict(n=len(rows),samples=sum(rows[0]['wall']+.25<times(x)<rows[-1]['wall']-.25 for x in lines('stats')),distinct=len({x['x'] for x in rows}),total_ms=round(sum(spans),2),gpu_ms=stats(spans),under_10us=sum(x<.01 for x in spans),host_ms=stats([(r['finish']-r['submit'])*1000 for r in rows]))
 res['load'+p]=r
a=tab('ci-diff')
assert len(a)==32 and all(not int(r[5]) and not int(r[6]) and not int(r[7]) for r in a)
res['ci_accuracy']=dict(n=len(a),pixels=sum(int(r[4]) for r in a),peak=max(int(r[8]) for r in a))
both=[]
for test in ['forward','reverse']:
 a=tab('ci-'+test)
 assert len(a)==324
 for w in ['960','1920','2880']:
  for op in ['0','1','2','3']:
   r=[v for v in a if v[1]==w and v[3]==op and int(v[4])>=3];assert len(r)==24
   both.extend(r)
for w in ['960','1920','2880']:
 for op in ['0','1','2','3']:
  r=[v for v in both if v[1]==w and v[3]==op]
  res['image_'+w+'_'+op]=dict(**bins([float(x[8]) for x in r]),encode=stats([float(x[5]) for x in r]),wait=stats([float(x[7]) for x in r]))
a=tab('preview');assert len(a)==342
for k in ['0','1','2']:
 b=[r for r in a if r[2]==k and r[0]=='time' and 3<=int(r[3])<51]
 diff=[r for r in a if r[2]==k and r[0]=='diff']
 assert len(b)==96 and len(diff)==6 and all(int(r[8])<int(r[9]) for r in diff)
 v=[float(r[6]) for r in b]
 res['preview'+k]=dict(**bins(v),first50=pct(v[:48],.5),second50=pct(v[48:],.5),peak=max(int(r[5]) for r in diff),above3=sum(int(r[6]) for r in diff),above3pct=round(100*sum(int(r[6]) for r in diff)/(6*1920*1080),4),mean_error=round(sum(int(r[4]) for r in diff)/(6*1920*1080*4),4))
frames=json.loads(read('frames.json'))
res['totals']={k:sum(x[k] for x in frames['runs'].values()) for k in ['ticks','submitted','zero']}
pairs=[]
for fname in e.glob('present*.csv'):
 a=[{k:float(x) for k,x in r.items()} for r in csv.DictReader(l for l in fname.read_text().splitlines() if l[0]!='#') if r['phase']=='2']
 b=[r for r in a if r['tick']>=a[0]['tick']+.5 and r['tick']<=a[-1]['tick']-.1 and r['shown']>0]
 for i,j in zip(b,b[1:]):pairs.append([round((j[k]-i[k])*120) for k in ['tick','submit','completed','shown','callback']])
assert len(pairs)==frames['0.5']['bufAll_60']['gaps']
res['pacing']=dict(pairs=len(pairs),tick2=sum(x[0]==2 for x in pairs),submitted2=sum(x[1]==2 for x in pairs),completed2=sum(x[2]==2 for x in pairs),completed2_but_shown_other=sum(x[2]==2 and x[3]!=2 for x in pairs),callback_matches=sum(x[3]==x[4] for x in pairs))
print(json.dumps(res,indent=2))
