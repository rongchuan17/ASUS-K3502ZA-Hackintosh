from pathlib import Path
s='''#include "AsusGT1.hpp"
#include <cstdio>
#include <cassert>
#include <random>
#include <cstdlib>
static uint64_t tick;
static int arg;
static bool PE_parse_boot_argn(const char*,int* p,unsigned){*p=arg;return arg>=0;}
static uint64_t mach_absolute_time(){return tick;}
static void absolutetime_to_nanoseconds(uint64_t n,uint64_t *p){*p=n;}
#define FunctionCast(a,b) sink
'''
for ns,p in [('base',next(Path('..').glob('129-*/候选/q5/source'))),('trial',Path('候选/gt1/source'))]:
 t=(p/'kern_gen11.cpp').read_text()
 a=t.index('void Gen11::wrapSetGTFrequencyMMIO(')
 b=t.index('\n}',a)+2
 s+='namespace '+ns+''' {
static uint32_t gXeGtAdaptive=1,gXeGtStaticMhz,gXeGtCurFloorMhz=1050,gXeGtFreqApple,gXeGtFreqN,gCs5SubmitN,gXeGtPolicyBusy,gXeGtLastBusyPct,out;
static int gXeGtMinMhz=600;
static uint64_t gXeGtActiveNs,gXeEngBusyStartNs[6];
static ASUSGtFreqPolicy::State gXeGtPolicyState{};
static AsusGT1::Trace gt1{};
static void sink(void*,unsigned v){out=v;}
'''+t[a:b].replace('Gen11::','')+'\n}\n'
Path('wrapper.inc').write_text(s)
