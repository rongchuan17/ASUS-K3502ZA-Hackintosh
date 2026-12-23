from activity import *
def audit(p):
 ev=events(p);rc=list(jobs(ev[0]));cc=list(jobs(ev[1]))
 print(p,'RCS,CCS pairs',len(rc),len(cc))
 totals=collections.Counter()
 for x,y,z in cc:
  if y-x<2000:continue
  for s,t,c in rc:
   if not x<=s<y:continue
   kind='early' if t<y-100 else 'near' if t<=y+100 else 'late'
   totals[c,kind]+=1
   if t-s>=2000 or p.name=='wide.bin':print('rcs,ccs,ccs span,entry after CCS start,remaining,end offset,rcs span',c,z,round(y-x),round(s-x),round(y-s),round(t-y),round(t-s))
 print(totals)
for g in ('159-*','183-*','198-*/fault'):
 audit(next(Path('..').glob(g))/'bcs-wake-source-v1.bin')
for f in ['paired.bin','wide.bin']:audit(Path(f))
