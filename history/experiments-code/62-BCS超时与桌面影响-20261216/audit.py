from pathlib import Path
import struct,re
for name,pattern in [('old','52-*/证据'),('ws','58-*/现场')]:
 p=next(Path('..').glob(pattern))
 lines=[x.split() for x in Path(name+'.txt').read_text().splitlines()]
 def event(key):
  rows=[x for x in lines if key in ' '.join(x[7:])]
  assert len(rows)==1
  return rows[0]
 a,b,c,d,e=events=[event(x)for x in ['initial wait','timeout waiting','GPURestartDequeued','GPURestartBegin','GPURestartEnd']]
 assert len({x[5]for x in events})==1 and all('stampIdx=33' in ' '.join(x) for x in [c,d,e])
 def t(x):return int(x[2])
 tid=a[5]
 ws=[x for x in lines if x[3]=='WindowServer' and x[5]==tid]
 other=[x for x in lines if x[3]=='WindowServer' and x[5]!=tid]
 prev=max((x for x in ws if t(x)<t(a)),key=t)
 post=min((x for x in ws if t(x)>t(e)),key=t)
 assert not any(t(a)<=t(x)<=t(e) for x in ws)
 assert prev[4]==post[4]
 raw=(p/'timeout.bin').read_bytes()[32:]
 before,after=[struct.unpack_from('<6Q8I',raw,j) for j in (8,88)]
 assert before[-1]==after[-1]==1 and before[10:13]==after[10:13]
 for x in [a,b]:assert f'stamp {before[10]} (gpu_stamp={before[11]})' in ' '.join(x)
 r=(p/'trace.bin').read_bytes()
 n=struct.unpack_from('<I',r,12)[0]
 def row(i):return struct.unpack_from('<IIQ6I',r,32+(i-1)%4096*40)
 z=next(row(i) for i in range(n,n-100,-1) if row(i)[1]==3073)
 assert row(n)[1]==9000 and row(n)[2]==before[0]
 print(name,'WindowServer pid',prev[4],'tid',tid,hex(int(tid)),prev[1],post[1])
 print('same thread log gap ms',(t(post)-t(prev))/1e6,'other WS records during',sum(t(a)<=t(x)<=t(e) for x in other))
 print('stamps',before[10:13],'progress calls and result code',before[-1],after[-1])
 print('first expired to timeout',(t(b)-t(a))/1e6,'dequeue to begin',(t(d)-t(c))/1e6,'restart',(t(e)-t(d))/1e6)
 print('native window',(after[0]-before[0])/1e6,'unaccounted in dequeue to begin us',((t(d)-t(c))-(after[0]-before[0]))/1000)
 print('CSBX to timeout',(before[0]-z[2])/1e6,'CSBX to restart end estimated ms',(before[0]-z[2]+t(e)-t(b))/1e6,'clock offset at timeout ms',(t(b)-before[0])/1e6)
 print('observed first expired to restart end ms',(t(e)-t(a))/1e6)
