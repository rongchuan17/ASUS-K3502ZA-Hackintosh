import struct,collections
def rings(root):
 out={}
 for batch in [False,True]:
  name='asus-bcs-recent-batch-v1' if batch else 'asus-bcs-recent-v1'
  if name not in root:out[name]=None;continue
  data=root[name];hdr=48 if batch else 32
  magic,version,cap,n,size,freeze,*rest=struct.unpack_from('<'+'I'*(hdr//4),data)
  assert (magic,version,cap,size)==((0x39424342,2,64,344) if batch else (0x31535742,1,1024,40))
  assert len(data)==hdr+size*cap
  d=out[name]=dict(next=n,version=version,capacity=cap,bytes=len(data),frozen=freeze)
  if batch:d.update(writer=rest[2],dropped=rest[3],truncated=rest[4])
  times=[];statuses=[];bad=0;unstable=0;cost=[]
  for i in range(max(0,n-cap),n):
   pos=hdr+size*(i%cap)
   begin,kind,ns=struct.unpack_from('<IIQ',data,pos)
   end=struct.unpack_from('<I',data,pos+(80 if batch else 36))[0]
   if begin!=end or begin!=i+1:unstable+=1;continue
   times.append(ns);statuses.append(kind)
   if batch:
    declared,copied,_,_,_,_,_,stable,finish=struct.unpack_from('<8IQ',data,pos+40)
    if kind in [0,9] and (not stable or copied!=min(64,declared)*4 or (declared>64)!=(kind==9)):bad+=1
    cost.append(finish-ns)
   elif struct.unpack_from('<I',data,pos+16)[0]!=2:bad+=1
  d.update(valid=len(times),unstable=unstable,inconsistent=bad,span_ms=round((max(times)-min(times))/1e6,4) if times else None,kinds=dict(collections.Counter(statuses)))
  if cost:d.update(median_ns=sorted(cost)[len(cost)//2],max_ns=max(cost))
 return out
