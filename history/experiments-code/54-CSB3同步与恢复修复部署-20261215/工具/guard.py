from pathlib import Path
src=next(Path('候选').glob('*/source'))
p=src/'ASUSCsbSemWaitFix.hpp'
s=p.read_text()
s=s.replace('struct State {\n\tEngineGuardState engines[kMaxEngines];\n\tStats stats;\n};','''// Native callbacks already serialize a streamer's A2I path. Keep state
// private to that engine and channel. Only reset generation crosses paths.
struct GuardSlot {
    EngineGuardState budget;
    uintptr_t context, image, channel;
    uint32_t generation;
};
struct State {
    Stats stats;
    GuardSlot slots[kMaxEngines][kMaxChannels];
    uint8_t channelPlusOne[kMaxEngines][2048];
    uint32_t epoch[kMaxEngines];
};
static_assert(sizeof(State)<=40000,"bounded semaphore guard storage");
static inline void resetEngine(State &s, uint32_t eng) {
    if(eng<kMaxEngines)__atomic_fetch_add(&s.epoch[eng],1u,__ATOMIC_RELEASE);
}
static inline void complete(State &s,uint32_t eng,uint32_t id,uintptr_t ctx) {
    if(id>=2048u)return;
    const uint32_t k=s.channelPlusOne[eng][id];
    if(!k || k>kMaxChannels)return;
    auto &g=s.slots[eng][k-1];
    if(g.context==ctx && g.budget.lastCtxId==id){
        g.budget.sameCount=0;
        g.budget.stagnantCount=0;
        s.channelPlusOne[eng][id]=0;
    }
}
static inline EngineGuardState &selectGuard(State &s,uint32_t eng,uint32_t ch,
        uint32_t id,uintptr_t ctx,uintptr_t image,uintptr_t channel){
    auto &g=s.slots[eng][ch];
    const uint32_t generation=__atomic_load_n(&s.epoch[eng],__ATOMIC_ACQUIRE);
    if(g.context!=ctx || g.image!=image || g.channel!=channel || g.generation!=generation ||
       g.budget.lastCtxId!=id){
        g.budget={};g.context=ctx;g.image=image;g.channel=channel;g.generation=generation;
    }
    s.channelPlusOne[eng][id]=static_cast<uint8_t>(ch+1u);
    return g.budget;
}''')
s=s.replace('const uint32_t ctxId = *reinterpret_cast<const uint32_t *>(ctx + 0x7c);','').replace('// Fast path (normal completion)', '''const uint32_t ctxId = *reinterpret_cast<const uint32_t *>(ctx + 0x7c);
    if(ctxId>=2048u)return Action::PassThrough;
    // Fast path (normal completion)''')
import re
s,n=re.subn(r'state.engines\[eng\].sameCount = 0;\s+state.engines\[eng\].stagnantCount = 0;', 'complete(state,eng,ctxId,reinterpret_cast<uintptr_t>(ctx));',s);assert n==2
s=s.replace('EngineGuardState &eg = state.engines[eng];','''EngineGuardState &eg = selectGuard(state,eng,chIdx,ctxId,reinterpret_cast<uintptr_t>(ctx),
        reinterpret_cast<uintptr_t>(img),reinterpret_cast<uintptr_t>(channel));''')
p.write_text(s)
p=src/'ASUSBcsCsbSettle.hpp';s=p.read_text().replace('static Counts stats{};', '''static Counts stats{};
static uint32_t sameIdToWait=0,sameIdToComplete=0;
// Diagnostic only. Reuse the original pair and native output. No extra polling.
inline void noteReason(uint32_t lo,uint32_t hi,const uint32_t *out) {
    if(!out || ((out[1]>>5)&2047u)!=(hi>>15))return;
    if(lo==Complete && out[0]==0x888u)bump(sameIdToWait);
    if(lo==Wait && out[0]==0x18u)bump(sameIdToComplete);
}''');p.write_text(s)
p=src/'kern_gen11.cpp';s=p.read_text().replace('v9bf2-csb2-hws-settle','v9bf2-csb3-sync')
def sub(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
sub('bool bcsProbe=false;', 'bool bcsProbe=false, sameBcs=false;')
sub('bcsProbe=!rcs;', 'bcsProbe=!rcs;')
sub('else probe=ASUSBcsCsbSettle::inspect(2u,true,idx,lo,hi,read,delay);\n            }','''else probe=ASUSBcsCsbSettle::inspect(2u,true,idx,lo,hi,read,delay);
            } else if(!rcs && (prev&0x7fffu)==0x19u && ASUSBcsCsbSettle::shape(lo,hi)) {
                sameBcs=true;
            }''')
sub('    if (__builtin_expect(probe.result!=0u,0)) {','''    if(sameBcs)ASUSBcsCsbSettle::noteReason(lo,hi,out);
    if (__builtin_expect(probe.result!=0u,0)) {''')
sub('pub32("xe-bcs-csb2-attempts",','''pub32("xe-csb3-same-to-wait",__atomic_load_n(&ASUSBcsCsbSettle::sameIdToWait,__ATOMIC_RELAXED));
            pub32("xe-csb3-same-to-complete",__atomic_load_n(&ASUSBcsCsbSettle::sameIdToComplete,__ATOMIC_RELAXED));
            pub32("xe-bcs-csb2-attempts",''')
sub('if (confirmedReset) {\n            auto *acc =', '''if (confirmedReset) {
            ASUSCsbSemWaitFix::resetEngine(gXeCsbSemFixState,ringEng);
            auto *acc =''')
sub('const bool gdrst = sharedDec.confirmedGdrst;', '''const bool gdrst = sharedDec.confirmedGdrst;
    if(ret && gdrst){
        ASUSCsbSemWaitFix::resetEngine(gXeCsbSemFixState,0u);
        ASUSCsbSemWaitFix::resetEngine(gXeCsbSemFixState,1u);
    }''')
p.write_text(s)
