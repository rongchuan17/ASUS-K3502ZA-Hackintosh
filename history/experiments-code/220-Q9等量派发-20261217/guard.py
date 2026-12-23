"""Read-only graphics preflight. No driver, boot or workload actions."""
import re,sys,json,hashlib,subprocess as sp,datetime as dt
from pathlib import Path
root=Path(__file__).resolve().parent.parent
keys='csb-invalid-bank-guards gpu-reset-diag-count rec-resets wake-timeout-count wake-bcs-timeout-count wake-nonbcs-timeout-count wake-last-timeout-seq stranded-null-timeouts fw-underflow fw-leakdrops'.split()
builds={'bcs5-ctx2-q5-slot3-gt1-q6-q7-w1-q8-w2-q9':'217-*/候选/q9','bcs5-ctx2-q5-slot3-gt1-q6-q7-w1-q8-w2':'199-*/候选/w2','bcs5-ctx2-q5-slot3-gt1-q6-q7-w1-q8':'181-*/候选/q8','bcs5-ctx2-q5-slot3-gt1-q6-q7-w1':'160-*/候选/w1','bcs5-ctx2-q5-slot3-gt1-q6':'142-*/候选/q6','bcs5-ctx2-q5-slot3-gt1':'134-*/候选/gt1','bcs5-ctx2-q5-slot3':'129-*/候选/q5','bcs5-ctx2-q4-slot3':'123-*/候选/q4','bcs5-ctx2-q3-slot3':'107-*/候选/q3','bcs5-ctx2-q1-slot3':'99-*/候选/slot3','bcs5-ctx2-q1-slot1':'93-*/候选/slot1','bcs5-ctx2-q1':'87-*/候选/q1','bcs5-ctx2':'82-*/候选/ctx2','bcs5-ctx1':'79-*/候选/ctx','rcs1':'56-*/候选/rcs','bcs5':'65-*/候选/bcs','bcs5-control':'66-*/候选/Control','bcs5-rotate':'66-*/候选/Rotate'}
def numbers(s):
 d={}
 for k,v in re.findall(r'"xe-([^"]+)" = (\d+)',s):
  if k in d and d[k]!=int(v):raise ValueError('inconsistent '+k)
  d[k]=int(v)
 return d
def health(d,variant):
 if variant=="bcs5-ctx2-q5-slot3-gt1-q6":return health(d,"bcs5-ctx2-q5-slot3-gt1")
 if variant in ('bcs5-ctx2-q5-slot3-gt1','bcs5-ctx2-q5-slot3','bcs5-ctx2-q3-slot3','bcs5-ctx2-q4-slot3'):return health(d,'bcs5-ctx2-q1-slot3')
 if variant=='bcs5-ctx2-q1-slot3':
  return health(d,'bcs5-ctx2-q1-slot1')+['missing slot2-'+k for k in 'missing epoch rotated copy badheader flags unstable accepted lastflags'.split() if 'slot2-'+k not in d]
 required=keys+['csb-sem-fix-bcs']
 if variant.startswith('bcs5'):required+=['bcs5-'+x for x in 'count stable expired moved pointer active confirmed'.split()]
 if variant.endswith(('rotate','control')):required+=['rcs-placed-'+str(i) for i in range(4)]
 if variant=='bcs5-ctx2-q1-slot1':required.extend('slot1-'+x for x in 'guard cold range notram source changed repair target'.split())
 if variant.startswith('bcs5-ctx2-q1'):
  required.extend('q1-'+x for x in 'busyentry multiafter selected peerscan peerqueued peerskipped peervacant'.split())
  required.extend('q1-'+eng+'-'+k for eng in ('rcs','ccs','bcs') for k in 'le1 le3 le5 le50 over50 lost first lastlong'.split())
 if variant.startswith('bcs5-ctx2'):required.extend('ctx2-'+k for k in 'guard unmapped different header changed target'.split())
 if variant in ('bcs5-ctx1','bcs5-ctx2','bcs5-ctx2-q1','bcs5-ctx2-q1-slot1'):
  for phase in ('init','slot'):
   prefix='ctx1-'+phase+'-'
   required.extend(prefix+k for k in ('calls','elapsed-ns','flush-ns','repairs','invalid'))
 issues=['missing '+k for k in required if k not in d]
 issues += [k+'='+str(d[k]) for k in keys if d.get(k,0)]
 if variant.startswith('bcs5') and not issues:
  b=lambda k:d['bcs5-'+k]
  if b('count')!=b('stable') or b('stable')!=b('confirmed') or any(b(k) for k in ['expired','moved','pointer','active']):
   issues.append('unresolved BCS observation, inspect trace and resample')
 return issues
def observations(d):
 notes=[]
 if d.get('bcs5-confirmed',0):
  notes.append('decoder match only, dispatch and stamp retirement unverified')
 if d.get('csb-sem-fix-bcs',0):
  notes.append('BCS semaphore reclassification observed, no per-event attribution')
 return notes
def read(*args):return sp.check_output(args,text=True,errors='replace',timeout=30)
def reporttime(name):
 m=re.search(r'_(\d{4}-\d\d-\d\d-\d{6})_',name)
 if not m:raise ValueError('unrecognized GPU report timestamp')
 return dt.datetime.strptime(m[1],'%Y-%m-%d-%H%M%S').timestamp()
