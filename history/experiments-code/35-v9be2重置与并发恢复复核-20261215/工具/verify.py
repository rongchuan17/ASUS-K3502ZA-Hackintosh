from prepare import *
import subprocess as sp,tempfile,re,csv,collections
verifyref()
for n in [31,32,33,34]:
 d=next(r.parent.glob(str(n)+'-v9be2*'));files=(d/'SHA256SUMS.txt').read_text().splitlines()
 for line in files:
  h,name=line.split('  ',1);check(sha(d/name)==h,name)
 print('verified previous',n,len(files))
build=lab/'candidate-build'
manifest=tree(lab/'source')
for mode in ('before','compiled','after'):check(manifest==json.loads((build/('source-manifest-'+mode+'.json')).read_text()),mode)
compare=tree(ref/'source')
diff=sorted(k for k in compare if compare[k]!=manifest[k]);check(len(manifest)==len(compare)==60 and diff==['ASUSRcsPriSched.hpp','kern_gen11.cpp'],'diff')
print('changed',diff)
with tempfile.TemporaryDirectory(dir=r) as tmp:
 d=Path(tmp)/'source'
 shutil.copytree(ref/'source',d)
 sp.run(['/usr/bin/patch','-p1','-i',lab/'changes.diff'],cwd=d,check=True)
 check(tree(d)==manifest,'patch mismatch')
 # re-run v9bc positive control and v9al ring oracle using the candidate.
 source=ref.parents[1]/'证据/ring.cpp'
 binary=d.parent/'ring'
 sp.run(['/usr/bin/clang++','-std=c++17','-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all','-I',d,source,'-o',binary],check=True)
 print(sp.check_output([binary],text=True))
def warnings(p):
 rows=json.loads((p/'candidate-build/log.json').read_text());check(all(x['returncode']==0 for x in rows),p)
 return collections.Counter(m for row in rows for m in re.findall(r'warning: (.*)',row['stderr']))
old=warnings(ref);new=warnings(lab)
print('warnings',sum(old.values()),sum(new.values()),'additional:',new-old)
check(old==new,'warnings')
info=json.loads((build/'result.json').read_text())
k=Path(info['kext']);dll=k/'Contents/MacOS/NootedGreen'
check(sha(dll)==info['sha256'] and info['module_uuid'] in sp.check_output(['/usr/bin/dwarfdump','--uuid',dll],text=True),'identity')
sp.run(['/usr/bin/codesign','--verify','--strict',k],check=True)
check(not info['installed'] and not info['power_actions'],'offline')
for n in ['base','rcs']:
 f=(a/(n+'-fast.log')).read_text();check('PASS' in f and f==(a/(n+'-checked.log')).read_text(),'model')
z=list(csv.DictReader((a/'summary.csv').open()))
print('summary total, median_faster, faster_at_least_six, slower_by_10pct',len(z),sum(float(v['paired_pct'])<0 for v in z),sum(int(v['faster'])>=6 for v in z),sum(float(v['paired_pct'])>=10 for v in z))
print('PASS integrity, rebuilt source, controls, scheduling, signature',info['module_uuid'])
