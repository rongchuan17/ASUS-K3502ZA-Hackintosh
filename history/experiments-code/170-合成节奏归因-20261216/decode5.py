import struct
N=2048
def decode(raw):
 v=struct.unpack('<2051Q',raw)
 count,end,now=v[0],v[-2],v[-1]//1000
 if end<count:raise ValueError('invalid sequence')
 rows=[];lost=0;repeats=[];prev=None
 for i in range(max(0,end-N),count):
  w=v[1+i%N]
  seq=(w>>21)&31
  age=(now-(w>>26))%(1<<38)
  bit=w&63;tier=w>>6&3;depth=w>>8&15;peer=w>>12&63
  rem=w>>18&1;vac=w>>19&1;same=w>>20&1
  if seq!=(i//N)%32 or not depth or age>min(60000000,now) or (rem and depth<2) or (vac and peer!=bit):
   lost+=1;prev=None;continue
  t=now-age
  row=[i,t,tier,bit,depth,peer,rem,vac,same]
  if prev and 0<t-prev[1]<50000 and prev[2:4]==row[2:4] and prev[6] and prev[7] and same and peer!=bit:
   repeats.append([i,t,tier,bit,peer,t-prev[1]])
  rows.append(row);prev=row
 return dict(count=count,end=end,now=now,excluded=lost,rows=rows,repeats=repeats)
