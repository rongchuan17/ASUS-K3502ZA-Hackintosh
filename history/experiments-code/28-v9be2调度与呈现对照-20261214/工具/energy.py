from base import *
def one(p):
 a=rows(p/'frames.csv.ticks');b=rows(p/'frames.csv')
 offset=stats.median(x['commit_wall_s']-x['commit_t'] for x in b)
 samples=readmeter.read(p/'samples.jsonl')
 used=[x for x in samples if a[0]['tick']+offset<=x['wall']<=a[-1]['tick']+offset]
 m=readmeter.report(used)
 check(m['pkg']==load(p/'result.json')['pkg'] and m['health'],'power')
 v=[y-x for x,y in zip(used[0]['cpu'],used[-1]['cpu'])]
 return dict(trial=p.parent.name,tag=p.name,credits=used[0]['high_pri_credits'],ia=m['ia'],gt=m['gt'],pkg=m['pkg'],cpu_busy=round(100*(sum(v)-v[2])/sum(v),2),idle=m['idle_min'],t50=m['temp'][1],peak=m['temp'][2],wait_wins=m['sched']['wait_pri_wins'],blocks=m['sched']['rcs-single-el-blocks'],el1=m['sched']['rcs_el1_seen'],defers=m['sched']['async_defers'])
rs=[]
for d in [out/'screen',out/'credits']:
 group=[one(p.parent) for p in sorted(d.glob('*/result.json'))]
 rs+=group
 for ids in [[0,3],[1,2]]:
  print(d.name,ids,{k:round(stats.mean(group[i][k] for i in ids),3) for k in ('ia','gt','pkg','cpu_busy','blocks','wait_wins')})
table(out/'energy.csv',rs)
