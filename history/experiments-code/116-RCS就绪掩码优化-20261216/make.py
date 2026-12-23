from pathlib import Path
import difflib
path=next(Path('..').glob('107-*/候选/q3/source/ASUSRcsPriSched.hpp'))
src=path.read_text()
Path('original.hpp').write_text(src.replace('ASUSRcsPriSched','Original'))
s=src.replace('uint32_t totalReadyBits = 0;', '''// Only zero, one or many are queried. Count distinct tiers separately:
    // one channel may occur at the same bit position in multiple tiers.
    uint32_t eligibleTiers = 0;''').replace('totalReadyBits = 0;', 'eligibleTiers = 0;')
for v in 'pq':
 s=s.replace(f'totalReadyBits += static_cast<uint32_t>(__builtin_popcountll(ready[{v}]));',f'eligibleTiers |= static_cast<uint32_t>(ready[{v}] != 0) << {v};')
s=s.replace('totalReadyBits == 0u','eligibleTiers == 0u').replace('if (totalReadyBits > 1u) {','if ((ready[p] & ~pick) || (eligibleTiers & ~(1u << p))) {')
assert 'totalReadyBits' not in s
Path(path.name).write_text(s)
Path('changes.diff').write_text(''.join(difflib.unified_diff(src.splitlines(True),s.splitlines(True))))
