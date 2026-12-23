from decode import *
def sim(kind):
 b=bytearray(2832)
 struct.pack_into('<4I',b,0,0x31574358,1,176,1)
 struct.pack_into('<4I',b,16,1,28,3,2)
 for pos in [32,104]:
  struct.pack_into('<Q',b,pos,pos)
  x=[15,24574,24573,1,0,32,1142929,1142928]
  y=[15,1142929,1142928,1,0,28,24574,24573]
  if kind=='unset':x[3]=y[3]=0
  if kind=='stale':x[7]+=1;y[7]+=1
  if kind=='missing':x[0]=y[0]=3
  if kind=='unrelated':x[5]=y[5]=1
  if kind=='partial':y[3]=0
  if kind=='outside':x[6]+=1;y[6]+=1
  if kind=='advance' and pos==104:y[2]+=1
  if kind=='wrap':x[2]=0xffffffff;x[1]=2;y[6]=1;y[7]=0xffffffff
  if kind=='ambig':x[1]=x[2]+0x80000000
  struct.pack_into('<16I',b,pos+8,*x,*y)
 struct.pack_into('<4I',b,176,4 if kind=='epoch' else 3,0,0 if kind=='torn' else 1,0)
 return b
for k,n in [('both',2),('wrap',2),('partial',1),('unset',0),('stale',0),('missing',0),('unrelated',0),('outside',0),('advance',0),('epoch',0),('ambig',0)]:
 need(len(decode(sim(k))[0]['stable_candidates'])==n,k)
for b in [sim('torn'),sim('both')[:-1],bytearray(2832)]:
 try:decode(b)
 except ValueError:continue
 raise ValueError('must reject malformed input')
print('synthetic cases=11 invalid_buffers=3 PASS')
