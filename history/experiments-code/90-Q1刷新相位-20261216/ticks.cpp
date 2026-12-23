#include <CoreVideo/CoreVideo.h>
#include <CoreGraphics/CoreGraphics.h>
#include <QuartzCore/QuartzCore.h>
#include <atomic>
#include <cstdio>
#include <unistd.h>
static double t[1600];static std::atomic<unsigned> count;
static CVReturn tick(CVDisplayLinkRef,const CVTimeStamp*,const CVTimeStamp*,CVOptionFlags,CVOptionFlags*,void*){
 auto i=count.load();if(i<1600){t[i]=CACurrentMediaTime();count.store(i+1);}return 0;
}
int main(){
 CVDisplayLinkRef l;
 if(CVDisplayLinkCreateWithCGDisplay(CGMainDisplayID(),&l)||CVDisplayLinkSetOutputCallback(l,tick,nullptr)||CVDisplayLinkStart(l))return 3;
 for(int i=0;i<1200&&count.load()<40;++i)usleep(1000);
 if(count.load()<40)return 4;
 fprintf(stderr,"ready\n");fflush(stderr);usleep(3500000);
 CVDisplayLinkStop(l);CVDisplayLinkRelease(l);
 for(unsigned i=0;i<count.load();i++)fprintf(stderr,"T %.9f\n",t[i]);
}
