#import <Foundation/Foundation.h>
#import <VideoToolbox/VideoToolbox.h>
#import <Metal/Metal.h>
#import <CommonCrypto/CommonDigest.h>
#include <dlfcn.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>

#define K(k) kVTCompressionPropertyKey_##k
enum { W = 640, H = 360, N = 75 };

typedef struct {
    int hevc, samples, errors, badPTS, badDuration, badNAL, disagree, headers, full;
    uint64_t bytes;
    int keys[N], idr[N], frameBytes[N];
    CMTime expectedPTS[N], expectedDur[N];
    uint8_t digest[N][32];
    char color[64];
} Ctx;

static void receive(void *opaque, void *ref, OSStatus err, VTEncodeInfoFlags flags, CMSampleBufferRef sb) {
    Ctx *c = opaque;
    int i = (int)(intptr_t)ref - 1;
    if (err || !sb || i < 0 || i >= N || (flags & kVTEncodeInfo_FrameDropped)) { c->errors++; return; }
    c->samples++;
    CMTime pts = CMSampleBufferGetPresentationTimeStamp(sb), dur = CMSampleBufferGetDuration(sb);
    if (!CMTIME_IS_NUMERIC(pts) || CMTimeCompare(pts, c->expectedPTS[i])) c->badPTS++;
    if (!CMTIME_IS_NUMERIC(dur) || CMTimeCompare(dur, c->expectedDur[i])) c->badDuration++;
    NSArray *ar = (__bridge NSArray *)CMSampleBufferGetSampleAttachmentsArray(sb, false);
    c->keys[i] = (!ar.count || ![ar[0][(__bridge NSString *)kCMSampleAttachmentKey_NotSync] boolValue]);
    CMFormatDescriptionRef fmt = CMSampleBufferGetFormatDescription(sb);
    if (!i) {
        NSDictionary *ext = (__bridge NSDictionary *)CMFormatDescriptionGetExtensions(fmt);
        c->full = [ext[(__bridge NSString *)kCMFormatDescriptionExtension_FullRangeVideo] boolValue];
        NSString *cp = ext[(__bridge NSString *)kCMFormatDescriptionExtension_ColorPrimaries];
        snprintf(c->color, 64, "%s", cp ? cp.UTF8String : "none");
    }
    int n = 0; size_t count = 0;
    OSStatus st = c->hevc
        ? CMVideoFormatDescriptionGetHEVCParameterSetAtIndex(fmt, 0, NULL, NULL, &count, &n)
        : CMVideoFormatDescriptionGetH264ParameterSetAtIndex(fmt, 0, NULL, NULL, &count, &n);
    if (st || n < 1 || n > 4) { c->headers++; return; }
    CMBlockBufferRef bb = CMSampleBufferGetDataBuffer(sb);
    size_t len = CMBlockBufferGetDataLength(bb);
    NSMutableData *a = [NSMutableData dataWithLength:len];
    uint8_t *p = a.mutableBytes;
    if (!len || CMBlockBufferCopyDataBytes(bb, 0, len, p)) { c->errors++; return; }
    c->bytes += len;
    c->frameBytes[i] = (int)len;
    CC_SHA256(p, (CC_LONG)len, c->digest[i]);
    for (size_t j = 0; j < len;) {
        if (len - j < (size_t)n) { c->badNAL++; break; }
        uint32_t sz = 0;
        for (int k = 0; k < n; k++) sz = sz * 256 + p[j++];
        if (!sz || sz > len - j) { c->badNAL++; break; }
        int typ = c->hevc ? ((p[j] >> 1) & 63) : (p[j] & 31);
        if (c->hevc ? (typ >= 16 && typ <= 21) : (typ == 5)) c->idr[i] = 1;
        j += sz;
    }
    c->disagree += (c->keys[i] != c->idr[i]);
}

static int prop(VTCompressionSessionRef s, CFStringRef k, id v) {
    return VTSessionSetProperty(s, k, (__bridge CFTypeRef)v);
}