def main(v):
 ref=next(root.glob(builds[v]))/'checked'
 meta=json.loads((ref/'result.json').read_text())
 sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
 if sha(next(ref.glob('*.kext/Contents/MacOS/*')))!=meta['sha256']:raise ValueError('reference changed')
 session=read('/usr/sbin/sysctl','-n','kern.bootsessionuuid').strip()
 boot=int(re.search(r'sec = (\d+)',read('/usr/sbin/sysctl','-n','kern.boottime'))[1])
 loaded=[x for x in read('/usr/bin/kmutil','showloaded','--list-only').splitlines() if 'NootedGreen' in x]
 issues=[]
 if len(loaded)!=1 or meta['module_uuid'] not in loaded[0]:issues.append('module UUID mismatch')
 for line in Path(__file__).with_name('expected.sha').read_text().splitlines():
  digest,path=line.split(None,1)
  if sha(Path(path))!=digest:issues.append('changed '+Path(path).name)
 s=read('/usr/sbin/ioreg','-lw0')
 tags=re.findall(r'"asus-bcs-wake-source-build" = "([^"]+)"',s)
 if tags!=['v9bf2-'+v]:issues.append('unexpected build tag')
 variant=v
 q9info=None
 if v.endswith('-w2-q9'):
  import q9
  raw,=re.findall('"asus-xe-q9-v1" = <([0-9a-fA-F]+)>',s)
  issued,drops=q9.header(bytes.fromhex(raw))
  q9info=dict(issued=issued,drops=drops)
  if not issued:issues.append("Q9 inactive")
  v=v[:-3]
 w2rows=None
 if v.endswith('-q8-w2'):
  import w2
  raw,=re.findall('"asus-ccs-timeout-v2" = <([0-9a-fA-F]+)>',s)
  w2rows=w2.decode(bytes.fromhex(raw))
  if w2rows:issues.append('W2 recorded timeout')
  v=v[:-3]
 q8=None
 if v.endswith('-w1-q8'):
  import decode8
  raw,=re.findall('"xe-q8-rcs" = <([0-9a-fA-F]+)>',s)
  q8=decode8.decode(bytes.fromhex(raw))
  if not q8:issues.append("empty Q8")
  v=v[:-3]
 q7=None
 if v=="bcs5-ctx2-q5-slot3-gt1-q6-q7-w1":
  import decode7
  q7={}
  for name in ('push','display'):
   raw,=re.findall('"xe-q7-'+name+'" = <([0-9a-fA-F]+)>',s)
   q7[name]=decode7.decode(bytes.fromhex(raw),name)
   if q7[name]['end'] and not q7[name]['rows']:issues.append('no recent Q7 '+name)
  v=v[:-6]
 runtime=v
 if v=="bcs5-ctx2-q5-slot3-gt1-q6":v="bcs5-ctx2-q5-slot3-gt1"
 d=numbers(s)
 import decode,decode3
 def unpack(key,module):
  raw,=re.findall('"xe-'+key+'-trace" = <([0-9a-fA-F]+)>',s)
  return module.decode(bytes.fromhex(raw))
 trace=unpack('q2',decode)
 phase=unpack('q3',decode3)
 import decode4
 rare=None
 choices=None
 gt1=unpack('gt1',__import__('gtdecode')) if v=='bcs5-ctx2-q5-slot3-gt1' else None
 if v in ('bcs5-ctx2-q5-slot3','bcs5-ctx2-q5-slot3-gt1'):
  choices=unpack('q5',__import__('decode5'))
 if v in ('bcs5-ctx2-q5-slot3-gt1','bcs5-ctx2-q4-slot3','bcs5-ctx2-q5-slot3'):
  raw,=re.findall('"xe-q4-trace" = <([0-9a-fA-F]+)>',s)
  rare=decode4.decode(bytes.fromhex(raw),phase)
 detail=None
 if runtime=="bcs5-ctx2-q5-slot3-gt1-q6":
  raw,=re.findall('"xe-q6-trace" = <([0-9a-fA-F]+)>',s)
  detail=__import__('decode6').match(bytes.fromhex(raw),choices)
  if choices['rows'] and not detail['rows']:issues.append("unmatched Q6")
 v=runtime
 issues+=health(d,v)
 reports=[p for p in Path('/Library/Logs/DiagnosticReports').iterdir() if p.name.endswith('.gpuRestart') and reporttime(p.name)>=boot]
 if reports:issues.append('current boot GPU reports='+str(len(reports)))
 print(json.dumps(dict(q9=q9info,w2=w2rows,q8=q8,q7=q7,q6=detail,gt1=gt1,choices=choices,rare=rare,trace=trace,phase=phase,time=dt.datetime.now().isoformat(),session=session,variant=variant,tag=tags,expectedUUID=meta['module_uuid'],issues=issues,observations=observations(d),counters={k:x for k,x in d.items() if k in keys or k=="csb-sem-fix-bcs" or k.startswith(('rcs-idle-','rcs-switch-','ccs-switch-','bcs-switch-','bcs-idle-','async-','bcs-idlw','ccs-idlw','idlw','slot2-','slot1-','gt-','csb-sem-','csb-stale-','q1-','rcs-single-el-','async-ccs-','bcs-defer-','ctx2-','ctx1-','rcs-q-','bg-service-','perf-rb-submits-','bcs5-','rcs-placed-'))}),indent=2))
 return 2 if issues else 0
if __name__=='__main__':sys.exit(main(sys.argv[1]))
