from block import *
print('Q9 selected predecessors for >4ms')
csb=dict((k,list(jobs(ev[k]))) for k in range(3))
for r in z:
 if r[1]<4000:continue
 i=r[0];now=q[i][1];y=matched[i][0]
 k=bisect_left(starts,now-1)
 pa,pb,pc=runs[k-1]
 first=q[i-1]
 print(i,'pred',pc,'depth',choices[i-1][4],'q8',sel.get(i-1,('?',))[0],'age',round(pb-pa),'start vs pick',round(pa-first[1]),'push after enter',round(y-pa),'next age',round(r[2]),'Q6',q[i-1][4])
print('bcs')
for k in range(3):
 print('raw csb (ctx,type)',k,Counter((r[3] if r[2]==1 else r[4],r[2]) for r in ev[k]).most_common(15))
for i in (58659,58661):
 if i not in q:continue
 x=q[i][1]
 print(i,'timing')
 for s,p,ww,st in batches:
  if not x-32000<s.begin/1e3<x+1000:continue
  print('submit',round(s.begin/1e3-x),s.ch,p.arg,[(w.arg,w.value) for w in ww],[v.value for v in st])
 for k in (1,2):
  for t,slot,ty,to,frm,hw in ev[k]:
   if x-32000<t<x+1000:print('CSB',k,round(t-x),ty,to,frm)
