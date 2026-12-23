#ifdef Q_SEED
#error This project ships a reader only; no UEFI seed may be built.
#endif
/* Manual seed boot-service driver and read application. No power or RTC interfaces. */
#include "ReaderCore.h"
#include "KernelCase.h"
#define ABI __attribute__((ms_abi))
#ifndef Q_MEMORY_POINTER
#define Q_MEMORY_POINTER(address) ((uint8_t*)(uintptr_t)(address))
#endif
typedef uint64_t Status;
typedef uint16_t Char;
typedef struct { uint32_t a; uint16_t b,c; uint8_t d[8]; } Guid;
typedef struct File File;
struct File {
    uint64_t revision;
    Status(ABI *open)(File*,File**,Char*,uint64_t,uint64_t);
    Status(ABI *close)(File*);void *delete_unused;
    Status(ABI *read)(File*,uint64_t*,void*);
    Status(ABI *write)(File*,uint64_t*,void*);
    void *get_position,*set_position,*get_info,*set_info;
    Status(ABI *flush)(File*);
};
typedef struct { uint64_t revision; Status(ABI *volume)(void*,File**); } Fs;
typedef struct {
    uint32_t revision,pad; void *parent,*system,*device,*path,*reserved;
    uint32_t options_size,pad2;void *options,*base;uint64_t size;
    uint32_t code_type,data_type;Status(ABI *unload)(void*);
} Image;
typedef struct { void *reset_unused; Status(ABI *output)(void*,Char*); } Console;
typedef struct {
    uint8_t header[24]; void *raise_tpl,*restore_tpl;
    Status(ABI *allocate_pages)(uint32_t,uint32_t,uint64_t,uint64_t*);
    Status(ABI *free_pages)(uint64_t,uint64_t);
    Status(ABI *get_memory_map)(uint64_t*,void*,uint64_t*,uint64_t*,uint32_t*);
    void *slots_5_to_15[11];
    Status(ABI *handle_protocol)(void*,Guid*,void**);
    void *slots_17_to_20[4];
    Status(ABI *install_configuration_table)(Guid*,void*);
} Boot;
typedef struct { Guid guid; void *table; } Config;
typedef struct {
    uint8_t header[24];void *vendor;uint32_t revision,pad;
    void *input_handle,*input,*output_handle;Console *output;
    void *error_handle,*error,*runtime_unused;Boot *boot;
    uint64_t config_count;Config *config;
} System;
_Static_assert(offsetof(Boot,allocate_pages)==40,"AllocatePages ABI");
_Static_assert(offsetof(Boot,get_memory_map)==56,"GetMemoryMap ABI");
_Static_assert(offsetof(Boot,handle_protocol)==152,"HandleProtocol ABI");
_Static_assert(offsetof(Boot,install_configuration_table)==192,"InstallConfigurationTable ABI");
_Static_assert(offsetof(System,boot)==96 && offsetof(System,config)==112,"system ABI");
_Static_assert(offsetof(File,read)==32 && offsetof(File,write)==40 && offsetof(File,flush)==80,"file ABI");
_Static_assert(offsetof(Image,unload)==88,"loaded image ABI");
#include "case.h"
static Guid image_guid={0x5b1b31a1,0x9562,0x11d2,{0x8e,0x3f,0,0xa0,0xc9,0x69,0x72,0x3b}};
static Guid *volatile image_lookup=&image_guid; /* Ensure a PE base relocation. */
static Guid fs_guid={0x964e5b22,0x6459,0x11d2,{0x8e,0x39,0,0xa0,0xc9,0x69,0x72,0x3b}};
static uint64_t map_buffer[16384];
static JRReport report;
/* Freestanding compiler-generated aggregate copies/zeroing. */
void *memcpy(void *out,const void *in,size_t n) {
    volatile uint8_t *d=out;const volatile uint8_t *s=in;for(size_t i=0;i<n;i++)d[i]=s[i];return out;
}
void *memset(void *out,int value,size_t n) {
    volatile uint8_t *d=out;for(size_t i=0;i<n;i++)d[i]=(uint8_t)value;return out;
}
static void say(System *s,Char *text) { if(s->output && s->output->output)s->output->output(s->output,text); }
static int same_boot(System *s) {
    if(s->config_count>4096 || (s->config_count && !s->config))return 1;
    for(uint64_t i=0;i<s->config_count;i++) if(q_equal(&s->config[i].guid,&session_guid,sizeof(Guid)))return 1;
    return 0;
}
static Status open_root(void *handle,System *s,File **root) {
    Image *image=0;Fs *fs=0;Status status;
    status=s->boot->handle_protocol(handle,image_lookup,(void**)&image);
    if(status || !image)return status?status:Q_ERROR(3);
    status=s->boot->handle_protocol(image->device,&fs_guid,(void**)&fs);
    if(status || !fs)return status?status:Q_ERROR(3);
    return fs->volume(fs,root);
}
static Status absent(File *root,Char *name) {
    File *file=0;Status status=root->open(root,&file,name,1,0);
    if(status==0) {if(file)file->close(file);return Q_ERROR(15);}
    return status==Q_ERROR(14)?0:status;
}
static Status read_descriptor(File *root,JRInput *d) {
    File *file=0;Status status=root->open(root,&file,(Char*)Q_SEED_NAME,1,0);
    if(status || !file)return status?status:Q_ERROR(3);
    uint8_t data[sizeof(*d)+1];uint64_t n=sizeof(data);
    status=file->read(file,&n,data);Status closed=file->close(file);
    if(status || closed)return status?status:closed;
    if(n!=sizeof(*d))return Q_ERROR(4);
    q_copy(d,data,sizeof(*d));return 0;
}
static Status write_new(File *root,Char *name,void *data,uint64_t bytes) {
    Status status=absent(root,name);if(status)return status;
    File *file=0;status=root->open(root,&file,name,0x8000000000000003ULL,0);
    if(status || !file)return status?status:Q_ERROR(3);
    uint64_t n=bytes;status=file->write(file,&n,data);
    if(!status && n!=bytes)status=Q_ERROR(7);
    if(!status)status=file->flush(file);
    Status closed=file->close(file);return status?status:closed;
}
static uint64_t get_map(void *context,const void **out,size_t *bytes,size_t *stride,uint32_t *version) {
    System *s=context;uint64_t n=sizeof(map_buffer),key=0,ds=0;
    Status status=s->boot->get_memory_map(&n,map_buffer,&key,&ds,version);
    *out=map_buffer;*bytes=(size_t)n;*stride=(size_t)ds;return status;
}
static uint64_t claim(void *context,uint64_t *address) {
    return ((System*)context)->boot->allocate_pages(2,2,1,address); /* AllocateAddress, EfiLoaderData */
}
static uint64_t release(void *context,uint64_t address) {
    return ((System*)context)->boot->free_pages(address,1);
}
static uint8_t read_owned(void *context,uint64_t address) {
    (void)context;return *(const volatile uint8_t*)Q_MEMORY_POINTER(address);
}

