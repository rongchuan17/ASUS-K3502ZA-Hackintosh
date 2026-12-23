from pathlib import Path
import struct,json,re,hashlib
P=Path(__file__).resolve().parents[1]/'现场'
p=P
def read(path,magic,size,n):
    b=(p/(path+'.bin')).read_bytes()
    h=struct.unpack_from('<8I',b)
    assert h[:3]==(magic,1,n) and h[4]==size and len(b)==32+n*size
    return h,[b[32+j*size:32+(j+1)*size] for j in range(n)]
def get(b,pos,fmt):return struct.unpack_from('<'+fmt,b,pos)
h,t=read('timeout',0x31474955,352,8)
assert h[3]==1 and h[5]==0
out={}
timeouts=[]
for i,b in enumerate(t[:h[3]]):
    seq,ch=get(b,0,'II')
    result,calls,end=get(b,336,'QII')
    before,after=[get(b,j,'6Q8I') for j in (8,88)]
    active=get(b,168,'9Q4I')
    fst,snd=[get(b,j,'3Q4I') for j in (256,296)]
    assert i+1==seq==end and before[0]<after[0] and before[6]&after[6]&15==15
    timeouts.append(dict(seq=seq,channel=ch,before_ns=before[0],after_ns=after[0],duration_ms=(after[0]-before[0])/1e6,submitted=before[10],returned=before[11],cached=before[12],after_submitted=after[10],after_returned=after[11],result_nonzero=bool(result),calls=calls,valid=active[9],engine=active[10],bank=active[11],slots=[bool(y) for y in active[4:8]],context_id=fst[4],context_channel=fst[5],context_ring=fst[6]))
out['timeouts']=timeouts
h,r=read('reset',0x31525047,384,8)
print(timeouts,'reset',h[3]);assert h[3]==0
h,tr=read('trace',0x31535742,40,4096)
assert h[5:7]==(1,33)
last={};lanes={0:[],2:[]}
for j in range(h[3]-4095,h[3]+1):
 x=get(tr[(j-1)%4096],0,'IIQ6I');assert x[0]==x[-1]==j
 if x[1]==5070:last[x[3]]=x
 if x[1]==5071:
  z=last.pop(x[3]);assert z[3:5]==x[3:5];lanes[x[3]].append((z[4],z[5],z[6],x[5],x[6],x[2]))
assert not last
for eng,a in lanes.items():
 pairs=[(u,v) for u,v in zip(a,a[1:]) if u[3]==1 and v[3] in (24,2184)]
 bad=[(u,v) for u,v in pairs if u[1]>>15!=v[2]>>15]
 print(eng,len(a),len(pairs),'bad',len(bad),bad[:3],'last',a[-2:])
 print('slot gaps',sum((u[0]+1)%6!=v[0] for u,v in zip(a,a[1:])))
print('cross',get((p/'cross.bin').read_bytes(),0,'4I'))
for a in lanes[2][-14:]:print(a[0],*[hex(y) for y in a[1:5]],a[5])
import re
g=(p/'110911.gpuRestart').read_text()
mm={}
for addr,vals in re.findall(r'^0x([a-fA-F0-9]{8})\s+:\s+([^\n]+)',g,re.M):
 for i,w in enumerate(re.findall(r'0x(\w+)',vals)):mm[int(addr,16)+4*i]=int(w,16)
z=lanes[2][-1];a=lanes[2][-2]
assert lanes[2][-7][:3]==z[:3] and a[1]>>15==12 and z[2]>>15==((z[4]>>5)&2047)==6
assert z[0]==(mm[0x223a0]&15)==1 and z[3]==0x888
diff=[]
for row in lanes[2][-6:]:
 for j in range(2):
  addr=0x22370+8*row[0]+4*j
  if row[j+1]!=mm[addr]:diff.append((hex(addr),hex(row[j+1]),hex(mm[addr])))
print('diff',diff,'same slot previous us',(z[-1]-lanes[2][-7][-1])/1e3,'timeout delay ms',(timeouts[0]['before_ns']-z[-1])/1e6)
assert all((u[0]+1)%6==v[0] for a in lanes.values() for u,v in zip(a,a[1:]))
assert all(v[2]>>15==((v[4]>>5)&2047) for a in lanes.values() for v in a)
print('final trace',x)
pairs=[]
for eng,rows in lanes.items():
 for a,b in zip(rows,rows[1:]):
  if a[3]==1 and b[3] in (24,2184):pairs.append([eng,a[1],a[2],b[1],b[2],b[0],a[1]>>15,b[4],b[3]])
(p/'new.json').write_text(json.dumps(pairs))
rows=[get(tr[(j-1)%4096],0,'IIQ6I') for j in range(h[3]-4095,h[3]+1)]
reject=[r for r in rows if r[1] in (3073,3074)]
assert not any(get((p/'timeout.bin').read_bytes(),off,'Q')[0]&0x80 for off in (48,128))
print("reject records",reject)
assert 'Signature:           2800' in g and 'context ID[12]' in g and '33:   0x000004b7   0x000004b5 <- BUSY' in g
assert diff==[('0x22378','0x3ff801c','0x3ff8018'),('0x2237c','0x30004','0x60000')]
assert x[1]==9000 and x[3:7]==(2,33,1207,1205)
assert len(reject)==2 and reject[0][3:7]==(2,0,6,0x43534258) and reject[1][3:7]==(2,12,0xffffffff,0)
assert z[5]<reject[0][2]<reject[1][2]<timeouts[0]['before_ns']
for r in rows[-26:]:print(r[0],r[1],round((r[2]-z[5])/1e6,6),*r[3:7])
print('PASS capture consistency')
