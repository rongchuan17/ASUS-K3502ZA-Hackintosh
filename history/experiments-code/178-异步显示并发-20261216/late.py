import json,statistics as st,glob,collections
for root in ['../177-*','.']:
 data=collections.defaultdict(list)
 for f in sorted(glob.glob(root+'/*.panel')):
  rows=[list(map(float,l.split())) for l in open(f)]
  d=json.load(open(f[:-6]+'-after.json'))
  w=d['trace']['intervals_us'];p=d['phase']['events']
  assert p[0][0]<rows[23][0]*1e6 and w[0][0]<rows[23][0]*1e6
  for i in range(24,168):
   r=rows[i];prev=rows[i-1];due=prev[5]*1e6+8333.333
   a=due-8333.333
   ends=[end-start for start,end,e,_ in w if a<=end<due and e=='rcs']
   cb=[cost for t,age,cost,e,done,_ in p if done and e=='rcs' and a<=t<due]
   assert prev[3]<=prev[4]<r[4]<=r[5] and 0<r[3]<=r[4] and 0<prev[4]<=prev[5]
   dt=(r[5]-prev[5])*1000
   data[dt>12.5].append([len(ends)>0,max(ends or [0]),max(cb or [0]),(r[7]-r[14])*1000,(r[4]-r[3])*1000,(r[5]-r[4])*1000,(r[4]-prev[4])*1000,(r[5]-r[4]-prev[5]+prev[4])*1000])
 for late,items in data.items():
  c=list(zip(*items))
  print(root,late,len(items),sum(c[0]),max(c[1]),max(c[2]),*[round(st.median(x),3) for x in c[3:]],'gpuSpacing>12.5',sum(t>12.5 for t in c[-2]),'postDelta>4',sum(t>4 for t in c[-1]))
