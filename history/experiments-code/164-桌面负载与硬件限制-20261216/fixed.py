from pathlib import Path
s=Path('frame.py').read_text().split('  pick=')[0]
s+='''
  if x+8333>=q[-1][1] or x+8333>=spans[-1][1]:continue
  tier=[t for _,t,lev,bit,*_ in q if x-30000<=t<x+8333 and (lev,bit)==(0,1)]
  picks=[t-x for t in tier if t>=x]
  hits=[]
  for u,v in spans:
   if not x<=u<x+8333:continue
   candidates=[r for r in q if u-150<=r[1]<=u+1]
   if len(candidates)!=1 or candidates[0][2:4]!=[0,1]:continue
   if any(u+1<r[1]<v-5 for r in q):continue
   hits.append((u-x,v-x))
  yield (r-l>12500,s-x>=8333),[s-x,len(picks),picks[0] if picks else None,hits]
'''
exec(s)
g=collections.defaultdict(list)
for n in sys.argv[1:]:
 for k,v in run(n):g[k].append(v)
for k,z in sorted(g.items()):
 first=[hits[0] for _,_,_,hits in z if hits]
 med=lambda l:round(st.median(l)) if l else '-'
 print(k,len(z),'picks',med([a[1] for a in z]),'first',med([a[2] for a in z if a[2]!=None]),'hits',len(first),'first start,duration,end',*[med(l) for l in ([u for u,v in first],[v-u for u,v in first],[v for u,v in first])],'late',sum(v>=8333 for u,v in first))
