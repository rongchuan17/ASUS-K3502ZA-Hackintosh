from pathlib import Path
src=next(Path('..').glob('93-*/候选/slot1/source/kern_gen11.cpp'))
s=src.read_text()
def patch(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
patch('q1-slot1','q1-slot2')
names='missing epoch rotated copy badheader flags unstable accepted lastflags'.split()
decl='static uint64_t slot2Stats[9]={};'
patch('static uint64_t slot1Stats',decl+'\nstatic uint64_t slot1Stats')
patch('        choice=AsusSlot1::attempt','''        if (!proof || epoch!=uint32_t(proof>>32) || slot!=((uint64_t(uint32_t(proof))<<12)|1))
            __atomic_fetch_add(&slot2Stats[!proof?0:(epoch!=uint32_t(proof>>32)?1:2)],1ULL,__ATOMIC_RELAXED);
        choice=AsusSlot1::attempt''')
patch('        __atomic_store_n(&slotProof,proven?', '''        const unsigned reason=needsCopy?3:!validSource?4:!AsusSlot1::normal(slot)?5:!proven?6:7;
        __atomic_fetch_add(&slot2Stats[reason],1ULL,__ATOMIC_RELAXED);
        // Only PTE attributes and range classifications, never physical page numbers.
        auto attrs=[](uint64_t p){return (p&4095ULL) | (p>>39?4096ULL:0ULL) |
            ((p&AsusSlot1::mask)<0x100000ULL?8192ULL:0ULL);};
        __atomic_store_n(&slot2Stats[8],attrs(slot)|(attrs(pair(ctxLo,ctxHi))<<16),__ATOMIC_RELAXED);
        __atomic_store_n(&slotProof,proven?''')
i=s.index('            pub64("xe-slot1-target')
i=s.index('\n',i)+1
s=s[:i]+''.join(f'            pub64("xe-slot2-{k}", __atomic_load_n(&slot2Stats[{j}],__ATOMIC_RELAXED));\n' for j,k in enumerate(names))+s[i:]
Path('候选/slot2/source/kern_gen11.cpp').write_text(s)
