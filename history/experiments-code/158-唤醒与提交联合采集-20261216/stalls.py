from incident import *
from epochs import parse
d=json.load(open('live/late.json'));rows,gaps=merge(sorted(Path('live').glob('*.bin')))
assert not gaps
zero=list(parse(Path('live/end.epoch').read_bytes()))[-1][2]//1000
q=d['q6']['rows']
h=sorted(x[1] for x in d['q7']['display']['rows'] if x[2]==6)
s=sorted(x[1] for x in d['q7']['display']['rows'] if x[2]==2)
p=sorted(x[1] for x in d['q7']['push']['rows'])
ext={(t,e):u for t,e,u,c in d['rare']['matches']}
def fmt(t):return round((t-zero)/1000,3)
for a,b,e,sat in d['trace']['intervals_us']:
 if b<zero or b-a<30000 or sat or e!='rcs':continue
 y=[(t-ext.get((t,e),age),t,c) for t,age,c,eng,ok,new in d['phase']['events'] if eng==e and ok and not new and 0<=b-t-c<=250 and (age<16383 or (t,e) in ext)]
 if len(y)!=1:print('unmatched',a,b);continue
 x,t,c=y[0]
 matches=[r for r in q if -1<=x-r[1]<150]
 print('stall',fmt(x),fmt(a),fmt(b),'age',t-x,'cb',c,'choice',[(x-r[1],r[2],r[3],r[4]) for r in matches],'during',sum(x+1<r[1]<t-5 for r in q),'pushes',sum(x<u<t for u in p))
 print('display',sum(x<u<t for u in s),sum(x<u<t for u in h),'cover',[(fmt(i),fmt(j),j-i) for i,j in zip(h,h[1:]) if min(t,j)-max(i,x)>10000])
 if t*1000<rows[-1][2]:
  print('CSB',[(round(r[2]/1000)-x,r[3],r[5]) for r in rows if r[1]==5071 and r[3] in (0,1) and x-10<=r[2]/1000<=t+10][:12])
