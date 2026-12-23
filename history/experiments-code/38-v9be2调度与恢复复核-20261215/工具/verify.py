from test import extract
from pairs import *
import re,collections,datetime
def msgs(folder):
 rows=json.loads((folder/'candidate-build/log.json').read_text())
 check(all(x['returncode']==0 for x in rows),'build failed')
 return collections.Counter(w for x in rows for w in re.findall(r'warning: (.*)',x['stderr']))
out={}
for i in range(31,38):
 d=next(root.parent.glob(str(i)+'-v9be2*'))
 rows=(d/'SHA256SUMS.txt').read_text().splitlines()
 for x in rows:
  h,f=x.split('  ',1);check(sha(d/f)==h,f)
 out[str(i)]=len(rows)
base=tree(ref/'source')
for n,d in [('ref',ref),('post',lab),('pair',pair)]:
 new=tree(d/'source')
 changed=sorted(k for k in new if new[k]!=base.get(k))
 check(new.keys()==base.keys() and changed==({'ref':[],'post':['kern_gen11.cpp'],'pair':['ASUSWakeSourceTrace.hpp','kern_gen11.cpp']}[n]),'change')
 for stage in ['before','compiled','after']:
  check(new==json.loads((d/('candidate-build/source-manifest-'+stage+'.json')).read_text()),stage)
 check(msgs(d)==msgs(ref),'warning drift')
 if n!='ref':
  with tempfile.TemporaryDirectory(dir=root) as tmp:
   dest=Path(tmp)/'source';shutil.copytree(ref/'source',dest)
   sp.run(['/usr/bin/patch','-s','-p1','-i',d/'changes.diff'],cwd=dest,check=True)
   check(tree(dest)==new,'patch')
 info=json.loads((d/'candidate-build/result.json').read_text())
 bundle=Path(info['kext']);dll=bundle/'Contents/MacOS/NootedGreen'
 check(sha(dll)==info['sha256'] and info['module_uuid'] in sp.check_output(['/usr/bin/dwarfdump','--uuid',dll],text=True),'output')
 sp.run(['/usr/bin/codesign','--verify','--strict',bundle],check=True)
 if n!='ref':check(not info['installed'] and not info['power_actions'],'offline')
 out[n]=dict(uuid=info['module_uuid'],sha=info['sha256'],files=len(new),changed=changed,warnings=sum(msgs(d).values()))
for path,tag in [(ref,'old'),(lab,'new')]:
 check(extract(path)==(a/(tag+'.inc')).read_text(),'post code')
for path,tag in [(ref,'old'),(pair,'new')]:
 check(code(path,tag)==(a/(tag+'pair.inc')).read_text(),'pair code')
def checklog(name):
 log=(a/(name+'-fast.log')).read_text()
 check((a/(name+'-checked.log')).read_text()==log,'checked mismatch')
 return log
old=checklog('old');new=checklog('new');plog=checklog('pair')
check('cases=196608 counted=32768' in old and 'cases=196608 counted=2' in new and 'accepted=48' in new and 'concurrent_pairs=18432' in plog,'tests')
check(re.findall(r'calls=\d+ digest=\d+',old)==re.findall(r'calls=\d+ digest=\d+',new),'native')
s=(lab/'source/kern_gen11.cpp').read_text()
check(s.count('xeRecResubmitPendingIfDropped(acc,')==3 and s.count('>(gOrgCs5Submit)(reinterpret_cast<void *>(cs), 0x80u)')==1,'submit points')
check('gRecExtraByEngine[engine]' in s and 'engine >= 6' in s and s.count('pub32("xe-rec-extra-')==6,'split')
j=json.loads((next(root.parent.glob('31-v9be2*'))/'证据/postfault.json').read_text())
check(j['current']['loaded_uuid']==out['ref']['uuid'],'boot')
metrics=j['observed'];out['historical']={k:metrics[k] for k in ('xe-rec-rcs-post-cb-ok','xe-rec-801-post-cb-ok','xe-rec-801-post-cb-latency-us','xe-csb-sem-fix-n','xe-rec-pend-resubmits','xe-wake-last-timeout-idx','xe-wake-last-timeout-submitted','xe-wake-last-timeout-returned')}
original=sha(a/'pair-summary.csv')
summarize();check(sha(a/'pair-summary.csv')==original,'summary')
records=json.loads((a/'sessions.json').read_text())
for record in records:
 eng=record['engines']
 tag=record['signature']
 raw=list(csv.DictReader((a/('trace-'+str(tag)+'.csv')).read_text().splitlines()))
 check(len(raw)==sum(e['count'] for e in eng.values()),'trace')
 if tag==803:
  u=next(z for z in reversed(raw) if z['engine']=='CCS')
  other=[z for z in raw if int(z['serial'])>int(u['serial'])]
  check([(x['engine'],x['event']) for x in other]==[('RCS','0x18'),('RCS','0x1'),('BCS','0x1'),('BCS','0x18'),('BCS','0x1'),('BCS','0x18')],'sequence')
  out['lead_ms']=round(float(other[1]['ms_vs_freeze'])-float(u['ms_vs_freeze']),6)
  out['to_reset_ms']=round(record['freeze_to_reset_ms']-float(u['ms_vs_freeze']),6)
lib=Path('/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib')
out['userlib']=sha(lib);check(out['userlib']==json.loads((next(root.parent.glob('37-v9be2*'))/'证据/build426.json').read_text())['system'],'lib')
out['latest_gpu_report']=max(x.name[7:24] for x in Path('/Library/Logs/DiagnosticReports').glob('Kernel_*.gpuRestart'))
out['time']=datetime.datetime.now().astimezone().isoformat()
(a/'verified.json').write_text(json.dumps(out,indent=2))
print(json.dumps(out))