Status ABI EfiMain(void *handle,System *s) {
    if(!s || !s->boot)return Q_ERROR(2);
    File *root=0;Status status=open_root(handle,s,&root);if(status || !root)return status?status:Q_ERROR(3);
    status=absent(root,(Char*)Q_READ_NAME);
    if(status){root->close(root);say(s,(Char*)u"STOP: output already exists or inaccessible. Preserve; do not repeat.\r\n");return status;}
    JRInput input={0};status=read_descriptor(root,&input);
    if(status){root->close(root);say(s,(Char*)u"STOP: input must be exactly 144 bytes. No physical read.\r\n");return status;}
    if(same_boot(s)){jr_init_report(&report,&input,case_id);report.outcome=Q_SAME_BOOT;}
    else{QOps ops={s,get_map,claim,release,read_owned};jr_capture(&ops,&input,case_id,&report);}
    report.crc=q_crc(&report,offsetof(JRReport,crc));report.commit=report.crc^~0u;
    status=write_new(root,(Char*)Q_READ_NAME,&report,sizeof(report));root->close(root);
    if(status){say(s,(Char*)u"STOP: output incomplete; preserve it.\r\n");return status;}
    say(s,report.outcome==Q_MATCH?(Char*)u"Saved: journal page captured after guarded reclaim; immutable identity matched.\r\nDecode the valid event prefix separately. This is not sleep/wake success.\r\n":
        (Char*)u"Saved STOP report. Preserve all files. Do not repeat.\r\n");
    return report.outcome==Q_MATCH?0:Q_ERROR(3);
}
