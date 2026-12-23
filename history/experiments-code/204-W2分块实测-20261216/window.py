from collections import deque
import struct,time,sys
def scan(b,last):
 magic,v,cap,n,size,frozen=struct.unpack_from('<6I',b)
 assert (magic,v,cap,size,len(b))==(0x31535742,1,4096,40,163872)
 assert n>=last and n-last<=cap,(last,n)
 found=[]
 for k in range(max(1,last-3),n+1):
  r=struct.unpack_from('<IIQIIIIII',b,32+(k-1)%cap*size)
  if r[0]==k==r[-1] and r[1] in (5070,5071) and r[3]==1:found.append(k)
 return n,found,frozen
def watch(name,seconds):
 from observed import check
 from reader import fetch,epoch
 check(name+'before')
 try:
  initial=fetch(1);last=epoch(initial);assert not scan(initial,last)[2]
  start=time.monotonic();buf=deque([initial],maxlen=6)
  peak=0;count=0
  while time.monotonic()-start<seconds:
   time.sleep(.075)
   b=fetch(1);buf.append(b);count+=1
   n,hits,frozen=scan(b,last);peak=max(peak,n-last);last=n
   if hits or frozen:
    print('trigger',n,hits[:4],frozen,flush=True)
    with open(name+'.bin','xb') as f:
     f.writelines(buf)
     for _ in range(10):
      if frozen:break
      time.sleep(.075);b=fetch(1);f.write(b)
      last,_,frozen=scan(b,last)
    break
  print('samples',count,'peak step',peak,'seq',epoch(initial),last)
 finally:check(name+'after')
if __name__=='__main__':watch(sys.argv[1],int(sys.argv[2]))
