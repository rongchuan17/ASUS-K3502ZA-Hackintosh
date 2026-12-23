from prepare import *
import collections,subprocess as sp,tempfile
source(be);source(af)
for n in range(31,36):
 folder=next(root.glob(str(n)+'-v9be2*'));files=(folder/'SHA256SUMS.txt').read_text().splitlines()
 for line in files:
  h,key=line.split('  ',1);must(sha(folder/key)==h,key)
 print('prior manifest',n,len(files))
cmp=tree(be/'source');change=tree(lab/'source')
must(cmp.keys()==change.keys() and [k for k in cmp if cmp[k]!=change[k]]==['kern_gen11.cpp'],'scope')
out=lab/'candidate-build'
for key in ('before','compiled','after'):must(json.loads((out/('source-manifest-'+key+'.json')).read_text())==change,key)
with tempfile.TemporaryDirectory(dir=r) as tmp:
 d=Path(tmp)/'source';shutil.copytree(be/'source',d)
 sp.run(['/usr/bin/patch','-p1','-i',lab/'changes.diff'],cwd=d,check=True)
 must(tree(d)==change,'reconstruct')
def warnings(d):
 log=json.loads((d/'candidate-build/log.json').read_text())
 must(all(z['returncode']==0 for z in log),'command status')
 return collections.Counter(m for row in log for m in re.findall('warning: (.*)',row['stderr']))
must(warnings(be)==warnings(lab),'warning drift');print('source_count',len(cmp),'warnings',sum(warnings(lab).values()))
for name,build in [('old',be),('new',lab)]:
 s=(build/'source/kern_gen11.cpp').read_text()
 start=s.index('static bool xeRecResubmitPendingIfDropped(void *acc, uint32_t engine) {')
 must(s[start:s.index('static bool xeRecResetGraphicsEngine(',start)]==(a/(name+'.inc')).read_text(),'tested code')
 must(s.count('>(gOrgCs5Submit)(reinterpret_cast<void *>(cs), 0x80u);')==1,'extra callsite')
info=json.loads((out/'result.json').read_text());dll=Path(info['kext'])/'Contents/MacOS/NootedGreen'
must(sha(dll)==info['sha256'] and info['module_uuid'] in sp.check_output(['/usr/bin/dwarfdump','--uuid',dll],text=True),'id')
sp.run(['/usr/bin/codesign','--verify','--strict',info['kext']],check=True)
must(not info['installed'] and info['power_actions']==[],'runtime')
z=json.loads((a/'history.json').read_text());last=z['captures'][-1]['timeouts'][-1]
must(last['index']==24 and last['gpu_after']==8305 and last['submitted_after']==8306 and z['did']==45,'historical')
for sn in [z['stages'][i] for i in (1,3,4)]:must(sn['slots'][0]==sn['slots'][2]!='-' and sn['slots'][1]==sn['slots'][3]=='-','alias')
text=(a/'checked.log').read_text()
must(text==(a/'fast.log').read_text() and 'matrix=344064' in text and 'stable pairs 65536' in text and 'additional_submits=0' in text and 'neither wrapper' in text,'tests')
print('PASS source, test coverage, patch, build, strict signature, historical sample',info['module_uuid'])
