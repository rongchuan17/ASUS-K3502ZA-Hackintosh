/* Qualification only. Physical reads are possible solely through QOps after ownership gates. */
#ifndef ASUS_QUAL_CORE_H
#define ASUS_QUAL_CORE_H
#include <stdint.h>
#include <stddef.h>
#define Q_PAGE 4096u
#define Q_LOW 0x1000000ULL
#define Q_HIGH 0x100000000ULL
#define Q_ERROR(n) (0x8000000000000000ULL | (n))
#define Q_WB 8ULL
#define Q_FORBIDDEN_ATTR (0x8000000000000000ULL | 0x2000ULL | 0x20000ULL)
typedef struct { uint32_t type, pad; uint64_t physical, virtual_address, pages, attributes; } QMemory;
typedef struct __attribute__((packed)) {
    uint8_t magic[8]; uint32_t version, size; uint8_t case_id[16];
    uint64_t address; uint32_t page_size, cache_line, page_crc, reserved, crc, commit;
} QDescriptor;
typedef struct __attribute__((packed)) {
    uint8_t magic[8]; uint32_t version, size; uint8_t case_id[16]; QDescriptor descriptor;
    uint32_t outcome, flags;
    uint64_t map_status, allocation_status, free_status, allocated_address;
    uint32_t gate, first_bad, observed_crc, target_type; uint64_t attributes;
    uint8_t page[Q_PAGE]; uint32_t crc, commit;
} QReport;
enum { Q_DESC_BAD=1, Q_MAP_STOP, Q_ALLOC_STOP, Q_POSTMAP_STOP,
       Q_MATCH, Q_MISMATCH, Q_FREE_STOP, Q_SAME_BOOT };
enum { Q_CLAIMED=1, Q_READ=2, Q_EQUAL=4, Q_FREED=8 };
enum { Q_GATE_OK, Q_GATE_LAYOUT, Q_GATE_BOUNDS, Q_GATE_MISSING,
       Q_GATE_OVERLAP, Q_GATE_TYPE, Q_GATE_ATTRIBUTES };
