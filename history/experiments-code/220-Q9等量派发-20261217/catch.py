from collect import *
import q9,audit,collections,energy
def main(out):
 out.mkdir()
 start=time.monotonic()
 pre=collections.deque(maxlen=20)
 pp=collections.deque(maxlen=6)
 qp=collections.deque(maxlen=2)
 prev=epoch(fetch(1));last=prev
 np=nq=0;peak=0;stop=None;lastns=0
 with (out/'events.bin').open('xb') as f,(out/'q9.bin').open('xb') as g:
  while True:
   t=time.monotonic()
   b=fetch(1);n=epoch(b)
   if n<prev or struct.unpack_from('<I',b,20)[0]:raise ValueError('regression or frozen')
   peak=max(peak,n-prev)
   if not pre or n-last>=450:pre.append(b);last=n
   if stop is None:
    for i in range(max(prev+1,n-4095),n+1):
     j=32+40*((i-1)%4096)
     seq,k,ts,engine=struct.unpack_from('<IIQI',b,j)
     if seq==i and k in (5080,5081,5082,5083,5070) and (k!=5070 or engine==1):
      stop=t+12;print('event',i,k,ts,engine,t-start,flush=True);break
   prev=n
   if t>=np:
    pp.append(q9.read()+q9.read());np=t+(.19 if stop else .4)
   if t>=nq:
    raw=blob(fields[0]);ns=struct.unpack_from('<Q',raw,len(raw)-8)[0]
    if ns!=lastns:
     val=raw+b''.join(blob(k) for k in fields[1:])
     if raw==blob(fields[0]):
      qp.append((ns,val));lastns=ns
      print('tick',ns,decode3.decode(raw)['calls'],energy.getenergy()[2],peak,flush=True)
    nq=t+.41
   if stop:
    while pre:f.write(pre.popleft())
    while pp:g.write(pp.popleft())
    while qp:
     stamp,val=qp.popleft();(out/f'{stamp}.bin').write_bytes(val)
    if t>=stop:break
   elif t-start>185:print('no trigger');break
   time.sleep(.022 if stop else .056)
 print('peak',peak)
 if stop:
  time.sleep(1.2);raw=blob(fields[0]);ns=struct.unpack_from('<Q',raw,len(raw)-8)[0]
  val=raw+b''.join(blob(k) for k in fields[1:])
  if raw==blob(fields[0]) and ns>lastns:(out/f'{ns}.bin').write_bytes(val)
name=sys.argv[1]
audit.snap(name+'-before.json')
try:main(Path(name))
finally:audit.snap(name+'-after.json')
