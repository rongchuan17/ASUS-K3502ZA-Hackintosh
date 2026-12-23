#import <Foundation/Foundation.h>
#import <AVFoundation/AVFoundation.h>
#import <VideoToolbox/VideoToolbox.h>
#import <Metal/Metal.h>
typedef struct { int n,errors; uint32_t format; } Counts;
static void out(void *ref,void *source,OSStatus status,VTDecodeInfoFlags info,CVImageBufferRef img,CMTime pts,CMTime duration){
    Counts *s=ref;
    if(status || !img){fprintf(stderr,"callback status=%d null=%d flags=%u\n",(int)status,!img,info);__atomic_fetch_add(&s->errors,1,__ATOMIC_RELAXED);}
    else {__atomic_store_n(&s->format,CVPixelBufferGetPixelFormatType(img),__ATOMIC_RELAXED);__atomic_fetch_add(&s->n,1,__ATOMIC_RELAXED);}
}
static CMSampleBufferRef nextVideo(AVAssetReaderTrackOutput *o) CF_RETURNS_RETAINED {
    for(int j=0;j<64;j++){
        CMSampleBufferRef s=[o copyNextSampleBuffer];if(!s)return NULL;
        if(CMSampleBufferGetFormatDescription(s) && CMSampleBufferGetNumSamples(s)>0 && CMSampleBufferGetTotalSampleSize(s)>0)return s;
        printf("skip format=%d count=%ld size=%zu\n",!!CMSampleBufferGetFormatDescription(s),(long)CMSampleBufferGetNumSamples(s),CMSampleBufferGetTotalSampleSize(s));
        CFRelease(s);
    }
    return NULL;
}
static int test(NSString *file){
    printf("File %s\n",file.lastPathComponent.UTF8String);
    AVURLAsset *asset=[AVURLAsset URLAssetWithURL:[NSURL fileURLWithPath:file] options:nil];
    AVAssetTrack *track=[asset tracksWithMediaType:AVMediaTypeVideo].firstObject;
    if(!track){puts("no track");return 1;}
    NSError *err=nil;
    AVAssetReader *r=[[AVAssetReader alloc] initWithAsset:asset error:&err];
    AVAssetReaderTrackOutput *o=[[AVAssetReaderTrackOutput alloc] initWithTrack:track outputSettings:nil];
    [r addOutput:o];
    if(![r startReading]){printf("reader failed %ld\n",(long)r.error.code);return 1;}
    CMSampleBufferRef sample=nextVideo(o);if(!sample){puts("no sample");return 1;}
    CMVideoFormatDescriptionRef f=CMSampleBufferGetFormatDescription(sample);
    CMVideoDimensions dims=CMVideoFormatDescriptionGetDimensions(f);
    Counts c={0};VTDecompressionOutputCallbackRecord cb={out,&c};
    VTDecompressionSessionRef session=NULL;
    NSDictionary *spec=@{(__bridge NSString*)kVTVideoDecoderSpecification_RequireHardwareAcceleratedVideoDecoder:@YES};
    OSStatus st=VTDecompressionSessionCreate(NULL,f,(__bridge CFDictionaryRef)spec,NULL,&cb,&session);
    printf("codec=%08x %dx%d nominal=%.2f create=%d\n",CMFormatDescriptionGetMediaSubType(f),dims.width,dims.height,track.nominalFrameRate,(int)st);
    if(st){CFRelease(sample);return 1;}
    int i=0;
    for(;sample && i<30;i++){
        VTDecodeInfoFlags flags=0;
        st=VTDecompressionSessionDecodeFrame(session,sample,0,NULL,&flags);
        CFRelease(sample);sample=NULL;
        if(st){printf("decode error=%d index=%d flags=%u\n",(int)st,i,flags);break;}
        if(i<29)sample=nextVideo(o);
    }
    OSStatus end=VTDecompressionSessionFinishDelayedFrames(session);
    OSStatus wait=VTDecompressionSessionWaitForAsynchronousFrames(session);
    CFTypeRef hw=NULL;
    OSStatus prop=VTSessionCopyProperty(session,kVTDecompressionPropertyKey_UsingHardwareAcceleratedVideoDecoder,NULL,&hw);
    int yes=!prop && hw && CFEqual(hw,kCFBooleanTrue);
    if(hw)CFRelease(hw);
    printf("usingHW=%d submitted=%d images=%d errors=%d format=%08x finish=%d wait=%d\n",yes,i,c.n,c.errors,c.format,(int)end,(int)wait);
    VTDecompressionSessionInvalidate(session);CFRelease(session);[r cancelReading];
    return !yes||i!=30||c.n!=30||c.errors||st||end||wait;
}
int main(){@autoreleasepool{
    id<MTLDevice> dev=MTLCreateSystemDefaultDevice();
    printf("metal=%s\n",dev?dev.name.UTF8String:"none");
    int rc=0;
    rc+=test(@"/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261201-AV1硬解适配/05-AV1显示隔离/samples/av1-1080p-8bit.mp4");
    rc+=test(@"/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261201-AV1硬解适配/05-AV1显示隔离/samples/av1-1080p-10bit.mp4");
    rc+=test(@"/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261201-AV1硬解适配/05-AV1显示隔离/samples/vp9-1080p-8bit.mp4");
    return rc;}}
