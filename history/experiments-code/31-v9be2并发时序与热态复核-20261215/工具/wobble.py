from context import *
d=out/'reference';result=[]
for path in sorted(d.glob('[1-8][AC].csv')):
 x=load(path.with_suffix('.json'))['metrics']
 check(sha(path)==x['csv_sha256'],'original')
 f=[r for r in rows(path) if r['presented_t']>0]
 per=x['period_ms']/1000
 def dt(a,b,key):return b[key]-a[key]
 def correct(a,b):return abs(dt(a,b,'final_present_at_t')-2*per)<=.0022
 def early(a):return a['commit_t']<=a['gpu_start_t']<=a['gpu_end_t']<=a['final_present_at_t']-per
 def kind(a,b):
  t=dt(a,b,'presented_t')
  for n in [1,3]:
   if abs(t-n*per)<=.0025:return n
  return 0
 alt=on=ready=ticks=0;indices=set()
 for i,(a,b,c) in enumerate(zip(f,f[1:],f[2:])):
  if {kind(a,b),kind(b,c)}!={1,3}:continue
  alt+=1;indices.update([i,i+1])
  if correct(a,b) and correct(b,c):
   on+=1
   if early(a) and early(b) and early(c):ready+=1
  if c['tick_seq']-b['tick_seq']==b['tick_seq']-a['tick_seq']==2:ticks+=1
 check(alt==x['alt_3_1_pairs'],'triplets')
 rec=dict(tag=path.stem,version='v4.23' if path.stem[-1]=='C' else 'v4.17',kind=x['load'],shown=len(f),bad=len(f)-1-int(x['hit_2x']),alt=alt,unique=len(indices),regular_request=on,ready=ready,regular_tick=ticks)
 print(*rec.values());result.append(rec)
table(d/'alternation.csv',result)
