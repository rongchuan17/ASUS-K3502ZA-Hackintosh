from audit import *
out=[]
for p in sorted(e.glob('*/native-heavy-*.worker.csv')):
 w=rows(p);f=rows(p.with_name(p.name.replace('.worker','')))
 t=sorted([r['done_mach_s'] for r in w])
 gaps=[(x,y) for x,y in zip(t,t[1:]) if y-x>.015 and x<=f[-1]['commit_t'] and y>=f[0]['commit_t']]
 visible=[r for r in f if r['presented_t']>0]
 shown=0;hit=0;inside=0;inside_bad=0
 for a,b in zip(visible,visible[1:]):
  score=abs(1000*(b['presented_t']-a['presented_t'])-1000/60)<=2.2
  affected=any(a['presented_t']<=end+.05 and b['presented_t']>=start-.05 for start,end in gaps)
  if affected:inside+=1;inside_bad+=not score
  else:shown+=1;hit+=score
 z=dict(group=p.parent.name,round=p.name.split('.')[0],gaps=len(gaps),max_ms=round(max([1000*(y-x) for x,y in gaps]+[0]),3),intervals_in_or_near_gaps=inside,misses_in_or_near_gaps=inside_bad,outside_count=shown,outside_misses=shown-hit,outside_hit_pct=round(hit/max(shown,1)*100,2))
 print(z);out.append(z)
with (e/'worker-gaps.json').open('w') as fp:json.dump(out,fp,indent=2)
