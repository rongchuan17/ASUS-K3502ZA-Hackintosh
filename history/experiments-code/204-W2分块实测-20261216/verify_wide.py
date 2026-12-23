from activity import *
d=json.load(open('wide-after.json'))
assert not d['issues'] and not d['w2'] and not d['rare']['faultCount']
data=[list(map(int,l.split())) for l in open('wide.txt')]
assert [(v[0],v[1]) for v in data]==[(-1,0),(0,0),(1,1),(2,2)]
times={}
for l in open('wide.err'):
 if not l.startswith('cb '):continue
 i,j,s,t=map(int,l.split()[1:])
 assert (i,j) not in times and s<=t
 times[i,j]=s,t
assert len(times)==14
for i,m,enc,start,ret,rend,end,w,cs,ce,rs,re in data:
 n=4 if m else 1
 assert enc<=start<=ret<=rend<=end and not w
 assert start<=rs<=re<=rend and times[i,4]==(rs,re)
 assert times[i,0][0]==cs and times[i,n-1][1]==ce
 assert all(start<=times[i,k][0]<=times[i,k][1]<=end for k in range(n))
 print(i,'render and total us incl encoding',round((rend-enc)/1000),round((end-enc)/1000))
ev=events('wide.bin')
_,_,_,start,_,rend,end,*_=data[1]
x,y,c,=next((x,y,c) for x,y,c in jobs(ev[1]) if start/1000<=x<y<end/1000)
for a,b,k in jobs(ev[0]):
 if not x<a<y:continue
 q=[v for v in d['q8'] if -1<=v[1]-b<=15]
 assert len(q)==1
 seq,t,u,h,ch=q[0];assert not ch
 if u is None:
  u,=[v for z,v,cb,e,done,changed in d['phase']['events'] if z==t and done and not changed and e=='rcs' and v<16383]
 pick,=[v for v in d['q6']['rows'] if abs(v[1]-(t-u))<=20]
 assert pick[0]==seq
 print('RCS ctx,selection,age,pre,activity before CCS exit,completion after exit',k,pick,u,round(a-(t-u)),round(min(b,y)-a),round(b-y))
 if k==127:assert b<rend/1000<y
 if k==7:assert a<y<b
