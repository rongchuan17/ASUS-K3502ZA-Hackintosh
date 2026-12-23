import json,statistics as st,collections,sys
from pathlib import Path
for name in sys.argv[1:]:
 a,b=[json.load(open(name+'-'+k+'.json')) for k in ['before','after']]
 assert a['session']==b['session'] and not a['issues']+b['issues']
 rows=[list(map(int,l.split())) for l in Path(name+'.txt').read_text().splitlines()]
 ev=b['phase']['events']
 print(name,'records',len(rows),'lead ms',round((rows[0][2]/1000-ev[0][0])/1000,2))
 assert ev[0][0]<rows[0][2]/1000 and b['phase']['snapshot_ns']>rows[-1][-2]
 by=collections.defaultdict(list)
 for i,n,t,r,ks,ke,scheduled,gs,ge,c,f,status in rows:
  assert status==4 and 0<gs<=ge<=f and t<=c<=f
  if gs<t:print("PRECOMMIT",i,(gs-t)/1e3,(ge-t)/1e3)
  cand=[(y,age,cost) for y,age,cost,k,ok,new in ev if k=='rcs' and ok and not new and abs(y-c/1e3)<1000 and t/1000<y and cost<4095]
  match=[]
  if len(cand)==1:
   y,age,cost=cand[0]
   if age<16383:match=[y-age-gs/1e3,age,y-ge/1e3,c/1e3-y,cost]
   else:match=[None,None,y-ge/1e3,c/1e3-y,cost]
  by[n].append([(ge-gs)/1e3,(c-ge)/1e3,(f-t)/1e3,(gs-ke)/1e3]+(match or [None]*5))
  print(i,n,'reported',round((ge-gs)/1e3,2),'after',round((c-ge)/1e3),'matched',len(cand),[None if v==None else round(v) for v in match])
 for n,lines in sorted(by.items()):
  print('SUMMARY',name,n,len(lines),sum(l[4]!=None for l in lines),sum(l[6]!=None for l in lines),*[round(st.median(x for x in col if x!=None),1) if any(x!=None for x in col) else '-' for col in zip(*lines)])
