from prepare import *
rot=r/'候选/kernel-rotate39'
out=a/'rotate'
def create_rot():
 verifyref()
 check(not rot.exists(),'preserve')
 k='kern_gen11.cpp';h='ASUSRcsPriSched.hpp'
 check(tree(lab/'source')==json.loads((lab/'candidate-build/source-manifest-after.json').read_text()),'lab')
 s=sub((lab/'source'/k).read_text(),'v9be2-retry39','v9be2-rotate39')
 hdr=(lab/'source'/h).read_text()
 begin=hdr.index('		uint64_t rem = ready[p];')
 end=hdr.index('			// v9al (P1-2)',begin)
 hdr=hdr[:begin]+'''        // Rotate the eligible set once per unchanged cursor. Empty probes just
        // remove its low bit. The full physical set is rebuilt only on a retry.
        auto cursor = [&]() -> uint32_t {
            const auto raw = static_cast<uint32_t>(*tierCursors[p]);
            return raw < 64u ? raw : 0u;
        };
        uint32_t start = cursor();
        uint64_t visited = 0;
        uint64_t rem = __builtin_rotateright64(ready[p],start);
        while (rem) {
            const int bit = static_cast<int>((start + __builtin_ctzll(rem)) & 63u);
            rem &= rem - 1u;

'''+hdr[end:]
 check(hdr.count('rem &= ~pick;')==2,'empty probes')
 hdr=hdr.replace('				rem &= ~pick;\n','')
 hdr=sub(hdr,'firstIdx = idx;','const uint64_t pick = 1ULL << bit;\n            firstIdx = idx;')
 hdr=sub(hdr,'const uint64_t waiting = liveWaitMask ?', '''// Account for every channel already probed, even if a later
            // callback unbinds and then rebinds a previously visited channel.
            visited |= ready[p] & ~__builtin_rotateleft64(rem,start);
            const uint64_t waiting = liveWaitMask ?''')
 hdr=sub(hdr,'rem = ready[p] & ~visited;', '''start = cursor();
            rem = __builtin_rotateright64(ready[p] & ~visited,start);''')
 check('rem &= ~pick;' not in hdr,'old mask clear')
 shutil.copytree(ref/'source',rot/'source')
 delta=[]
 for name,content in [(k,s),(h,hdr)]:
  file=rot/'source'/name;delta.extend(difflib.unified_diff(file.read_text().splitlines(True),content.splitlines(True),'a/'+name,'b/'+name))
  file.write_text(content)
 (rot/'changes.diff').write_text(''.join(delta));out.mkdir()
 (rot/'build.py').write_text(sub((ref/'build.py').read_text(),'NootedGreenK3502ZAV9be2Flow.kext','NootedGreenK3502ZARotate39.kext'))
 sp.run([sys.executable,rot/'build.py'],stdout=(out/'build.log').open('w'),check=True)
if __name__=='__main__':create_rot()
