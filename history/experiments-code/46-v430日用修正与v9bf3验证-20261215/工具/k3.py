from pathlib import Path
import subprocess,tempfile
src=Path('候选/kernel-v9bf3/source/ASUSRcsPriSched.hpp').read_text()
s=src[src.index('static inline void atomicHideBits'):src.index('static inline uint64_t pickNextBit')]
add='if (toRestore) __atomic_fetch_or(maskPtr, toRestore, __ATOMIC_ACQ_REL);'
remove='__atomic_fetch_and(maskPtr, ~remove, __ATOMIC_ACQ_REL);'
assert s.count(add)==s.count(remove)==1
s=s.replace(add,'''if (toRestore && !pass) {
    __atomic_store_n(&counts[5],0u,__ATOMIC_RELEASE);
    __atomic_fetch_and(maskPtr,~(1ULL<<5),__ATOMIC_ACQ_REL);
    __atomic_fetch_or(maskPtr,1ULL<<9,__ATOMIC_ACQ_REL);
}
'''+add).replace(remove,'''{
    if (rebind && pass==1) {
        __atomic_store_n(&counts[5],1u,__ATOMIC_RELEASE);
        __atomic_fetch_or(maskPtr,1ULL<<5,__ATOMIC_ACQ_REL);
    }
    '''+remove+'''
}''')
with tempfile.TemporaryDirectory() as td:
    cpp=Path(td)/'check.cpp'
    cpp.write_text('#include <stdint.h>\n#include <cstdio>\n#include <cassert>\nuint32_t counts[64];bool rebind;\n'+s+'''
int main(){
 for(int i=0;i<2;i++){
    rebind=i; counts[5]=1;
    uint64_t mask=32;
    atomicHideBits(&mask,32);
    atomicRestoreBoundBits(&mask,32,counts);
    printf("K3 count=%u mask[5]=%d other=%d retries_exhausted=%u\\n", counts[5],int(mask>>5&1),int(mask>>9&1),reconcileBusy);
    assert(counts[5]==i && mask==(512+32*i) && !reconcileBusy);
 }
}''')
    for opts in [['-O2'],['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all']]:
        exe=Path(td)/'test'
        subprocess.run(['clang++','-std=c++17',*opts,str(cpp),'-o',str(exe)],check=True)
        subprocess.run([str(exe)],check=True)
