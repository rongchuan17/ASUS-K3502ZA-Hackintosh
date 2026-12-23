from refine import *
import tempfile,struct,csv,re,statistics
def manifest(p):return {str(z.relative_to(p)):sha(z) for z in p.rglob('*') if z.is_file()}
def run():
 check_current()
 dll=Path('/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib')
 hdr=system.with_name('libv9hdr10sync.dylib')
 hashes={p.name:sha(p) for p in (system,dll,hdr)}
 check(hashes[dll.name]=='67d85c2e2dff3d7c47cb12f18fc64534ba6197bc3a61196479be28da751a1f30','Xe file')
 check(hashes[hdr.name]=='3697ec4761196fa1e4b7942763bf1878b4c34036e52352bea353490c11b92c83','HDR')
 check((a/'boot.txt').read_text().splitlines()[0]==next(root.glob('41-v9be*/证据/boot.txt')).read_text().splitlines()[0],'session')
 check(struct.unpack_from('<12I',(a/'epoch.bin').read_bytes())[7]==0,'fault')
 for n in [40,41]:
  d=next(root.glob(str(n)+'-v9be*'))
  for line in (d/'SHA256SUMS.txt').read_text().splitlines():
   h,path=line.split('  ',1);check(sha(d/path)==h,path)
 def exports(p):return sorted(sp.check_output(['/usr/bin/nm','-gjU',p],text=True).splitlines())
 for version,carry in [(427,dst),(428,new)]:
  with tempfile.TemporaryDirectory(dir=r) as tmp:
   folder=Path(tmp)/'source';shutil.copytree(base/'source',folder)
   sp.run(['/usr/bin/patch','-p1','-i',carry/f'v426-v{version}.diff'],cwd=folder,check=True)
   check(manifest(folder)==manifest(carry/'source'),'reconstruct')
   sp.run(['/usr/bin/codesign','--verify','--strict',carry/lib],check=True)
   check(exports(carry/lib)==exports(base/lib),'symbols')
   check(str(system) in sp.check_output(['/usr/bin/otool','-D',carry/lib],text=True),'install name')
   check(sha(carry/lib)!=hashes[lib],'separate')
 for v in ['417','426','427','428']:
  for flag in ['fast','checked']:
   lines=(a/f'transition-{v}-{flag}.log').read_text().splitlines()
   check('PASS' in lines and 'matrix=1680 expected=80' in lines[2],'transition')
   if v=='428':
    check('extra=0 missing=0' in lines[2] and 'wrong_receiver=0 unacknowledged=0 missed_conflict=0' in lines[0] and sum('timeout=0' in x for x in lines)==2,'target')
 for flag in ['fast','checked']:
  check('waits=72 timeouts=0 PASS' in (a/f'race-{flag}.log').read_text(),'race')
  check('cases=160' in (a/f'428-lifecycle-{flag}.log').read_text(),'matrix')
  check('old_preserved=1' in (a/f'428-late-{flag}.log').read_text(),'late')
  check('matrix,384' in (a/f'428-fixture-{flag}.log').read_text(),'fixture')
  for test in ('group','notify'):
   check(len((a/f'428-{test}-{flag}.log').read_text().splitlines())>12,test)
 totals=[]
 for prefix,N,reps in [('',8192,12),('focus-',32768,24)]:
  with (a/(prefix+'timings.csv')).open() as f:lines=list(csv.DictReader(f))
  check(len(lines)==144 and all(int(x['count'])==N for x in lines),'count')
  totals.append(N*len(lines))
  with (a/(prefix+'speed.csv')).open() as f:sums=list(csv.DictReader(f))
  for row in sums:
   def group(ver):return {z['pair']:float(z['p99_ns']) for z in lines if z['threads']==row['threads'] and z['version']==ver}
   x=group(row['version']);y=group('428')
   check(len(x)==reps and x.keys()==y.keys(),'pair')
   check(abs(statistics.median(100*(y[k]/x[k]-1) for k in x)-float(row['p99_ns_delta_pct']))<=0.011,'p99')
 result=dict(software_on_disk=hashes,candidate_sha=sha(new/lib),discarded_sha=sha(dst/lib),installed=False,source=manifest(new/'source'),candidate_exports=len(exports(new/lib)),previous_exports=len(exports(system)),symbols_added=sorted(set(exports(new/lib))-set(exports(system))),symbols_removed=sorted(set(exports(system))-set(exports(new/lib))),host_samples=sum(totals),install_name=str(system),passed=True)
 (a/'verified.json').write_text(json.dumps(result,indent=2)+'\n');print(result)
if __name__=='__main__':run()
