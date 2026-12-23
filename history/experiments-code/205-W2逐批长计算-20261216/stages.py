from bcs import *
def stages(path):
 ev=events(path);m=records(path);r=list(jobs(ev[0]))
 e=sorted((v[2]/1000,v[1],v[6]) for v in m.values() if v[3]==2 and 4500<=v[1]<=4505)
 result=[];lost=0
 for x,y,z,c in waits(ev[2]):
  seq=[(t,k,h) for t,k,h in e if x<t<y]
  if [k for t,k,h in seq] not in ([4500,4501,4502,4504,4505],[4500,4501,4502,4503,4504,4505]):
   lost+=1;continue
  a=seq[0][0];b=seq[-2][0];d=seq[-1][0]
  before=[(s,t,k) for s,t,k in r if x<t<a]
  v=before[-1][1] if before else None
  result.append((y-x,a-x,b-a,d-b,y-d,z-y,a-v if v else None,before[-1][2] if before else None,seq[1][2],len(seq)))
 print(path,'linked',len(result),'unlinked',lost,'4501 nonzero',sum(v[-2]!=0 for v in result),'4503 seen',sum(v[-1]==6 for v in result))
 for label,rows in [('all',result),('>=1ms',[row for row in result if row[0]>=1000])]:
  print(label,'last RCS context',collections.Counter(v[7] for v in rows))
  for name,col in zip(['wait','to submit','guards','original','to active','to idle','last RCS to submit'],zip(*rows)):
   print(name,summary([x for x in col if x!=None]))
if __name__=='__main__':
 for p in sys.argv[1:]:stages(p)
