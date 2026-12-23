#include "ReaderCore.h"
#include "KernelCase.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static const uint8_t id[16]=ASUS_STAGE_CASE_BYTES;
static const uint8_t boot[16]={1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16};
static const uint8_t gen[16]={16,15,14,13,12,11,10,9,8,7,6,5,4,3,2,1};
static _Alignas(4096) uint8_t page[4096],persisted[4096];
static JRWriter writer;
static unsigned flushes,nest;
static unsigned snapshotCount,collectSnapshots;
static uint8_t snapshots[24][4096];
static void flush(void *ctx,void *address,size_t n) {
    (void)ctx;size_t off=(uint8_t*)address-page;assert(off<4096 && n<=4096-off);
    memcpy(persisted+off,address,n);flushes++;
    if(collectSnapshots){assert(snapshotCount<24);memcpy(snapshots[snapshotCount++],persisted,4096);}
    if(nest && n==80){nest=0;assert(!jr_append(&writer,JR_RTC_ENTRY,3,31));}
}
static void init(void) {flushes=0;memset(persisted,0xee,4096);assert(jr_init(&writer,page,id,boot,gen,flush,0));}
typedef struct {QMemory m;unsigned maps,claims,reads,frees;uint64_t maperr,claimerr,freeerr;int postbad;} Mock;
static uint64_t map(void *v,const void **p,size_t *n,size_t *stride,uint32_t *version) {
    Mock *m=v;m->maps++;if(m->postbad && m->claims)m->m.type=11;
    *p=&m->m;*n=sizeof(m->m);*stride=sizeof(m->m);*version=1;return m->maperr;
}
static uint64_t claim(void *v,uint64_t *a) {Mock *m=v;assert(*a==0x2000000);m->claims++;m->m.type=2;return m->claimerr;}
static uint64_t release(void *v,uint64_t a) {Mock *m=v;assert(a==0x2000000);m->frees++;return m->freeerr;}
static uint8_t read_byte(void *v,uint64_t a) {
    Mock *m=v;assert(m->maps==2 && m->claims==1 && !m->postbad && a>=0x2000000 && a<0x2001000);
    m->reads++;return page[a-0x2000000];
}
static Mock base(void) {Mock m={0};m.m=(QMemory){7,0,0x1000000,0,0x4000,8};return m;}
static uint32_t capture(Mock *m,JRInput *in,JRReport *r) {QOps ops={m,map,claim,release,read_byte};return jr_capture(&ops,in,id,r);}
static void save(const char *path,const void *data,size_t n){FILE *f=fopen(path,"wb");assert(f && fwrite(data,1,n,f)==n && fclose(f)==0);}
int main(int argc,char **argv) {
    unsigned checks=0;uint8_t u[16];assert(jr_uuid("01020304-0506-0708-090a-0b0c0d0e0f10",36,u)&&!memcmp(u,boot,16));checks++;
    char text[37]="01020304-0506-0708-090a-0b0c0d0e0f10";
    for(unsigned i=0;i<36;i++){char old=text[i];text[i]='!';assert(!jr_uuid(text,36,u));text[i]=old;checks++;}
    collectSnapshots=1;init();assert(flushes==4 && jr_header_valid((JRHeader*)persisted,id));checks++;
    assert(jr_append(&writer,JR_ARMED,JR_UNKNOWN,0));assert(jr_append(&writer,JR_SLEEP_ENTRY,JR_UNKNOWN,0));
    assert(jr_append(&writer,JR_CALLBACK_ENTRY,3,0));assert(jr_append(&writer,JR_RTC_ENTRY,3,31));
    assert(jr_append(&writer,JR_RTC_RETURN,3,31));assert(jr_append(&writer,JR_LEGACY_ENTRY,3,0));
    assert(jr_append(&writer,JR_PM1A_ENTRY,3,0x2400));
    /* Native restore skips all of these nested returns and returns through saved outer stack. */
    assert(jr_append(&writer,JR_SLEEP_RETURN,3,0));checks++;
    JRInput in;jr_make_input(&in,&writer.header,0x2000000,64);assert(jr_input_valid(&in,id));JRReport r;Mock m=base();
    assert(capture(&m,&in,&r)==Q_MATCH && r.flags==15 && m.reads==4096 && m.frees==1);checks++;
    if(argc>=4){r.crc=q_crc(&r,offsetof(JRReport,crc));r.commit=r.crc^~0u;save(argv[1],&in,sizeof(in));save(argv[2],page,4096);save(argv[3],&r,sizeof(r));}
    if(argc==5)save(argv[4],snapshots,snapshotCount*4096);collectSnapshots=0;
    for(unsigned i=0;i<sizeof(in);i++)for(unsigned b=0;b<8;b++) {
        JRInput bad=in;((uint8_t*)&bad)[i]^=1u<<b;m=base();
        assert(capture(&m,&bad,&r)==Q_DESC_BAD && !m.maps && !m.claims && !m.reads);checks++;
    }
    for(unsigned type=0;type<16;type++)if(type!=7) {m=base();m.m.type=type;assert(capture(&m,&in,&r)==Q_MAP_STOP && !m.claims && !m.reads);checks++;}
    const uint64_t badattrs[]={0,8|0x2000,8|0x20000,8|0x8000000000000000ULL};
    for(unsigned i=0;i<4;i++){m=base();m.m.attributes=badattrs[i];assert(capture(&m,&in,&r)==Q_MAP_STOP && !m.claims && !m.reads);checks++;}
    m=base();m.maperr=Q_ERROR(5);assert(capture(&m,&in,&r)==Q_MAP_STOP && !m.claims && !m.reads);checks++;
    m=base();m.claimerr=Q_ERROR(14);assert(capture(&m,&in,&r)==Q_ALLOC_STOP && !m.reads && !m.frees);checks++;
    m=base();m.postbad=1;assert(capture(&m,&in,&r)==Q_POSTMAP_STOP && !m.reads && m.frees==1);checks++;
    m=base();m.freeerr=Q_ERROR(7);assert(capture(&m,&in,&r)==Q_FREE_STOP && m.reads==4096);checks++;
    page[0]^=1;m=base();assert(capture(&m,&in,&r)==Q_MISMATCH && m.reads==4096 && m.frees==1);checks++;page[0]^=1;
    init();nest=1;assert(!jr_append(&writer,JR_ARMED,JR_UNKNOWN,0) && writer.fault && writer.dropped==1);checks++;
    JRRecord *fault=(JRRecord*)(page+80+2*80);assert(fault->event==JR_FAULT && fault->aux==1);checks++;
    init();for(unsigned i=2;i<=49;i++)assert(jr_append(&writer,JR_ARMED,JR_UNKNOWN,0));
    assert(!jr_append(&writer,JR_ARMED,JR_UNKNOWN,0) && writer.next==51 && writer.fault);checks++;
    fault=(JRRecord*)(page+80+49*80);assert(fault->event==JR_FAULT && fault->aux==2);checks++;
    printf("{\"checks\":%u,\"passed\":true,\"hardware_tested\":false}\n",checks);
}
