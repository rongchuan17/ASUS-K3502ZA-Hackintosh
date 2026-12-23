from pathlib import Path
from collections import Counter
import re,csv,hashlib,json,subprocess as sp
r=Path(__file__).resolve().parents[1]
old=next(r.parent.glob('26-v9be系统级*'))/'候选/kernel-v9be2'
base=next(r.parent.glob('31-v9be2并发*'))
a=base/'证据'
d=r/'证据'
k=r/'候选/kernel-v9be2-ccs'
dr=Path('/Library/Logs/DiagnosticReports')
def verify(x,m):
 if not x:raise ValueError(m)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def dump(p,data):p.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
for line in (base/'SHA256SUMS.txt').read_text().splitlines():
 h,f=line.split('  ',1);verify(sha(base/f)==h,f)
ts={}
for l in (d/'recovery.log').read_text().splitlines()[1:]:
 t,tid=re.search(r'(08:\d\d:\d\d\.\d+) .*kernel\[0:(\w+)\]',l).groups()
 key='no_channel' if 'no channel associated with stamp_idx 28 (type 2)' in l else 'skipped' if 'GPURestartSkipped stampIdx=28 type=2' in l else 'other'
 ts.setdefault((t,'0x'+tid),Counter())[key]+=1
verify(len(ts)==40 and all(v=={'no_channel':1,'skipped':1} for v in ts.values()),'not 40 exact pairs')
prev={(x['time'],x['thread']) for x in csv.DictReader((a/'events.csv').open()) if x['event']=='GPURestartSkipped' and x['channel']=='28'}
verify(set(ts)==prev,'pair difference')
obs=load(a/'postfault.json')['observed']
keys=['resets','wa22011802037-applied','wa22011802037-idle-ok','sibreplays','pend-resubmits','rcs-post-cb-ok','rcs-reset-ok','801-seen','last','rcu']
counters={n:obs['xe-rec-'+n] for n in keys}
verify([counters[n] for n in keys[:8]]==[1,1,0,1,2,1,1,0],'counters changed')
# Legacy packing is intentionally left alone for previous consumers.
alias=[(hex(x),hex(action)) for x in range(0x40004000,0x40008000,4096) for action in range(64) if x|(action<<8)|16==counters['last']]
evidence=dict(paired=len(ts),owners=dict(Counter(tid for t,tid in ts)),counters=counters,legacy_collisions=alias)
paths=sorted(dr.glob('Kernel*.gpuRestart'))
reports=[]
words=[]
for p in paths:
 text=p.read_text(errors='replace')
 sig=re.findall(r'Signature: +(\d+)',text)
 if not sig or sig[0] not in ('801','803'):continue
 busy=[(int(ch),int(b,16)-int(c,16)) for ch,b,c in re.findall(r'(?m)^ *(\d+):\s+(0x\w+)\s+(0x\w+) <- BUSY',text) if 24<=int(ch)<32]
 head,tail=[int(n,16) for n in re.findall(r'RING_(?:HEAD|TAIL) .*?offset = (0x\w+)',text)[:2]]
 ip=re.findall(r'IPEHR.*?(0x[0-9a-f]+)',text)
 act=re.findall(r'ACTHD += (0x\w+)',text)
 item=dict(date=p.name[7:24],sha256=sha(p),signature=sig[0],head=head,tail=tail,delta=tail-head,ipehr=ip[0] if ip else None,acthd=act[0] if act else None,ccs=busy)
 if sig[0]=='803':
  ring={int(x,16)-head:int(y,16) for x,y in re.findall(r'(?m)^(0x\w+) : (0x\w+)',text)}
  item.update(adjacent=hex(ring[-4]),has_ipehr_in_dump=int(ip[0],16) in ring.values(),dump_words=len(ring))
  words.append(ring)
 reports.append(item)
shared=set.intersection(*(set(w) for w in words))
same=sum(len({w[i] for w in words})==1 for i in shared)
verify(len(words)==3 and reports[-1]['sha256']==load(a/'incident.json')['gpu']['sha256'],'incident changed')
evidence.update(reports_available=len(paths),reports=reports,common_words=len(shared),same_words=same)
dump(d/'correlation.json',evidence)
print('pairs',len(ts),'803',len(words),'common words',len(shared),'identical',same,'packed pairs',len(alias))
def warnings(folder):
 a=load(folder/'candidate-build/log.json')
 return Counter(y.split('warning: ')[1] for row in a for y in row['stderr'].splitlines() if 'warning: ' in y)
before=warnings(old);after=warnings(k)
print('warnings',sum(before.values()),sum(after.values()),'added',sum((after-before).values()))
loc=k/'candidate-build'
meta=load(loc/'result.json')
ext=Path(meta['kext'])
exe=ext/'Contents/MacOS/NootedGreen'
sp.run(['/usr/bin/codesign','--verify','--strict',ext],check=True)
uuid=sp.check_output(['/usr/bin/dwarfdump','--uuid',exe],text=True).split()[1]
verify(uuid==meta['module_uuid'] and sha(exe)==meta['sha256'] and uuid!=load(a/'reboot.json')['current']['loaded_uuid'],'build')
verify(b'v9be2-ccs-restore-lab1' in exe.read_bytes() and b'xe-rec-ccs-hws-result' in exe.read_bytes(),'markers')
for tree in [old,k]:
 man={str(p.relative_to(tree/'source')):sha(p) for p in (tree/'source').rglob('*') if p.is_file()}
 for name in ('before','compiled','after'):verify(man==load(tree/('candidate-build/source-manifest-'+name+'.json')),'source change')
for key in ['release','sanitized']:
 verify(key+' case 0 ' in (d/'exercise.log').read_text(),'missing test')
verify((d/'exercise.log').read_text().count('PASS cases=276480 extraWrites=32')==2,'model')
verify((base/'证据/reboot.json').is_file(),'boot record')
sig=(d/'boot-session.txt').read_text().strip()
verify(sig==load(a/'reboot.json')['current']['boot_session'],'new reboot detected')
dump(d/'verify.json',dict(module_uuid=uuid,sha256=sha(exe),boot_session=sig,loaded_at_0810=load(a/'reboot.json')['current']['loaded_uuid'],candidate_installed=False,sign_verify=True,warning_counts=[sum(before.values()),sum(after.values())],warning_changes=dict(after-before),source_count=len(man)))
print('PASS build, manifests, boot check, warnings delta',len(after-before))
