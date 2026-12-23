from pathlib import Path
p=Path("候选/bcs/source/kern_gen11.cpp")
s=next(Path('..').glob('44-*/候选/kernel-v9bf/source/kern_gen11.cpp')).read_text().replace('v9bf2-full-audit-opt','v9bf2-bcs4')
s=s.replace('static uint64_t xeCsbDetail(void *that, uint32_t *out, uint32_t *idxp) {','''#include "ASUSBcsVisibility.hpp"
static uint64_t xeCsbDetail(void *that, uint32_t *out, uint32_t *idxp) {
    ASUSBcsVisibility::Probe probe{};
    uint8_t *page=nullptr;''').replace('if (b68) raw = b68 + 0x40 + idx * 8;', '''if (b68) {
                raw = b68 + 0x40 + idx * 8;
                auto *desc=*reinterpret_cast<uint8_t **>(cs+0x28);
                if(xeKptr((uintptr_t)b68) && !((uintptr_t)b68&4095) &&
                   xeKptr((uintptr_t)desc) && desc[0]==2)page=b68;
            }''')
i=s.index('uint64_t r = FunctionCast(xeCsbDetail, gOrgCsbDetail)')
j=s.index('    auto *traceDesc=',i)
s=s[:i]+'''if(page){
        auto pair=[&](unsigned slot){
            uint64_t value;
            asm volatile("movq (%1),%0" : "=r"(value) : "r"(page+0x40+8*slot) : "memory");
            return value;
        };
        auto ptr=[&](){
            ASUSCsbSemWaitFix::readFence();
            return *reinterpret_cast<volatile uint32_t *>(page+0xbc);
        };
        auto active=[&]()->uint32_t{
            const auto bank=*reinterpret_cast<volatile uint32_t *>(cs+0x50);
            if(bank>1 || *reinterpret_cast<uint8_t *volatile *>(cs+0x30+(1-bank)*16))return 0;
            auto *el=*reinterpret_cast<uint8_t *volatile *>(cs+0x30+bank*16);
            if(!xeKptr((uintptr_t)el))return 0;
            auto *ctx=*reinterpret_cast<uint8_t *volatile *>(el);
            if(!xeKptr((uintptr_t)ctx))return 0;
            return *reinterpret_cast<volatile uint32_t *>(ctx+0x7c);
        };
        auto refresh=[&](){asm volatile("clflush (%0); mfence"::"r"(page+0x40):"memory");};
        probe=ASUSBcsVisibility::inspect(idx,lo,hi,pair,ptr,active,refresh,[](){IODelay(1);});
        if(probe.reason)probe.before=ptr();
    }
    uint64_t r = FunctionCast(xeCsbDetail, gOrgCsbDetail)(that, out, idxp);
    if(probe.reason){
        probe.after=*reinterpret_cast<volatile uint32_t *>(page+0xbc);
        ASUSBcsVisibility::record(probe,out);
    }
'''+s[j:]
key='pub32("xe-rcs-q-empty-probes"'
pub='''{
                auto &v=ASUSBcsVisibility::stats;
'''
for k in 'count stable expired moved pointer active confirmed'.split():
 pub+=f'                pub32("xe-bcs4-{k}",__atomic_load_n(&v.{k},__ATOMIC_RELAXED));\n'
pub+='                if(__atomic_load_n(&v.state,__ATOMIC_ACQUIRE)==2){\n'
for k in 'reason slot entry before after incoming lo hi lastLo lastHi polls refreshed nativeType nativeId'.split():
 pub+=f'                    pub32("xe-bcs4-first-{k}",v.first.{k});\n'
pub+='                }\n            }\n            '
assert s.count(key)==1 and s.count('page=b68;')==1 and s.count('#include "ASUSBcsVisibility.hpp"')==1
p.write_text(s.replace(key,pub+key))
s=p.read_text()
key='if (base && c28) raw = base + *reinterpret_cast<uint32_t *>(c28 + 0x29) + idx * 8;'
assert s.count(key)==1
s=s.replace(key,'''if (base && c28) {
                uint32_t offset;
                __builtin_memcpy(&offset,c28+0x29,sizeof(offset));
                raw=base+offset+idx*8;
            }''').replace('if(probe.reason)probe.before=ptr();','''if(probe.reason){
            probe.before=ptr();
            if(probe.reason==ASUSBcsVisibility::Stable && probe.before!=idx)
                probe.reason=ASUSBcsVisibility::Moved;
        }''').replace('probe.after=*reinterpret_cast','ASUSCsbSemWaitFix::readFence();\n        probe.after=*reinterpret_cast')
p.write_text(s)
