from pathlib import Path
import datetime as dt,re,csv
D=Path('/Library/Logs/DiagnosticReports')
def reports():
 for p in sorted(D.glob('Kernel_*.gpuRestart')):
  s=p.read_text()
  stamp=p.name[7:24]
  d=dt.datetime.strptime(stamp,'%Y-%m-%d-%H%M%S')
  sig=re.search(r'Signature: +(\d+)',s)[1]
  ctx=re.search(r'context ID\[(\d+)\]',s)[1]
  busy=re.findall(r'^\s*(\d+):\s+0x\w+\s+0x\w+ <- BUSY',s,re.M)
  mm={}
  for addr,vals in re.findall(r'^0x([a-fA-F0-9]{8})\s+:\s+([^\n]+)',s,re.M):
   for i,w in enumerate(re.findall(r'0x(\w+)',vals)):mm[int(addr,16)+4*i]=int(w,16)
  idx=mm.get(0x223a0,15)&15
  word=lambda j:tuple(mm.get(0x22370+8*(j%6)+k,0) for k in (0,4))
  prev,cur=(word(idx-1),word(idx)) if idx<6 else ((0,0),(0,0))
  yield d,sig,ctx,'/'.join(busy),idx,prev[0]>>15,cur[1]>>15,hex(cur[0]&32767),hex(cur[1]&32767)
if __name__=='__main__':
 with open('reports.csv','w') as f:
  w=csv.writer(f);w.writerow('date signature context busy bcs_slot previous_id reported_id low_flags high_flags'.split())
  w.writerows(reports())
