from evaluate import *
modes=collections.defaultdict(list);ctrl=collections.defaultdict(dict)
perq=collections.defaultdict(list)
timings={int(l.split()[0]):list(map(int,l.split())) for l in open(prefix+'.txt')}
for i,m,c,r,q in csbs:
 (rc,x,y),=[z for z in r if z[0]==1996]
 (cc,s,t),=[z for z in c if z[0]==1999]
 for k,a,b in q:
  assert k in (4295080471,4295080472)
  idx=int(k==4295080472)
  low,high=cb[i,0 if idx else 4]
  assert queues[i][k][1]-queues[i-1].get(k,(0,0))[1]==high-low
  perq[idx].append([(s if idx else x)-a, (t-s if idx else y-x)-b])
 assert len(q)==2
 if i==-1:continue
 events_i=events(prefix+str(i)+'.slice')
 begin=timings[i][2]/1000;end=timings[i][6]/1000
 def competing(eng,excluded):
  return round(sum(max(0,min(b,end)-max(a,begin)) for a,b,h in jobs(events_i[eng]) if h!=excluded))
 other=competing(0,rc)
 ext=competing(1,cc)
 bcs=competing(2,-1)
 overlap=max(0,min(y,t)-max(x,s))
 vals=[x-s,y-t,y-x,t-s,overlap,other,ext,bcs]
 modes[m].append(vals)
 if other<=200 and not ext and len(c)==1:ctrl[i//3][m]=vals
 print(i,m,vals)
print('queue->CSB and CSB duration minus Metal')
for k,v in perq.items():
 print(k,[[min(u),median(u),max(u)] for u in zip(*v)])
print('RCS entry relative to CCS, RCS exit relative to CCS, RCS, CCS, overlap, other RCS, other CCS, BCS')
for m,v in modes.items():
 print(m,len(v),[median(u) for u in zip(*v)],'lead >1ms',sum(z[1]<-1000 for z in v),'ccs earlier',sum(z[0]>0 for z in v))
for m in (1,2):
 valid=[k for k,v in ctrl.items() if 0 in v and m in v]
 print('controlled',m,valid)
 if valid:
  for q in (2,3):
   diffs=[rows[k][m][q]-rows[k][0][q] for k in valid]
   print(q,diffs,median(diffs))
