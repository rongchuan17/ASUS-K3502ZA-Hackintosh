/* Standalone, manually launched EFI application. No direct port backend. */
#include <stdint.h>
#include <stddef.h>
#define ABI __attribute__((ms_abi))
typedef uint64_t Status;
typedef uint16_t Char;
typedef struct {uint32_t a;uint16_t b,c;uint8_t d[8];} Guid;
#define ERR(x) (0x8000000000000000ULL | (x))
typedef struct Rtc Rtc;
struct Rtc {uint64_t (ABI *size)(Rtc*);Status (ABI *read)(Rtc*,uint8_t*,uint64_t,uint64_t);void *write_unused,*reset_unused;};
typedef struct {uint64_t revision;uint32_t flags,reserved;uint64_t capacity,status[2],interface_address,size_address,read_address;uint8_t raw[2][8];} Sample;
enum {F_COMPLETE=1,F_STABLE=2,F_ALL_ZERO=4,F_ALL_FF=8};
static Status sample(Rtc *p,Sample *s) {
    if(!p || !p->size || !p->read) return ERR(3);
    s->revision=1;s->flags=0;s->reserved=0;
    for(unsigned j=0;j<2;j++) {
        s->status[j]=ERR(6);
        for(unsigned i=0;i<8;i++) s->raw[j][i]=j?0x5a:0xa5;
    }
    s->interface_address=(uint64_t)(uintptr_t)p;
    s->size_address=(uint64_t)(uintptr_t)p->size;
    s->read_address=(uint64_t)(uintptr_t)p->read;
    s->capacity=p->size(p);
    if(s->capacity!=256) return ERR(3); /* capacity alone is not bank proof */
    for(unsigned j=0;j<2;j++) {
        s->status[j]=p->read(p,s->raw[j],8,0xb0);
        if(s->status[j]!=0) return s->status[j]; /* no busy retries */
    }
    s->flags=F_COMPLETE;
    unsigned equal=1,zero=1,ff=1;
    for(unsigned i=0;i<8;i++) {
        equal &= s->raw[0][i]==s->raw[1][i];
        zero &= s->raw[0][i]==0; ff &= s->raw[0][i]==255;
    }
    if(equal) s->flags|=F_STABLE;
    if(zero) s->flags|=F_ALL_ZERO;
    if(ff) s->flags|=F_ALL_FF;
    return equal?0:ERR(33);
}
#ifndef HOST_TEST
typedef struct File File;
struct File {uint64_t revision;Status(ABI *open)(File*,File**,Char*,uint64_t,uint64_t);Status(ABI *close)(File*);void *delete_unused,*read_unused;Status(ABI *write)(File*,uint64_t*,void*);void *rest[4];Status(ABI *flush)(File*);};
typedef struct {uint64_t revision;Status(ABI *volume)(void*,File**);} Fs;
typedef struct {uint32_t revision,pad;void *parent,*system,*device;} Image;
typedef struct {void *reset_unused;Status(ABI *output)(void*,Char*);} Console;
typedef struct {uint8_t hdr[24];void *slots[44];} Boot;
typedef struct {uint8_t hdr[24];void *vendor;uint32_t rev,pad;void *cinhandle,*cin,*couthandle;Console *cout;void *errhandle,*cerr,*runtime;Boot *boot;} System;
_Static_assert(offsetof(System,boot)==96,"system ABI");
_Static_assert(offsetof(File,write)==40,"file ABI");
_Static_assert(offsetof(File,flush)==80,"file ABI");
_Static_assert(offsetof(Image,device)==24,"image ABI");
static Guid rtc_guid={0xe121ec07,0x9c42,0x45ee,{0xb0,0xb6,0xff,0xf8,0xef,0x03,0xc5,0x21}};
static Guid *volatile rtc_lookup=&rtc_guid; /* Explicit PE base relocation. */
static Guid image_guid={0x5b1b31a1,0x9562,0x11d2,{0x8e,0x3f,0,0xa0,0xc9,0x69,0x72,0x3b}};
static Guid fs_guid={0x964e5b22,0x6459,0x11d2,{0x8e,0x39,0,0xa0,0xc9,0x69,0x72,0x3b}};
static void say(System *s,Char *text){if(s && s->cout && s->cout->output)s->cout->output(s->cout,text);}
Status ABI EfiMain(void *handle,System *s) {
    typedef Status(ABI *Locate)(Guid*,void*,void**);
    typedef Status(ABI *Handle)(void*,Guid*,void**);
    if(!s || !s->boot) return ERR(2);
    Locate locate=(Locate)s->boot->slots[37]; /* 24+37*8 = 320 */
    Handle hp=(Handle)s->boot->slots[16]; /* 24+16*8 = 152 */
    Rtc *rtc=0;Status status=locate(rtc_lookup,0,(void**)&rtc);
    if(status || !rtc){say(s,(Char*)u"STOP: existing AppleRtcRam not available.\r\n");return status?status:ERR(3);}
    Sample data={0};Status captured=sample(rtc,&data);
    /* Sample before filesystem operations. No GetTime or NVRAM operations. */
    Image *image=0;Fs *fs=0;File *root=0,*file=0;
    if((status=hp(handle,&image_guid,(void**)&image)) || !image)return status?status:ERR(3);
    if((status=hp(image->device,&fs_guid,(void**)&fs)) || !fs)return status?status:ERR(3);
    if((status=fs->volume(fs,&root)) || !root)return status?status:ERR(3);
    Char *name=(Char*)u"\\ASUS-RTC-PROTOCOL-READ-v1.bin";
    status=root->open(root,&file,name,1,0);
    if(status==0){if(file)file->close(file);root->close(root);say(s,(Char*)u"STOP: output exists; preserved.\r\n");return ERR(15);}
    if(status!=ERR(14)){root->close(root);return status;}
    status=root->open(root,&file,name,0x8000000000000003ULL,0);
    if(status || !file){root->close(root);return status?status:ERR(3);}
    struct {uint8_t magic[16];uint64_t sample_status;Sample sample;} record={
        {'A','S','U','S','R','T','C','P','R','O','T','O','v','1',0,0},captured,data};
    uint64_t len=sizeof(record);status=file->write(file,&len,&record);
    if(!status && len!=sizeof(record))status=ERR(7);
    if(!status)status=file->flush(file);
    Status closed=file->close(file);root->close(root);if(!status)status=closed;
    if(status){say(s,(Char*)u"STOP: output incomplete; preserve for inspection.\r\n");return status;}
    say(s,(Char*)u"Saved ASUS-RTC-PROTOCOL-READ-v1.bin at this image volume root.\r\nNot proof of sleep success or raw CMOS validity.\r\n");
    return captured;
}
#endif
