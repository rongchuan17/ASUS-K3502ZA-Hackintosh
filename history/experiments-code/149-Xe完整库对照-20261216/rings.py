import struct,glob
for p in sorted(glob.glob('*.bin')):
 data=open(p,'rb').read()
 magic,version,cap,n,size,frozen,fault,_=struct.unpack_from('<8I',data)
 assert (magic,version,size,len(data))==(0x31535742,1,40,32+40*cap)
 rows=[r for i,r in enumerate(struct.iter_unpack('<IIQIIIIII',data[32:])) if r[0]==r[-1]!=0 and (r[0]-1)%cap==i and n-cap<r[0]<=n]
 ts=[r[2] for r in rows]
 print(p,len(ts),min(ts),max(ts),frozen,[(r[2],r[3]) for r in rows if r[1]==1078])
