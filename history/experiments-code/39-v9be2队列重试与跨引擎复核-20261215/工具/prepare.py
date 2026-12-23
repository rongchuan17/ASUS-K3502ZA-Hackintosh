"""Offline build only. Share Mask35's verified base work-queue change."""
from pathlib import Path
import sys,subprocess as sp,shutil,json,difflib,hashlib
r=Path(__file__).resolve().parents[1];a=r/'证据';t=r/'工具';ws=r.parent
ref=next(ws.glob('26-v9be系统级*/候选/kernel-v9be2'))
prev=next(ws.glob('35-v9be2重置*'))
mask=prev/'候选/kernel-mask'
lab=r/'候选/kernel-retry39'
def check(test,msg):
 if not test:raise ValueError(msg)
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def tree(d):return {str(f.relative_to(d)):sha(f) for f in d.rglob('*') if f.is_file()}
def sub(s,x,y):
 check(s.count(x)==1,x);return s.replace(x,y)
def verifyref():
 for k in [ref,mask]:
  check(tree(k/'source')==json.loads((k/'candidate-build/source-manifest-after.json').read_text()),'source')
  obj=json.loads((k/'candidate-build/result.json').read_text())
  check(sha(Path(obj['kext'])/'Contents/MacOS/NootedGreen')==obj['sha256'],'output')
 check(tree(ref/'source').keys()==tree(mask/'source').keys(),'source keys')
 check([n for n,h in tree(mask/'source').items() if tree(ref/'source')[n]!=h]==['kern_gen11.cpp'],'base')
def create():
 verifyref()
 check(not lab.exists(),'preserve')
 k='kern_gen11.cpp';h='ASUSRcsPriSched.hpp'
 s=(mask/'source'/k).read_text()
 s=sub(s,'v9be2-lab-mask35','v9be2-retry39')
 s=sub(s,'uint64_t remaining = origMask;', '''uint64_t remaining = origMask;
            uint64_t visited = 0;''')
 s=sub(s,'''origMask = *waitMaskPtr;
				remaining &= ~pick;''','''// A callback can make a peer eligible without filling EL0.
                // Re-read after restoring hidden peers. Never retry a bit in this pass.
                visited |= pick;
                origMask = *waitMaskPtr;
                remaining = origMask & ~visited;''')
 s=sub(s,'&gXeRcsEl1Seen, &obs);','&gXeRcsEl1Seen, &obs, reinterpret_cast<const uint64_t *>(cs + 0x3c0));')
 hdr=(ref/'source'/h).read_text()
 hdr=sub(hdr,'uint32_t *rcsEl1Seen, QueueSamples *samples = nullptr) {','''uint32_t *rcsEl1Seen, QueueSamples *samples = nullptr,
    const uint64_t *liveWaitMask = nullptr) {''')
 hdr=sub(hdr,'uint64_t rem = ready[p];','''uint64_t rem = ready[p];
        uint64_t visited = 0;''')
 hdr=sub(hdr,'const uint64_t pick = pickNextBit(rem, *tierCursors[p]);','''const uint64_t pick = pickNextBit(rem, *tierCursors[p]);
            visited |= pick;''')
 hdr=sub(hdr,'''			rem &= ~pick;
		}
		return false;
	};''','''            // Only after native no-fill. A consumed or newly bound channel
            // can change the visible set. Rebuild all four masks so the next
            // invocation neither restores a removed bit nor exposes new peers.
            // Preserve priority passes and do not revisit a probed bit in this tier.
            const uint64_t waiting = liveWaitMask ? *liveWaitMask : waitMask;
            totalReadyBits = 0;
            for (int q = 0; q < kPriTiers; ++q) {
                orig[q] = *tierMasks[q];
                ready[q] = orig[q] & ~waiting;
                if (!thr || !thr[q])
                    totalReadyBits += static_cast<uint32_t>(__builtin_popcountll(ready[q]));
            }
            rem = ready[p] & ~visited;
		}
		return false;
	};''')
 shutil.copytree(ref/'source',lab/'source')
 delta=[]
 for key,content in [(k,s),(h,hdr)]:
  p=lab/'source'/key
  delta.extend(difflib.unified_diff(p.read_text().splitlines(True),content.splitlines(True),'a/'+key,'b/'+key))
  p.write_text(content)
 (lab/'changes.diff').write_text(''.join(delta))
 (lab/'build.py').write_text(sub((ref/'build.py').read_text(),'NootedGreenK3502ZAV9be2Flow.kext','NootedGreenK3502ZARetry39.kext'))
 sp.run([sys.executable,lab/'build.py'],stdout=(a/'build.log').open('w'),check=True)
if __name__=='__main__':create()
