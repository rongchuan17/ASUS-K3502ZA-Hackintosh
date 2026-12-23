#define HOST_TEST
#include "reader.c"
#include <assert.h>
#include <stdio.h>
static unsigned reads,mode,capacity=256;
static uint64_t ABI size_mock(Rtc *p){(void)p;return capacity;}
static Status ABI read_mock(Rtc *p,uint8_t *b,uint64_t n,uint64_t a){
    (void)p;assert(n==8 && a==0xb0);reads++;
    if(mode==1)return ERR(18);
    if(mode==2 && reads==2)return ERR(15);
    if(mode==3)return 0; /* falsely successful unfilled buffer */
    for(unsigned i=0;i<(mode==4?4:8);i++)
        b[i]=mode==5?255:mode==6?0:(uint8_t)(i+1+(mode==7 && reads==2));
    return 0;
}
int main(void){
    Rtc p={size_mock,read_mock,0,0};Sample s;
    for(mode=0;mode<8;mode++){
        s=(Sample){0};reads=0;Status rc=sample(&p,&s);
        if(mode==1){assert(rc==ERR(18) && reads==1 && s.status[1]==ERR(6));}
        else if(mode==2){assert(rc==ERR(15) && reads==2 && !s.flags);}
        else if(mode==3 || mode==4 || mode==7){assert(rc==ERR(33) && !(s.flags&F_STABLE));}
        else {assert(rc==0 && (s.flags&F_STABLE));}
        if(mode==5)assert(s.flags&F_ALL_FF);
        if(mode==6)assert(s.flags&F_ALL_ZERO);
    }
    for(unsigned n=0;n<300;n++)if(n!=256){
        capacity=n;reads=0;s=(Sample){0};assert(sample(&p,&s)==ERR(3) && reads==0);
    }
    assert(sample(0,&s)==ERR(3));p.read=0;assert(sample(&p,&s)==ERR(3));
    puts("PASS: protocol range, capacity rejection, no retries, partial/unfilled buffers, changing/zero/FF samples; hardware calls: 0.");
}
