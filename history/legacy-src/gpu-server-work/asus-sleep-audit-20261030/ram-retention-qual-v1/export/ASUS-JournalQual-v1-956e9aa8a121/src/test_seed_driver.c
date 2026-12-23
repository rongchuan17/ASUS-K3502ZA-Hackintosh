/* Actual driver entry/unload lifecycle, with owned physical page replaced by a host array. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <stdint.h>
static uint8_t *owned_host_pointer(uint64_t address);
#define Q_MEMORY_POINTER(address) owned_host_pointer(address)
#define Q_SEED
#define memcpy firmware_memcpy
#define memset firmware_memset
#include "qual_app.c"
#undef memcpy
#undef memset
static File fake_root,fake_file;static Fs fake_fs;static Image image;
static uint8_t owned_page[Q_PAGE];static QDescriptor saved;
static int allocated,published,writes,files_exist,maps_called,postmap_bad,write_bad,install_bad,remove_bad,free_bad;
static uint64_t allocation_error;
static uint8_t *owned_host_pointer(uint64_t address) {
    assert(allocated && maps_called==2 && !postmap_bad);
    assert(address>=0x3000000 && address<0x3000000+Q_PAGE);return owned_page+(address-0x3000000);
}
static Status ABI close_file(File *f) {(void)f;return 0;}
static Status ABI open_file(File *root,File **out,Char *name,uint64_t mode,uint64_t attr) {
    (void)attr;assert(root==&fake_root && q_equal(name,Q_SEED_NAME,sizeof(Q_SEED_NAME)));
    if(mode==1 && !files_exist)return Q_ERROR(14);
    if(mode!=1) {assert(mode==0x8000000000000003ULL);files_exist=1;}
    *out=&fake_file;return 0;
}
static Status ABI write_file(File *f,uint64_t *n,void *in) {
    assert(f==&fake_file && *n==64 && published && allocated);writes++;
    memcpy(&saved,in,64);return write_bad?Q_ERROR(7):0;
}
static Status ABI read_file(File *f,uint64_t *n,void *out) {assert(f==&fake_file && *n==65);memcpy(out,&saved,64);*n=64;return 0;}
static Status ABI flush_file(File *f) {(void)f;return 0;}
static Status ABI volume(void *fs,File **root) {(void)fs;*root=&fake_root;return 0;}
static Status ABI hp(void *h,Guid *g,void **out) {
    (void)h;if(q_equal(g,&image_guid,sizeof(Guid)))*out=&image;else {assert(q_equal(g,&fs_guid,sizeof(Guid)));*out=&fake_fs;}return 0;
}
static Status ABI map(uint64_t *n,void *out,uint64_t *key,uint64_t *stride,uint32_t *version) {
    QMemory m={allocated?(postmap_bad?11u:10u):7u,0,0x1000000,0,0x4000,Q_WB};maps_called++;
    assert(*n>=sizeof(m));memcpy(out,&m,sizeof(m));*n=sizeof(m);*key=0;*stride=sizeof(m);*version=1;return 0;
}
static Status ABI alloc(uint32_t kind,uint32_t type,uint64_t pages,uint64_t *address) {
    assert(kind==2 && type==10 && pages==1 && *address==0x3000000 && !allocated);
    if(!allocation_error)allocated=1;return allocation_error;
}
static Status ABI free_page(uint64_t address,uint64_t pages) {
    assert(address==0x3000000 && pages==1 && allocated);
    if(free_bad)return Q_ERROR(7);allocated=0;return 0;
}
static Status ABI install(Guid *g,void *table) {
    assert(q_equal(g,&session_guid,sizeof(Guid)));
    if(table) {assert((uintptr_t)table==0x3000000 && allocated);if(install_bad)return Q_ERROR(7);published=1;}
    else {assert(published);if(remove_bad)return Q_ERROR(7);published=0;}return 0;
}
static void reset(void) {
    fake_root=(File){0};fake_file=(File){0};fake_fs=(Fs){0};image=(Image){0};
    fake_root.open=open_file;fake_root.close=close_file;fake_file.close=close_file;
    fake_file.read=read_file;fake_file.write=write_file;fake_file.flush=flush_file;fake_fs.volume=volume;
    image.code_type=3;image.data_type=4;
    allocated=published=writes=files_exist=maps_called=postmap_bad=write_bad=install_bad=remove_bad=free_bad=0;
    allocation_error=0;seed_system=0;seed_address=0;seed_table_published=0;
}
int main(void) {
    Boot b={0};b.handle_protocol=hp;b.get_memory_map=map;b.allocate_pages=alloc;b.free_pages=free_page;b.install_configuration_table=install;
    System s={0};s.boot=&b;unsigned checks=0;
    reset();assert(EfiMain(0,&s)==0 && allocated && published && writes==1 && image.unload);checks++;
    assert(q_descriptor_valid(&saved,case_id) && q_crc(owned_page,Q_PAGE)==saved.page_crc);checks++;
    assert(image.unload(0)==0 && !allocated && !published && !seed_address);checks++;
    reset();image.code_type=1;assert(EfiMain(0,&s)!=0 && !allocated && !maps_called);checks++;
    reset();files_exist=1;assert(EfiMain(0,&s)!=0 && !allocated && !maps_called);checks++;
    reset();allocation_error=Q_ERROR(14);assert(EfiMain(0,&s)!=0 && !allocated && !published && !writes);checks++;
    reset();postmap_bad=1;assert(EfiMain(0,&s)!=0 && !allocated && !published && !writes);checks++;
    reset();install_bad=1;assert(EfiMain(0,&s)!=0 && !allocated && !published && !writes);checks++;
    reset();write_bad=1;assert(EfiMain(0,&s)==0 && allocated && published && image.unload);checks++;
    assert(image.unload(0)==0 && !allocated && !published);checks++;
    reset();assert(EfiMain(0,&s)==0);remove_bad=1;assert(image.unload(0)!=0 && allocated && published);checks++;
    remove_bad=0;free_bad=1;assert(image.unload(0)!=0 && allocated && !published);checks++;
    free_bad=0;assert(image.unload(0)==0 && !allocated);checks++;
    printf("{\"seed_lifecycle_checks\":%u,\"passed\":true,\"hardware_tested\":false}\n",checks);return 0;
}
