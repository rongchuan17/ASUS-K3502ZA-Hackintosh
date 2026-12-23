from lib import *
from route_analysis import analyze
def main():
 root=j/'routes'
 for p,s in load(root/'hashes.json').items():check(sha(Path(p))==s,'hash')
 for file in ('start','final'):
  s=load(root/(file+'.json'))
  check(s['runtime_status']==s['install_status']=='PASS' and s['runtime_details']['boot_session']==boot and s['runtime_details']['loaded_uuid']==post.uid and s['runtime_details']['build_tag']==post.tag and len(s['runtime_details']['zero_counters'])==10 and all(x==0 for x in s['runtime_details']['zero_counters'].values()),'runtime')
 records=[]
 for n in ['1R','2D','3D','4R']:
  d=root/n;r=analyze(d)
  check(r==load(d/'result.json') and r['draw']==n.endswith('R'),'audit')
  q=rows(d/'frames.csv.ticks')
  displayed=[x for x in q if x['shown']>0]
  gap=sum(y['target']-x['target']>1.5/120 for x,y in zip(q,q[1:]))
  late=[x for x in displayed if x['shown']-x['tick']>.045]
  reported=sum(x['commit']<x['requested']-1/120 for x in late)
  timely=sum((x['completed'] if r['draw'] else x['commit'])<x['requested']-1/120 for x in late)
  pairs=list(zip(displayed,displayed[1:]))
  bad=[(x,y) for x,y in pairs if abs((y['shown']-x['shown'])*1000-1000/60)>2.2]
  ongrid=[(x,y) for x,y in bad if abs((y['requested']-x['requested'])*1000-1000/60)<=2.2]
  r.update(gap=gap,lateEarlyRequest=reported,lateEarlyReady=timely,bad=len(bad),badOnGrid=len(ongrid))
  check(r['hits']+len(bad)==r['shown']-1,'intervals')
  records.append(r)
 table(root/'results.csv',records)
 for draw in [True,False]:
  sub=[x for x in records if x['draw']==draw]
  print('per-frame render',draw,{k:round(stats.mean(x[k] for x in sub),3) for k in ('he','lag50','lag99','rcs','ccs','pkg','lead50','target_to_shown99')})
  print('counts',{k:sum(x[k] for x in sub) for k in ('late','lateEarlyRequest','lateEarlyReady','bad','badOnGrid','gap','nonpos','skips')})
if __name__=='__main__':main()
