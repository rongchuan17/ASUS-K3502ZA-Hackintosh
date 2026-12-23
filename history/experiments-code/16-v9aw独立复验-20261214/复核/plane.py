"""Run actual pure timing branches against in-memory stubs only."""
import tempfile,subprocess as sp
from pathlib import Path
f=Path(__file__).resolve().parent
s=next((f.parents[1]/'07-增量诊断').glob('20261213-v9aw-*/kernel-v9aw/source/kern_gen11.cpp')).read_text()
def body(key):
 i=s.index('static void '+key+'(')
 return s[i:s.index('\n}',i)+2]
code=r'''
#include <cassert>
#include <cstdio>
#include <cstdint>
using thread_call_param_t=void*;
enum {AsusPipeAConfig,AsusPlaneSurface,AsusPlaneControl};
static uint32_t gAsusWakePlaneControl=0x80000000u,gAsusWakePlaneOldSurface=4096u,gAsusWakePlaneTimeoutDeferred=0,gAsusWakePlaneEpoch=1,gAsusWakePlaneStaleTimerDrops=0;
static uint64_t gAsusWakePlaneDeadline=100,now=90;
struct NGreen {
 static NGreen *callback;
 unsigned writes=0;
 uint32_t pipe=0xc0000000u,surf=4096u;
 uint32_t readReg32(int k){return k==AsusPipeAConfig?pipe:surf;}
 void writeReg32(int,uint32_t){++writes;}
};
NGreen model;
NGreen *NGreen::callback=&model;
static int gAsusWakePlaneLock=0;
int IOSimpleLockLockDisableInterrupt(int){return 0;}
void IOSimpleLockUnlockEnableInterrupt(int,int){}
void asusSleepTraceS2(int,void*,uint32_t){}
uint64_t mach_absolute_time(){return now;}
void absolutetime_to_nanoseconds(uint64_t t,uint64_t*p){*p=t;}
bool asusWakePlaneCanReuseOld(NGreen*,uint32_t,uint32_t){return false;}
namespace ASUSWakeEpochTrace{
 uint32_t epoch=1,last=0;
 uint32_t currentEpochValue(){return epoch;}
 void onPlaneRelease(unsigned r,unsigned,uint64_t,unsigned expected){assert(epoch==expected);last=r;}
}
'''
for line in s.splitlines():
 if line.startswith('static constexpr') and any(' '+name+' =' in line for name in ['AsusPlaneEnable','AsusPlaneSurfaceMask','AsusPipeEnabledAndActive','AsusWakePlaneAwaitFreshSurface']):code+=line+'\n'
for name in ('asusReleaseWakePlane','asusWakePlaneTimeout','asusWakePlaneSurfaceWritten'):
 code+=body(name)+'\n'
code+='''
int main(){
 auto timer=[](){asusWakePlaneTimeout(nullptr,nullptr);};
 timer();assert(model.writes==0 && gAsusWakePlaneDeadline==100);puts("early no release OK");
 now=110;ASUSWakeEpochTrace::epoch=2;
 timer();assert(!model.writes && !gAsusWakePlaneDeadline && gAsusWakePlaneStaleTimerDrops==1);puts("expired previous epoch discarded OK");
 gAsusWakePlaneDeadline=130;gAsusWakePlaneEpoch=2;
 timer();assert(!model.writes && gAsusWakePlaneDeadline==130);puts("new deadline guarded OK");
 now=140;timer();assert(!model.writes && gAsusWakePlaneDeadline==AsusWakePlaneAwaitFreshSurface && ASUSWakeEpochTrace::last==3);puts("old surface deferred OK");
 timer();assert(gAsusWakePlaneTimeoutDeferred==1);puts("repeated timer inactive OK");
 asusWakePlaneSurfaceWritten(AsusPlaneSurface,8192u);
 assert(model.writes==0);puts("mismatched readback held OK");model.surf=8192u;asusWakePlaneSurfaceWritten(AsusPlaneSurface,8192u);
 assert(model.writes==2 && !gAsusWakePlaneDeadline && ASUSWakeEpochTrace::last==1);puts("fresh surface released OK");
 gAsusWakePlaneDeadline=155;gAsusWakePlaneEpoch=2;now=156;model.surf=12288;timer();
 assert(model.writes==4 && !gAsusWakePlaneDeadline && ASUSWakeEpochTrace::last==2);puts("valid same-epoch timeout release OK");
}
'''
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp)/'mock';sp.run(['clang++','-std=c++17','-fsanitize=address,undefined','-x','c++','-','-o',p],input=code,text=True,check=True)
 sp.run([p],check=True)
