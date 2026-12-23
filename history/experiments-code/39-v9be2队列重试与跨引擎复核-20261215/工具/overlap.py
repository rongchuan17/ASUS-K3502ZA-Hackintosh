"""Bounded observation intervals. Omit raw pointers, never query the live GPU."""
from prepare import *
from collections import Counter
import struct,csv,statistics as st
cap=Path.home()/'Library/Application Support/K3502ZAWakeSourceDiagnostics/captures'
def validate(p):
 hashes={q:h for h,q in (z.split('  ',1) for z in (p.parent/'SHA256SUMS.txt').read_text().splitlines())}
 for f in [p,p.parent/'summary.json']:check(sha(f)==hashes[f.name],f.name)
 m=json.loads((p.parent/'summary.json').read_text())
 check(m['system']['exit_code']==0,'boot')
 return m['system']['stdout'].splitlines()[0].split()[-1],m['reason']
def table(name,rows):
 with (a/name).open('w') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def process():
 stats=Counter();capture=[];intervals=[];used={};unique=set();boots=set();ambiguous=0
 for f in sorted(cap.glob('*/asus-bcs-wake-source-v1.bin')):
  data=f.read_bytes();stats['files']+=1
  if len(data)!=163872:continue
  magic,version,size,total,rsize,frozen,fault,res=struct.unpack_from('<8I',data)
  if (magic,version,size,rsize)!=(0x31535742,1,4096,40):continue
  raw=list(struct.iter_unpack('<IIQ6I',data[32:]))
  if not any(x[1]==5071 and x[3]==1 for x in raw):continue
  stats['ccs_files']+=1
  boot,reason=validate(f)
  key=(boot,sha(f))
  if key in unique:
   stats['same_file']+=1;continue
  unique.add(key);boots.add(boot)
  code=f.parent.name[:15];kind='open' if not frozen else '803' if code=='20261211-112017' else '801' if code=='20261211-172600' else 'other'
  check(total>=4096 and frozen in (0,1),'size')
  rec=[]
  for seq in range(total-4095,total+1):
   z=raw[(seq-1)%4096]
   check(z[0]==seq==z[-1] and z[2]>0,code)
   rec.append(z)
  final=max(x[2] for x in rec)
  if frozen:check(rec[-1][1]==9000 and final==rec[-1][2],'freeze')
  events={}
  for engine in [0,1,2]:
   entries=[z for z in rec if z[3]==engine and z[1] in (5070,5071)]
   if entries and entries[0][1]==5071:entries=entries[1:];stats['boundary_loss']+=1
   if entries and entries[-1][1]==5070:entries=entries[:-1];stats['boundary_loss']+=1
   check(len(entries)%2==0,'pairs')
   paired=[]
   for x,y in zip(entries[::2],entries[1::2]):
    check(x[1]==5070 and y[1]==5071 and x[4]==y[4] and x[2]<=y[2],code+' pair')
    check(not paired or y[2]>=paired[-1][2],code+' time')
    paired.append(y)
   events[engine]=paired
  ccs=events[1];rcs=events[0]
  capture.append(dict(time=code,session=boot[:8],reason=reason,kind=kind,trace_sha=key[1],first_seq=total-4095,last_seq=total,ccs=len(ccs),rcs=len(rcs)))
  for j,start in enumerate(ccs):
   if start[5]!=1:continue
   # End at the next decoded CCS event, whether completion, preemption or another type.
   nxt=ccs[j+1] if j+1<len(ccs) else None
   if nxt and nxt[4]!=(start[4]+1)%6:
    stats['discontinuous']+=1;continue
   lo=start[2];hi=nxt[2] if nxt else final
   prev=[x for x in rcs if x[2]<lo]
   during=[x for x in rcs if lo<x[2]<hi]
   last=prev[-1] if prev else None
   row=dict(kind=kind,sample=code,session=boot[:8],seq=start[0],duration_us=round((hi-lo)/1000,3),next_event=hex(nxt[5]) if nxt else 'cut',prior_render=hex(last[5]) if last else 'none',prior_us=round((lo-last[2])/1000,3) if last else '',render_end=sum(x[5]==0x18 for x in during),render_start=sum(x[5]==1 for x in during),blit_end=sum(x[5]==0x18 and lo<x[2]<hi for x in events[2]))
   event=(boot,start[0])
   if event in used:
    stats['overlap']+=1
    old=used[event]
    if old['next_event']!='cut' and nxt:check(old['duration_us']==row['duration_us'] and old['next_event']==row['next_event'],'overlap mismatch')
    if old['next_event']!='cut' or (not nxt and old['duration_us']>=row['duration_us']):continue
   used[event]=row
 intervals=sorted(used.values(),key=lambda z:(z['sample'],z['seq']))
 table('captures.csv',capture);table('ccs-starts.csv',intervals)
 stats['sessions']=len(boots);stats['unique_traces']=len(capture)
 out={'stats':dict(stats)}
 for kind in ('open','803','801'):
  z=[x for x in intervals if x['kind']==kind];complete=[x for x in z if x['next_event']!='cut']
  close=[x for x in complete if x['prior_render']=='0x1' and x['prior_us']<=100]
  out[kind]=dict(samples=len([c for c in capture if c['kind']==kind]),starts=len(z),following=Counter(x['next_event'] for x in z),max_to_next_us=max(x['duration_us'] for x in complete),near=len(close),near_with_rcs_end=sum(bool(x['render_end']) for x in close),near_next=Counter(x['next_event'] for x in close),with_rcs_end=sum(bool(x['render_end']) for x in complete),cut_us=[x['duration_us'] for x in z if x['next_event']=='cut'])
 (a/'ccs-summary.json').write_text(json.dumps(out,indent=2))
 print(out)
if __name__=='__main__':process()
