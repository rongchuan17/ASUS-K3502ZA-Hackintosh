from pathlib import Path
import json,hashlib,re,struct
p=next(Path('..').glob('221-*/候选/kernel-v25/source'))
q=next(Path('..').glob('229-*/stage2-kernel/source'))
for n in ['ASUSUiTimeoutDiag','ASUSStrandedChannelDiag','ASUSResetPendingReplay','ASUSCcsRestoreCheck','ASUSCcsTimeoutObservation','ASUSRcsResetWa','ASUSAdlpRenderWaRestore']:
 x,y=[(d/(n+'.hpp')).read_bytes() for d in [p,q]]
 print(n,'identical',x==y,hashlib.sha256(x).hexdigest())
def fn(path,name):
 s=(path/'kern_gen11.cpp').read_text()
 a=re.search('^static [^\\n]* '+name+r'\([^;\n]*\) \{',s,re.M).start()
 return s[a:s.index('\n}',a)+2]
for n in ['xeRecResetGraphicsEngine','xeRecProc','xeRecResubmitPendingIfDropped','xeDequeueExecList','xeRcsEvalWorkQueues','xeEvalWorkQueues','xePrepSubmit']:
 a,b=fn(p,n),fn(q,n)
 print(n,'identical',a==b,'v25',hashlib.sha256(a.encode()).hexdigest(),'v26',hashlib.sha256(b.encode()).hexdigest())
d=json.load(open('evidence/reports.json'))
rings=[]
for e in d:
 if e['sig']!='803':continue
 r={int(i)-(int(e['head'],16)&0x1ffffc):v for i,v in e['ring'].items()}
 hits=[i for i in range(24) if e['stamps'][str(i)][1]==int(r[-12],16)]
 print(e['time'],'length',len(r),'head[-28,-12,-4]',r[-28],r[-12],r[-4],'matches returned',hits,'contains IPEHR',e['ringContainsIPEHR'])
 rings.append(r)
common=set.intersection(*(set(r) for r in rings))
print('aligned',len(common),'equal',sum(len({r[k] for r in rings})==1 for k in common))
for n in ['159','183']:
 b=next(Path('..').glob(n+'-*/timeout-stranded-diag-v1.bin')).read_bytes()
 print(n,hashlib.sha256(b).hexdigest())
 for i in range(struct.unpack_from('<I',b,12)[0]):
  o=struct.unpack_from('<Q18I',b,64+80*i)
  print('time idx eng sent done bank flag empty pending wait work target waitstamp peer satisfied head tail wake valid',*o)
import difflib
print(''.join(difflib.unified_diff(fn(p,'xePrepSubmit').splitlines(True),fn(q,'xePrepSubmit').splitlines(True),'v25','v26',n=0)))
