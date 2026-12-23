from prepare import *
import subprocess as sp,tempfile
def run():
 before=tree(src/'source');after=tree(lab/'source')
 changed=sorted(n for n in after if before.get(n)!=after[n])
 check(changed==['ASUSBcsBatchTrace.hpp','ASUSCrossWait.hpp','ASUSUiTimeoutDiag.hpp','ASUSUiTimeoutInstall.hpp','kern_gen11.cpp'] and not before.keys()-after.keys(),'scope')
 with tempfile.TemporaryDirectory(dir=w) as tmp:
  folder=Path(tmp)/'source';shutil.copytree(src/'source',folder)
  sp.run(['/usr/bin/patch','-p1','-i',lab/'changes.diff'],cwd=folder,check=True)
  check(tree(folder)==after,'reconstruct')
 def audit(p):
  out=p/'candidate-build';info=json.loads((out/'result.json').read_text())
  for k in ['before','compiled','after']:check(json.loads((out/f'source-manifest-{k}.json').read_text())==tree(p/'source'),'drift')
  dll=Path(info['kext'])/'Contents/MacOS/NootedGreen'
  check(sha(dll)==info['sha256'] and info['module_uuid'] in sp.check_output(['/usr/bin/dwarfdump','--uuid',dll],text=True),'UUID')
  sp.run(['/usr/bin/codesign','--verify','--strict',info['kext']],check=True)
  log=json.loads((out/'log.json').read_text());check(all(x['returncode']==0 for x in log),'build')
  return info,collections.Counter(m for row in log for m in re.findall('warning: (.*)',row['stderr']))
 base,prev=audit(src);new,now=audit(lab)
 check(not new['installed'] and new['power_actions']==[],'deploy')
 check(base['module_uuid'] in (p/'module-followup.txt').read_text() and base['module_uuid']!=new['module_uuid'],'module')
 for k in ('race','probe'):
  check((a/(k+'-fast.log')).read_bytes()==(a/(k+'-checked.log')).read_bytes() and 'PASS' in (a/(k+'-checked.log')).read_text(),'test')
 check(sha(t/'ASUSCrossWait.hpp')==after['ASUSCrossWait.hpp'],'header')
 for k in (src,lab):
  s=(k/'source/ASUSUiTimeoutDiag.hpp').read_text();check(s.count('=original(machine,index)')==1 and s.count('= original(machine,index)')==1,'call')
 out=dict(changes=changed,files=len(after),source_rebuilt=True,signature=True,old_warning_count=sum(prev.values()),new_warning_count=sum(now.values()),extra=dict(now-prev),dropped=dict(prev-now),base=base['module_uuid'],candidate=new['module_uuid'],sha=new['sha256'],installed=False)
 print(out);dump('verify.json',out)
if __name__=='__main__':run()
