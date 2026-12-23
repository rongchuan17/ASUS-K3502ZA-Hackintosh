import sys,statistics as st,json
from pathlib import Path
for n in sys.argv[1:]:
 d=json.load(open(n+'-after.json'))
 data=[list(map(int,l.split())) for l in Path(n+'.txt').read_text().splitlines()]
 print(n,len(data),'lead ms',round((data[0][2]/1000-d['phase']['events'][0][0])/1000))
 for mode in (0,1,2):
  vals=[]
  for i,split,t,m,r,a,b,c,f,gs,ls,ms in data[6:]:
   if split!=mode:continue
   assert t<=m<=r<=f and t<=a<=f and t<=b<=f and m<=c<=f
   ev=[age for entry,age,cost,k,ok,new in d['phase']['events'] if k=='rcs' and ok and not new and t<=(entry-age)*1000 and entry*1000<=f and age<16383]
   vals.append([(c-m)/1000,(b-t)/1000,(f-t)/1000,(m-t)/1000,(c-b)/1000,(a-t)/1000,len(ev),max(ev,default=0)])
   print(i,mode,*[round(x) for x in vals[-1]])
  if vals:print('SUMMARY',mode,len(vals),*[round(st.median(v),1) for v in zip(*vals)],'marker first',sum(v[4]<0 for v in vals),'total',sum(v[2] for v in vals))
