from pathlib import Path
import subprocess as sp
src=Path('候选/source')
s=(src/'queue-candidate.m').read_text().replace('static int              g_mq_cross_trial;', 'static uint64_t grants;\nstatic int              g_mq_cross_trial;').replace('if (*ticket) need=false;', 'if (*ticket){need=false;__atomic_fetch_add(&grants,1,__ATOMIC_RELAXED);}')
s+='''
__attribute__((destructor)) static void meter(void) {
 fprintf(stderr,"CROSS %d %llu %llu %llu %llu\\n",g_mq_cross_trial,grants,g_stat_mq_pace_waits,g_stat_mq_pace_timeouts,g_stat_split_timeouts);
}
'''
Path('meter.m').write_text(s)
sp.run(['clang','-O2','-Werror','-dynamiclib','-fblocks','-fno-objc-arc','-fobjc-weak','-I'+str(src),'-framework','Foundation','-framework','Metal','-framework','IOSurface','-framework','CoreFoundation','-install_name','/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib','meter.m','-o','meter.dylib'],check=True)
sp.run(['codesign','-f','-s','-','meter.dylib'],check=True)
sp.run(['codesign','--verify','--strict','meter.dylib'],check=True)
