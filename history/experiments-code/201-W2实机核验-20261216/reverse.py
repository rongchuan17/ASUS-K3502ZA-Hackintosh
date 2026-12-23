from coupled import *
def reverse(d):
 jobs=extract(d);rcs=jobs['rcs'];ccs=jobs['ccs'];q=d['q6']['rows']
 def tier(x):
  v=[z[2] for z in q if abs(z[1]-x)<=70]
  return v[0] if len(v)==1 else -1
 for k in [0,2,-1]:
  during=[(i,j,x,y) for i,j,_ in ccs for x,y,_ in rcs if x<=i<y and tier(x)==k]
  if during:print('prior RCS tier',k,'ccs started during',len(during),'ccs before RCS by >100us',sum(j<y-100 for i,j,x,y in during),'same',sum(abs(j-y)<=100 for i,j,x,y in during),'delta p50',median(j-y for i,j,x,y in during),'ccs age p50',median(j-i for i,j,x,y in during))
 v=[j-i for i,j,_ in ccs if not any(x<=i<y for x,y,_ in rcs)]
 if v:print('no visible earlier rcs',len(v),median(v))
 for k in [0,2]:
  first=[(x,y,i,j) for x,y,_ in rcs if tier(x)==k for i,j,_ in ccs if i<=x<j]
  if first:print('prior CCS tier',k,len(first),'RCS finished before CCS by >100us',sum(y<j-100 for x,y,i,j in first),'remaining 3-4ms',sum(3000<=y-j<4000 for x,y,i,j in first),'delta p50',median(y-j for x,y,i,j in first))
for f in sys.argv[1:]:print(f);reverse(json.load(open(f)))
