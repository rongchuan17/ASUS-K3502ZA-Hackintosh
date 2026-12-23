/* Exercise the actual reader entry point and file ABI with no physical-memory success path. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <stdint.h>
static uint8_t *host_pointer(uint64_t);
#define Q_MEMORY_POINTER(a) host_pointer(a)
#define memcpy firmware_memcpy
#define memset firmware_memset
#include "Reader.c"
#undef memcpy
#undef memset
static File fake_root,fake_seed,fake_output;
static _Alignas(4096) uint8_t host_page[4096];
static void host_flush(void *c,void *p,size_t n){(void)c;(void)p;(void)n;}
static uint8_t *host_pointer(uint64_t a){assert(a>=0x2000000 && a<0x2001000);return host_page+(a-0x2000000);}
static Fs fake_fs;
static Image fake_image;
static JRInput input_descriptor;
static JRReport saved;
static uint64_t seed_length;
static int existing_output,write_calls,claim_calls,map_calls,root_closes,flush_fails;
static uint64_t map_failure,allocation_failure;
static uint32_t memory_type;
static Status ABI file_close(File *file) {if(file==&fake_root)root_closes++;return 0;}
static Status ABI file_read(File *file,uint64_t *n,void *out) {
    assert(file==&fake_seed && *n==145);assert(seed_length<=145);
    unsigned char buffer[145]={0};memcpy(buffer,&input_descriptor,144);memcpy(out,buffer,seed_length);*n=seed_length;return 0;
}
static Status ABI file_write(File *file,uint64_t *n,void *data) {
    assert(file==&fake_output && *n==sizeof(saved));memcpy(&saved,data,sizeof(saved));write_calls++;return 0;
}
static Status ABI file_flush(File *file) {(void)file;return flush_fails?Q_ERROR(7):0;}
static Status ABI file_open(File *root,File **file,Char *name,uint64_t mode,uint64_t attr) {
    (void)attr;assert(root==&fake_root);
    if(q_equal(name,Q_SEED_NAME,sizeof(Q_SEED_NAME))) {*file=&fake_seed;return 0;}
    assert(q_equal(name,Q_READ_NAME,sizeof(Q_READ_NAME)));
    if(mode==1) {if(!existing_output)return Q_ERROR(14);*file=&fake_output;return 0;}
    assert(mode==0x8000000000000003ULL);*file=&fake_output;return 0;
}
static Status ABI volume(void *fs,File **root) {(void)fs;*root=&fake_root;return 0;}
static Status ABI handle_protocol(void *handle,Guid *guid,void **out) {
    (void)handle;if(q_equal(guid,&image_guid,sizeof(Guid)))*out=&fake_image;
    else {assert(q_equal(guid,&fs_guid,sizeof(Guid)));*out=&fake_fs;}return 0;
}
static Status ABI memory_map(uint64_t *n,void *out,uint64_t *key,uint64_t *stride,uint32_t *version) {
    QMemory m={memory_type,0,0x1000000,0,0x4000,Q_WB};
    assert(*n>=sizeof(m));memcpy(out,&m,sizeof(m));*n=sizeof(m);*key=0;*stride=sizeof(m);*version=1;map_calls++;return map_failure;
}
static Status ABI allocate(uint32_t kind,uint32_t type,uint64_t pages,uint64_t *address) {
    assert(kind==2 && type==2 && pages==1 && *address==0x2000000);claim_calls++;if(!allocation_failure)memory_type=2;return allocation_failure;
}
static unsigned freed;
static Status ABI release_page(uint64_t a,uint64_t n){assert(a==0x2000000 && n==1);freed++;return 0;}
static void reset(void) {
    fake_root=(File){0};fake_seed=(File){0};fake_output=(File){0};fake_fs=(Fs){0};fake_image=(Image){0};
    fake_root.open=file_open;fake_root.close=file_close;fake_seed.read=file_read;fake_seed.close=file_close;
    fake_output.close=file_close;fake_output.write=file_write;fake_output.flush=file_flush;fake_fs.volume=volume;
    uint8_t b[16]={1},g[16]={2};JRWriter w;assert(jr_init(&w,host_page,case_id,b,g,host_flush,0));jr_make_input(&input_descriptor,&w.header,0x2000000,64);
    seed_length=144;existing_output=write_calls=claim_calls=map_calls=root_closes=flush_fails=0;
    map_failure=0;allocation_failure=Q_ERROR(14);memory_type=11;freed=0;
}
int main(void) {
    Boot boot={0};boot.handle_protocol=handle_protocol;boot.get_memory_map=memory_map;boot.allocate_pages=allocate;boot.free_pages=release_page;
    System s={0};s.boot=&boot;unsigned checks=0;
    reset();existing_output=1;assert(EfiMain(0,&s)!=0 && !map_calls && !claim_calls && !write_calls);checks++;
    for(unsigned n=143;n<=145;n+=2) {
        reset();seed_length=n;assert(EfiMain(0,&s)!=0 && !map_calls && !claim_calls && !write_calls);checks++;
    }
    reset();input_descriptor.descriptor.case_id[0]^=1;
    assert(EfiMain(0,&s)!=0 && !map_calls && saved.outcome==Q_DESC_BAD && !(saved.flags&Q_READ));checks++;
    Config config={session_guid,(void*)1};s.config_count=1;s.config=&config;reset();
    assert(EfiMain(0,&s)!=0 && !map_calls && !claim_calls && saved.outcome==Q_SAME_BOOT);checks++;
    s.config_count=0;s.config=0;reset();
    assert(EfiMain(0,&s)!=0 && map_calls==1 && !claim_calls && saved.outcome==Q_MAP_STOP && !(saved.flags&Q_READ));checks++;
    reset();memory_type=7;assert(EfiMain(0,&s)!=0 && claim_calls==1 && saved.outcome==Q_ALLOC_STOP && !(saved.flags&Q_READ));checks++;
    reset();flush_fails=1;assert(EfiMain(0,&s)!=0 && write_calls==1 && root_closes==1);checks++;
    reset();memory_type=7;allocation_failure=0;assert(EfiMain(0,&s)==0 && saved.flags==15 && freed==1 && claim_calls==1 && map_calls==2);checks++;
    printf("{\"reader_entry_checks\":%u,\"passed\":true,\"hardware_tested\":false}\n",checks);return 0;
}