static void encode_loop(VTCompressionSessionRef s, Ctx *c, int test, int fpsNum, int vfr_disc) {
    for (int i = 0; i < N; i++) @autoreleasepool {
        if (test == 4 && i == 15) prop(s, K(MaxKeyFrameInterval), @5);
        CMTime pts, dur;
        if (!vfr_disc) {
            pts = CMTimeMake(fpsNum + i, fpsNum);
            dur = CMTimeMake(1, fpsNum);
        } else {
            // VFR with forward jump at i=18 (+0.8s) and backward discontinuity at i=42
            if (i < 18) pts = CMTimeMake(i * 100, 1000);
            else if (i < 42) pts = CMTimeMake(1800 + 800 + (i - 18) * 100, 1000);
            else pts = CMTimeMake((i - 42) * 100, 1000);
            dur = CMTimeMake(100, 1000);
        }
        c->expectedPTS[i] = pts;
        c->expectedDur[i] = dur;

        CVPixelBufferRef pb = NULL;
        NSDictionary *attr = @{(__bridge NSString *)kCVPixelBufferIOSurfacePropertiesKey: @{}};
        if (CVPixelBufferCreate(NULL, W, H, kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange, (__bridge CFDictionaryRef)attr, &pb)) {
            c->errors++; break;
        }
        CVPixelBufferLockBaseAddress(pb, 0);
        for (int pl = 0; pl < 2; pl++) {
            uint8_t *p = CVPixelBufferGetBaseAddressOfPlane(pb, pl);
            size_t step = CVPixelBufferGetBytesPerRowOfPlane(pb, pl);
            for (int y = 0; y < (pl ? H / 2 : H); y++)
                for (int x = 0; x < W; x++) {
                    int b = (x + 4 * i) % W;
                    p[y * step + x] = pl ? (x % 2 ? 90 + (b / 16) % 80 : 150 - y % 48)
                                         : 16 + ((b / 2 + y + (b ^ y) % 19 + 35 * ((b / 32 + y / 32) & 1)) % 220);
                }
        }
        CVPixelBufferUnlockBaseAddress(pb, 0);
        NSDictionary *options = (test == 5 && (i == 7 || i == 29 || i == 61))
            ? @{(__bridge NSString *)kVTEncodeFrameOptionKey_ForceKeyFrame: @YES} : nil;
        int rc = VTCompressionSessionEncodeFrame(s, pb, pts, dur, (__bridge CFDictionaryRef)options, (void *)(intptr_t)(i + 1), NULL);
        CVPixelBufferRelease(pb);
        if (rc) { c->errors++; break; }
    }
}

static int run_case(int hevc, int test) {
    @autoreleasepool {
        Ctx c = {.hevc = hevc};
        VTCompressionSessionRef s = NULL;
        NSDictionary *spec = @{(__bridge NSString *)kVTVideoEncoderSpecification_RequireHardwareAcceleratedVideoEncoder: @YES};
        int rc = VTCompressionSessionCreate(NULL, W, H, hevc ? kCMVideoCodecType_HEVC : kCMVideoCodecType_H264,
                                            (__bridge CFDictionaryRef)spec, NULL, NULL, receive, &c, &s);
        if (rc || !s) { printf("create_fail %d %d %d\n", hevc, test, rc); return 1; }
        CFTypeRef eid = NULL;
        VTSessionCopyProperty(s, CFSTR("EncoderID"), NULL, &eid);
        const char *eidStr = eid ? [(__bridge NSString *)eid UTF8String] : "none";

        int fps = 30, vfr = 0;
        prop(s, K(AllowFrameReordering), @NO);
        if (test == 11) { fps = 24; prop(s, K(ExpectedFrameRate), @24); prop(s, K(MaxKeyFrameIntervalDuration), @0.5); }
        else if (test == 12) { fps = 60; prop(s, K(ExpectedFrameRate), @60); prop(s, K(MaxKeyFrameIntervalDuration), @0.5); }
        else if (test == 13) { fps = 10; vfr = 1; prop(s, K(ExpectedFrameRate), @10); prop(s, K(MaxKeyFrameIntervalDuration), @0.5); }
        else { prop(s, K(ExpectedFrameRate), @30); }

        if (test == 1 || test == 3 || test == 4) prop(s, K(MaxKeyFrameInterval), @(test == 1 ? 12 : 45));
        if (test == 2 || test == 3) prop(s, K(MaxKeyFrameIntervalDuration), @0.4);
        if (test == 6 || test == 7 || test == 8) prop(s, K(Quality), @(test == 7 ? 0.95 : 0.1));
        if (test == 9 || test == 10) prop(s, K(AverageBitRate), @(test == 9 ? 200000 : 3000000));

        VTCompressionSessionPrepareToEncodeFrames(s);
        encode_loop(s, &c, test, fps, vfr);
        VTCompressionSessionCompleteFrames(s, kCMTimeInvalid);
        VTCompressionSessionInvalidate(s);
        CFRelease(s);
        if (eid) CFRelease(eid);

        printf("codec=%s case=%d eid=%s encoded=%d errors=%d badPTS=%d badDur=%d badNAL=%d disagree=%d bytes=%llu sync=",
               hevc ? "hevc" : "h264", test, eidStr, c.samples, c.errors, c.badPTS, c.badDuration, c.badNAL, c.disagree, c.bytes);
        for (int i = 0; i < N; i++) if (c.keys[i]) printf("%d,", i);
        printf("\n");
        return (c.samples != N || c.errors || c.badPTS || c.badDuration || c.badNAL || c.disagree) ? 1 : 0;
    }
}

