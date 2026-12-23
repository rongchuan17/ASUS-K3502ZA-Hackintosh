from pathlib import Path
import re
src=next(Path('..').glob('65-*/候选/bcs'))
dst=Path('候选/ctx')
(dst/'build.py').write_text((src/'build.py').read_text().replace('isolated Bcs5','isolated Bcs5Ctx1').replace('Bcs5.kext','Bcs5Ctx1.kext'))
s=(src/'source/kern_gen11.cpp').read_text().replace('"v9bf2-bcs5"','"v9bf2-bcs5-ctx1"')
a=s.index('// V509: Hook IGHardwareContext::initWithOptions')
b=s.index('// V508/V509: Hook',a)
c=s.index('\n}',s.index('void *Gen11::IGHardwareContextwithOptions',b))+2
i=s[a:b];w=s[b:c]
prefix='''// CTX1: timers measure the local RCS repair paths only, excluding Apple's
// implementation. Keep formatting, counter publication and conversions out of
// the temporary GGTT mapping. No nested native times are added to these totals.
struct AsusCtxPhase {
    uint64_t calls, elapsedNs, flushNs, repairs, invalid;
    void record(uint64_t start, uint64_t flushed, uint64_t end, bool repaired, bool bad) {
        uint64_t elapsed=0,flush=0;
        absolutetime_to_nanoseconds(end-start,&elapsed);
        absolutetime_to_nanoseconds(flushed-start,&flush);
        __atomic_fetch_add(&elapsedNs,elapsed,__ATOMIC_RELAXED);
        __atomic_fetch_add(&flushNs,flush,__ATOMIC_RELAXED);
        if (repaired) __atomic_fetch_add(&repairs,1ULL,__ATOMIC_RELAXED);
        if (bad) __atomic_fetch_add(&invalid,1ULL,__ATOMIC_RELAXED);
        __atomic_fetch_add(&calls,1ULL,__ATOMIC_RELAXED);
    }
};
static AsusCtxPhase asusInitCtx={},asusSlotCtx={};

'''
def measure(t):
 assert t.count('asm volatile("wbinvd"')==1
 return t.replace('asm volatile("wbinvd" ::: "memory");','const uint64_t started=mach_absolute_time();\n\tasm volatile("wbinvd" ::: "memory");\n\tconst uint64_t flushed=mach_absolute_time();')
i=measure(i);w=measure(w)
i=i[:i.index('\tIOLog("XeNG V509 init')]+'''    const bool repair = ap[1] == 0x00ffffff;
    bool invalid = false;
    if (repair) {
'''+i[i.index('\t\t// Read ring setup'):]
i=re.sub(r'\t\tSYSLOG\("ngreen", "V509: repairing .*?;\n','',i,flags=re.S)
i=re.sub(r'\t\tSYSLOG\("ngreen", "V509: repair done .*?;\n','\t\tinvalid = ap[1] != 0x11001005; // preserve post-fence readback\n',i,flags=re.S)
i=i.replace('\treturn ret;\n}', '''    asusInitCtx.record(started,flushed,mach_absolute_time(),repair,invalid);
    if (invalid) SYSLOG("ngreen", "CTX1: context repair readback mismatch");
    return ret;
}''')
w=w.replace('// V508 (diagnostic, first 4 calls): logs FIFO/ring-buffer fields and page1 raw content.','// CTX1 omits diagnostic FIFO and raw page dumps.')
w=w[:w.index('\t// V508: diagnostic')]+w[w.index('\t// V509 repair:'):]
w=w[:w.index('\tif (v508Count <= 4)')]+w[w.index('\t// Pass 2:'):]
w=w[:w.index('\tif (v508Count <= 4)')]+'''    const bool needsCopy=(ap[1] & 0x1F801000) != 0x11001000;
    const bool validSource=(buf[1] & 0x1F801000) == 0x11001000;
    if (needsCopy && validSource) {
        for (int i = 0; i < 96; i++) ap[i] = buf[i];
        asm volatile("sfence" ::: "memory");
    }

'''+w[w.index('\tcb->writeReg32(GGTT_PTE_LO(0), saveLo)'):]
w=w.replace('\treturn ctx;\n}', '''    asusSlotCtx.record(started,flushed,mach_absolute_time(),needsCopy && validSource,needsCopy && !validSource);
    if (needsCopy && !validSource) SYSLOG("ngreen", "CTX1: invalid slot and source, skipped");
    return ctx;
}''')
s=s[:a]+prefix+i+w+s[c:]
pub=''.join(f'            pub64("xe-ctx1-{tag}-{key}", __atomic_load_n(&{var}.{field},__ATOMIC_RELAXED));\n' for tag,var in [('init','asusInitCtx'),('slot','asusSlotCtx')] for key,field in zip(['calls','elapsed-ns','flush-ns','repairs','invalid'],['calls','elapsedNs','flushNs','repairs','invalid']))
s=s.replace('\t\t\tif (allPublished) diagPublishedOnce = true;',pub+'\t\t\tif (allPublished) diagPublishedOnce = true;')
assert 'v508Count' not in s and s.count('xe-ctx1-')==10
print('slots',len(re.findall(r'pub(?:32|64)\("',s[s.index('auto pub32 ='):s.index('if (allPublished) diagPublishedOnce')])))
(dst/'source/kern_gen11.cpp').write_text(s)
