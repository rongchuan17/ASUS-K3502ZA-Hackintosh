from pathlib import Path
import subprocess as sp
src=next(Path('..').glob('121-*/候选/source'))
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
s=next(Path('..').glob('120-*/retry.py')).read_text()
s=s.replace("if __name__=='__main__':\n n=sys.argv[1]","for n in sys.argv[1:]:\n mode=int(n[-1])\n env=dict(os.environ,V9MTL_INITFIX_LOG='1',V9MTL_INITFIX_DISABLE='1',V9MTL_V437_FORCE='1',V9MTL_CROSS_TRIAL=str(mode),DYLD_INSERT_LIBRARIES=str(Path('meter.dylib').resolve()))").replace("sp.Popen(['./mips'],stdout=f)","open(n+'.err','x') as err,sp.Popen(['./batch'],env=env,stdout=f,stderr=err)").replace('==32,p.returncode','==12,p.returncode').replace('range(120)','range(75)')
s+='''
 log=Path(n+'.err').read_text()
 assert re.findall(r'v9mtlinitfix (v[0-9.]+):.*installed hooks',log)==['v4.37']
 meter=re.findall(r'CROSS (.*)',log);print(n,meter,flush=True)
 assert len(meter)==1
 v,g,w,t,x=map(int,meter[0].split())
 assert v==mode and not t and not x and (mode or not g)
'''
Path('run.py').write_text(s)
