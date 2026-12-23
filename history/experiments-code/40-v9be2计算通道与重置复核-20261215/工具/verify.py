from prepare import *
import tempfile,subprocess as sp
from timeline import process
def verify():
 manifests={}
 for n in range(31,40):
  p=next(w.parent.glob(f'{n}-v9be2*'));lst=(p/'SHA256SUMS.txt').read_text().splitlines()
  for l in lst:
   h,k=l.split('  ',1);check(sha(p/k)==h,k)
  manifests[n]=len(lst)
 before=tree(src/'source');after=tree(lab/'source')
 check(before.keys()==after.keys() and sorted(k for k in before if before[k]!=after[k])==['ASUSCsbSemWaitFix.hpp','kern_gen11.cpp'],'scope')
 check((src/'source/kern_gen11.cpp').read_text().replace('v9be2-rcs-bounded-restore','v9be2-ccs40-budget')==(lab/'source/kern_gen11.cpp').read_text(),'tag only')
 with tempfile.TemporaryDirectory(dir=w) as tmp:
  folder=Path(tmp)/'source';shutil.copytree(src/'source',folder)
  sp.run(['/usr/bin/patch','-p1','-i',lab/'changes.diff'],cwd=folder,check=True)
  check(tree(folder)==after,'reproduce')
 def audit(p):
  out=p/'candidate-build';info=json.loads((out/'result.json').read_text())
  for k in ['before','compiled','after']:check(json.loads((out/f'source-manifest-{k}.json').read_text())==tree(p/'source'),'drift')
  dll=Path(info['kext'])/'Contents/MacOS/NootedGreen'
  check(sha(dll)==info['sha256'] and info['module_uuid'] in sp.check_output(['/usr/bin/dwarfdump','--uuid',dll],text=True),'UUID')
  sp.run(['/usr/bin/codesign','--verify','--strict',info['kext']],check=True)
  log=json.loads((out/'log.json').read_text());check(all(x['returncode']==0 for x in log),'build')
  warnings=collections.Counter(m for row in log for m in re.findall('warning: (.*)',row['stderr']))
  return info,warnings
 base,old=audit(src);new,now=audit(lab)
 check(old==now and not new['installed'] and new['power_actions']==[],'delta')
 check(base['module_uuid'] in (a/'module-followup.txt').read_text() and base['module_uuid']!=new['module_uuid'],'live')
 check((a/'boot.txt').read_text().splitlines()[0]!=(a/'boot-followup.txt').read_text().splitlines()[0],'restart')
 check((a/'fast.log').read_bytes()==(a/'checked.log').read_bytes() and 'equivalent calls=300000' in (a/'fast.log').read_text(),'model')
 check(json.loads((a/'window.json').read_text())['count']==125,'cycles')
 ret=dict(prior_files=sum(manifests.values()),prior=manifests,source_files=len(after),warnings=sum(now.values()),installed=False,strict_signature=True,base=base['module_uuid'],candidate=new['module_uuid'],sha256=new['sha256'])
 print(ret);save('verified.json',ret)
if __name__=='__main__':
 analyze();process();verify()
