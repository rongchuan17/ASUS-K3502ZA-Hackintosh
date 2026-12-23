from pathlib import Path
import struct,math
p=Path('证据/desktop')
lines=[l.split() for l in (p/'watch.txt').read_text().splitlines()]
def s(a):
 if not a:return '-'
 a=sorted(a)
 return [len(a)]+[round(a[math.ceil(len(a)*q)-1]/1e6,2) for q in (.5,.95,.99,1)]
q=[tuple(map(int,r[1:])) for r in lines if r[0]=='Q' and r[2]=='0']
v=[int(r[1]) for r in lines if r[0]=='V']
t=int(next(r[2] for r in lines if r[0]=='START'))
ranges=[('before',t,t+4000000000)]
for f in sorted(p.glob('*eight.bin')):
 r=list(struct.iter_unpack('<6Q',f.read_bytes()))
 ranges.append((f.name,min(x[0] for x in r),max(x[3] for x in r)))
ranges.append(('after',ranges[-1][2],int(lines[-1][1])))
for name,a,b in ranges:
 w=sorted(set(r[2] for r in q if a<=r[2]<=b))
 x=[r for r in v if a<=r<=b]
 print(name,round((b-a)*1e-9,2),'WS submit intervals',s([j-i for i,j in zip(w,w[1:])]),'display link intervals',s([j-i for i,j in zip(x,x[1:])]))
