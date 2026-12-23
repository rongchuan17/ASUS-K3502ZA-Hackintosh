#import <Foundation/Foundation.h>
#import <VideoToolbox/VideoToolbox.h>
#import <Metal/Metal.h>
#import <CommonCrypto/CommonDigest.h>
#include <stdio.h>
#define K(k) kVTCompressionPropertyKey_##k
enum {W=640,H=360,N=75};
typedef struct {
 int hevc,samples,errors,badPTS,badDuration,badNAL,disagree,headers,full;
 uint64_t bytes; int keys[N],idr[N],frameBytes[N];uint8_t digest[N][32];char color[64];
} Ctx;
static void receive(void*opaque,void*ref,OSStatus err,VTEncodeInfoFlags flags,CMSampleBufferRef sb){
 Ctx*c=opaque;int i=(int)(intptr_t)ref-1;
 if(err||!sb||i<0||i>=N||flags&kVTEncodeInfo_FrameDropped){c->errors++;return;}
 c->samples++;
 CMTime pts=CMSampleBufferGetPresentationTimeStamp(sb),dur=CMSampleBufferGetDuration(sb);
 if(!CMTIME_IS_NUMERIC(pts)||CMTimeCompare(pts,CMTimeMake(30+i,30)))c->badPTS++;
 if(!CMTIME_IS_NUMERIC(dur)||CMTimeCompare(dur,CMTimeMake(1,30)))c->badDuration++;
 NSArray *ar=(__bridge NSArray*)CMSampleBufferGetSampleAttachmentsArray(sb,false);
 c->keys[i]=(!ar.count||![ar[0][(__bridge NSString*)kCMSampleAttachmentKey_NotSync] boolValue]);
 CMFormatDescriptionRef fmt=CMSampleBufferGetFormatDescription(sb);
 if(!i){
  NSDictionary *ext=(__bridge NSDictionary*)CMFormatDescriptionGetExtensions(fmt);
  c->full=[ext[(__bridge NSString*)kCMFormatDescriptionExtension_FullRangeVideo] boolValue];
  NSString*cp=ext[(__bridge NSString*)kCMFormatDescriptionExtension_ColorPrimaries];
  snprintf(c->color,64,"%s",cp?cp.UTF8String:"none");
 }
 int n=0;size_t count=0;
 OSStatus st=c->hevc?CMVideoFormatDescriptionGetHEVCParameterSetAtIndex(fmt,0,NULL,NULL,&count,&n):CMVideoFormatDescriptionGetH264ParameterSetAtIndex(fmt,0,NULL,NULL,&count,&n);
 if(st||n<1||n>4){c->headers++;return;}
 CMBlockBufferRef bb=CMSampleBufferGetDataBuffer(sb);size_t len=CMBlockBufferGetDataLength(bb);
 NSMutableData *a=[NSMutableData dataWithLength:len];uint8_t*p=a.mutableBytes;
 if(!len||CMBlockBufferCopyDataBytes(bb,0,len,p)){c->errors++;return;}
 c->bytes+=len;c->frameBytes[i]=(int)len;CC_SHA256(p,(CC_LONG)len,c->digest[i]);
 for(size_t j=0;j<len;){
  if(len-j<n){c->badNAL++;break;}uint32_t sz=0;for(int k=0;k<n;k++)sz=sz*256+p[j++];
  if(!sz||sz>len-j){c->badNAL++;break;}
  int typ=c->hevc?((p[j]>>1)&63):(p[j]&31);
  if(c->hevc?(typ>=16&&typ<=21):typ==5)c->idr[i]=1;j+=sz;
 }
 c->disagree+=c->keys[i]!=c->idr[i];
}
static int prop(VTCompressionSessionRef s,CFStringRef k,id v){return VTSessionSetProperty(s,k,(__bridge CFTypeRef)v);}
static void run(int hevc,int test){
 @autoreleasepool{
 Ctx c={.hevc=hevc};VTCompressionSessionRef s=NULL;
 NSDictionary *spec=@{(__bridge NSString*)kVTVideoEncoderSpecification_RequireHardwareAcceleratedVideoEncoder:@YES};
 int rc=VTCompressionSessionCreate(NULL,W,H,hevc?kCMVideoCodecType_HEVC:kCMVideoCodecType_H264,(__bridge CFDictionaryRef)spec,NULL,NULL,receive,&c,&s);
 if(rc||!s){printf("create_fail %d %d %d\n",hevc,test,rc);return;}
 CFDictionaryRef sup=NULL;VTSessionCopySupportedPropertyDictionary(s,&sup);
 int advSec=sup&&CFDictionaryContainsKey(sup,K(MaxKeyFrameIntervalDuration)),advQ=sup&&CFDictionaryContainsKey(sup,K(Quality));if(sup)CFRelease(sup);
 int reorder=prop(s,K(AllowFrameReordering),@NO),fps=prop(s,K(ExpectedFrameRate),@30);
 int k=-1,sec=-1,q=-1,bit=-1,change=-1;
 if(test==1||test==3||test==4)k=prop(s,K(MaxKeyFrameInterval),@(test==1?12:45));
 if(test==2||test==3)sec=prop(s,K(MaxKeyFrameIntervalDuration),@0.4);
 if(test==6||test==7||test==8)q=prop(s,K(Quality),@(test==7?0.95:0.1));
 if(test==9||test==10)bit=prop(s,K(AverageBitRate),@(test==9?200000:3000000));
 int prep=VTCompressionSessionPrepareToEncodeFrames(s); CFTypeRef hw=NULL;
 int hrc=VTSessionCopyProperty(s,K(UsingHardwareAcceleratedVideoEncoder),NULL,&hw);
 int hv=hw&&CFEqual(hw,kCFBooleanTrue);if(hw)CFRelease(hw);
 for(int i=0;i<N;i++)@autoreleasepool{
  if(test==4&&i==15)change=prop(s,K(MaxKeyFrameInterval),@5);
  CVPixelBufferRef pb=NULL;
  NSDictionary *attr=@{(__bridge NSString*)kCVPixelBufferIOSurfacePropertiesKey:@{}};
  if(CVPixelBufferCreate(NULL,W,H,kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange,(__bridge CFDictionaryRef)attr,&pb)){c.errors++;break;}
  CVPixelBufferLockBaseAddress(pb,0);
  for(int pl=0;pl<2;pl++){
   uint8_t*p=CVPixelBufferGetBaseAddressOfPlane(pb,pl);size_t step=CVPixelBufferGetBytesPerRowOfPlane(pb,pl);
   for(int y=0;y<(pl?H/2:H);y++)for(int x=0;x<W;x++){
    int b=(x+4*i)%W; p[y*step+x]=pl?(x%2?90+(b/16)%80:150-y%48):16+((b/2+y+(b^y)%19+35*((b/32+y/32)&1))%220);
   }
  }
  CVPixelBufferUnlockBaseAddress(pb,0);
  NSDictionary *options=test==5&&(i==7||i==29||i==61)?@{(__bridge NSString*)kVTEncodeFrameOptionKey_ForceKeyFrame:@YES}:nil;
  rc=VTCompressionSessionEncodeFrame(s,pb,CMTimeMake(30+i,30),CMTimeMake(1,30),(__bridge CFDictionaryRef)options,(void*)(intptr_t)(i+1),NULL);
  CVPixelBufferRelease(pb);if(rc){c.errors++;break;}
 }
 int flush=VTCompressionSessionCompleteFrames(s,kCMTimeInvalid);
 VTCompressionSessionInvalidate(s);CFRelease(s);
 printf("codec=%s case=%d hw=%d hrc=%d prep=%d reorder=%d fps=%d frames=%d sec=%d quality=%d bitrate=%d change=%d advSec=%d advQ=%d encoded=%d errors=%d flush=%d badPTS=%d badDur=%d badNAL=%d headers=%d disagree=%d full=%d color=%s bytes=%llu sync=",hevc?"hevc":"h264",test,hv,hrc,prep,reorder,fps,k,sec,q,bit,change,advSec,advQ,c.samples,c.errors,flush,c.badPTS,c.badDuration,c.badNAL,c.headers,c.disagree,c.full,c.color,c.bytes);
 for(int i=0;i<N;i++)if(c.keys[i])printf("%d,",i);
 printf(" intra=");for(int i=0;i<N;i++)if(c.idr[i])printf("%d,",i);
 unsigned char digest[32];CC_SHA256(c.digest,sizeof(c.digest),digest);printf(" hash=");for(int j=0;j<32;j++)printf("%02x",digest[j]);printf("\n");
 }}
int main(int argc,char **argv){@autoreleasepool{
 setbuf(stdout,NULL);id<MTLDevice>d=MTLCreateSystemDefaultDevice();if(!d)return 2;
 for(int h=0;h<=1;h++) for(int i=argc>1?atoi(argv[1]):0;i<=(argc>2?atoi(argv[2]):10);i++)run(h,i);
}}
