from base import *
from trace_analysis import analyze
def audit(root):
 d=out/root
 with (d/'results.csv').open() as fp:trials=list(csv.DictReader(fp))
 check(len(trials)==4,'rounds')
 records=[]
 for meta in trials:
  p=d/meta['tag'];r=analyze(p)
  stored=load(p/'result.json')
  check(json.loads(json.dumps(r))=={k:stored[k] for k in r},'agreement')
  credits=int(meta.get('credits','16'))
  sm=readmeter.read(p/'samples.jsonl')
  check(len(sm)==31 and set(x['high_pri_credits'] for x in sm)=={credits},'setting')
  for state in ('start','end'):
   x=load(p/(state+'.json'))
   check(x['boot']==boot and x['mode']==dict(standard,high_pri_credits=credits) and '120.00Hz' in x['hz'],'conf')
  t=rows(p/'frames.csv.ticks')
  a=[x for x in t if x['submitted']];visible=[x for x in a if x['shown']>0]
  check(all(abs(x['requested']-x['target']-.0125)<.00001 for x in a),'phase')
  wk=rows(p/'worker.csv')
  dur=t[-1]['tick']-t[0]['tick']
  work=sum(t[0]['tick']<=x['done_mach_s']<=t[-1]['tick'] for x in wk)
  lead=stats.median(1000*(x['requested']-x['tick']) for x in a)
  bad=[(x,y) for x,y in zip(visible,visible[1:]) if abs((y['shown']-x['shown'])*1e3-1000/60)>2.2]
  good=sum(abs((y['requested']-x['requested'])*1e3-1000/60)<=2.2 for x,y in bad)
  late=[x for x in visible if x['shown']-x['tick']>.045]
  observations=dict(tag=p.name,version=meta['version'],credits=credits,work_s=round(work/dur,2),lead=round(lead,3),bad=len(bad),requests_ok=good,late45=len(late),complete_by_target=sum(x['completed']<=x['requested'] for x in late))
  observations.update({k:r[k] for k in ['he','hv','lag50','lag99','queue99','skipped','pkg','rcs','ccs','peak','nonpositive','chat','other','size']})
  records.append(observations)
 table(d/'audit.csv',records)
 for pair in [[0,3],[1,2]]:
  print(root,pair,{k:round(stats.mean(records[i][k] for i in pair),3) for k in ['he','lag50','lag99','queue99','skipped','work_s','rcs','pkg']})
if __name__=='__main__':audit(sys.argv[1])
