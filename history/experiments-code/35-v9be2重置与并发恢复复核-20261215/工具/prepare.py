"""Isolated scheduling experiment, derived from the exact v9be2 source manifest."""
from pathlib import Path
import json,hashlib,shutil,difflib
r=Path(__file__).resolve().parents[1];ref=next(r.parent.glob('26-v9be系统级*'))/'候选/kernel-v9be2'
lab=r/'候选/kernel-sched'; a=r/'证据'
def check(test,msg):
 if not test:raise ValueError(msg)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def tree(p):return {str(x.relative_to(p)):sha(x) for x in p.rglob('*') if x.is_file()}
def verifyref():
 check(tree(ref/'source')==json.loads((ref/'candidate-build/source-manifest-after.json').read_text()),'source')
 result=json.loads((ref/'candidate-build/result.json').read_text())
 check(result['module_uuid']=='F38D7AF9-ACA9-3F70-8AF6-497AB42EAB39' and sha(Path(result['kext'])/'Contents/MacOS/NootedGreen')==result['sha256'],'module')
def sub(s,old,new):
 check(s.count(old)==1,old)
 return s.replace(old,new)
def build():
 verifyref()
 check(not lab.exists(),'respect existing builds')
 shutil.copytree(ref/'source',lab/'source')
 out=lab/'source'
 f=out/'kern_gen11.cpp'
 s=sub(f.read_text(),'v9be2-rcs-bounded-restore','v9be2-lab-sched35')
 s=sub(s,'uint64_t remaining = readyMask;', '''uint64_t visited = 0;
			uint64_t remaining = readyMask;''')
 s=sub(s,'''				uint64_t hidden = readyMask & ~pick;
				*workMaskPtr &= ~hidden;''','''				// Hide only live peers in this iteration, never resurrect a cleared bit.
				const uint64_t hidden = readyMask & ~pick;
				*workMaskPtr &= ~hidden;''')
 s=sub(s,'''				remaining &= ~pick;
			}
			return r;
		}
	}
	return FunctionCast(xeEvalWorkQueues,''','''				// A no-fill native pass may change work/wait membership or the cursor.
				// Re-evaluate eligibility only on this slow path. Each bit at most once.
				visited |= pick;
				waitMask = *reinterpret_cast<uint64_t *>(cs + 0x3c0);
				readyMask = *workMaskPtr & ~waitMask;
				remaining = readyMask & ~visited;
			}
			return r;
		}
	}
	return FunctionCast(xeEvalWorkQueues,''')
 f.write_text(s)
 f=out/'ASUSRcsPriSched.hpp'
 s=sub(f.read_text(),'''			const uint64_t pick = pickNextBit(rem, *tierCursors[p]);
			const int bit = __builtin_ctzll(pick);''','''			// Iterate bound channels in cyclic order. Invalid cursors start at zero.
			// Re-read the cursor after any native evaluation, including no-fill.
			const uint32_t cursor = static_cast<uint32_t>(*tierCursors[p]);
			const uint64_t suffix = ~0ULL << (cursor < 64u ? cursor : 0u);
			const uint64_t upper = rem & suffix;
			const uint64_t scan = upper ? upper : rem;
			const int bit = __builtin_ctzll(scan);
			const uint64_t pick = scan & -scan;''')
 f.write_text(s)
 (lab/'build.py').write_text(sub((ref/'build.py').read_text(),'NootedGreenK3502ZAV9be2Flow.kext','NootedGreenK3502ZASched35.kext'))
 patch=[]
 for n in ['ASUSRcsPriSched.hpp','kern_gen11.cpp']:
  patch.extend(difflib.unified_diff((ref/'source'/n).read_text().splitlines(True),(out/n).read_text().splitlines(True),fromfile='a/'+n,tofile='b/'+n))
 (lab/'changes.diff').write_text(''.join(patch))
if __name__=='__main__':build()
