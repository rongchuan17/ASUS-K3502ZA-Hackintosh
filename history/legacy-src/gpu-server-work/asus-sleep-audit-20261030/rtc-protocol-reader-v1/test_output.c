#include "reader.c"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static File root,file;
static Fs fs;
static Image img;
static Rtc rtc;
static unsigned exists,opens,writes,flushes,shortwrite,failedflush,failedopen,reads;
static uint8_t saved[104];
static uint64_t ABI cap(Rtc*p){(void)p;return 256;}
static Status ABI rd(Rtc*p,uint8_t*b,uint64_t n,uint64_t a){(void)p;assert(n==8 && a==0xb0);reads++;for(unsigned i=0;i<8;i++)b[i]=(uint8_t)i;return 0;}
static Status ABI close_f(File*p){assert(p==&file || p==&root);return 0;}
static Status ABI open_f(File*p,File**out,Char*name,uint64_t mode,uint64_t attrs){
    assert(p==&root && name[0]=='\\' && attrs==0);opens++;
    if(mode==1){if(exists){*out=&file;return 0;}return failedopen?ERR(7):ERR(14);}
    assert(mode==0x8000000000000003ULL);*out=&file;return 0;
}
static Status ABI write_f(File*p,uint64_t*n,void*b){assert(p==&file && *n==104);writes++;memcpy(saved,b,104);if(shortwrite)*n=80;return 0;}
static Status ABI flush_f(File*p){assert(p==&file);flushes++;return failedflush?ERR(7):0;}
static Status ABI volume(void*p,File**out){assert(p==&fs);*out=&root;return 0;}
static Status ABI locate(Guid*g,void*unused,void**out){assert(g->a==rtc_guid.a && !unused);*out=&rtc;return 0;}
static Status ABI hp(void*h,Guid*g,void**out){
    if(g->a==image_guid.a){assert(h==(void*)1);*out=&img;}
    else {assert(g->a==fs_guid.a && h==(void*)2);*out=&fs;}return 0;
}
int main(void){
    Boot bs={0};System sys={0};sys.boot=&bs;bs.slots[37]=(void*)locate;bs.slots[16]=(void*)hp;
    rtc=(Rtc){cap,rd,0,0};img.device=(void*)2;fs.volume=volume;
    root.open=open_f;root.close=close_f;file.close=close_f;file.write=write_f;file.flush=flush_f;
    assert(EfiMain((void*)1,&sys)==0 && writes==1 && opens==2 && flushes==1 && reads==2);
    assert(memcmp(saved,"ASUSRTCPROTOv1",14)==0);
    exists=1;opens=writes=flushes=0;
    assert(EfiMain((void*)1,&sys)==ERR(15) && writes==0 && opens==1);
    exists=0;failedopen=1;opens=writes=0;
    assert(EfiMain((void*)1,&sys)==ERR(7) && writes==0 && opens==1);
    failedopen=0;shortwrite=1;writes=flushes=0;
    assert(EfiMain((void*)1,&sys)==ERR(7) && writes==1 && flushes==0);
    shortwrite=0;failedflush=1;
    assert(EfiMain((void*)1,&sys)==ERR(7));
    puts("PASS: mocked EFI service slots, image-volume output, fixed 104-byte record, overwrite refusal, open/short-write/flush failure; hardware calls: 0.");
}
