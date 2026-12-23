from prepare import *
import re,struct,csv,collections
p=root.parent
cap=Path.home()/'Library/Application Support/K3502ZAWakeSourceDiagnostics/captures'
reports=list(csv.DictReader((next(p.glob('35-v9be2*'))/'证据/reports.csv').read_text().splitlines()))
def checked(folder,name):
 pairs=dict((n,h) for h,n in (row.split('  ',1) for row in (folder/'SHA256SUMS.txt').read_text().splitlines()))
 check(sha(folder/name)==pairs[name],name)
 return (folder/name).read_bytes()
def get(codes,src,sig,at):
 old=next((p/'07-增量诊断').glob(src))
 manifest=json.loads((old/'candidate-build/source-manifest-after.json').read_text())
 for f in ('kern_gen11.cpp','ASUSWakeSourceTrace.hpp','ASUSGpuResetDiag.hpp','ASUSUiTimeoutDiag.hpp'):
  check(manifest[f]==sha(old/'source'/f),f)
 s=(old/'source/kern_gen11.cpp').read_text()
 for frag in ('asusWakeSourceEvent(5070,traceDesc[0],idx,lo,hi)','asusWakeSourceEvent(5071,traceDesc[0],idx,out?out[0]:0,out?out[1]:0)'):
  check(s.count(frag)==1,frag)
 dirs=[next(cap.glob('20261211-'+code+'-*')) for code in codes]
 ids=[];hashes=[]
 for d in dirs:
  meta=json.loads(checked(d,'summary.json'));check(meta['system']['exit_code']==0,'meta')
  ids.append(meta['system']['stdout'].splitlines()[0])
  raw,u,g=[checked(d,k) for k in ('asus-bcs-wake-source-v1.bin','asus-ui-timeout-v1.bin','asus-gpu-reset-v1.bin')]
  hashes.append(sha(d/'asus-bcs-wake-source-v1.bin'))
 check(len(set(ids))==len(set(hashes))==1,'capture chain')
 h=struct.unpack_from('<8I',raw)
 check(h[:3]==(0x31535742,1,4096) and h[4:6]==(40,1) and len(raw)==163872,'trace header')
 records=sorted(struct.iter_unpack('<IIQ6I',raw[32:]))
 check(all(x[0]==x[-1]==h[3]-4095+i and x[2]>0 for i,x in enumerate(records)),'sequence')
 check(all(z==records[(j+1-(h[3]-4095))%4096] for j,z in enumerate(struct.iter_unpack('<IIQ6I',raw[32:]))),'slot')
 marker=records[-1];zero=marker[2]
 check(marker[1]==9000 and marker[4]==h[6] and sum(z[1]==9000 for z in records)==1,'boundary')
 check(len(u)==2848 and struct.unpack_from('<5I',u)[:3]==(0x31474955,1,8) and struct.unpack_from('<I',u,16)[0]==352,'timeout header')
 check(struct.unpack_from('<IIQ',u,32)==(1,h[6],zero) and struct.unpack_from('<I',u,380)[0]==1,'first timeout')
 check(struct.unpack_from('<2I',u,32+8+64)==marker[5:7],'freeze pair')
 active=struct.unpack_from('<4I',u,32+280)
 check(active[0]==7,'active context')
 check(len(g)==3104 and struct.unpack_from('<5I',g)==(0x31525047,1,8,1,384),'reset header')
 check(struct.unpack_from('<3I',g,32)==(1,0,1) and struct.unpack_from('<I',g,408)[0]==1,'reset record')
 start,end=struct.unpack_from('<2Q',g,32+40);check(zero<=start<=end,'timeline')
 report,=[x for x in reports if x['time']==at]
 f,=Path('/Library/Logs/DiagnosticReports').glob('Kernel_'+at+'_*.gpuRestart')
 check(sha(f)==report['hash'] and int(report['signature'])==sig,'report')
 oslog=f.read_text()
 ctx=int(re.search(r'Processing hang for hardware context ID\[(\d+)\]',oslog)[1])
 busy={int(i):(int(x,16),int(y,16)) for i,x,y in re.findall(r'(?m)^ *(\d+):\s+(0x\w+)\s+(0x\w+) <- BUSY',oslog)}
 check(busy[h[6]]==marker[5:7] and ctx==active[1],'OS match')
 engines={};timeline=[]
 for j,eng in enumerate(['RCS','CCS','BCS']):
  stream=[x for x in records if x[3]==j and x[1] in (5070,5071)]
  check(len(stream)%2==0 and all(x[2]<=y[2]<=zero for x,y in zip(stream,stream[1:])),'time')
  pairs=[]
  for x,y in zip(stream[::2],stream[1::2]):
   check(x[1]==5070 and y[1]==5071 and x[4]==y[4]<6,'pair')
   if pairs:check((pairs[-1][0][4]+1)%6==x[4],'CSB cursor')
   pairs.append((x,y))
   timeline.append(dict(serial=y[0],engine=eng,position=y[4],ms_vs_freeze=round((y[2]-zero)/1e6,6),event=hex(y[5]),raw_low=hex(x[5]),raw_high=hex(x[6]),converted_high=hex(y[6])))
  sequence=collections.Counter(hex(y[5]) for x,y in pairs)
  origins=[(u,z) for (x,u),(w,z) in zip(pairs,pairs[1:]) if u[5]==1]
  gaps=[(z[2]-u[2])/1e6 for u,z in origins]
  handed=[((x[5]>>15)&2047,(z[6]>>5)&2047) for (x,y),(w,z) in zip(pairs,pairs[1:]) if y[5]==1 and z[5] in (0x18,0x888)]
  last,typed=pairs[-1]
  engines[eng]=dict(count=len(pairs),types=sequence,last_ms=round((typed[2]-zero)/1e6,6),last_type=hex(typed[5]),start_to_next_count=len(gaps),max_start_to_next_ms=round(max(gaps),6),prior_context_equal=sum(x==y for x,y in handed),prior_context_pairs=len(handed),last_start_context_hint=((last[5]>>15)&2047) if typed[5]==1 else None)
 check(engines['RCS']['last_start_context_hint']==ctx,'cross check')
 timeline.sort(key=lambda x:x['serial'])
 with (a/('trace-'+str(sig)+'.csv')).open('w') as file:
  writer=csv.DictWriter(file,fieldnames=timeline[0]);writer.writeheader();writer.writerows(timeline)
 return dict(signature=sig,report=report['hash'],session_prefix=ids[0].split()[-1][:8],trace_sha=hashes[0],captures=codes,channel=h[6],active_channel=active[2],active_context=ctx,stamp=marker[5:7],freeze_to_reset_ms=round((start-zero)/1e6,6),engines=engines)
rows=[get(['112017','112020','112028'],'20261210-1935-*/revision-v9af',803,'2026-12-11-112019'),get(['172600','172602','172610'],'20261211-1337-*',801,'2026-12-11-172603')]
for row in rows:
 print(row['signature'],row['channel'],row['active_channel'],row['active_context'],row['freeze_to_reset_ms'])
 for engine,info in row['engines'].items():print(engine,*info.values())
(a/'sessions.json').write_text(json.dumps(rows,indent=2))
