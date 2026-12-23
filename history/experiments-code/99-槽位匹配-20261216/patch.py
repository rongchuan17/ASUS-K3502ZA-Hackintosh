from pathlib import Path
src=next(Path('..').glob('96-*/候选/slot2/source'))
dst=Path('候选/slot3/source')
h=(src/'AsusSlot1.hpp').read_text()
h=h.replace('inline bool normal(uint64_t p){','''// Preserve the exact mapping class in bit 27 above the 27-bit PPN.
inline uint64_t pack(uint32_t epoch,uint64_t p) {
    return (uint64_t(epoch)<<32)|((p&mask)>>12)|((p&4095)==0x8b?(1ULL<<27):0);
}
inline uint64_t unpack(uint64_t proof) {
    return ((proof&0x7ffffffULL)<<12)|((proof&(1ULL<<27))?0x8bULL:1ULL);
}
inline bool normal(uint64_t p,uint64_t src){''').replace('(p&~mask)==1','((p&~mask)==1 || ((p&~mask)==0x8b && (src&~mask)==0x8b))').replace('normal(slot)','normal(slot,src)')
(dst/'AsusSlot1.hpp').write_text(h)
s=(src/'kern_gen11.cpp').read_text().replace('q1-slot2','q1-slot3')
assert s.count('(uint64_t(uint32_t(proof))<<12)|1')==2
s=s.replace('(uint64_t(uint32_t(proof))<<12)|1','AsusSlot1::unpack(proof)').replace('((uint64_t(epoch)<<32)|(slot>>12))','AsusSlot1::pack(epoch,slot)').replace('AsusSlot1::normal(slot)','AsusSlot1::normal(slot,pair(ctxLo,ctxHi))')
(dst/'kern_gen11.cpp').write_text(s)
