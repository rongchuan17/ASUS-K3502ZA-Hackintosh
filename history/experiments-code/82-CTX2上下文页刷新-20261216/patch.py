from pathlib import Path
src=next(Path('..').glob('79-*/候选/ctx'))
dest=Path('候选/ctx2')
(dest/'build.py').write_text((src/'build.py').read_text().replace('Bcs5Ctx1','Bcs5Ctx2'))
(dest/'source/AsusCtx2.hpp').write_text(Path('page.hpp').read_text())
s=(src/'source/kern_gen11.cpp').read_text().replace('"v9bf2-bcs5-ctx1"','"v9bf2-bcs5-ctx2"')
i=s.index('// V509: Hook IGHardwareContext::initWithOptions')
s=s[:i]+'''#include "AsusCtx2.hpp"
static uint64_t ctx2Stats[AsusCtx2::Count]={};
static AsusCtx2::Result tryCtx2(void *that, uint32_t page, uint64_t &expected) {
    auto *cb=NGreen::callback;
    if (!gSmbGetVA || !gPmapFindPhys || !gKernelPmap ||
        __atomic_load_n(&asusInitCtx.calls,__ATOMIC_RELAXED)<32 ||
        __atomic_load_n(&asusInitCtx.invalid,__ATOMIC_RELAXED) ||
        __atomic_load_n(&asusSlotCtx.invalid,__ATOMIC_RELAXED) ||
        __atomic_load_n(&gRecResets,__ATOMIC_RELAXED) ||
        page >= (1U<<20) || uint64_t(GGTT_PTE_HI(page))+4 > cb->mmioLength())
        return AsusCtx2::Guard;
    auto *kp=*reinterpret_cast<void **>(gKernelPmap);
    if (!kp) return AsusCtx2::Guard;
    auto cpu=[kp](uint64_t addr) {
        return reinterpret_cast<uint32_t (*)(void *,uint64_t)>(gPmapFindPhys)(kp,addr);
    };
    // Same live shared mapped buffer used by xeRestoreSafe. No saved
    // addresses across calls and no clflush against the BAR aperture.
    auto *smb=getMember<void *>(that,0x98);
    auto key=reinterpret_cast<uint64_t>(smb);
    if ((key>>47)!=0x1ffffULL || (key&7) || !cpu(key)) return AsusCtx2::Unmapped;
    auto *img=reinterpret_cast<uint8_t *(*)(void *)>(gSmbGetVA)(smb);
    auto gpu=[cb,&expected](uint32_t idx) {
        const uint32_t lo=cb->readReg32(GGTT_PTE_LO(idx));
        const uint32_t hi=cb->readReg32(GGTT_PTE_HI(idx));
        expected=(uint64_t(hi)<<32)|lo;
        return expected;
    };
    return AsusCtx2::attempt(reinterpret_cast<uint64_t>(img),page,cpu,gpu,
        [](uint64_t addr){return reinterpret_cast<volatile uint32_t *>(addr)[1];},
        [](uint64_t addr){
            asm volatile("mfence" ::: "memory");
            for (unsigned off=0;off<4096;off+=64)
                asm volatile("clflush (%0)" :: "r"(addr+off) : "memory");
            asm volatile("mfence" ::: "memory");
        });
}

'''+s[i:]
pos=s.index('asm volatile("wbinvd"',s.index('uint64_t Gen11::IGHardwareContextinitWithOptions'))
s=s[:pos]+'''uint64_t expected=0;
    auto choice=tryCtx2(that,page1Idx,expected);
    if (choice!=AsusCtx2::Target) '''+s[pos:]
s=s.replace('const uint64_t flushed=mach_absolute_time();', 'uint64_t flushed=mach_absolute_time();',1)
pos=s.index('if (!(p1Lo & 1)',s.index('uint64_t Gen11::IGHardwareContextinitWithOptions'))
s=s[:pos]+'''if (choice==AsusCtx2::Target && ((uint64_t(p1Hi)<<32)|p1Lo)!=expected) {
        choice=AsusCtx2::Changed;
        asm volatile("wbinvd" ::: "memory");
        flushed=mach_absolute_time();
        p1Lo=cb->readReg32(GGTT_PTE_LO(page1Idx));
        p1Hi=cb->readReg32(GGTT_PTE_HI(page1Idx));
    }
    '''+s[pos:]
s=s.replace('    asusInitCtx.record(','''    const uint64_t ended=mach_absolute_time();
    __atomic_fetch_add(&ctx2Stats[choice],1ULL,__ATOMIC_RELAXED);
    asusInitCtx.record(''').replace('asusInitCtx.record(started,flushed,mach_absolute_time(),','asusInitCtx.record(started,flushed,ended,')
pub=''.join(f'            pub64("xe-ctx2-{name.lower()}", __atomic_load_n(&ctx2Stats[AsusCtx2::{name}],__ATOMIC_RELAXED));\n' for name in ['Guard','Unmapped','Different','Header','Changed','Target'])
s=s.replace('\t\t\tif (allPublished) diagPublishedOnce = true;',pub+'\t\t\tif (allPublished) diagPublishedOnce = true;')
(dest/'source/kern_gen11.cpp').write_text(s)
