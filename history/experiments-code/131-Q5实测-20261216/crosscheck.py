import json,glob,collections
d=json.load(open('f-after.json'))
r=d['choices']['rows'];print('depth',collections.Counter((x[2],x[3],x[4]) for x in r if x[3]==8))
for n in [4,6,10,14,17,18]:
 l=list(map(int,open('f.txt').readlines()[n].split()))
 start=l[14]/1000;end=l[20]/1000
 for t,age,c,e,ok,z in d['phase']['events']:
  if start<t<=end and ok and not z and e=='rcs' and c<4095 and age<16383:
   candidates=[x for x in r if 0<=t-age-x[1]<=150]
   if len(candidates)==1 and candidates[0][2]==0:print(n,t,age,c,candidates[0])
