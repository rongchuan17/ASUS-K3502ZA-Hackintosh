"""Offline comparison of immutable v9bf2 data, the two MMIO dumps and the active wait entry."""
from pathlib import Path
import struct,re,hashlib,csv,json,collections,sys
root=Path(__file__).resolve().parents[1]
e=root/'证据'
work=root.parent
old=next(work.glob('48-*'))
p=old/'证据/现场'
base=next(work.glob('44-*'))/'候选'
candidate=next(work.glob('47-*'))/'日用候选'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def get(b,o,k):return struct.unpack_from('<'+k,b,o)
def data(name):return (p/name).read_bytes()
def dump(file,lines):
 with (e/file).open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(lines[0]));w.writeheader();w.writerows(lines)
manifest=(old/'SHA256SUMS.txt').read_text().splitlines()
for l in manifest:
 h,name=l.split('  ',1)
 assert sha(old/name)==h,name
print('Archive 48 intact',len(manifest))
q=base/'kernel-v9bf/candidate-build-v2'
m=json.loads((q/'result.json').read_text())
assert m['sha256']==sha(next(q.glob('*.kext/Contents/MacOS/NootedGreen'))) and m['module_uuid'] in (old/'证据/soak.log').read_text()
for f,h in json.loads((q/'source-manifest-after.json').read_text()).items():assert sha(q.parent/'source'/f)==h
print('Kernel',m['module_uuid'],m['source_files'],'files')
for d in [base/'metal-v430',candidate]:
 h=sha(d/'libv9mtlinitfix.dylib');assert h in (old/'证据/soak.log').read_text()
 print(d.name,h)
def queue(d):return (d/'source/queue-candidate.m').read_text()
assert queue(candidate).replace('"v4.30.1"','"v4.30"').replace('V9MTL_V4301_FORCE','V9MTL_V430_FORCE')==queue(base/'metal-v430')
assert sha(candidate/'source/v9clearfix.m')==sha(base/'metal-v430/source/v9clearfix.m')
assert 'v4.30.1:eight pid=9536' in (old/'证据/soak/b01-hot00B.err').read_text()
print('Queue source equivalent after two substitutions, clear identical. Depth/color allocation differs.')
assert data('timeout.bin')==(e/'first.bin').read_bytes()==(e/'last.bin').read_bytes() and data('cross.bin')==(e/'cross.bin').read_bytes()
b=(e/'stranded.bin').read_bytes()
assert len(b)==1344 and get(b,0,'10I')==(0x31445354,1,80,1,1,1,1,0,0,0)
r=get(b,64,'Q18I')
t=data('timeout.bin')
assert r[0]==get(t,32+88,'Q')[0] and r[1:]==(32,2,835143,835142,1,1,1,0,1,1,8,1078722,1078721,0,465,465,0,15)
assert get(t,32+352+256+24,'4I')==(7,1910,14,14)
cross=data('cross.bin')
for off in [32,104]:
 assert get(cross,off+40,'8I')==(15,835143,835142,1,1,8,1078722,1078721)
print('Stranded native wait, timestamps match',r)
g=data('201347.gpuRestart').decode()
assert 'context ID[1910]' in g
busy={int(idx):(int(a,16),int(z,16)) for idx,a,z in re.findall(r'^\s*(\d+):\s+0x(\w+)\s+0x(\w+) <- BUSY',g,re.M)}
assert busy=={1:(642102,642099),8:(1078722,1078721),14:(76404,76396),32:(835143,835142),60:(0,268252)},busy
print('Report submitted / returned',busy)
named={int(a,16):int(v,16) for a,v in re.findall(r'^\[0x(\w+)\]:[^\n]*?:\s*0x(\w+)',g,re.M)}
hexrows={}
for a,vals in re.findall(r'^0x([a-fA-F0-9]{8})\s+:\s+([^\n]+)',g,re.M):
 for i,w in enumerate(re.findall(r'0x(\w+)',vals)):hexrows[int(a,16)+i*4]=int(w,16)
