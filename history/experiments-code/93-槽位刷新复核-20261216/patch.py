from pathlib import Path
src=next(Path('..').glob('87-*/候选/q1'))
out=Path('候选/slot1')
(out/'build.py').write_text((src/'build.py').read_text().replace('Bcs5Ctx2Q1','Bcs5Ctx2Q1Slot1'))
(out/'source/AsusSlot1.hpp').write_bytes(Path('AsusSlot1.hpp').read_bytes())
s=(src/'source/kern_gen11.cpp').read_text().replace('"v9bf2-bcs5-ctx2-q1"','"v9bf2-bcs5-ctx2-q1-slot1"')
i=s.index('static mach_vm_address_t gPmapFindPhys')
s=s[:i]+'''#include "AsusSlot1.hpp"
static mach_vm_address_t slotValid=0,slotBase=0,slotLimit=0,slotFlush=0;
static uint64_t slot1Stats[AsusSlot1::Count]={},slotProof=0;

'''+s[i:]
i=s.index('if (!gKernelPmap) patcher.clearError();')+len('if (!gKernelPmap) patcher.clearError();')
insert='\n            const auto minorAddr=patcher.solveSymbol(KernelPatcher::KernelID,"_version_minor");\n            if (!minorAddr) patcher.clearError();\n            if (version_major==25 && minorAddr && *reinterpret_cast<const int *>(minorAddr)==6) {\n'
for v,sym in [('slotValid','_pmap_valid_page'),('slotBase','_physmap_base'),('slotLimit','_physmap_max'),('slotFlush','_flush_dcache64')]:
 insert+=f'                {v}=patcher.solveSymbol(KernelPatcher::KernelID,"{sym}");\n                if (!{v}) patcher.clearError();\n'
s=s[:i]+insert+'            }'+s[i:]
i=s.index('uint32_t slotLo =',s.index('void *Gen11::IGHardwareContextwithOptions('))
s=s[:i]+'''if (ctxPage1Idx >= (1U<<20) ||
        uint64_t(GGTT_PTE_HI(ctxPage1Idx))+4>cb->mmioLength() ||
        uint64_t(GGTT_PTE_HI(0x19))+4>cb->mmioLength()) return ctx;
    '''+s[i:]
