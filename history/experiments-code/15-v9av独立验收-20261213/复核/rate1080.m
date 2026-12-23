#import <Foundation/Foundation.h>
#import <VideoToolbox/VideoToolbox.h>
#import <Metal/Metal.h>
#include <dlfcn.h>
#include <mach/mach_time.h>
#include <stdio.h>
#include <stdlib.h>

static double nowSec(void) {
    static mach_timebase_info_data_t tb = {0, 0};
    if (tb.denom == 0) mach_timebase_info(&tb);
    return (double)mach_absolute_time() * tb.numer / tb.denom / 1e9;
}

typedef struct {
    int samples, errors;
    uint64_t bytes, segments[60];
} SCtx;

static void rx(void *opaque, void *ref, OSStatus err, VTEncodeInfoFlags flags, CMSampleBufferRef sb) {
    SCtx *c = opaque; (void)ref;
    if (err || !sb || (flags & kVTEncodeInfo_FrameDropped)) { c->errors++; return; }
    c->samples++;
    CMBlockBufferRef bb = CMSampleBufferGetDataBuffer(sb);
    if (bb) {
  size_t len=CMBlockBufferGetDataLength(bb); c->bytes+=len;
  int pos=(int)CMTimeGetSeconds(CMSampleBufferGetPresentationTimeStamp(sb));
  if (pos>=0 && pos<60) c->segments[pos]+=len; else c->errors++;
 }
}

static int run_codec(int hevc, int seconds, uint32_t target_bps) {
    @autoreleasepool {
        const int W = 1920, H = 1080, fps = 30;
        const int frames = seconds * fps;
        SCtx c = {0};
        VTCompressionSessionRef s = NULL;
        NSDictionary *spec = @{(__bridge NSString *)kVTVideoEncoderSpecification_RequireHardwareAcceleratedVideoEncoder: @YES};
        int rc = VTCompressionSessionCreate(NULL, W, H, hevc ? kCMVideoCodecType_HEVC : kCMVideoCodecType_H264,
                                            (__bridge CFDictionaryRef)spec, NULL, NULL, rx, &c, &s);
        if (rc || !s) return 1;
        VTSessionSetProperty(s, kVTCompressionPropertyKey_AllowFrameReordering, kCFBooleanFalse);
        VTSessionSetProperty(s, kVTCompressionPropertyKey_ExpectedFrameRate, (__bridge CFTypeRef)@(fps));
        VTSessionSetProperty(s, kVTCompressionPropertyKey_MaxKeyFrameInterval, (__bridge CFTypeRef)@60);
        OSStatus set=VTSessionSetProperty(s,kVTCompressionPropertyKey_AverageBitRate,(__bridge CFTypeRef)@(target_bps));
        CFTypeRef rate=NULL,eid=NULL;
        OSStatus get=VTSessionCopyProperty(s,kVTCompressionPropertyKey_AverageBitRate,NULL,&rate);
        VTSessionCopyProperty(s,kVTCompressionPropertyKey_EncoderID,NULL,&eid);
        printf("property set=%d get=%d rate=%d encoder=%s\n",set,get,[(__bridge NSNumber*)rate intValue],[(__bridge NSString*)eid UTF8String]);
        if (rate) CFRelease(rate);
        if (eid) CFRelease(eid);

        VTCompressionSessionPrepareToEncodeFrames(s);

        CVPixelBufferRef pbs[4] = {0};
        NSDictionary *attr = @{(__bridge NSString *)kCVPixelBufferIOSurfacePropertiesKey: @{}};
        for (int k = 0; k < 4; k++) {
            CVPixelBufferCreate(NULL, W, H, kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange, (__bridge CFDictionaryRef)attr, &pbs[k]);
            CVPixelBufferLockBaseAddress(pbs[k], 0);
            for (int pl = 0; pl < 2; pl++) {
                uint8_t *p = CVPixelBufferGetBaseAddressOfPlane(pbs[k], pl);
                size_t st = CVPixelBufferGetBytesPerRowOfPlane(pbs[k], pl);
                for (int y = 0; y < (pl ? H / 2 : H); y++)
                    for (int x = 0; x < W; x++)
                        p[y * st + x] = pl ? (uint8_t)(90 + ((x + y + k * 7) & 63))
                                           : (uint8_t)(16 + (((x + k * 13) / 2 + y + ((x ^ y) & 15)) % 210));
            }
            CVPixelBufferUnlockBaseAddress(pbs[k], 0);
        }

        double t0 = nowSec();
        for (int i = 0; i < frames; i++) @autoreleasepool {
            rc = VTCompressionSessionEncodeFrame(s, pbs[i & 3], CMTimeMake(i, fps), CMTimeMake(1, fps), NULL, NULL, NULL);
            if (rc) { c.errors++; break; }
        }
        VTCompressionSessionCompleteFrames(s, kCMTimeInvalid);
        double elapsed = nowSec() - t0;
        for (int k = 0; k < 4; k++) if (pbs[k]) CVPixelBufferRelease(pbs[k]);
        VTCompressionSessionInvalidate(s);
        CFRelease(s);
        double kbps = (c.bytes * 8.0) / ((double)frames / fps) / 1000.0;
        printf("SUSTAINED codec=%s res=%dx%d frames=%d encoded=%d errors=%d target_kbps=%.1f actual_kbps=%.1f elapsed_s=%.2f enc_fps=%.1f\n",
               hevc ? "hevc" : "h264", W, H, frames, c.samples, c.errors, target_bps / 1000.0, kbps, elapsed, frames / elapsed);
        uint64_t all=0;
        for(int i=0;i<seconds;i++){all+=c.segments[i];printf("segment %d %llu\n",i,c.segments[i]);}
        if (all!=c.bytes) return 3;
        return (c.samples != frames || c.errors != 0) ? 1 : 0;
    }
}

int main(int argc, char **argv) {
    @autoreleasepool {
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) return 2;
        int rc = 0;
        // 60s H.264 stream (1800 frames) + 60s HEVC stream (1800 frames)
        rc |= run_codec(0, 60, 2000000);
        rc |= run_codec(1, 60, 2000000);
        return rc;
    }
}
