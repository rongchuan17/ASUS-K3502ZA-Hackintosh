# Instrument the last RMW with an explicit competing unbind. No thread scheduling assumptions.
from pathlib import Path
import subprocess,tempfile
src=next(Path('..').glob('44-*/候选/kernel-v9bf/source/ASUSRcsPriSched.hpp')).read_text()
s=src[src.index('static inline void atomicHideBits'):src.index('static inline uint64_t pickNextBit')]
p='__atomic_fetch_or(maskPtr, toRestore, __ATOMIC_ACQ_REL);'
assert s.count(p)==1
s=s.replace(p,'''// Simulated unbind AFTER the count was read but BEFORE the OR.
        __atomic_store_n(&counts[5],0u,__ATOMIC_RELEASE);
        __atomic_fetch_and(maskPtr,~(1ULL<<5),__ATOMIC_ACQ_REL);
        '''+p)
with tempfile.TemporaryDirectory() as t:
    cpp=Path(t)/'test.cpp'
    cpp.write_text('#include <stdint.h>\n#include <cstdio>\nuint32_t counts[64];\n'+s+'''
int main() {
    counts[5]=1;
    uint64_t mask=32;
    atomicHideBits(&mask,32);
    atomicRestoreBoundBits(&mask,32,counts);
    printf("K3 at return count[5]=%u mask[5]=%d\\n", counts[5],int(mask>>5 & 1));
    return mask==32&&counts[5]==0?0:1;
}
''')
    exe=Path(t)/'test'
    subprocess.run(['clang++','-std=c++17','-O2',str(cpp),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
