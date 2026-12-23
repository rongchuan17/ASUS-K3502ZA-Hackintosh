from pathlib import Path
p=Path('候选/bcs/source/kern_gen11.cpp')
s=next(Path('..').glob('64-*/候选/bcs/source/kern_gen11.cpp')).read_text()
s=s.replace('v9bf2-bcs4','v9bf2-bcs5').replace('xe-bcs4-','xe-bcs5-')
i=s.index('                if(__atomic_load_n(&v.state,__ATOMIC_ACQUIRE)==2){')
j=s.index('            }\n            pub32("xe-rcs-q-empty',i)
keys=s[i:j].splitlines()[1:-1]
assert len(keys)==14
s=s[:i]+'''                // Keep cache indices fixed even before the first anomaly.
                const bool ready=__atomic_load_n(&v.state,__ATOMIC_ACQUIRE)==2;
                const ASUSBcsVisibility::Probe blank{};
                const auto &snapshot=ready?v.first:blank;
'''+''.join(line[4:].replace('v.first.','snapshot.')+'\n' for line in keys)+s[j:]
i=s.index('static uint64_t xeCsbDetail(void *that, uint32_t *out')
a=s.index('lo = reinterpret_cast<volatile uint32_t *>(raw)[0];',i)
b=s.index('\n\t\t}',a)
s=s[:a]+'''if(page){
                // Only aligned BCS HWS. MMIO must retain two 32-bit reads.
                uint64_t value;
                asm volatile("movq (%1),%0" : "=r"(value) : "r"(raw) : "memory");
                lo=uint32_t(value);
                hi=uint32_t(value>>32);
            }else{
                lo = reinterpret_cast<volatile uint32_t *>(raw)[0];
                hi = reinterpret_cast<volatile uint32_t *>(raw)[1];
            }'''+s[b:]
s=s.replace('        ASUSBcsVisibility::record(probe,out);','''        ASUSBcsVisibility::record(probe,out);
        // Emit only after native decode. Group by token even across nested callbacks.
        static uint32_t serial=0;
        const uint32_t token=__atomic_add_fetch(&serial,1u,__ATOMIC_RELAXED);
        const uint32_t flags=idx | (probe.reason<<4) | (probe.polls<<8) |
            (probe.refreshed<<12) | (out?0x2000u:0u) | (probe.incoming<<16);
        asusWakeSourceEvent(5080,2,token,probe.entry,probe.before,probe.after);
        asusWakeSourceEvent(5081,2,token,flags,probe.lo,probe.hi);
        asusWakeSourceEvent(5082,2,token,probe.lastLo,probe.lastHi,out?out[0]:0);
        asusWakeSourceEvent(5083,2,token,out?out[1]:0,flags,probe.after);''')
assert s.count('asusWakeSourceEvent(508')==4
p.write_text(s)
