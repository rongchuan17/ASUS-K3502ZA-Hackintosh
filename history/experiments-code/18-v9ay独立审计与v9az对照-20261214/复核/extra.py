from pathlib import Path
import sys,tempfile,subprocess,hashlib,plistlib,importlib,json,re
o=Path(__file__).resolve().parents[1];base=o.parent/'07-增量诊断'
y=next(base.glob('20261214-v9ay-*'));z=next(base.glob('20261214-v9az-*重载*'))
for d,v in [(y,'v9ay'),(z,'v9az')]:
 sys.path.insert(0,str(d/'deploy'))
 mod=importlib.import_module('deploy_'+v)
 p=next(d.glob('deploy/backups/snapshots/*/EFI/OC/config.plist'))
 b=p.read_bytes()
 new=mod.update_oc_plist_for_kext(b,mod.KEXT_CANDIDATE_NAME,'ASUS K3502ZA '+v+' full-fix')
 receipt=json.loads(next(d.glob('deploy/apply-live*.json')).read_text())
 print(v,'after config hash reproduced',hashlib.sha256(new).hexdigest()==receipt['after_config_sha256'])
 def normalize(p):
  cfg=plistlib.loads(p)
  for a in cfg['Kernel']['Add']:
   if a['BundlePath'].startswith('NootedGreen'):a.pop('Comment',None)
  return cfg
 print('equal excluding NootedGreen comments',normalize(b)==normalize(new))
for f in sorted(z.glob('evidence/*/*.log')):
 txt=f.read_text()
 w=[dict(re.findall(r'(\w+)=(\d+)',r)) for r in txt.splitlines() if r.startswith('window ')]
 if w:print(f.name,len(w),len(set((x['round'],x['N'],x['idx']) for x in w)),'failed_windows',sum(bool(int(x['drains'])<16 or int(x['failed']) or int(x['px'])) for x in w),'throttled_windows',sum(int(x['dep_throttle'])>0 for x in w),'fully_throttled_windows',sum(int(x['dep_throttle'])==16 for x in w),'dep_throttle_total',sum(int(x['dep_throttle']) for x in w))
print('Counter classification from original C++ source, #include headers only, no Metal:',flush=True)
p=(y/'tests/test_p104_gen_workload_v2.mm').read_text()
src='#include <cstdio>\n#include <stdint.h>\n'+p[p.index('struct KernelHealthSnap'):p.index('static int64_t readPropInt')]
src+='int main(){for(int k=0;k<4;k++){KernelHealthSnap healthBefore{},healthAfter{};if(k>0)healthBefore=healthAfter={0,0,0,0};if(k==2)healthAfter.rec801=-1;if(k==3)healthAfter.resets=1;\n'
src+=p[p.index('int64_t resetDelta'):p.index('std::sort(fgLat')]
src+='printf("case %d kernelClean=%d\\n",k,kernelClean);}}'
with tempfile.TemporaryDirectory() as tmp:
 test=Path(tmp)/'counter'
 subprocess.run(['clang++','-std=c++17','-x','c++','-','-o',test],input=src,text=True,check=True)
 subprocess.run([test],check=True)
 print('Cases 0 absent all, 1 true zero, 2 rec801 absent at end, 3 reset increased')
 exe=Path(tmp)/'policy'
 subprocess.run(['clang++','-std=c++17','-I',y/'kernel-v9ay/source','-fsanitize=address,undefined',o/'复核/policy.cpp','-o',exe],check=True)
 subprocess.run([exe],check=True)
