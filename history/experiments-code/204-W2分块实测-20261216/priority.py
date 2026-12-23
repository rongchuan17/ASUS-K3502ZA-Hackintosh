from latency import *
p=sys.argv[1]
sel=measure(p+'.bin',p+'-after.json')
cc=list(jobs(events(p+'.bin')[1]))
rows=[list(map(int,l.split())) for l in open(p+'.txt')]
for k,v in sel.items():
 if k[1]:continue
 for u,w,a,b,s,t in v:
  for x,y,c in cc:
   if not (x<t and s<y):continue
   print('tier0',k[0],'batch',[(i,m) for i,m,enc,start,ret,rend,end,*_ in rows if start/1000<=x<y<=end/1000],'age,pre,active,submit-ccsBegin,activeStart-ccsEnd,end-ccsEnd,CCS duration',*map(round,[u,w,a,s-x,s+w-y,t-y,y-x]))