trace=data('trace.bin');h=get(trace,0,'8I')
assert h[:3]==(0x31535742,1,4096) and h[4:7]==(40,1,32)
x=[get(trace,32+(i-1)%4096*40,'IIQ6I') for i in range(h[3]-4095,h[3]+1)]
assert all(a[0]==a[-1]==j for j,a in enumerate(x,h[3]-4095))
assert x[-1][1]==9000 and x[-1][3:7]==(2,32,835143,835142)
records=[];last={}
for a in x:
 if a[1]==5070:
  assert a[3] not in last
  last[a[3]]=a
 elif a[1]==5071:
  z=last.pop(a[3])
  assert z[3:5]==a[3:5] and a[2]>=z[2]
  raw_start=(z[5]>>15)&2047;raw_end=(z[6]>>15)&2047
  assert raw_end==((a[6]>>5)&2047)
  records.append(dict(engine=a[3],slot=a[4],seq=z[0],ns=a[2],raw_lo=hex(z[5]),raw_hi=hex(z[6]),native_type=hex(a[5]),native_detail=hex(a[6]),incoming=raw_start,outgoing=raw_end))
assert not last
dump('csb.csv',records)
lanes=[[a for a in records if a['engine']==eng] for eng in range(3)]
for eng,l in enumerate(lanes):
 assert len(l)==[922,910,26][eng]
 assert all(a['ns']<b['ns'] and (a['slot']+1)%6==b['slot'] for a,b in zip(l,l[1:]))
 mismatch=[]
 for i,(a,z) in enumerate(zip(l[::2],l[1::2])):
  assert a['native_type']=='0x1' and z['native_type'] in ('0x18','0x888')
  if a['incoming']!=z['outgoing']:mismatch.append((i+1,a['incoming'],z['outgoing']))
 print(['RCS','CCS','BCS'][eng],len(l)//2,'pairs. Mismatches',mismatch)
 assert mismatch==([(461,1910,1914)] if eng==0 else [])
rcs,ccs,bcs=lanes
assert bcs[-1]['native_type']=='0x888'
assert rcs[-1]['slot']==3 and rcs[-7]['raw_hi']==rcs[-1]['raw_hi'] and rcs[-7]['raw_lo']==rcs[-1]['raw_lo']
assert rcs[-1]['ns']<ccs[-1]['ns']<bcs[-1]['ns']<x[-1][2]
comparisons=[]
for a in sorted(rcs[-6:],key=lambda t:t['slot']):
 for j in range(2):
  addr=0x2370+8*a['slot']+4*j
  oldword=int(a[['raw_lo','raw_hi'][j]],16)
  assert named[addr]==hexrows[addr]
  comparisons.append(dict(slot=a['slot'],addr=hex(addr),seq=a['seq'],hws=hex(oldword),mmio_named=hex(named[addr]),mmio_hex=hex(hexrows[addr]),match=int(oldword==named[addr])))
dump('slots.csv',comparisons)
assert [r['addr'] for r in comparisons if not r['match']]==['0x238c']
assert named[0x238c]==1910<<15 and named[0x23a0]&15==hexrows[0x23a0]&15==3
assert get(data('reset.bin'),32+56,'4I')==(1,0,3,1)
print('Slot comparison 11/12 words equal. Difference',comparisons[7])
print('0x23a0',hex(named[0x23a0]),hex(hexrows[0x23a0]),'reset head=3')
for name,a in [('prior_slot3',rcs[-7]),('rcs_start',rcs[-2]),('rcs_end',rcs[-1]),('ccs_end',ccs[-1]),('bcs_wait',bcs[-1]),('timeout',dict(ns=x[-1][2]))]:
 print(name,a['ns'],'delta from RCS end (us)',(a['ns']-rcs[-1]['ns'])/1e3)
assert get((e/'task.bin').read_bytes(),0,'4I')==(0x334b4c54,1,48,0)
print('TaskLink not frozen. No attribution from rolling ring.')
assert all(not get(t,off,'Q')[0]&0x80 for off in (48,128,400,480))
print('Timeout snapshots × 4 use HWS. Display range',get(t,32+8+56,'2I'))
for path in sorted(work.glob('4[013]-*/证据/**/trace.bin')):
 raw=path.read_bytes()
 hdr=get(raw,0,'8I')
 assert hdr[:3]==(0x31535742,1,4096) and hdr[4]==40
 n=hdr[3]
 events=[get(raw,32+(j-1)%4096*40,'IIQ6I') for j in range(n-4095,n+1)]
 assert all(a[0]==a[-1]==j for j,a in enumerate(events,n-4095))
 a=[v for v in events if v[1]==5070 and v[3]==0]
 pairs=[(u,z) for u,z in zip(a,a[1:]) if u[6]>>15==2047 and z[5]>>15==2047 and (u[4]+1)%6==z[4]]
 print('Archive comparator',path.relative_to(work),sha(path)[:12],len(pairs),'simple adjacent pairs, mismatched',sum(u[5]>>15!=z[6]>>15 for u,z in pairs))
