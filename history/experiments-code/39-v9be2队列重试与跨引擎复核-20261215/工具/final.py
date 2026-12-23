from bounded import *
final=r/'候选/kernel-wait39b'
hname='ASUSRcsPriSched.hpp'
def make():
 check(not final.exists(),'preserve')
 check(tree(limited/'source')==json.loads((limited/'candidate-build/source-manifest-after.json').read_text()),'input')
 shutil.copytree(limited/'source',final/'source')
 f=final/'source'/hname
 s=sub(f.read_text(),'start + __builtin_ctzll(rem)','start + static_cast<uint32_t>(__builtin_ctzll(rem))')
 f.write_text(s)
 k=final/'source/kern_gen11.cpp'
 k.write_text(sub(k.read_text(),'v9be2-wait39','v9be2-wait39b'))
 delta=[]
 for name in ('kern_gen11.cpp',hname):
  delta.extend(difflib.unified_diff((ref/'source'/name).read_text().splitlines(True),(final/'source'/name).read_text().splitlines(True),'a/'+name,'b/'+name))
 (final/'changes.diff').write_text(''.join(delta))
 (final/'build.py').write_text(sub((ref/'build.py').read_text(),'NootedGreenK3502ZAV9be2Flow.kext','NootedGreenK3502ZAWait39B.kext'))
 sp.run([sys.executable,final/'build.py'],stdout=(a/'final-build.log').open('w'),check=True)
if __name__=='__main__':make()