a=s.index('const uint64_t started=',i)
b=s.index('volatile uint32_t *ap =',a)
s=s[:a]+'''const uint64_t started=mach_absolute_time();
    auto epoch=ASUSWakeEpochTrace::currentEpochValue();
    auto pair=[](uint32_t lo,uint32_t hi){return (uint64_t(hi)<<32)|lo;};
    auto slot=pair(slotLo,slotHi);
    const auto src=pair(ctxLo,ctxHi);
    auto stable=[&]{
        return epoch==ASUSWakeEpochTrace::currentEpochValue() &&
            !__atomic_load_n(&gRecResets,__ATOMIC_RELAXED) &&
            cb->readReg32(GGTT_PTE_LO(0x19))==slotLo && cb->readReg32(GGTT_PTE_HI(0x19))==slotHi &&
            cb->readReg32(GGTT_PTE_LO(ctxPage1Idx))==ctxLo && cb->readReg32(GGTT_PTE_HI(ctxPage1Idx))==ctxHi;
    };
    auto choice=AsusSlot1::Guard;
    if (slotValid && slotBase && slotLimit && slotFlush && gKernelPmap && gPmapFindPhys &&
        __atomic_load_n(&asusSlotCtx.calls,__ATOMIC_RELAXED)>=32) {
        const auto proof=__atomic_load_n(&slotProof,__ATOMIC_ACQUIRE);
        choice=AsusSlot1::attempt(slot,src,(uint64_t(uint32_t(proof))<<12)|1,epoch,uint32_t(proof>>32),
            *reinterpret_cast<const uint64_t*>(slotBase),*reinterpret_cast<const uint64_t*>(slotLimit),
            [](uint32_t ppn,uint64_t va){
                auto *kp=*reinterpret_cast<void **>(gKernelPmap);
                return kp && reinterpret_cast<int(*)(uint32_t)>(slotValid)(ppn)==1 &&
                    reinterpret_cast<uint32_t(*)(void*,uint64_t)>(gPmapFindPhys)(kp,va)==ppn;
            },stable,[&]{
                uint64_t expected=0;
                return tryCtx2(ctx,ctxPage1Idx,expected)==AsusCtx2::Target && expected==src;
            },[](uint64_t addr){reinterpret_cast<void(*)(uint64_t,unsigned,int)>(slotFlush)(addr,4096,1);});
    }
    // Full writeback for initial validation, fallback, and any repair.
    bool retried=false;
    for (unsigned pass=0;pass<3;++pass) {
    const bool ready=stable();
    if (choice!=AsusSlot1::Target && ready) asm volatile("wbinvd" ::: "memory");
    if (!ready || !stable() || (choice==AsusSlot1::Target && __atomic_load_n(&gRecResets,__ATOMIC_RELAXED))) {
        if (!retried) {
            retried=true;
            choice=AsusSlot1::Changed;
            epoch=ASUSWakeEpochTrace::currentEpochValue();
            slotLo=cb->readReg32(GGTT_PTE_LO(0x19));
            slotHi=cb->readReg32(GGTT_PTE_HI(0x19));
            ctxLo=cb->readReg32(GGTT_PTE_LO(ctxPage1Idx));
            ctxHi=cb->readReg32(GGTT_PTE_HI(ctxPage1Idx));
            slot=pair(slotLo,slotHi);
            if ((slotLo&1) && (ctxLo&1)) continue;
        }
        __atomic_store_n(&slotProof,0ULL,__ATOMIC_RELEASE);
        __atomic_fetch_add(&slot1Stats[AsusSlot1::Changed],1ULL,__ATOMIC_RELAXED);
        return ctx;
    }
    const uint64_t flushed=mach_absolute_time();

    '''+s[b:]
s=s.replace('return epoch==ASUSWakeEpochTrace::currentEpochValue() &&\n            !__atomic_load_n(&gRecResets,__ATOMIC_RELAXED) &&','return epoch==ASUSWakeEpochTrace::currentEpochValue() &&')
a=s.index('    if (needsCopy && validSource)',a)
s=s[:a]+'''    if (choice==AsusSlot1::Target && (needsCopy || !validSource)) {
        cb->writeReg32(GGTT_PTE_LO(0), saveLo);
        cb->writeReg32(GGTT_PTE_HI(0), saveHi);
        cb->writeReg32(0x101008, 0x1);
        choice=AsusSlot1::Repair;
        continue;
    }
'''+s[a:]
a=s.index('    asusSlotCtx.record(',a)
s=s[:a]+'''    if (choice!=AsusSlot1::Target) {
        const bool proven=!needsCopy && validSource && AsusSlot1::normal(slot) && stable();
        __atomic_store_n(&slotProof,proven?((uint64_t(epoch)<<32)|(slot>>12)):0ULL,__ATOMIC_RELEASE);

    }
    __atomic_fetch_add(&slot1Stats[choice],1ULL,__ATOMIC_RELAXED);
'''+s[a:]
a=s.index('    return ctx;',a)
s=s[:a]+'        return ctx;\n    }\n'+s[a:]
pub=''.join(f'            pub64("xe-slot1-{n.lower()}", __atomic_load_n(&slot1Stats[AsusSlot1::{n}],__ATOMIC_RELAXED));\n' for n in 'Guard Cold Range NotRam Source Changed Repair Target'.split())
s=s.replace('\t\t\tif (allPublished) diagPublishedOnce = true;',pub+'\t\t\tif (allPublished) diagPublishedOnce = true;')
(out/'source/kern_gen11.cpp').write_text(s)
