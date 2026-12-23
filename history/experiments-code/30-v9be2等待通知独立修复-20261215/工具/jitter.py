from context import *
base=out/'reference'
doubles=[]
clusters=[]
for p in sorted(base.glob('[1-8][AC].csv')):
 r=[x for x in rows(p) if x['presented_t']>0]
 for x,y in zip(r,r[1:]):
  if y['presented_t']<=x['presented_t']:
   doubles.append(dict(tag=p.stem,first=x['tick_seq'],second=y['tick_seq'],requested_a=x['final_present_at_t'],requested_b=y['final_present_at_t'],end_a=x['gpu_end_t'],end_b=y['gpu_end_t'],shown_a=x['presented_t'],shown_b=y['presented_t']))
 for bucket in ['short','long','switch']:
  def b(x):return 'long' if x['final_present_at_t']-x['host_t']>=1/60 else 'short'
  pairs=[(x,y) for x,y in zip(r,r[1:]) if (b(x) if b(x)==b(y) else 'switch')==bucket]
  if not pairs:continue
  def on(x,y,k):return abs((y[k]-x[k])*1000-1000/60)<=2.2
  ok=sum(on(x,y,'presented_t') for x,y in pairs)
  bad=[(x,y) for x,y in pairs if not on(x,y,'presented_t')]
  clusters.append(dict(tag=p.stem,bucket=bucket,pairs=len(pairs),hits=ok,hit_rate=round(ok*100/len(pairs),2),bad=len(bad),on_grid=sum(on(x,y,'final_present_at_t') for x,y in bad)))
check(len(set(x['tag'] for x in clusters))==8,'reference')
table(base/'phase-groups.csv',clusters)
if doubles:table(base/'repeats.csv',doubles)
summary=load(out/'initial.json')
end=load(base/'final.json')
delta={k:v-summary['state']['queues'][k] for k,v in end['queues'].items()}
check(all(t>=0 for t in delta.values()),'counter continuity')
print('doubles',len(doubles),'queue delta',delta)
for a in 'AC':
 for bucket in ['short','long','switch']:
  part=[x for x in clusters if x['bucket']==bucket and x['tag'][1]==a and int(x['tag'][0])>=3]
  n=sum(x['pairs'] for x in part)
  if n:print(a,bucket,n,round(sum(x['hits'] for x in part)*100/n,2))
