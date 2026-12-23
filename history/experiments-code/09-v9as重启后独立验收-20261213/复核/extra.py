"""Rebuild from archive, instrument local counters. No install."""
from pathlib import Path
import sys,subprocess
d=Path(__file__).resolve().parents[2]/'07-增量诊断'
c=d/'20261213-v24-四项核心与性能修复候选'
m=c/'userland-v9mtlinitfix-v49'
x=c/'userland-libxedrv-v22'
z=Path(sys.argv[1])
def compile_file(p,name,flags):
    cmd=['clang++' if p.suffix in ['.cpp','.mm'] else 'clang','-O2','-Wno-deprecated-declarations',str(p),'-o',str(z/name)]+flags.split()
    if p.suffix!='.cpp':
        for g in 'Foundation Metal IOSurface QuartzCore CoreGraphics CoreImage CoreMedia CoreVideo VideoToolbox OpenGL AppKit'.split():cmd+=['-framework',g]
    subprocess.run(cmd,check=True)
def changed(name,code):
    path=z/(name+'.mm')
    path.write_text(code)
    compile_file(path,name,'-std=c++17 -fobjc-arc')
a=(m/'source/queue-candidate.m').read_text()
i=a.index('static bool bcs_rate_guard_allow_tiered(')
(z/'bcs_tiered_body.inc').write_text(a[i:a.index('\n}\n',i)+3])
compile_file(m/'test_v49_policy.cpp','policy',f'-I{z} -std=c++17 -fsanitize=address,undefined -fno-sanitize-recover=all')
subprocess.run([z/'policy'],check=True)
stats=r'''
static void extra_stats(){
 void*h=dlopen("/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib",RTLD_NOLOAD|RTLD_LAZY);
 if(!h)exit(64);
 auto f=(void(*)(uint64_t*,uint64_t*,uint64_t*,uint64_t*,uint64_t*))dlsym(h,"v9mtlinitfix_get_v49_stats");
 if(!f)exit(65);
 uint64_t a,b,c,d,e; f(&a,&b,&c,&d,&e);
 printf("V49 redundant=%llu dep_throttle=%llu critical_bypass=%llu mq_waits=%llu mq_timeouts=%llu\n",a,b,c,d,e);
 dlclose(h);
}
'''
guard=(z/'guard.mm').read_text().replace('static double nowMs()',stats+'\nstatic double nowMs()').replace('return runPart1(dev,lib,18.0);','int rc=runPart1(dev,lib,18.0); extra_stats();return rc;')
changed('guard49',guard)
lanes=(z/'lanes.mm').read_text().replace('int main(){',stats+'\nint main(){').replace('if(copies(dev))return 4;','').replace('for(int n:{1,4,8,8,4,1})','for(int n:{8})').replace('runPart2(n,dev,lib,4.0)','runPart2(n,dev,lib,6.0)').replace('  stats();fflush(stdout);','  extra_stats();fflush(stdout);')
changed('pace',lanes)
xe=(x/'test_xedrv_v22_ab.mm').read_text().replace('dlsym(RTLD_DEFAULT, "xedrv_get_cache_stats")','dlsym(dlopen("/Library/GPUBundles/AppleIntelTGLGraphicsMTLDriver.bundle/Contents/MacOS/libxedrv.dylib",RTLD_LAZY|RTLD_NOLOAD), "xedrv_get_cache_stats")')
changed('cache',xe)
for name in ['test_coreanimation','test_gpu_dependencies','test_presentation_style','test_hdr10_xq_syphon_v45']:
    path,=d.glob(('20261211-1837*' if 'hdr10' in name else '20261210-130330*')+'/'+name+'.m')
    compile_file(path,name,'-fblocks '+('-fobjc-arc' if 'hdr10' in name else ''))
