from pathlib import Path
src=next(Path('..').glob('99-*/候选/slot3/source'))
dst=Path('候选/q2/source')
s=(src/'AsusQ1.hpp').read_text()
s=s.replace('struct Probe {','''// 42 bits absolute end in us, 20 bits duration in us (saturating), 2 engine bits.
struct Trace {
    uint64_t count, words[512];
    void push(uint64_t end,uint64_t duration,unsigned engine) {
        uint64_t us=duration/1000;
        uint64_t word=((end/1000)<<22)|((us>1048575?1048575:us)<<2)|engine;
        auto i=__atomic_fetch_add(&count,1ULL,__ATOMIC_RELAXED);
        __atomic_store_n(&words[i%512],word,__ATOMIC_RELEASE);
    }
};
struct Probe {''').replace('Clock now)', 'Clock now, Trace *trace=nullptr, unsigned engine=0)').replace('if (b>=2) __atomic_store_n','if (b>=2 && trace) trace->push(n,d,engine);\n        if (b>=2) __atomic_store_n')
(dst/'AsusQ1.hpp').write_text(s)
s=(src/'kern_gen11.cpp').read_text().replace('q1-slot3','q2-slot3')
def rep(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
rep('static AsusQ1::Probe','static AsusQ1::Trace q2Trace{};\nstatic uint64_t q2Failure[3]={};\nstatic AsusQ1::Probe')
rep('sample(false,[]{return mach_absolute_time();});','sample(false,[]{return mach_absolute_time();},&q2Trace,eng);')
rep('''return kp && reinterpret_cast<int(*)(uint32_t)>(slotValid)(ppn)==1 &&
                    reinterpret_cast<uint32_t(*)(void*,uint64_t)>(gPmapFindPhys)(kp,va)==ppn;''','''if (!kp) __atomic_fetch_add(&q2Failure[0],1ULL,__ATOMIC_RELAXED);
                else if (reinterpret_cast<int(*)(uint32_t)>(slotValid)(ppn)!=1)
                    __atomic_fetch_add(&q2Failure[1],1ULL,__ATOMIC_RELAXED);
                else if (reinterpret_cast<uint32_t(*)(void*,uint64_t)>(gPmapFindPhys)(kp,va)!=ppn)
                    __atomic_fetch_add(&q2Failure[2],1ULL,__ATOMIC_RELAXED);
                else return true;
                return false;''')
rep('if (allPublished) diagPublishedOnce','''// Single publisher, no allocation or locks in dequeue. Best-effort atomic snapshots.
            static uint32_t publishing=0;
            static uint64_t snap[517]={};
            if (!__atomic_exchange_n(&publishing,1u,__ATOMIC_ACQUIRE)) {
                snap[0]=__atomic_load_n(&q2Trace.count,__ATOMIC_ACQUIRE);
                for(unsigned j=0;j<3;j++) snap[j+1]=__atomic_load_n(&q2Failure[j],__ATOMIC_RELAXED);
                for(unsigned j=0;j<512;j++) snap[j+4]=__atomic_load_n(&q2Trace.words[j],__ATOMIC_ACQUIRE);
                snap[516]=mach_absolute_time();
                svc->setProperty("xe-q2-trace",snap,sizeof(snap));
                __atomic_store_n(&publishing,0u,__ATOMIC_RELEASE);
            }
            if (allPublished) diagPublishedOnce''')
(dst/'kern_gen11.cpp').write_text(s)
