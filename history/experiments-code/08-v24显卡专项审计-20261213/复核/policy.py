"""Run real refresh decision and BCS rate policy with fake power, display, time, lock & logger."""
import tempfile,subprocess,re
from pathlib import Path
d=Path(__file__).resolve().parents[2]/'07-增量诊断'
m,=d.glob('20261211-1719*/source/queue-candidate.m')
r,=d.glob('20261211-2129*/source/*refresh*.m')
def body(src,sig):
    start=src.index(sig)
    return src[start:src.index('\n}\n',start)+3]
code=r"""
#include <cstdint>
#include <cstdio>
#include <cassert>
#include <ctime>
#include <cstdlib>
using BOOL=bool;
static int g_last_power_state=-1;
static bool g_shutting_down=false;
static bool is_disabled(){return false;}
static bool is_on_ac_power(){return true;}
static bool is_low_power_mode(){return false;}
static int calls=0;
static int switch_builtin_refresh(double hz,const char*){assert(hz==120);++calls;return calls==1?-3:0;}
#define log_msg(...) ((void)0)
#define os_log(...) ((void)0)
#define os_unfair_lock_lock(...) ((void)0)
#define os_unfair_lock_unlock(...) ((void)0)
#define clock_gettime(clock, t) ((t)->tv_sec=now_sec)
static int now_sec=100;
static bool g_oslog=false;
static uint64_t g_stat_bcs_throttled=0;
"""
s=m.read_text()
code+='\n'.join(re.findall(r'^(?:#define BCS_(?:RATE|HOT|COOLDOWN).*|static uint(?:32|64)_t +g_bcs_.*? = 0;)$',s,re.M))+'\n'
code+=body(s,'static bool bcs_rate_guard_allow(')+body(r.read_text(),'static void evaluate_and_apply(')
code+=r"""
int main(){
 evaluate_and_apply("startup",true);evaluate_and_apply("same",false);
 assert(calls==1);
 printf("First switch failed, then same power event: total attempts=%d\n",calls);
 evaluate_and_apply("wake",true);assert(calls==2);
 printf("After forced wake at same power: total attempts=%d\n",calls);
 for(;now_sec<103;now_sec++)for(int i=0;i<120;i++)assert(bcs_rate_guard_allow());
 for(;now_sec<106;now_sec++)for(int i=0;i<121;i++)assert(bcs_rate_guard_allow());
 for(;now_sec<116;now_sec++)assert(!bcs_rate_guard_allow());
 assert(bcs_rate_guard_allow());
 puts("120/s x3 allowed, 121/s x3 triggers denial on next second; denied at seconds 106..115, allowed at 116");
}
"""
with tempfile.TemporaryDirectory() as t:
    p=Path(t)/'policy.cpp'
    p.write_text(code)
    subprocess.run(['clang++','-std=c++17',str(p),'-o',t+'/policy'],check=True)
    subprocess.run([t+'/policy'],check=True)
