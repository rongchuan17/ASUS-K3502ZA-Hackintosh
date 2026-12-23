"""Build the work-mask correction alone without the mixed CPU timing change."""
from prepare import *
import tempfile,subprocess as sp,sys,re,collections
verifyref()
solo=lab.parent/'kernel-mask'
if 'build' in sys.argv:
 check(not solo.exists(),'preserve artifacts')
 shutil.copytree(ref/'source',solo/'source')
 f='kern_gen11.cpp'
 sd=sub((lab/'source'/f).read_text(),'v9be2-lab-sched35','v9be2-lab-mask35')
 (solo/'source'/f).write_text(sd)
 (solo/'changes.diff').write_text(''.join(difflib.unified_diff((ref/'source'/f).read_text().splitlines(True),sd.splitlines(True),fromfile='a/'+f,tofile='b/'+f)))
 (solo/'build.py').write_text(sub((ref/'build.py').read_text(),'NootedGreenK3502ZAV9be2Flow.kext','NootedGreenK3502ZAMask35.kext'))
 sp.run([sys.executable,solo/'build.py'],stdout=(a/'mask-build.log').open('w'),check=True)
manifest=tree(solo/'source');orig=tree(ref/'source')
check(manifest.keys()==orig.keys() and [k for k in manifest if orig[k]!=manifest[k]]==['kern_gen11.cpp'],'scope')
k=(solo/'source/kern_gen11.cpp').read_text()
check(k.replace('v9be2-lab-mask35','v9be2-lab-sched35')==(lab/'source/kern_gen11.cpp').read_text(),'tested revision')
with tempfile.TemporaryDirectory(dir=r) as tmp:
 d=Path(tmp)/'source';shutil.copytree(ref/'source',d)
 sp.run(['/usr/bin/patch','-p1','-i',solo/'changes.diff'],cwd=d,check=True)
 check(tree(d)==manifest,'patch')
build=solo/'candidate-build'
for mode in ('before','compiled','after'):check(manifest==json.loads((build/('source-manifest-'+mode+'.json')).read_text()),mode)
def msgs(path):return collections.Counter(m for row in json.loads((path/'candidate-build/log.json').read_text()) for m in re.findall(r'warning: (.*)',row['stderr']))
check(msgs(ref)==msgs(solo),'warnings')
info=json.loads((build/'result.json').read_text())
out=Path(info['kext']);binary=out/'Contents/MacOS/NootedGreen'
check(info['sha256']==sha(binary) and info['module_uuid'] in sp.check_output(['/usr/bin/dwarfdump','--uuid',binary],text=True),'binary')
sp.run(['/usr/bin/codesign','--verify','--strict',out],check=True)
check(not info['installed'] and not info['power_actions'],'offline')
print('PASS mask-only, patch, three manifests, matched tested function, warning parity, signature',info['module_uuid'],info['sha256'])
