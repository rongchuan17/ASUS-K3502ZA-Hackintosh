#import <Metal/Metal.h>
#import <AVFoundation/AVFoundation.h>
#import <VideoToolbox/VideoToolbox.h>
#include <CommonCrypto/CommonDigest.h>
#include <dlfcn.h>
#include <stdarg.h>

static CMSampleBufferRef nextSample(AVAssetReaderTrackOutput *output) {
    CMSampleBufferRef sample;
    while ((sample = [output copyNextSampleBuffer])) {
        if (CMSampleBufferGetNumSamples(sample) > 0 && CMSampleBufferGetDataBuffer(sample)) return sample;
        CFRelease(sample);
    }
    return NULL;
}

static CVMetalTextureCacheRef cache;
static id<MTLDevice> device;
static id<MTLCommandQueue> queue;
static id<MTLBuffer> readback[2];
static int mapped[2],bad[2],failed[2];
static void planes(CVPixelBufferRef im){
 @autoreleasepool{
 OSType fmt=CVPixelBufferGetPixelFormatType(im);
 int bits=fmt=='x420'||fmt=='xf20'?2:1;
 if(CVPixelBufferGetPlaneCount(im)!=2)exit(7);
 CVMetalTextureRef refs[2]={NULL,NULL};size_t steps[2];
 id<MTLCommandBuffer>cmd=[queue commandBuffer];id<MTLBlitCommandEncoder>b=[cmd blitCommandEncoder];
 if(!cmd||!b)exit(8);
 for(int pl=0;pl<2;pl++){
  int w=(int)CVPixelBufferGetWidthOfPlane(im,pl),h=(int)CVPixelBufferGetHeightOfPlane(im,pl);
  MTLPixelFormat pf=bits==1?(pl?MTLPixelFormatRG8Unorm:MTLPixelFormatR8Unorm):(pl?MTLPixelFormatRG16Unorm:MTLPixelFormatR16Unorm);
  CVReturn rc=CVMetalTextureCacheCreateTextureFromImage(NULL,cache,im,NULL,pf,w,h,pl,&refs[pl]);
  if(rc||!refs[pl]||!CVMetalTextureGetTexture(refs[pl])){if(!failed[pl]++)printf("plane=%d import=%d\n",pl,rc);continue;}
  mapped[pl]++;
  size_t row=(w*bits*(pl+1)+255)&~255;steps[pl]=row;
  if(!readback[pl]||readback[pl].length<row*h)readback[pl]=[device newBufferWithLength:row*h options:MTLResourceStorageModeShared];
  if(!readback[pl])exit(9);
  [b copyFromTexture:CVMetalTextureGetTexture(refs[pl]) sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0) sourceSize:MTLSizeMake(w,h,1) toBuffer:readback[pl] destinationOffset:0 destinationBytesPerRow:row destinationBytesPerImage:row*h];
 }
 [b endEncoding];[cmd commit];[cmd waitUntilCompleted];if(cmd.status!=MTLCommandBufferStatusCompleted)exit(10);
 if(CVPixelBufferLockBaseAddress(im,kCVPixelBufferLock_ReadOnly))exit(11);
 for(int pl=0;pl<2;pl++)if(refs[pl]){
  if(CVMetalTextureGetTexture(refs[pl])){
   size_t w=CVPixelBufferGetWidthOfPlane(im,pl)*bits*(pl+1),h=CVPixelBufferGetHeightOfPlane(im,pl),stride=CVPixelBufferGetBytesPerRowOfPlane(im,pl);
   uint8_t*base=CVPixelBufferGetBaseAddressOfPlane(im,pl);uint8_t*copy=readback[pl].contents;
   if(!base||w>stride)exit(12);
   for(int y=0;y<h;y++)if(memcmp(base+stride*y,copy+steps[pl]*y,w)){bad[pl]++;break;}
  }
  CFRelease(refs[pl]);
 }
 CVPixelBufferUnlockBaseAddress(im,kCVPixelBufferLock_ReadOnly);
 }}
