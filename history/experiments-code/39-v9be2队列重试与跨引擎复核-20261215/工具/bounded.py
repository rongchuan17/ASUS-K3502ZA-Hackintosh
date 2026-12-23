from rotate import *
limited=r/'候选/kernel-wait39'
a2=a/'wait39'
def make():
 check(not limited.exists(),'preserve')
 check(tree(rot/'source')==json.loads((rot/'candidate-build/source-manifest-after.json').read_text()),'rotate')
 f='kern_gen11.cpp'
 s=sub((rot/'source'/f).read_text(),'v9be2-rotate39','v9be2-wait39')
 s=sub(s,'uint64_t remaining = origMask;', '''const uint64_t entry = origMask;
            uint64_t allowed = ~0ULL;
            uint64_t remaining = origMask;''')
 s=sub(s,'remaining = origMask & ~visited;','''// Permit one extra native attempt on a newly arrived wait bit.
                // All untried entry bits stay eligible. Leave every deferred peer
                // visible in the restored mask for the next native notification.
                if (!(pick & entry)) allowed = entry;
                remaining = origMask & allowed & ~visited;''')
 shutil.copytree(rot/'source',limited/'source')
 (limited/'source'/f).write_text(s)
 delta=[]
 for name in [f,'ASUSRcsPriSched.hpp']:
  old=(ref/'source'/name).read_text();new=(limited/'source'/name).read_text()
  delta.extend(difflib.unified_diff(old.splitlines(True),new.splitlines(True),'a/'+name,'b/'+name))
 (limited/'changes.diff').write_text(''.join(delta))
 (limited/'build.py').write_text(sub((ref/'build.py').read_text(),'NootedGreenK3502ZAV9be2Flow.kext','NootedGreenK3502ZAWait39.kext'))
 a2.mkdir()
 sp.run([sys.executable,limited/'build.py'],stdout=(a2/'build.log').open('w'),check=True)
if __name__=='__main__':make()
