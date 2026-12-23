from pathlib import Path
p=Path('候选/rcs3/source/ASUSRcsPriSched.hpp')
base=next(Path('..').glob('56-*/候选/rcs/source'))
s=(base/p.name).read_text().replace('uint32_t skipped[4]={},','''// Ages are measured in successful placements, modulo 2^32.
    // One atomic increment per placement replaces up to three increments.
    uint32_t placed=0, last[4]={},''')
s=s.replace('bool normal=__atomic_exchange_n', '''const uint32_t now=__atomic_load_n(&service->placed,__ATOMIC_RELAXED);
        bool normal=__atomic_load_n(&service->normalNext,__ATOMIC_RELAXED) &&
                    __atomic_exchange_n''').replace('service->skipped[q],0u','service->last[q],now').replace('} else if(!normal && q && preferred<0 && __atomic_load_n(&service->skipped[q],__ATOMIC_RELAXED)>=8u)\n                preferred=static_cast<int>(q);','''} else if(!normal && q && preferred<0){
                const uint32_t age=now-__atomic_load_n(&service->last[q],__ATOMIC_RELAXED);
                if(age>=8u && age<0x80000000u)preferred=static_cast<int>(q);
            }''')
i=s.index('                    for(int q=0;q<4;q++){\n                        auto *v=')
j=s.index('                    if(p==preferred)',i)
s=s[:i]+'''                    const uint32_t seq=__atomic_add_fetch(&service->placed,1u,__ATOMIC_RELAXED);
                    for(int q=1;q<4;q++){
                        if(q==p || !ready[q] || (thr && thr[q]) || *tierCredits[q]<=0)
                            __atomic_store_n(&service->last[q],seq,__ATOMIC_RELAXED);
                    }
'''+s[j:]
s=s.replace('&service->skipped[preferred],0u','&service->last[preferred],__atomic_load_n(&service->placed,__ATOMIC_RELAXED)')
assert 'skipped[' not in s
p.write_text(s)
p=p.with_name('kern_gen11.cpp')
p.write_text((base/p.name).read_text().replace('v9bf2-rcs1','v9bf2-rcs3').replace('pub32("xe-bg-service-attempts"', 'pub32("xe-bg-service-placed",__atomic_load_n(&gBgService.placed,__ATOMIC_RELAXED));\n            pub32("xe-bg-service-attempts"'))