typedef struct {
    void *context;
    uint64_t (*map)(void *, const void **, size_t *, size_t *, uint32_t *);
    uint64_t (*claim)(void *, uint64_t *);
    uint64_t (*release)(void *, uint64_t);
    uint8_t (*read_byte)(void *, uint64_t);
} QOps;
_Static_assert(sizeof(QMemory)==40, "memory descriptor ABI");
_Static_assert(sizeof(QDescriptor)==64, "descriptor format");
_Static_assert(sizeof(QReport)==4264, "report format");
static inline void q_copy(void *out, const void *in, size_t n) {
    uint8_t *d=out; const uint8_t *s=in; for(size_t i=0;i<n;i++) d[i]=s[i];
}
static inline int q_equal(const void *a,const void *b,size_t n) {
    const uint8_t *x=a,*y=b; for(size_t i=0;i<n;i++) if(x[i]!=y[i]) return 0; return 1;
}
static inline uint32_t q_crc(const void *p,size_t n) {
    const uint8_t *b=p; uint32_t c=~0u;
    for(size_t i=0;i<n;i++) { c^=b[i]; for(unsigned k=0;k<8;k++) c=(c>>1)^(0xedb88320u & (0u-(c&1))); }
    return ~c;
}
static inline uint8_t q_pattern_byte(unsigned i,const uint8_t *id,uint32_t *x) {
    *x^=id[i&15];*x^=*x<<13;*x^=*x>>17;*x^=*x<<5;
    if(i<8)return (uint8_t)"ASJQPG01"[i];
    if(i<16)return i==8?1:(i==13?16:0);
    if(i<32)return id[i-16];
    return (uint8_t)*x;
}
static inline void q_pattern(uint8_t *p,const uint8_t *id) {
    uint32_t x=0x6a09e667u;
    for(unsigned i=0;i<Q_PAGE;i++)p[i]=q_pattern_byte(i,id,&x);
}
static inline uint32_t q_pattern_crc(const uint8_t *id) {
    uint32_t x=0x6a09e667u,c=~0u;
    for(unsigned i=0;i<Q_PAGE;i++) {
        c^=q_pattern_byte(i,id,&x);
        for(unsigned k=0;k<8;k++)c=(c>>1)^(0xedb88320u & (0u-(c&1)));
    }
    return ~c;
}
static inline int q_address(uint64_t p) { return p>=Q_LOW && p<=Q_HIGH-Q_PAGE && !(p&(Q_PAGE-1)); }
static inline int q_descriptor_valid(const QDescriptor *d,const uint8_t *id) {
    return q_equal(d->magic,"ASJQSD01",8) && d->version==1 && d->size==sizeof(*d)
        && q_equal(d->case_id,id,16) && q_address(d->address) && d->page_size==Q_PAGE
        && d->cache_line>=16 && d->cache_line<=256 && !(d->cache_line&(d->cache_line-1))
        && d->reserved==0 && d->page_crc==q_pattern_crc(id)
        && d->crc==q_crc(d,offsetof(QDescriptor,crc)) && d->commit==(d->crc^~0u);
}
static inline void q_make_descriptor(QDescriptor *d,const uint8_t *id,uint64_t address,uint32_t line) {
    q_copy(d->magic,"ASJQSD01",8); d->version=1; d->size=sizeof(*d); q_copy(d->case_id,id,16);
    d->address=address;d->page_size=Q_PAGE;d->cache_line=line;d->page_crc=q_pattern_crc(id);d->reserved=0;
    d->crc=q_crc(d,offsetof(QDescriptor,crc));d->commit=d->crc^~0u;
}
/* Type must be conventional (7) before AllocateAddress, and owned loader data (2) afterwards. */
static inline uint32_t q_map_gate(const void *map,size_t bytes,size_t stride,uint32_t version,
                                 uint64_t address,uint32_t wanted,QMemory *found) {
    if(!q_address(address)) return Q_GATE_BOUNDS;
    if(!map || !bytes || bytes>131072 || stride<sizeof(QMemory) || stride>4096 || (stride&7)
       || bytes%stride || version!=1) return Q_GATE_LAYOUT;
    unsigned overlaps=0; QMemory chosen={0};
    for(size_t off=0;off<bytes;off+=stride) {
        QMemory d; q_copy(&d,(const uint8_t*)map+off,sizeof(d));
        if(!d.pages || (d.physical&(Q_PAGE-1)) || d.pages>(UINT64_MAX-d.physical)/Q_PAGE)
            return Q_GATE_LAYOUT;
        uint64_t end=d.physical+d.pages*Q_PAGE;
        if(d.physical<address+Q_PAGE && address<end) {
            overlaps++;
            if(d.physical>address || end<address+Q_PAGE) return Q_GATE_OVERLAP;
            chosen=d;
        }
    }
    if(!overlaps) return Q_GATE_MISSING;
    if(overlaps!=1) return Q_GATE_OVERLAP;
    *found=chosen;
    if(chosen.type!=wanted) return Q_GATE_TYPE;
    if(!(chosen.attributes&Q_WB) || (chosen.attributes&Q_FORBIDDEN_ATTR)) return Q_GATE_ATTRIBUTES;
    return Q_GATE_OK;
}
static inline uint64_t q_choose_seed(const void *map,size_t bytes,size_t stride,uint32_t version) {
    if(!map || !bytes || bytes>131072 || stride<sizeof(QMemory) || stride>4096 || (stride&7)
       || bytes%stride || version!=1) return 0;
    uint64_t best=0, span=0;
    for(size_t off=0;off<bytes;off+=stride) {
        QMemory d,check; q_copy(&d,(const uint8_t*)map+off,sizeof(d));
        if(!d.pages || (d.physical&(Q_PAGE-1)) || d.pages>(UINT64_MAX-d.physical)/Q_PAGE) return 0;
        if(d.type!=7 || !(d.attributes&Q_WB) || (d.attributes&Q_FORBIDDEN_ATTR)) continue;
        uint64_t lo=d.physical<Q_LOW?Q_LOW:d.physical, hi=d.physical+d.pages*Q_PAGE;
        if(hi>Q_HIGH) hi=Q_HIGH;
        if(hi<=lo || hi-lo<0x1000000 || hi-lo<=span) continue;
        uint64_t candidate=(lo+(hi-lo)/2)&~(uint64_t)(Q_PAGE-1);
        if(q_map_gate(map,bytes,stride,version,candidate,7,&check)!=Q_GATE_OK) return 0;
        best=candidate;span=hi-lo;
    }
    return best;
}
static inline void q_init_report(QReport *r,const QDescriptor *descriptor,const uint8_t *id) {
    for(size_t i=0;i<sizeof(*r);i++) ((uint8_t*)r)[i]=0;
    q_copy(r->magic,"ASJQRD01",8);r->version=1;r->size=sizeof(*r);q_copy(r->case_id,id,16);
    r->descriptor=*descriptor;r->first_bad=~0u;
    r->map_status=r->allocation_status=r->free_status=Q_ERROR(6);
}
static inline uint32_t q_capture(QOps *ops,const QDescriptor *descriptor,const uint8_t *id,QReport *r) {
    const void *map=0; size_t bytes=0,stride=0; uint32_t version=0; QMemory found={0};
    q_init_report(r,descriptor,id);
    if(!q_descriptor_valid(descriptor,id)) return r->outcome=Q_DESC_BAD;
    r->map_status=ops->map(ops->context,&map,&bytes,&stride,&version);
    if(r->map_status) return r->outcome=Q_MAP_STOP;
    r->gate=q_map_gate(map,bytes,stride,version,descriptor->address,7,&found);
    r->target_type=found.type;r->attributes=found.attributes;
    if(r->gate) return r->outcome=Q_MAP_STOP;
    uint64_t address=descriptor->address;
    r->allocation_status=ops->claim(ops->context,&address);r->allocated_address=address;
    if(r->allocation_status || address!=descriptor->address) return r->outcome=Q_ALLOC_STOP;
    r->flags|=Q_CLAIMED;
    r->map_status=ops->map(ops->context,&map,&bytes,&stride,&version);
    r->gate=r->map_status?Q_GATE_LAYOUT:q_map_gate(map,bytes,stride,version,address,2,&found);
    if(r->map_status || r->gate) r->outcome=Q_POSTMAP_STOP;
    else {
        /* The only read callback site; all ownership/map gates above must have passed. */
        for(unsigned i=0;i<Q_PAGE;i++) r->page[i]=ops->read_byte(ops->context,address+i);
        r->flags|=Q_READ;r->observed_crc=q_crc(r->page,Q_PAGE);
        uint32_t x=0x6a09e667u;
        for(unsigned i=0;i<Q_PAGE;i++) if(r->page[i]!=q_pattern_byte(i,id,&x)) {r->first_bad=i;break;}
        if(r->first_bad==~0u) {r->flags|=Q_EQUAL;r->outcome=Q_MATCH;}
        else r->outcome=Q_MISMATCH;
    }
    r->free_status=ops->release(ops->context,address);
    if(!r->free_status) r->flags|=Q_FREED; else r->outcome=Q_FREE_STOP;
    return r->outcome;
}
#endif