int main(int argc, const char *argv[]) {
    @autoreleasepool {
        device=MTLCreateSystemDefaultDevice();queue=[device newCommandQueue];
        if(!queue||CVMetalTextureCacheCreate(NULL,NULL,device,NULL,&cache))return 4;
        setvbuf(stdout, NULL, _IONBF, 0);
        NSString *mode = (argc == 3 || argc == 5) ? @(argv[2]) : @"";
        BOOL requireHardware = [mode isEqualToString:@"hardware"];
        BOOL forceSoftware = [mode isEqualToString:@"software"];
        if (!requireHardware && !forceSoftware && ![mode isEqualToString:@"automatic"]) {
            fprintf(stderr, "usage: %s MP4 hardware|software|automatic [ANV.dylib libixdec.dylib]\n", argv[0]);
            return 2;
        }

        AVURLAsset *asset = [AVURLAsset URLAssetWithURL:[NSURL fileURLWithPath:@(argv[1])] options:nil];
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
        AVAssetTrack *track = [asset tracksWithMediaType:AVMediaTypeVideo].firstObject;
#pragma clang diagnostic pop
        if (!track) {
            fprintf(stderr, "no readable video track\n");
            return 2;
        }

        NSError *error = nil;
        AVAssetReader *reader = [[AVAssetReader alloc] initWithAsset:asset error:&error];
        AVAssetReaderTrackOutput *output = [[AVAssetReaderTrackOutput alloc] initWithTrack:track outputSettings:nil];
        if (!reader || ![reader canAddOutput:output]) {
            fprintf(stderr, "reader setup failed: %s\n", error.description.UTF8String ?: "incompatible track output");
            return 2;
        }
        [reader addOutput:output];
        if (![reader startReading]) {
            fprintf(stderr, "startReading failed: %s\n", reader.error.description.UTF8String ?: "unknown error");
            return 2;
        }

        CMSampleBufferRef sample = nextSample(output);
        if (!sample) {
            fprintf(stderr, "no compressed sample: %s\n", reader.error.description.UTF8String ?: "empty track");
            return 2;
        }
        CMFormatDescriptionRef format = CMSampleBufferGetFormatDescription(sample);
        if (!format) {
            CFRelease(sample);
            fprintf(stderr, "missing format description\n");
            return 2;
        }
        CMVideoCodecType codec = CMFormatDescriptionGetMediaSubType(format);
        VTRegisterSupplementalVideoDecoderIfAvailable(kCMVideoCodecType_AV1);
        CMVideoDimensions size = CMVideoFormatDescriptionGetDimensions(format);
        printf("mode=%s codec=%c%c%c%c size=%dx%d advertised=%d\n", mode.UTF8String,
               (char)(codec >> 24), (char)(codec >> 16), (char)(codec >> 8), (char)codec,
               size.width, size.height, VTIsHardwareDecodeSupported(codec));

        NSDictionary *specification = @{};
        if (requireHardware) {
            specification = @{(__bridge NSString *)kVTVideoDecoderSpecification_RequireHardwareAcceleratedVideoDecoder: @YES};
        } else if (forceSoftware) {
            specification = @{(__bridge NSString *)kVTVideoDecoderSpecification_EnableHardwareAcceleratedVideoDecoder: @NO};
        }

        VTDecompressionSessionRef session = NULL;
        OSStatus status = VTDecompressionSessionCreate(NULL, format, (__bridge CFDictionaryRef)specification,
                                                       (__bridge CFDictionaryRef)@{(__bridge NSString*)kCVPixelBufferMetalCompatibilityKey:@YES,(__bridge NSString*)kCVPixelBufferIOSurfacePropertiesKey:@{}}, NULL, &session);
        printf("create=%d\n", (int)status);
        if (status || !session) {
            CFRelease(sample);
            [reader cancelReading];
            return 1;
        }

        
        __block NSUInteger hashErrors = 0;
        __block NSUInteger frames = 0;
        __block NSUInteger callbackErrors = 0;
        __block OSStatus firstCallbackError = noErr;
        NSObject *lock = [NSObject new];
        VTDecompressionOutputHandler handler = ^(OSStatus result, VTDecodeInfoFlags flags,
                                                  CVImageBufferRef image, CMTime pts, CMTime duration) {
            (void)flags;
            (void)duration;
            @synchronized (lock) {
                if (result) {
                    if (callbackErrors++ == 0) firstCallbackError = result;
                } else if (image) {
                    planes(image);
                    if (frames++ == 0) {
                        printf("first_frame_format=0x%08x\n", (unsigned)CVPixelBufferGetPixelFormatType(image));
                    }
                }
            }
        };

        NSUInteger samples = 0;
        NSUInteger submissionErrors = 0;
        OSStatus firstSubmissionError = noErr;
        do {
            status = VTDecompressionSessionDecodeFrameWithOutputHandler(session, sample,
                kVTDecodeFrame_EnableAsynchronousDecompression | kVTDecodeFrame_EnableTemporalProcessing,
                NULL, handler);
            samples++;
            if (status && submissionErrors++ == 0) firstSubmissionError = status;
            CFRelease(sample);
        } while ((sample = nextSample(output)));

        OSStatus finish = VTDecompressionSessionFinishDelayedFrames(session);
        OSStatus wait = VTDecompressionSessionWaitForAsynchronousFrames(session);
        CFBooleanRef property = NULL;
        OSStatus propertyStatus = VTSessionCopyProperty(session,
            kVTDecompressionPropertyKey_UsingHardwareAcceleratedVideoDecoder, NULL, &property);
        BOOL usingHardware = propertyStatus == noErr && property == kCFBooleanTrue;
        const char *hardware = propertyStatus || !property ? "unknown" : usingHardware ? "yes" : "no";
        if (property) CFRelease(property);

        VTDecompressionSessionInvalidate(session);
        CFRelease(session);
        printf("samples=%lu frames=%lu submission_errors=%lu first_submission_error=%d "
               "callback_errors=%lu first_callback_error=%d finish=%d wait=%d "
               "using_hw=%s property_status=%d reader_status=%ld hash_errors=%lu\n",
               samples, frames, submissionErrors, (int)firstSubmissionError,
               callbackErrors, (int)firstCallbackError, (int)finish, (int)wait,
               hardware, (int)propertyStatus, (long)reader.status, hashErrors);
        if (reader.error) fprintf(stderr, "%s\n", reader.error.description.UTF8String);
        printf("mapped=%d,%d bad=%d,%d failed=%d,%d\n",mapped[0],mapped[1],bad[0],bad[1],failed[0],failed[1]);CFRelease(cache);
        return mapped[0]==frames&&mapped[1]==frames&&!bad[0]&&!bad[1]&&frames && !hashErrors && !submissionErrors && !callbackErrors && !finish && !wait &&
               reader.status == AVAssetReaderStatusCompleted && (!requireHardware || usingHardware) &&
               (!forceSoftware || !usingHardware) ? 0 : 1;
    }
}
