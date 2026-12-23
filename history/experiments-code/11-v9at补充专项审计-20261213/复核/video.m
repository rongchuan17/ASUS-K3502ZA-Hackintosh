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

static BOOL hashFrame(CVPixelBufferRef image, CMTime pts) {
    OSType format = CVPixelBufferGetPixelFormatType(image);
    size_t bytesPerComponent;
    switch (format) {
        case kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange:
        case kCVPixelFormatType_420YpCbCr8BiPlanarFullRange:
            bytesPerComponent = 1;
            break;
        case kCVPixelFormatType_420YpCbCr10BiPlanarVideoRange:
        case kCVPixelFormatType_420YpCbCr10BiPlanarFullRange:
            bytesPerComponent = 2;
            break;
        default:
            return NO;
    }
    if (CVPixelBufferGetPlaneCount(image) != 2 ||
        CVPixelBufferLockBaseAddress(image, kCVPixelBufferLock_ReadOnly) != kCVReturnSuccess) return NO;

    CC_SHA256_CTX context;
    CC_SHA256_Init(&context);
    for (size_t plane = 0; plane < 2; plane++) {
        const uint8_t *base = CVPixelBufferGetBaseAddressOfPlane(image, plane);
        size_t stride = CVPixelBufferGetBytesPerRowOfPlane(image, plane);
        // Plane 1 contains interleaved Cb and Cr. Ignore the IOSurface stride padding.
        size_t rowBytes = CVPixelBufferGetWidthOfPlane(image, plane) * bytesPerComponent * (plane + 1);
        if (!base || rowBytes > stride || rowBytes > UINT32_MAX) {
            CVPixelBufferUnlockBaseAddress(image, kCVPixelBufferLock_ReadOnly);
            return NO;
        }
        for (size_t row = 0; row < CVPixelBufferGetHeightOfPlane(image, plane); row++) {
            CC_SHA256_Update(&context, base + row * stride, (CC_LONG)rowBytes);
        }
    }
    CVPixelBufferUnlockBaseAddress(image, kCVPixelBufferLock_ReadOnly);

    unsigned char digest[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256_Final(digest, &context);
    printf("frame_sha256 pts=%lld/%d ", (long long)pts.value, (int)pts.timescale);
    for (size_t index = 0; index < sizeof(digest); index++) printf("%02x", digest[index]);
    putchar('\n');
    return YES;
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        id<MTLDevice> dev = getenv("METAL_FIRST") ? MTLCreateSystemDefaultDevice() : nil;
        printf("metal_first=%d\n",dev!=nil);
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
                                                       NULL, NULL, &session);
        printf("create=%d\n", (int)status);
        if (status || !session) {
            CFRelease(sample);
            [reader cancelReading];
            return 1;
        }

        BOOL hashFrames = getenv("K3502ZA_VT_FRAME_SHA256") != NULL;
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
                    if (hashFrames && !hashFrame(image, pts)) hashErrors++;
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
        return frames && !hashErrors && !submissionErrors && !callbackErrors && !finish && !wait &&
               reader.status == AVAssetReaderStatusCompleted && (!requireHardware || usingHardware) &&
               (!forceSoftware || !usingHardware) ? 0 : 1;
    }
}
