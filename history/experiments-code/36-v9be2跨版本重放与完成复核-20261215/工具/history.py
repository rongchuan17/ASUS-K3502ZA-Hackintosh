"""Read existing OS and collector evidence only. Do not query any live accelerator."""
from pathlib import Path
import json,hashlib,struct,re
r=Path(__file__).resolve().parents[1];root=r.parent;a=r/'证据'
cap=Path.home()/'Library/Application Support/K3502ZAWakeSourceDiagnostics/captures'
af=next((root/'07-增量诊断').glob('20261210-1935-*/revision-v9af'))
be=next(root.glob('26-v9be系统级*/候选/kernel-v9be2'))
def must(x,m):
 if not x:raise ValueError(m)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def source(d):
 hashes=json.loads((d/'candidate-build/source-manifest-after.json').read_text())
 for k in ('ASUSUiTimeoutDiag.hpp','ASUSGpuResetDiag.hpp','ASUSResetPendingReplay.hpp','kern_gen11.cpp'):
  must(sha(d/'source'/k)==hashes[k],k)
 return {k:hashes[k] for k in hashes if k in ('ASUSUiTimeoutDiag.hpp','ASUSGpuResetDiag.hpp','ASUSResetPendingReplay.hpp','kern_gen11.cpp')}
def checked(p,k):
 lines=(p/'SHA256SUMS.txt').read_text().splitlines()
 hashes={n:h for h,n in (z.split('  ',1) for z in lines)}
 must(sha(p/k)==hashes[k],p.name+'/'+k)
 return (p/k).read_bytes()
def rows(b,magic,size):
 h=struct.unpack_from('<8I',b)
 must(len(b)==32+8*size and h[:3]==(magic,1,8) and h[4]==size,'ABI')
 for j in range(min(h[3],8)):
  z=b[32+j*size:32+(j+1)*size]
  must(struct.unpack_from('<I',z)[0]==j+1,'sequence')
  yield z
def ui(b):
 out=[]
 for z in rows(b,0x31474955,352):
  start,ch=struct.unpack_from('<II',z)
  result,calls,end=struct.unpack_from('<QII',z,336)
  if start!=end:
   out.append(dict(index=ch,complete=False));continue
  before,after=(struct.unpack_from('<6Q8I',z,p) for p in (8,88))
  must(all((s[6]&15)==15 for s in (before,after)) and before[0]<=after[0],'stamps')
  v=struct.unpack_from('<9Q4I',z,168)
  out.append(dict(index=ch,complete=True,before_ns=before[0],after_ns=after[0],submitted_before=before[10],submitted_after=after[10],gpu_before=before[11],gpu_after=after[11],cached_after=after[12],progress_calls=before[13],progress_first=after[13],active_calls=calls,active_valid=v[9],engine=v[10],descriptor=v[12],bank=v[11],occupied=[int(bool(n)) for n in v[4:8]],progress=v[8],active_output=[bool(struct.unpack_from('<Q',z,x)[0]) for x in [256,296]],non_null_return=bool(result)))
 return out
def parse():
 sources={'af':source(af),'be':source(be)}
 group=[];boot=None
 for pat in ['20261211-100519','20261211-112017','20261211-112020','20261211-112028']:
  p,=cap.glob(pat+'-*')
  d=json.loads(checked(p,'summary.json'));sid=d['system']['stdout'].splitlines()[0].split()[-1]
  if boot is None:boot=sid
  must(boot==sid and d['system']['exit_code']==0,'boot')
  names=['asus-gpu-reset-v1.bin','asus-ui-timeout-v1.bin']
  g,u=[checked(p,k) for k in names]
  records=list(rows(g,0x31525047,384))
  group.append(dict(time=d['time'],boot=sid,hashes={n:sha(p/n) for n in ['summary.json',*names]},reset_count=len(records),timeouts=ui(u)))
 must([o['reset_count'] for o in group]==[0,0,1,1],'reset')
 must(group[2]['hashes'][names[0]]==group[3]['hashes'][names[0]],'changed capture')
 must([len(x['timeouts']) for x in group]==[0,1,2,2] and not group[1]['timeouts'][0]['complete'] and not group[2]['timeouts'][1]['complete'],'partial')
 z,=records;h=struct.unpack_from('<10I2Q',z)
 must(h[:6]==(1,0,1,13,45,256) and struct.unpack_from('<I',z,376)[0]==1,'not published')
 snaps=[];obj={}
 def label(x):
  if not x:return '-'
  return obj.setdefault(x,'S'+str(len(obj)+1))
 for i,n in enumerate(('ownBefore','sibBefore','ownAfterOrig','sibAfterOrig','sibAfterReplay')):
  v=struct.unpack_from('<4I6Q',z,56+i*64)
  must(v[0]==1 and v[1] in (0,1),'invalid')
  snaps.append(dict(stage=n,bank=v[1],csb_head=v[2],flag=v[3],stream=label(v[4]),slots=[label(k) for k in v[5:9]],progress=v[9]))
 t0,t1=group[-1]['timeouts']
 au=list(rows(u,0x31474955,352))[1]
 must(t0['after_ns']<=h[10]<h[11]<=t1['before_ns'] and t1['active_valid']==3 and t1['engine']==t1['descriptor']==1 and t1['active_calls']==1,'order')
 must(label(struct.unpack_from('<Q',au,176)[0])==snaps[-1]['stream'] and len({snaps[i]['stream'] for i in (1,3,4)})==1,'stream')
 must(t1['progress']==snaps[-1]['progress']+1 and not any(t1['occupied']) and not any(t1['active_output']) and not t1['non_null_return'],'observation')
 must(t1['gpu_after']==t1['gpu_before']<t1['submitted_before']==t1['submitted_after'] and t1['progress_calls']==t1['progress_first']==1,'gap')
 path,=Path('/Library/Logs/DiagnosticReports').glob('Kernel_2026-12-11-112019*.gpuRestart')
 text=path.read_text();must(re.search(r'Signature:\s+803\b',text),'signature')
 for t in [t0,t1]:
  m=re.search(r'(?m)^ *'+str(t['index'])+r':\s+(0x\w+)\s+(0x\w+) <- BUSY',text)
  must(m and [int(x,16) for x in m.groups()]==[t['submitted_before'],t['gpu_before']],'gpu')
 must(sha(path) in next(root.glob('35-*/证据/reports.csv')).read_text(),'link')
 print('SAME BOOT',boot,'GPU',sha(path))
 print('reset_us',(h[11]-h[10])/1000,'timeout starts us after reset',(t1['before_ns']-h[11])/1000,'duration_ms',(t1['after_ns']-t1['before_ns'])/1e6)
 print('progress',snaps[-1]['progress'],t1['progress'],'stamp',t1['submitted_after'],t1['gpu_after'],'replay',bool(h[4]&4),'extra_ccs',bool(h[4]&16))
 print('slots',[x['slots'] for x in snaps])
 (a/'history.json').write_text(json.dumps(dict(sources=sources,boot=boot,captures=group,gpu_sha256=sha(path),reset_ns=h[10:],flags=h[3],did=h[4],exDid=h[5],hws_zero_after=h[7]==0,stages=snaps),indent=2)+'\n')
if __name__=='__main__':parse()
