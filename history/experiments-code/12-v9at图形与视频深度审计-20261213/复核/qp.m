#import <Foundation/Foundation.h>
#import <VideoToolbox/VideoToolbox.h>
#import <Metal/Metal.h>
#import <CommonCrypto/CommonDigest.h>
#include <stdio.h>
#define K(k) kVTCompressionPropertyKey_##k
enum {W=640,H=360,N=240};
typedef struct {
 CMSampleBufferRef saved[N]; int hevc,samples,errors,badPTS,badDuration,badNAL,disagree,headers,full;
 uint64_t bytes; int keys[N],idr[N],frameBytes[N];uint8_t digest[N][32];char color[64];
} Ctx;
static void receive(void*opaque,void*ref,OSStatus err,VTEncodeInfoFlags flags,CMSampleBufferRef sb){
 Ctx*c=opaque;int i=(int)(intptr_t)ref-1;
 if(err||!sb||i<0||i>=N||flags&kVTEncodeInfo_FrameDropped){c->errors++;return;}
 c->samples++; c->saved[i]=(CMSampleBufferRef)CFRetain(sb);
 CMTime pts=CMSampleBufferGetPresentationTimeStamp(sb),dur=CMSampleBufferGetDuration(sb);
 if(!CMTIME_IS_NUMERIC(pts)||CMTimeCompare(pts,CMTimeMake(30+i,30)))c->badPTS++;
 if(!CMTIME_IS_NUMERIC(dur)||CMTimeCompare(dur,CMTimeMake(1,30)))c->badDuration++;
 NSArray *ar=(__bridge NSArray*)CMSampleBufferGetSampleAttachmentsArray(sb,false);
 c->keys[i]=(!ar.count||![ar[0][(__bridge NSString*)kCMSampleAttachmentKey_NotSync] boolValue]);
 CMFormatDescriptionRef fmt=CMSampleBufferGetFormatDescription(sb);
 if(!i){
  for(int j=0;j<2;j++){const uint8_t *data;size_t len;
  if(CMVideoFormatDescriptionGetH264ParameterSetAtIndex(fmt,j,&data,&len,NULL,NULL))exit(9);
  printf("param %d ",j);for(int b=0;b<len;b++)printf("%02x",data[b]);printf("\n");}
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
  if(typ==1||typ==5){printf("slice %d ",i);for(int x=0;x<MIN(sz,20);x++)printf("%02x",p[j+x]);printf("\n");}
  if(c->hevc?(typ>=16&&typ<=21):typ==5)c->idr[i]=1;j+=sz;
 }
 c->disagree+=c->keys[i]!=c->idr[i];
}
static int prop(VTCompressionSessionRef s,CFStringRef k,id v){return VTSessionSetProperty(s,k,(__bridge CFTypeRef)v);}

static int mode=0,entropy=0;
static int targets[]={200000,500000,1000000,3000000,0};
static inline int pattern(int x,int y,int i,int pl){
 int b=(x+4*i)%W;
 if(mode==1)return pl?128:((b/80+y/60)&1?200:40);
 return pl?(x%2?90+(b/16)%80:150-y%48):16+((b/2+y+(b^y)%19+35*((b/32+y/32)&1))%220);
}
typedef struct { long long sq[2][N]; int got[N],errors; } Score;
static void decoded(void *opaque,void *ref,OSStatus st,VTDecodeInfoFlags flags,CVImageBufferRef img,CMTime pts,CMTime dur){
 Score*a=opaque;int i=(int)(intptr_t)ref-1;
 if(st||!img||CVPixelBufferGetWidth(img)!=W||CVPixelBufferGetHeight(img)!=H||CVPixelBufferGetPixelFormatType(img)!=kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange){a->errors++;return;}
 if(CVPixelBufferLockBaseAddress(img,kCVPixelBufferLock_ReadOnly)){a->errors++;return;}
 a->got[i]++;
 for(int pl=0;pl<2;pl++){
 const uint8_t*p=CVPixelBufferGetBaseAddressOfPlane(img,pl);size_t stride=CVPixelBufferGetBytesPerRowOfPlane(img,pl);long long se=0;
 for(int y=0;y<(pl?H/2:H);y++)for(int x=0;x<W;x++){int delta=p[stride*y+x]-pattern(x,y,i,pl); se+=delta*delta;}
 a->sq[pl][i]=se;
 }
 CVPixelBufferUnlockBaseAddress(img,kCVPixelBufferLock_ReadOnly);
}
static void score(Ctx *c,int target){
 if(!c->saved[0])exit(3);
 Score a={0};VTDecompressionSessionRef dec=NULL;
 NSDictionary*fmt=@{(__bridge NSString*)kCVPixelBufferPixelFormatTypeKey:@(kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange)};
 NSDictionary*options=@{(__bridge NSString*)kVTVideoDecoderSpecification_EnableHardwareAcceleratedVideoDecoder:@NO};
 VTDecompressionOutputCallbackRecord cb={decoded,&a};
 int create=VTDecompressionSessionCreate(NULL,CMSampleBufferGetFormatDescription(c->saved[0]),(__bridge CFDictionaryRef)options,(__bridge CFDictionaryRef)fmt,&cb,&dec);
 if(create){printf("decode_create=%d\n",create);exit(4);}
 for(int i=0;i<N;i++)@autoreleasepool{
 if(!c->saved[i])exit(5);
 if(VTDecompressionSessionDecodeFrame(dec,c->saved[i],0,(void*)(intptr_t)(i+1),NULL))a.errors++;
 CFRelease(c->saved[i]);}
 VTDecompressionSessionFinishDelayedFrames(dec);VTDecompressionSessionWaitForAsynchronousFrames(dec);
 CFTypeRef hw=NULL;int hrc=VTSessionCopyProperty(dec,kVTDecompressionPropertyKey_UsingHardwareAcceleratedVideoDecoder,NULL,&hw);
 int hv=hw&&CFEqual(hw,kCFBooleanTrue);if(hw)CFRelease(hw);
 VTDecompressionSessionInvalidate(dec);CFRelease(dec);
 int count=0;for(int i=0;i<N;i++)count+=a.got[i]==1;
 printf("score codec=%s pattern=%d target=%d dec_hw=%d property=%d decoded=%d errors=%d\n",c->hevc?"hevc":"h264",mode,target,hv,hrc,count,a.errors);
 for(int i=0;i<N;i++)printf("f %d %d %d %d %d %d %lld %lld\n",c->hevc,mode,target,i,c->frameBytes[i],c->idr[i],a.sq[0][i],a.sq[1][i]);
 if(count!=N||a.errors)exit(6);
}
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
 if(entropy){ int rc1=prop(s,K(ProfileLevel),(__bridge id)kVTProfileLevel_H264_Main_AutoLevel);
 int rc2=prop(s,K(H264EntropyMode),(__bridge id)(entropy==1?kVTH264EntropyMode_CAVLC:kVTH264EntropyMode_CABAC));
 printf("mode=%d profile_rc=%d entropy_rc=%d\n",entropy,rc1,rc2);}
 if(targets[test])bit=prop(s,K(AverageBitRate),@(targets[test]));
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
    p[y*step+x]=pattern(x,y,i,pl);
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
 score(&c,targets[test]);
 }}
int main(int argc,char **argv){@autoreleasepool{
 setbuf(stdout,NULL);id<MTLDevice>d=MTLCreateSystemDefaultDevice();if(!d)return 2;
 mode=0; entropy=argc>1?atoi(argv[1]):0;
 for(int h=0;h<=0;h++) for(int i=0;i<5;i++)run(h,argc>2?4-i:i);
}}
