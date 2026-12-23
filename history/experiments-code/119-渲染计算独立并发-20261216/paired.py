from pathlib import Path
import statistics as st,sys
for n in sys.argv[1:]:
 data=[list(map(int,l.split())) for l in Path(n+'.txt').read_text().splitlines()][6:]
 assert len(data)%3==0
 sets=[]
 for j in range(0,len(data),3):
  triplet={}
  for i,mode,t,m,r,a,b,c,f,gs,ls,ms in data[j:j+3]:
   triplet[mode]=((c-m)/1000,(max(a,b)-t)/1000,(f-t)/1000,(c-t)/1000)
  assert len(triplet)==3
  sets.append(triplet)
 print(n,len(sets),len(set(tuple(v) for v in sets)))
 for k in range(4):
  for z in (0,1):
   diff=[v[2][k]-v[z][k] for v in sets]
   print(k,'2 vs',z,'win',sum(x<0 for x in diff),'delta',round(st.median(diff)),'max control/2',*[round(max(v[m][k] for v in sets)) for m in (z,2)])