static int run_prop_checks(int hevc) {
    @autoreleasepool {
        VTCompressionSessionRef s = NULL;
        NSDictionary *spec = @{(__bridge NSString *)kVTVideoEncoderSpecification_RequireHardwareAcceleratedVideoEncoder: @YES};
        int rc = VTCompressionSessionCreate(NULL, W, H, hevc ? kCMVideoCodecType_HEVC : kCMVideoCodecType_H264,
                                            (__bridge CFDictionaryRef)spec, NULL, NULL, NULL, NULL, &s);
        if (rc || !s) return 1;
        int rc_q1 = prop(s, K(Quality), @0.1);
        CFTypeRef qref = NULL;
        int rc_qc1 = VTSessionCopyProperty(s, K(Quality), NULL, &qref);
        double qv1 = qref ? [(__bridge NSNumber *)qref doubleValue] : -1.0;
        if (qref) CFRelease(qref);
        int rc_q2 = prop(s, K(Quality), @0.95);
        qref = NULL;
        int rc_qc2 = VTSessionCopyProperty(s, K(Quality), NULL, &qref);
        double qv2 = qref ? [(__bridge NSNumber *)qref doubleValue] : -1.0;
        if (qref) CFRelease(qref);
        int rc_qbad = prop(s, K(Quality), @1.5);
        int rc_unk_s = prop(s, CFSTR("BogusUnsupportedKey"), @123);
        CFTypeRef uref = NULL;
        int rc_unk_c = VTSessionCopyProperty(s, CFSTR("BogusUnsupportedKey"), NULL, &uref);
        VTCompressionSessionInvalidate(s);
        CFRelease(s);
        printf("PROPS codec=%s rc_q=(%d,%d) q_readback=(%.3f,%.3f) rc_qbad=%d rc_unk=(%d,%d)\n",
               hevc ? "hevc" : "h264", rc_q1, rc_qc1, qv1, qv2, rc_qbad, rc_unk_s, rc_unk_c);
        if (rc_q1 || rc_qc1 || rc_q2 || rc_qc2) return 1;
        if (fabs(qv1 - 0.1) > 0.01 || fabs(qv2 - 0.95) > 0.01) return 1;
        if (rc_qbad == 0 || rc_unk_s == 0 || rc_unk_c == 0) return 1;
        return 0;
    }
}

int main(int argc, char **argv) {
    @autoreleasepool {
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) return 3;
        int fails = 0;
        for (int h = 0; h <= 1; h++) {
            fails += run_prop_checks(h);
            uint64_t qLowBytes = 0, qHighBytes = 0;
            for (int t = 0; t <= 13; t++) {
                fails += run_case(h, t);
            }
            // Also check Q=0.1 vs Q=0.95 byte ordering directly
            Ctx cl = {.hevc = h}, ch = {.hevc = h};
            for (int m = 0; m < 2; m++) {
                Ctx *cp = m ? &ch : &cl;
                VTCompressionSessionRef s = NULL;
                NSDictionary *spec = @{(__bridge NSString *)kVTVideoEncoderSpecification_RequireHardwareAcceleratedVideoEncoder: @YES};
                VTCompressionSessionCreate(NULL, W, H, h ? kCMVideoCodecType_HEVC : kCMVideoCodecType_H264,
                                           (__bridge CFDictionaryRef)spec, NULL, NULL, receive, cp, &s);
                prop(s, K(AllowFrameReordering), @NO);
                prop(s, K(ExpectedFrameRate), @30);
                prop(s, K(Quality), @(m ? 0.95 : 0.1));
                VTCompressionSessionPrepareToEncodeFrames(s);
                encode_loop(s, cp, 6, 30, 0);
                VTCompressionSessionCompleteFrames(s, kCMTimeInvalid);
                VTCompressionSessionInvalidate(s);
                CFRelease(s);
            }
            qLowBytes = cl.bytes; qHighBytes = ch.bytes;
            printf("QUALITY_SIZE_CHECK codec=%s q0.1_bytes=%llu q0.95_bytes=%llu ratio=%.2fx\n",
                   h ? "hevc" : "h264", qLowBytes, qHighBytes, qLowBytes ? (double)qHighBytes / qLowBytes : 0.0);
            if (!(qHighBytes > qLowBytes * 2)) fails++;
        }
        printf("VT_V2_V3_SUMMARY fails=%d\n", fails);
        return fails == 0 ? 0 : 1;
    }
}
