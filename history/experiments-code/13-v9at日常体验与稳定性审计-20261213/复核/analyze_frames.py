from presentation import analyze,pct,delta,e
import statistics as st
from collections import Counter
import json,csv,re
def data(file):
 lines=file.read_text().splitlines()
 hdr=next(l for l in lines if l.startswith('# n='))
 head=re.search('n=(\\d+) done=(\\d+) handlers=(\\d+) nil=0 bg_error=0',hdr)
 assert head and len(set(head.groups()))==1 and 'max=120 scale=2.0' in lines[0]
 rows=[{k:float(v) for k,v in r.items()} for r in csv.DictReader(l for l in lines if l[0]!='#')]
 assert sum(bool(r['submit']) for r in rows)==int(head[1]) and all(r['status']==4 and r['completed'] and r['callback'] for r in rows if r['submit'])
 return rows
def combined(items,skip=.5):
 tick=[];sub=[];gaps=[];content=[];lag=[];post=[];wait=[];main=[];complete=[];gpu=[];eligible=0;request=0;gone=0;missing=0;glitches=0;commands=0
 for name,p in items:
  part=[r for r in raw[name] if r['phase']==p]
  rows=[r for r in part if r['tick']>=part[0]['tick']+skip and r['tick']<=part[-1]['tick']-.1]
  half=name.startswith('timed') or (name.startswith('present') and p in (2,4)) or name.startswith('repeat')
  tick.extend(delta([r['tick'] for r in rows]))
  expected={int(r['seq'])//(2 if half else 1) for r in rows if not half or int(r['seq'])%2==0}
  eligible+=len(expected)
  seen={};stamps=[]
  for r in rows:
   if not r['submit']:continue
   request+=1
   if not r['shown']:gone+=1;continue
   stamps.append(r['shown'])
   idx=int(r['seq'])//(2 if half else 1)
   if idx in expected and idx not in seen:seen[idx]=r
  assert all(v>=0 for v in delta(stamps))
  missing+=len(expected-set(seen))
  gaps.extend(delta([r['shown'] for r in seen.values()]))
  sub.extend(delta([r['submit'] for r in seen.values()]))
  byIndex={int(r['seq']):r['tick'] for r in rows}
  for idx,r in seen.items():
   lag.append(1e3*(r['shown']-byIndex[idx*(2 if half else 1)]))
   post.append(1e3*(r['shown']-r['completed']))
   wait.append(1e3*(r['drawable']-r['start']))
   main.append(1e3*(r['start']-r['tick']))
   complete.append(1e3*(r['completed']-r['submit']))
   gpu.append(1e3*(r['gpu_end']-r['gpu_start']))
 hist=Counter(round(x*.12) for x in gaps)
 base=2 if half else 1
 return dict(eligible=eligible,submitted=request,zero=gone,missing=missing,cv_over_12_5=sum(x>12.5 for x in tick),cv_p99=pct(tick,.99),gaps=len(gaps),cycles=dict(sorted(hist.items())),exact_pct=round(100*hist[base]/len(gaps),2),avg_gap=round(st.mean(gaps),3),submit_gap99=pct(sub,.99),gap99=pct(gaps,.99),max_gap=pct(gaps,1),tick_show50=pct(lag,.5),tick_show95=pct(lag,.95),main95=pct(main,.95),next95=pct(wait,.95),complete95=pct(complete,.95),gpu95=pct(gpu,.95),post50=pct(post,.5))
raw={p.stem:data(p) for pattern in ['present*.csv','timed-*.csv','repeat[23].csv'] for p in sorted(e.glob(pattern))}
groups={}
for b in ['2','3','']:
 for phases,label in [([0,3],'120'),([1],'120ci'),([2],'60'),([4],'60ci')]:
  groups['buf'+(b or 'All')+'_'+label]=[(n,p) for n in raw if n.startswith('present'+b) for p in phases]
for phases,label in [([0,4],'direct'),([1],'plus2'),([2],'minimum'),([3],'plus1')]:
 groups['time_'+label]=[(n,p) for n in raw if n.startswith('timed') for p in phases]
for b in ['2','3']:
 for phases,label in [([0,2],'direct'),([1,3],'twice')]:
  groups['repeat'+b+'_'+label]=[('repeat'+b,p) for p in phases]
out={'runs':{n:dict(ticks=len(rr),submitted=sum(r['status']==4 for r in rr),zero=sum(r['status']==4 and not r['shown'] for r in rr)) for n,rr in raw.items()}}
for skip in [.5,.8]:out[str(skip)]={k:combined(items,skip) for k,items in groups.items()}
print(json.dumps(out,indent=2))
