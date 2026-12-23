from pathlib import Path
p=Path('patch.py')
s=p.read_text().replace('tryCtx2(void *that, uint32_t page)', 'tryCtx2(void *that, uint32_t page, uint64_t &expected)').replace('auto gpu=[cb]', 'auto gpu=[cb,&expected]').replace('return (uint64_t(hi)<<32)|lo;', 'expected=(uint64_t(hi)<<32)|lo;\n        return expected;').replace('const auto choice=tryCtx2(that,page1Idx);','uint64_t expected=0;\n    auto choice=tryCtx2(that,page1Idx,expected);')
s=s.replace("s=s.replace('    asusInitCtx.record('",'''s=s.replace('const uint64_t flushed=mach_absolute_time();', 'uint64_t flushed=mach_absolute_time();',1)
pos=s.index('if (!(p1Lo & 1)',s.index('uint64_t Gen11::IGHardwareContextinitWithOptions'))
s=s[:pos]+\'''if (choice==AsusCtx2::Target && ((uint64_t(p1Hi)<<32)|p1Lo)!=expected) {
        choice=AsusCtx2::Changed;
        asm volatile("wbinvd" ::: "memory");
        flushed=mach_absolute_time();
        p1Lo=cb->readReg32(GGTT_PTE_LO(page1Idx));
        p1Hi=cb->readReg32(GGTT_PTE_HI(page1Idx));
    }
    \'''+s[pos:]
s=s.replace('    asusInitCtx.record(\'''')
p.write_text(s)
