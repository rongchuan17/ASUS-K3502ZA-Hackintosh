from prepare import *
def apply():
 f=lab/'source/ASUSRcsPriSched.hpp'
 x=(ref/'source'/f.name).read_text()
 x=sub(x,'''		while (rem) {
			const uint64_t pick = pickNextBit(rem, *tierCursors[p]);
			const int bit = __builtin_ctzll(pick);''','''		// Traverse one cyclic segment at a time. Refresh the cursor whenever
		// native code runs. Empty channels require no further cursor arithmetic.
		while (rem) {
			const uint32_t cursor = static_cast<uint32_t>(*tierCursors[p]);
			uint64_t lane = rem & (~0ULL << (cursor < 64u ? cursor : 0u));
			if (!lane) lane = rem;
			while (lane) {
			const int bit = __builtin_ctzll(lane);
			const uint64_t pick = lane & -lane;
			lane &= lane - 1;''')
 x=sub(x,'''			rem &= ~pick;
		}
		return false;''','''			rem &= ~pick;
			break; // The native no-fill path can move the cursor.
			}
		}
		return false;''')
 start=x.index('\n',x.index('while (lane) {'))+1
 end=x.index('\n',x.index('break; // The native no-fill'))
 x=x[:start]+'\n'.join(('\t'+v if v else v) for v in x[start:end].split('\n'))+x[end:]
 f.write_text(x)
 patch=[]
 for n in ['ASUSRcsPriSched.hpp','kern_gen11.cpp']:
  patch.extend(difflib.unified_diff((ref/'source'/n).read_text().splitlines(True),(lab/'source'/n).read_text().splitlines(True),fromfile='a/'+n,tofile='b/'+n))
 (lab/'changes.diff').write_text(''.join(patch))
if __name__=='__main__':apply()
