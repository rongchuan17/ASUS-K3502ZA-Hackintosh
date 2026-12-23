from watch import *
from collections import Counter
import struct,csv
a=root/'证据'
def unpack(b,o,s):return struct.unpack_from('<'+s,b,o)
def ring(b,cap):
 h=unpack(b,0,'8I')
 assert h[:3]==(0x31535742,1,cap) and h[4]==40 and h[5] in (0,1) and len(b)==32+40*cap
 r=[]
 for i in range(max(1,h[3]-cap+1),h[3]+1):
  x=unpack(b,32+(i-1)%cap*40,'IIQ6I')
  assert i==x[0]==x[-1]
  r.append(x)
 marker=[x for x in r if x[1]==9000]
 late=[]
 if h[5]:
  assert len(marker)==1 and marker[0][4]==h[6]
  m=marker[0]; late=[x for x in r if x[0]>m[0] or x[2]>m[2]]
  if late:r=[x for x in r if x[0]<min(z[0] for z in late)]
 else:assert not marker
 return r,h[5],len(late)
def inspect(r,seen,boot,rows,key):
 ev=[x for x in r if x[3]==2 and x[1] in (5070,5071,3070,3071,3072,3073,3074)]
 for j,x in enumerate(ev):
  if x[1]!=5071 or x[5] not in (0x888,24):continue
  if j<1 or j+3>=len(ev):continue
  raw,copy,cvt,slots=ev[j-1],*ev[j+1:j+4]
  if (raw[1],copy[1],cvt[1],slots[1])!=(5070,3070,3071,3072):continue
  if raw[4:7]!=copy[4:7] or x[4:7]!=cvt[4:7] or x[4]!=raw[4] or slots[4]>1:continue
  if not raw[2]<=x[2]<=copy[2]<=cvt[2]<=slots[2]:continue
  uid=(boot,x[0])
  if uid in seen:
   assert seen[uid]==(x,slots);continue
  seen[uid]=(x,slots)
  ctx=(x[6]>>5)&2047;active=slots[5];pend=slots[6]
  relation='both' if active==pend==ctx else 'active' if active==ctx else 'pending_only' if pend==ctx else 'neither'
  rows.append([key,boot[:8],x[0],hex(x[5]),ctx,active,pend,relation,int(j+4<len(ev) and ev[j+4][1]==3073)])
def analyze():
 cap=Path.home()/'Library/Application Support/K3502ZAWakeSourceDiagnostics/captures'
 old=next(root.parent.glob('40-v9be2*'))/'证据'
 seen={};keys=set();sessions=set();rows=[];manifest=[];s=Counter()
 for f in sorted(cap.glob('*/asus-bcs-wake-source-v1.bin')):
  b=f.read_bytes();s['read']+=1
  if len(b)!=163872 or unpack(b,0,'3I')!=(0x31535742,1,4096):continue
  r,fr,late=ring(b,4096)
  events=[x for x in r if x[1]==5071 and x[3]==2]
  if not events:continue
  m=f.parent/'SHA256SUMS.txt';j=f.parent/'summary.json'
  if not m.is_file():continue
  d={l.split('  ',1)[1]:l[:64] for l in m.read_text().splitlines()}
  assert all(hashfile(l)==d[l.name] for l in [j,f])
  meta=json.loads(j.read_text())['system'];assert meta['exit_code']==0
  boot=meta['stdout'].splitlines()[0].split()[-1];k=boot,d[f.name]
  if k in keys:continue
  keys.add(k)
  if not all(y[4]==(x[4]+1)%6 and x[2]<=y[2] for x,y in zip(events,events[1:])):continue
  manifest.append([f.parent.name[:15],boot[:8],k[1],late]);sessions.add(boot)
  s['late']+=late;s['used']+=1
  inspect(r,seen,boot,rows,'archive')
 s['sessions']=len(sessions)
 run=next(a.glob('observe-*'));meta=json.loads((run/'session.json').read_text())
 assert meta['header'] and not meta['issue'] and meta['matched']==0 and meta['elapsed_s']>=150
 details={}
 for p in [old,next((v/'证据').glob('cross-*')),run/'start',run/'finish']:
  if p.parent==run:
   rr=json.loads((p/'receipt.json').read_text());assert rr['status']==0
   for name,digest in rr['sha'].items():assert hashfile(p/name)==digest
   for name,magic,ii in [('start',0x50454b57,7),('end',0x50454b57,7),('reset',0x31525047,3),('timeout',0x31474955,3)]:
    h=unpack((p/(name+'.bin')).read_bytes(),0,'12I');assert h[0]==magic and h[ii]==0
  key='12-54' if p==old else p.name
  for name,n in [('trace',4096),('recent',1024)]:
   f=p/(name+'.bin')
   if not f.exists():continue
   r,fr,late=ring(f.read_bytes(),n);k=key+'-'+name
   inspect(r,{},key,rows,k)
   item=dict(duration_ms=(r[-1][2]-r[0][2])/1e6,late=late,frozen=fr,encodes=Counter(x[4] for x in r if x[1]==1030),engines=Counter(x[3] for x in r if x[1]==5071),pushes=Counter(x[4] for x in r if x[1]==2088),guard_mismatch=sum(x[1]==3073 for x in r))
   if name=='trace' and (p/'batch.bin').exists():
    b=(p/'batch.bin').read_bytes();h=unpack(b,0,'12I')
    assert h[:3]==(0x39424342,2,64) and h[4:6]==(344,0) and not h[8]
    counts=Counter();links=Counter()
    for i in range(h[3]-63,h[3]+1):
     z=unpack(b,48+(i-1)%64*344,'IIQ4IQ8IQII')
     assert z[0]==i==z[17] and z[1] in (0,9) and z[15] and z[2]<=z[16]
     pair=str(z[4])+'/'+str(z[5]);counts[pair]+=1
     pre=[x for x in r if x[1]==1030 and x[4]==z[4] and x[6]==z[3] and x[2]<=z[2]]
     post=[x for x in r if x[1]==1033 and x[4]==z[4] and x[6]==z[3] and x[2]>=z[16]]
     if len(pre)==len(post)==1 and pre[0][5]==z[10]==z[11]:links[pair]+=1
    item.update(batch=counts,matched=links)
   details[k]=item
 summary=Counter('/'.join(map(str,[x[0],x[3],x[7],x[8]])) for x in rows)
 for file,header,data in [('slots','sample session seq event ctx active pending match mismatch',rows),('input','time session sha256 late',manifest)]:
  with (a/(file+'.csv')).open('w') as out:
   writer=csv.writer(out);writer.writerow(header.split());writer.writerows(data)
 result=dict(files=s,groups=summary,details=details)
 (a/'slots.json').write_text(json.dumps(result,indent=2))
 print(s,summary);print({k:v for k,v in details.items() if k.startswith(('start','finish'))})
if __name__=='__main__':analyze()
