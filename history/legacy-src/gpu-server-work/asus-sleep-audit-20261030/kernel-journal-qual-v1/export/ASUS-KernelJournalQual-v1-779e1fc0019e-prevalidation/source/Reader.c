#ifdef Q_SEED
#error This project ships a reader only; no UEFI seed may be built.
#endif
/* Manual seed boot-service driver and read application. No power or RTC interfaces. */
#include "qual_core.h"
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
#ifndef Q_SEED
static QReport report;
#endif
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
static Status read_descriptor(File *root,QDescriptor *d) {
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
#ifndef Q_SEED
static uint64_t claim(void *context,uint64_t *address) {
    return ((System*)context)->boot->allocate_pages(2,2,1,address); /* AllocateAddress, EfiLoaderData */
}
static uint64_t release(void *context,uint64_t address) {
    return ((System*)context)->boot->free_pages(address,1);
}
static uint8_t read_owned(void *context,uint64_t address) {
    (void)context;return *(const volatile uint8_t*)Q_MEMORY_POINTER(address);
}
#else
static System *seed_system;
static uint64_t seed_address;
static int seed_table_published;
static Status ABI unload_seed(void *handle) {
    (void)handle;
    if(!seed_address)return 0;
    Status status=0;
    if(seed_table_published) {
        status=seed_system->boot->install_configuration_table(&session_guid,0);
        if(status)return status;
        seed_table_published=0;
    }
    status=seed_system->boot->free_pages(seed_address,1);
    if(!status)seed_address=0;
    return status;
}
static uint32_t cache_line(void) {
    uint32_t a=1,b,c,d;__asm__ volatile("cpuid":"+a"(a),"=b"(b),"=c"(c),"=d"(d));
    uint32_t line=((b>>8)&255)*8;
    return (d&(1u<<19)) && line>=16 && line<=256 && !(line&(line-1))?line:0;
}
static void flush_owned(uint64_t address,uint32_t line) {
    __asm__ volatile("mfence":::"memory");
    for(unsigned i=0;i<Q_PAGE;i+=line)__asm__ volatile("clflush (%0)"::"r"(Q_MEMORY_POINTER(address+i)):"memory");
    __asm__ volatile("mfence":::"memory");
}
#endif
Status ABI EfiMain(void *handle,System *s) {
    if(!s || !s->boot)return Q_ERROR(2);
    File *root=0;Status status=open_root(handle,s,&root);
    if(status || !root)return status?status:Q_ERROR(3);
    QDescriptor descriptor={0};
#ifdef Q_SEED
    status=absent(root,(Char*)Q_SEED_NAME);
    if(status || same_boot(s)) {root->close(root);say(s,(Char*)u"STOP: existing seed/session preserved.\r\n");return status?status:Q_ERROR(15);}
    uint32_t line=cache_line();if(!line) {root->close(root);return Q_ERROR(3);}
    Image *owner=0;status=s->boot->handle_protocol(handle,image_lookup,(void**)&owner);
    if(status || !owner || owner->code_type!=3 || owner->data_type!=4) {
        root->close(root);say(s,(Char*)u"STOP: seed must be loaded as a boot-service DRIVER, not an application.\r\n");
        return status?status:Q_ERROR(3);
    }
    const void *map=0;size_t bytes=0,stride=0;uint32_t version=0;QMemory found;
    status=get_map(s,&map,&bytes,&stride,&version);
    uint64_t address=status?0:q_choose_seed(map,bytes,stride,version);
    if(!address) {root->close(root);say(s,(Char*)u"STOP: no eligible free RAM span.\r\n");return status?status:Q_ERROR(14);}
    uint64_t requested=address;status=s->boot->allocate_pages(2,10,1,&address); /* exact address, ACPI NVS */
    if(status || address!=requested) {root->close(root);return status?status:Q_ERROR(7);}
    status=get_map(s,&map,&bytes,&stride,&version);
    if(status || q_map_gate(map,bytes,stride,version,address,10,&found)) {
        s->boot->free_pages(address,1);root->close(root);return status?status:Q_ERROR(3);
    }
    q_pattern(Q_MEMORY_POINTER(address),case_id);flush_owned(address,line);
    q_make_descriptor(&descriptor,case_id,address,line);
    status=s->boot->install_configuration_table(&session_guid,(void*)(uintptr_t)address);
    if(status) {s->boot->free_pages(address,1);root->close(root);return status;}
    seed_system=s;seed_address=address;seed_table_published=1;owner->unload=unload_seed;
    /* After session publication, keep NVS reserved even if output fails. No dangling table. */
    status=write_new(root,(Char*)Q_SEED_NAME,&descriptor,sizeof(descriptor));
    if(!status) {
        QDescriptor verify;status=read_descriptor(root,&verify);
        if(!status && !q_equal(&verify,&descriptor,sizeof(verify)))status=Q_ERROR(7);
    }
    root->close(root);
    say(s,status?(Char*)u"STOP: seed output incomplete. Driver retained to own resources. Do not continue qualification.\r\n":
        (Char*)u"SEED READY. Resident driver owns one 4KiB NVS page and one session table.\r\nReturn to normal macOS; later use an agreed manual normal restart. No sleep test.\r\n");
    /* A driver with published resources must remain resident even on output failure. */
    return 0;
#else
    status=absent(root,(Char*)Q_READ_NAME);
    if(status) {root->close(root);say(s,(Char*)u"STOP: reader output already exists or is inaccessible.\r\n");return status;}
    status=read_descriptor(root,&descriptor);
    if(status) {root->close(root);say(s,(Char*)u"STOP: missing/incomplete descriptor; no physical read.\r\n");return status;}
    if(same_boot(s)) {q_init_report(&report,&descriptor,case_id);report.outcome=Q_SAME_BOOT;}
    else {QOps ops={s,get_map,claim,release,read_owned};q_capture(&ops,&descriptor,case_id,&report);}
    report.crc=q_crc(&report,offsetof(QReport,crc));report.commit=report.crc^~0u;
    status=write_new(root,(Char*)Q_READ_NAME,&report,sizeof(report));root->close(root);
    if(status) {say(s,(Char*)u"STOP: reader output incomplete; preserve it.\r\n");return status;}
    say(s,report.outcome==Q_MATCH?(Char*)u"Saved: known pattern matched after guarded reclaim. Limited qualification only.\r\nNot proof of failure-reset retention or sleep/wake success.\r\n":
        (Char*)u"Saved STOP result. No qualification pass. Do not repeat or start sleep testing.\r\n");
    return report.outcome==Q_MATCH?0:Q_ERROR(3);
#endif
}
