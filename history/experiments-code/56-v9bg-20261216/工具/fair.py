from pathlib import Path
d=Path('候选/fair')
p=d/'build.py';p.write_text(p.read_text().replace('V9bg.kext','V9bgFair.kext'))
d=d/'source'
p=d/'ASUSRcsPriSched.hpp'
s=p.read_text().replace('struct QueueSamples {','''// RCS only. A tier mask is a binding hint, not proof of queued work.
// Rotate one opportunity after 8 other successful placements. Never
// bypass a wait, throttling, empty check, or the positive-credit pass.
struct Service {
    uint32_t skipped[4]={}, cursor=1, normalNext=0, grants=0, attempts=0;
};
struct QueueSamples {''').replace('tierBindCounts[kPriTiers] = nullptr) {','tierBindCounts[kPriTiers] = nullptr, Service *service=nullptr) {')
s=s.replace('auto tryTier =', '''int preferred=-1;
    if(service && kPriTiers==4){
        bool normal=__atomic_exchange_n(&service->normalNext,0u,__ATOMIC_RELAXED)!=0;
        unsigned start=__atomic_load_n(&service->cursor,__ATOMIC_RELAXED)%4;
        for(unsigned i=0;i<4;i++){
            unsigned q=(start+i)%4;
            if(!ready[q] || (thr&&thr[q]) || *tierCredits[q]<=0){
                __atomic_store_n(&service->skipped[q],0u,__ATOMIC_RELAXED);
            } else if(!normal && q && preferred<0 && __atomic_load_n(&service->skipped[q],__ATOMIC_RELAXED)>=8u)
                preferred=static_cast<int>(q);
        }
    }
    auto tryTier =''')
s=s.replace('outRet = r;\n\t\t\t\treturn true;', '''if(service){
                    for(int q=0;q<4;q++){
                        auto *v=&service->skipped[q];
                        if(q==p || !ready[q] || (thr && thr[q]) || *tierCredits[q]<=0)
                            __atomic_store_n(v,0u,__ATOMIC_RELAXED);
                        else if(__atomic_load_n(v,__ATOMIC_RELAXED)<8u)
                            __atomic_fetch_add(v,1u,__ATOMIC_RELAXED);
                    }
                    if(p==preferred){
                        __atomic_store_n(&service->normalNext,1u,__ATOMIC_RELAXED);
                        __atomic_fetch_add(&service->grants,1u,__ATOMIC_RELAXED);
                    }
                }
                outRet = r;
                return true;''')
assert 'service->grants' in s
s=s.replace('uint64_t ret = 0;\n\tfor (int p = 0; p < kPriTiers; ++p) {','''uint64_t ret = 0;
    if(service && preferred>0){
        __atomic_store_n(&service->skipped[preferred],0u,__ATOMIC_RELAXED);
        __atomic_store_n(&service->cursor,static_cast<unsigned>(preferred+1),__ATOMIC_RELAXED);
        __atomic_fetch_add(&service->attempts,1u,__ATOMIC_RELAXED);
        if(tryTier(preferred,ret))return ret;
    }
    for (int p = 0; p < kPriTiers; ++p) {
        if(p==preferred)continue;''')
assert 'service->attempts' in s
p.write_text(s)
p=d/'kern_gen11.cpp'
p.write_text(p.read_text().replace('v9bg-index-recovery','v9bg-fair').replace('static ASUSRcsPriSched::QueueSamples gXeQueueTotals{};', 'static ASUSRcsPriSched::QueueSamples gXeQueueTotals{};\nstatic ASUSRcsPriSched::Service gBgService{};').replace('0x3c0), tierBindCounts);','0x3c0), tierBindCounts,&gBgService);').replace('pub32("xe-rcs-q-empty-probes"', '''pub32("xe-bg-service-attempts",__atomic_load_n(&gBgService.attempts,__ATOMIC_RELAXED));
            pub32("xe-bg-service-grants",__atomic_load_n(&gBgService.grants,__ATOMIC_RELAXED));
            pub32("xe-rcs-q-empty-probes"'''))
