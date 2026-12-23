from pathlib import Path
import subprocess,sys
src,=(Path(__file__).resolve().parents[2]/'07-增量诊断').glob('20261211-1425*/v19_full_stress.mm')
out=Path(sys.argv[1])
out.mkdir(exist_ok=True)
s=src.read_text()
s=s[:s.index('static int runPart2')]+s[s.index('int main(int argc'):]
s=s[:s.index('        int rc = 0;')]+'''        return runPart1(dev,lib,18.0);
    }
}
'''
s='#include <dlfcn.h>\n'+s
s=s.replace('    double tStart = nowMs();',r'''
    void *h=dlopen("/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib",RTLD_NOLOAD|RTLD_LAZY);
    if(!h)return 3;
    auto stats=(void(*)(uint64_t*,uint64_t*,uint64_t*))dlsym(h,"v9mtlinitfix_get_stats");
    auto failures=(void(*)(uint64_t*,uint64_t*))dlsym(h,"v9mtlinitfix_get_dependency_flush_stats");
    if(!stats||!failures)return 4;
    uint64_t a=0,b=0,c=0,e=0,f=0,deniedFrames=0,full[2]={},bad[2]={},cmdFail=0;
    stats(&a,&b,&c);
    double tStart = nowMs();''')
s=s.replace('            // Verify non-64B-pitch',r'''
            uint64_t prev=c;
            stats(&a,&b,&c);failures(&e,&f);
            bool denied=c!=prev;
            if(denied)++deniedFrames;
            if(cbBcs.status!=MTLCommandBufferStatusCompleted||cbRcs.status!=MTLCommandBufferStatusCompleted)++cmdFail;
            if(frames%16==0 || (denied && !full[1])){
                uint32_t want=(255u<<24)|(uint32_t(expR)<<16)|(uint32_t(expG)<<8)|expB;
                const uint32_t *buf=(const uint32_t*)px;
                ++full[denied];
                for(unsigned i=0;i<1024*1024;i++)if(buf[i]!=want){++bad[denied];break;}
            }
            if(frames%100==0) printf("ms=%.1f frame=%llu drains=%llu waits=%llu throttled=%llu dep_ok=%llu dep_failed=%llu\n",nowMs()-tStart,frames,a,b,c,e,f);
            // Verify non-64B-pitch''')
s=s.replace('    printf("PART1_BCS_RCS',r'''    printf("drains=%llu waits=%llu throttled=%llu dep_ok=%llu dep_failed=%llu frames_with_throttle_delta=%llu cmd_fail=%llu normal_full=%llu normal_bad=%llu delta_full=%llu delta_bad=%llu\n",a,b,c,e,f,deniedFrames,cmdFail,full[0],bad[0],full[1],bad[1]);
    errors+=bad[0]+bad[1]+cmdFail;
    printf("PART1_BCS_RCS''')
assert s.count('void *h=dlopen')==1
f=out/'guard.mm'
f.write_text(s)
cmd=['clang++','-O2','-std=c++17','-fobjc-arc','-Wno-deprecated-declarations',str(f),'-o',str(out/'guard')]
for name in 'Foundation Metal CoreVideo CoreMedia CoreImage IOSurface VideoToolbox OpenGL CoreGraphics'.split():
    cmd+=['-framework',name]
subprocess.run(cmd,check=True)
