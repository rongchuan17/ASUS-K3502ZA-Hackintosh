from lib import *
def analyze(d,case,extra=False):
 if extra:
  t=rows(d/'frames.csv.ticks');rs=[x for x in t if x['submitted']]
  pre=[(x['gpu0']-x['commit'])*1000 for x in rs]
  end=[(x['gpu1']-x['commit'])*1000 for x in rs]
  postdelta=[(x['completed']-x['gpu1'])*1000 for x in rs]
  late=[x for x in rs if x['shown']>0 and x['shown']-x['tick']>.045]
  times=dict(completedBeforeGPU=sum(v<0 for v in postdelta),late45=len(late),completedEarly=sum(x['requested']-x['completed']>=1/120 for x in late),latchedAfterTarget=sum(x['completed']>x['requested'] for x in late))
  g=[(x['gpu1']-x['gpu0'])*1000 for x in rs]
 else:
  rs=rows(d)
  pre=[(x['gpu_start_t']-x['commit_t'])*1000 for x in rs];end=[(x['gpu_end_t']-x['commit_t'])*1000 for x in rs]
  times={k:None for k in ['completedBeforeGPU','late45','completedEarly','latchedAfterTarget']}
  g=[x['gpu_ms'] for x in rs]
 return dict(case=case,tag=d.name,submitted=len(rs),before_commit=sum(t<0 for t in pre),end_before_commit=sum(t<0 for t in end),min_ms=round(min(pre),4),median=pct(pre,.5),gpu99=pct(g,.99),invalidGpu=sum(v<=0 for v in g),**times)
rec=[]
for arm,d in [('bc-other',e/'bc-wide'),('be2-chat',w/'be2-native'),('be2-other',j/'matched/be2-other')]:
 for p in sorted(d.glob('native-*.csv')):
  if '.worker.' not in p.name:rec.append(analyze(p,arm))
for p in sorted((j/'traces').glob('*/frames.csv.ticks')):
 rec.append(analyze(p.parent,'trace',True))
table(j/'clock-check.csv',rec)
