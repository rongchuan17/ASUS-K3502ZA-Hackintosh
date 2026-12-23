from pathlib import Path
from collections import Counter
import math
e=Path(__file__).resolve().parents[1]/'证据'
class Bits:
 def __init__(self,h):
  b=bytes.fromhex(h)[1:].replace(b'\0\0\3',b'\0\0')
  self.s=''.join(format(x,'08b') for x in b)
 def u(self,n=1):
  assert len(self.s)>=n
  v=int(self.s[:n],2);self.s=self.s[n:];return v
 def ue(self):
  n=self.s.index('1');self.s=self.s[n:];return self.u(n+1)-1
 def se(self):
  a=self.ue();return (a+1)//2 if a%2 else -a//2
print('mode,profile,cabac,target,kbps,tail_kbps,min_qp,max_qp,tail_p_qp,tail_p_count,tail_p_avg_bytes,psnr_y')
for mode in range(3):
 for line in (e/('qp%d.txt'%mode)).read_text().splitlines():
  if line.startswith('param 0'):
   s=Bits(line.split()[2]);profile=s.u(8);s.u(16);assert s.ue()==0
   if profile==100:assert [s.ue(),s.ue(),s.ue(),s.u(),s.u()]==[1,0,0,0,0]
   assert s.ue()==0 and s.ue()==2
   qp=[];a=[]
  if line.startswith('param 1'):
   p=Bits(line.split()[2]);assert p.ue()==p.ue()==0
   cabac=p.u();assert [p.u(),p.ue(),p.ue(),p.ue(),p.u(),p.u(2),p.se()]==[0]*7
  if line.startswith('slice '):
   _,i,h=line.split();assert int(i)==len(qp)
   idr=(int(h[:2],16)&31)==5;b=Bits(h)
   assert [b.ue(),b.ue(),b.ue()]==[0,7 if idr else 5,0]
   b.u(4)
   if idr:b.ue();assert b.u(2)==0
   else:
    assert b.u(3)==0
    if cabac:assert b.ue()==0
   qp.append(26+b.se());assert [b.ue(),b.se(),b.se()]==[0,0,0]
  if line.startswith('f '):
   _,_,t,i,size,k,y,u=map(int,line.split()[1:]);a.append((size,k,y))
   if i==239:
    assert len(qp)==len(a)==240
    ps=[j for j in range(60,240) if not a[j][1]]
    fq,n=Counter(qp[j] for j in ps).most_common(1)[0]
    print(mode,profile,cabac,t,round(sum(z[0] for z in a)/1000,2),round(sum(z[0] for z in a[60:])/750,2),min(qp),max(qp),fq,n,round(sum(a[j][0] for j in ps)/len(ps),1),round(10*math.log10(640*360*240*255**2/sum(z[2] for z in a)),2),sep=',')
