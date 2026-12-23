import struct
def decode(raw,kind):
 n={'push':4096,'display':2048}[kind]
 v=struct.unpack('<%dQ'%(n+3),raw)
 first,end,ns=v[0],v[-2],v[-1]
 if end<first or not ns:raise ValueError('counter or clock')
 now=ns//1000
 rows=[]
 for i in range(max(0,end-n),first):
  w=v[1+i%n]
  if not w or w>>54!=(i//n)%1024:continue
  k=w&7
  if k not in ([1] if kind=='push' else range(2,7)):raise ValueError('event kind')
  age=(now-(w>>18))%(1<<36)
  if age>min(now,60000000):continue
  cost=w>>3&32767
  if age<cost:continue
  rows.append([i,now-age,k,cost if cost!=32767 else None])
 return dict(begin=first,end=end,snapshot_ns=ns,rows=rows,excluded=min(first,n)-len(rows))
