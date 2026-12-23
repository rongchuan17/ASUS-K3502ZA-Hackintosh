"""Bounded passive W2 capture. Recheck full published slots, including late writers."""
import time,struct,sys,collections
from pathlib import Path
codes=[struct.pack('<I',k) for k in range(5080,5084)]
import ctypes as ct
detect=ct.CDLL(str(Path('detect.dylib').resolve())).suspect
detect.argtypes=[ct.c_char_p,ct.c_size_t]
detect.restype=ct.c_int
def scan(b):
 m,v,c,n,w,f=struct.unpack_from('<6I',b)
 assert (m,v,c,w,len(b))==(0x31535742,1,4096,40,163872)
 hits={}
 if detect(bytes(b),len(b))==0:return n,f,hits
 for code in codes:
  j=b.find(code,36)
  while j>=0:
   if (j-36)%40==0:
    row=struct.unpack_from('<IIQIIIIII',b,j-4)
    k=row[0]
    if k and k==row[-1] and n-c<k<=n and (k-1)%c==(j-36)//40 and row[3]==2:hits[k]=row
   j=b.find(code,j+1)
 return n,f,hits
def watch(tag,seconds):
 from reader import fetch
 assert 1<=seconds<=600
 ring=collections.deque(maxlen=12);prev=None;peak=count=0
 start=time.monotonic()
 while time.monotonic()-start<seconds:
  b=fetch(1);ring.append(b)
  n,f,h=scan(b);count+=1
  delta=0 if prev is None else n-prev
  peak=max(peak,delta)
  if f or h or not 0<=delta<4096:
   print('stop',f,sorted(h),delta,flush=True)
   with open(tag+'.bin','xb') as out:
    out.writelines(ring);out.flush()
    for _ in range(20):
     if f:break
     time.sleep(.025);b=fetch(1);out.write(b);out.flush()
     n,f,h=scan(b)
   break
  prev=n;time.sleep(.012)
 print('samples',count,'peak step',peak,'last',prev)
if __name__=='__main__':watch(sys.argv[1],int(sys.argv[2]))
