/*
 * v9_h264_vt.c - VideoToolbox hardware H.264 encoder plugin backed by Gen12 VCS0 VDEnc.
 *
 * Registers an in-process H.264 ('avc1') hardware encoder via VTRegisterVideoEncoderWithInfo,
 * using the same CMBaseObject + VTVideoEncoderClass SPI pattern proven in V9AV1 / nvencvt.
 * Zero kernel changes, zero RCS usage, zero HuC dependency; low-latency IDR+P for video calls.
 */
#include <CoreFoundation/CoreFoundation.h>
#include <CoreMedia/CoreMedia.h>
#include <CoreVideo/CoreVideo.h>
#include <VideoToolbox/VideoToolbox.h>
#include <math.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct CMBaseProtocolVTable CMBaseProtocolVTable;
typedef struct CMBaseProtocolTable CMBaseProtocolTable;
#include "spi/CMBaseObjectSPI.h"

#include "v9_h264_vdenc.h"

typedef CMBaseObjectRef VTVideoEncoderRef;
typedef void *VTEncoderSessionRef;
typedef void *VTEncoderFrameRef;

extern CMBaseClassID VTVideoEncoderGetClassID(void);
extern OSStatus VTRegisterVideoEncoderWithInfo(FourCharCode, CFDictionaryRef, void *);
extern OSStatus VTEncoderSessionEmitEncodedFrame(VTEncoderSessionRef, VTEncoderFrameRef,
                                                 OSStatus, VTEncodeInfoFlags, CMSampleBufferRef);
extern OSStatus VTEncoderSessionSetPixelBufferAttributes(VTEncoderSessionRef, CFDictionaryRef);

#pragma pack(push, 4)
typedef struct {
    uint32_t version;
    OSStatus (*startSession)(VTVideoEncoderRef, VTEncoderSessionRef, CMVideoDimensions);
    OSStatus (*encodeFrame)(VTVideoEncoderRef, VTEncoderFrameRef, CVImageBufferRef,
                            CMTime, CMTime, CFDictionaryRef, VTEncodeInfoFlags *);
    OSStatus (*completeFrames)(VTVideoEncoderRef, CMTime);
    OSStatus (*copySupportedPropertyDictionary)(VTVideoEncoderRef, CFDictionaryRef *);
    void *reserved[8];
} EncoderClass;
#pragma pack(pop)

typedef struct {
    CMBaseVTable base;
    const EncoderClass *encoderClass;
} EncoderVTable;

#define V9H264_ENCODER_ID   "org.local.k3502za.videoencoder.h264.vdenc"
#define V9H264_ENCODER_NAME "Intel Iris Xe VDEnc H.264 (HW)"

typedef struct {
    pthread_mutex_t lock;
    VTEncoderSessionRef session;
    CMVideoDimensions dims;
    V9H264Enc *enc;
    CMVideoFormatDescriptionRef fmt;

    uint32_t bitrate_bps;
    int      bitrate_set;
    uint32_t fps_num;
    uint32_t keyint;
    int      keyint_set;
    double   keyint_sec;
    double   quality;
    int      quality_set;
    int      real_time;
    int      allow_reorder;
    int      allow_temporal;
    int      speed_over_quality;
    int      max_frame_delay;
    uint32_t frames_encoded;
    uint32_t frames_since_idr;
    CMTime   last_idr_pts;
    int      has_last_idr_pts;

    uint8_t  profile_idc;
    uint8_t  entropy_mode;
    CFArrayRef  data_rate_limits;
    CFStringRef color_primaries;
    CFStringRef transfer_function;
    CFStringRef ycbcr_matrix;
} V9VTState;

static inline int qp_from_quality(double q) {
    if (q < 0.0) q = 0.0;
    if (q > 1.0) q = 1.0;
    int qp = (int)llround(48.0 - q * 34.0);
    if (qp < 14) qp = 14;
    if (qp > 48) qp = 48;
    return qp;
}

static inline V9VTState *vt_state(VTVideoEncoderRef e) {
    return *(V9VTState **)CMBaseObjectGetDerivedStorage(e);
}

static CFArrayRef g_supported_profiles = NULL;
static pthread_once_t g_profiles_once = PTHREAD_ONCE_INIT;

static void init_supported_profiles(void) {
    const void *p[] = {
        kVTProfileLevel_H264_Baseline_AutoLevel,
        kVTProfileLevel_H264_Baseline_3_0,
        kVTProfileLevel_H264_Baseline_3_1,
        kVTProfileLevel_H264_Baseline_3_2,
        kVTProfileLevel_H264_Baseline_4_0,
        kVTProfileLevel_H264_Baseline_4_1,
        kVTProfileLevel_H264_Baseline_4_2,
        kVTProfileLevel_H264_Baseline_5_0,
        kVTProfileLevel_H264_Baseline_5_1,
        kVTProfileLevel_H264_Baseline_5_2,
        kVTProfileLevel_H264_ConstrainedBaseline_AutoLevel,
        kVTProfileLevel_H264_Main_AutoLevel,
        kVTProfileLevel_H264_Main_3_0,
        kVTProfileLevel_H264_Main_3_1,
        kVTProfileLevel_H264_Main_3_2,
        kVTProfileLevel_H264_Main_4_0,
        kVTProfileLevel_H264_Main_4_1,
        kVTProfileLevel_H264_Main_4_2,
        kVTProfileLevel_H264_Main_5_0,
        kVTProfileLevel_H264_Main_5_1,
        kVTProfileLevel_H264_Main_5_2,
        kVTProfileLevel_H264_High_AutoLevel,
        kVTProfileLevel_H264_High_3_0,
        kVTProfileLevel_H264_High_3_1,
        kVTProfileLevel_H264_High_3_2,
        kVTProfileLevel_H264_High_4_0,
        kVTProfileLevel_H264_High_4_1,
        kVTProfileLevel_H264_High_4_2,
        kVTProfileLevel_H264_High_5_0,
        kVTProfileLevel_H264_High_5_1,
        kVTProfileLevel_H264_High_5_2,
    };
    g_supported_profiles = CFArrayCreate(kCFAllocatorDefault, p, (CFIndex)(sizeof(p) / sizeof(p[0])),
                                         &kCFTypeArrayCallBacks);
}

static CFArrayRef supported_profiles(void) {
    pthread_once(&g_profiles_once, init_supported_profiles);
    return g_supported_profiles;
}

static CFDictionaryRef g_supported_props = NULL;
static pthread_once_t g_props_once = PTHREAD_ONCE_INIT;

static void init_supported_properties_dict(void) {
    CFMutableDictionaryRef m = CFDictionaryCreateMutable(
        kCFAllocatorDefault, 0, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    CFDictionaryRef rw = CFDictionaryCreate(
        kCFAllocatorDefault,
        (const void *[]){ kVTPropertyReadWriteStatusKey },
        (const void *[]){ kVTPropertyReadWriteStatus_ReadWrite },
        1, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    CFDictionaryRef ro = CFDictionaryCreate(
        kCFAllocatorDefault,
        (const void *[]){ kVTPropertyReadWriteStatusKey },
        (const void *[]){ kVTPropertyReadWriteStatus_ReadOnly },
        1, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);

    const CFStringRef rw_keys[] = {
        kVTCompressionPropertyKey_AverageBitRate,
        kVTCompressionPropertyKey_DataRateLimits,
        kVTCompressionPropertyKey_ExpectedFrameRate,
        kVTCompressionPropertyKey_MaxKeyFrameInterval,
        kVTCompressionPropertyKey_MaxKeyFrameIntervalDuration,
        kVTCompressionPropertyKey_AllowFrameReordering,
        kVTCompressionPropertyKey_RealTime,
        kVTCompressionPropertyKey_ProfileLevel,
        kVTCompressionPropertyKey_H264EntropyMode,
        kVTCompressionPropertyKey_Quality,
        kVTCompressionPropertyKey_MaxFrameDelayCount,
        kVTCompressionPropertyKey_AllowTemporalCompression,
        kVTCompressionPropertyKey_PrioritizeEncodingSpeedOverQuality,
        kVTCompressionPropertyKey_ColorPrimaries,
        kVTCompressionPropertyKey_TransferFunction,
        kVTCompressionPropertyKey_YCbCrMatrix,
    };
    for (size_t i = 0; i < sizeof(rw_keys) / sizeof(rw_keys[0]); i++) {
        CFDictionarySetValue(m, rw_keys[i], rw);
    }
    CFDictionarySetValue(m, kVTCompressionPropertyKey_UsingHardwareAcceleratedVideoEncoder, ro);
    CFDictionarySetValue(m, CFSTR("EncoderID"), ro);
    CFRelease(rw);
    CFRelease(ro);
    g_supported_props = m;
}

static CFDictionaryRef supported_properties_dict(void) {
    pthread_once(&g_props_once, init_supported_properties_dict);
    return g_supported_props;
}

static uint8_t map_color_primaries(CFStringRef cp) {
    if (!cp) return 2;
    if (CFEqual(cp, kCVImageBufferColorPrimaries_ITU_R_709_2)) return 1;
    if (CFEqual(cp, kCVImageBufferColorPrimaries_EBU_3213))    return 5;
    if (CFEqual(cp, kCVImageBufferColorPrimaries_SMPTE_C))     return 6;
    if (CFEqual(cp, kCVImageBufferColorPrimaries_ITU_R_2020))  return 9;
    if (CFEqual(cp, kCVImageBufferColorPrimaries_DCI_P3))      return 11;
    if (CFEqual(cp, kCVImageBufferColorPrimaries_P3_D65))      return 12;
    return 2;
}

static uint8_t map_transfer_function(CFStringRef tf) {
    if (!tf) return 2;
    if (CFEqual(tf, kCVImageBufferTransferFunction_ITU_R_709_2))      return 1;
    if (CFEqual(tf, kCVImageBufferTransferFunction_SMPTE_240M_1995))  return 7;
    if (CFEqual(tf, kCVImageBufferTransferFunction_Linear))           return 8;
    if (CFEqual(tf, kCVImageBufferTransferFunction_sRGB))             return 13;
    if (CFEqual(tf, kCVImageBufferTransferFunction_ITU_R_2020))       return 14;
    if (CFEqual(tf, kCVImageBufferTransferFunction_SMPTE_ST_2084_PQ)) return 16;
    if (CFEqual(tf, kCVImageBufferTransferFunction_ITU_R_2100_HLG))   return 18;
    return 2;
}

static uint8_t map_ycbcr_matrix(CFStringRef mx) {
    if (!mx) return 2;
    if (CFEqual(mx, kCVImageBufferYCbCrMatrix_ITU_R_709_2))     return 1;
    if (CFEqual(mx, kCVImageBufferYCbCrMatrix_ITU_R_601_4))     return 6;
    if (CFEqual(mx, kCVImageBufferYCbCrMatrix_SMPTE_240M_1995)) return 7;
    if (CFEqual(mx, kCVImageBufferYCbCrMatrix_ITU_R_2020))      return 9;
    return 2;
}

static CFStringRef resolve_color_str(CFStringRef session_val, CVPixelBufferRef pb,
                                     CFStringRef pb_key, CFStringRef fallback,
                                     CFTypeRef *copied_out) {
    *copied_out = NULL;
    if (session_val) return session_val;
    if (pb) {
        CFTypeRef att = CVBufferCopyAttachment(pb, pb_key, NULL);
        if (att) {
            if (CFGetTypeID(att) == CFStringGetTypeID()) {
                *copied_out = att;
                return (CFStringRef)att;
            }
            CFRelease(att);
        }
    }
    return fallback;
}

static uint8_t parse_profile_idc(CFStringRef prof) {
    if (!prof) return 100;
    if (CFStringFind(prof, CFSTR("Baseline"), 0).location != kCFNotFound) return 66;
    if (CFStringFind(prof, CFSTR("Main"), 0).location != kCFNotFound) return 77;
    if (CFStringFind(prof, CFSTR("High"), 0).location != kCFNotFound) return 100;
    return 100;
}

static int ensure_encoder_open(V9VTState *s, CVPixelBufferRef pb) {
    if (s->enc) return 0;

    OSType pixFmt = pb ? CVPixelBufferGetPixelFormatType(pb) : kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange;
    uint8_t full_range = (pixFmt == kCVPixelFormatType_420YpCbCr8BiPlanarFullRange) ? 1 : 0;

    int is_hd = (s->dims.height >= 720);
    CFTypeRef att_cp = NULL, att_tf = NULL, att_mx = NULL;
    CFStringRef cp = resolve_color_str(
        s->color_primaries, pb, kCVImageBufferColorPrimariesKey,
        is_hd ? kCVImageBufferColorPrimaries_ITU_R_709_2 : kCVImageBufferColorPrimaries_SMPTE_C, &att_cp);
    CFStringRef tf = resolve_color_str(
        s->transfer_function, pb, kCVImageBufferTransferFunctionKey,
        kCVImageBufferTransferFunction_ITU_R_709_2, &att_tf);
    CFStringRef mx = resolve_color_str(
        s->ycbcr_matrix, pb, kCVImageBufferYCbCrMatrixKey,
        is_hd ? kCVImageBufferYCbCrMatrix_ITU_R_709_2 : kCVImageBufferYCbCrMatrix_ITU_R_601_4, &att_mx);

    V9H264EncConfig cfg;
    memset(&cfg, 0, sizeof(cfg));
    cfg.width = (uint32_t)s->dims.width;
    cfg.height = (uint32_t)s->dims.height;
    cfg.fps_num = s->fps_num ? s->fps_num : 30;
    cfg.fps_den = 1;
    cfg.bitrate_bps = s->bitrate_bps;
    // VT layer enforces both frame-count and timestamp-duration keyframe limits cleanly
    cfg.keyint = 0;
    cfg.init_qp = (!s->bitrate_set && s->quality_set) ? qp_from_quality(s->quality) : 26;
    cfg.profile_idc = s->profile_idc ? s->profile_idc : 100;
    cfg.entropy_mode = s->entropy_mode;
    cfg.color_primaries = map_color_primaries(cp);
    cfg.transfer_characteristics = map_transfer_function(tf);
    cfg.matrix_coeffs = map_ycbcr_matrix(mx);
    cfg.video_full_range_flag = full_range;
    cfg.color_desc_present = 1;

    s->enc = v9_h264_enc_create(&cfg);
    if (!s->enc) {
        if (att_cp) CFRelease(att_cp);
        if (att_tf) CFRelease(att_tf);
        if (att_mx) CFRelease(att_mx);
        return -1;
    }

    const uint8_t *sps = NULL, *pps = NULL;
    size_t sps_len = 0, pps_len = 0;
    v9_h264_enc_get_sps_pps(s->enc, &sps, &sps_len, &pps, &pps_len);
    const uint8_t *ptrs[2] = { sps, pps };
    size_t sizes[2] = { sps_len, pps_len };
    CMVideoFormatDescriptionRef tmp_fmt = NULL;
    OSStatus st = CMVideoFormatDescriptionCreateFromH264ParameterSets(
        kCFAllocatorDefault, 2, ptrs, sizes, 4, &tmp_fmt);
    if (st == noErr && tmp_fmt) {
        CFDictionaryRef base_ext = CMFormatDescriptionGetExtensions(tmp_fmt);
        CFMutableDictionaryRef ext = base_ext
            ? CFDictionaryCreateMutableCopy(kCFAllocatorDefault, 0, base_ext)
            : CFDictionaryCreateMutable(kCFAllocatorDefault, 0,
                                        &kCFTypeDictionaryKeyCallBacks,
                                        &kCFTypeDictionaryValueCallBacks);
        if (ext) {
            if (cp) CFDictionarySetValue(ext, kCMFormatDescriptionExtension_ColorPrimaries, cp);
            if (tf) CFDictionarySetValue(ext, kCMFormatDescriptionExtension_TransferFunction, tf);
            if (mx) CFDictionarySetValue(ext, kCMFormatDescriptionExtension_YCbCrMatrix, mx);
            CFDictionarySetValue(ext, kCMFormatDescriptionExtension_FullRangeVideo,
                                 full_range ? kCFBooleanTrue : kCFBooleanFalse);
            OSStatus st2 = CMVideoFormatDescriptionCreate(
                kCFAllocatorDefault, kCMVideoCodecType_H264,
                s->dims.width, s->dims.height, ext, &s->fmt);
            CFRelease(ext);
            if (st2 != noErr || !s->fmt) {
                s->fmt = tmp_fmt;
                tmp_fmt = NULL;
            }
        } else {
            s->fmt = tmp_fmt;
            tmp_fmt = NULL;
        }
        if (tmp_fmt) CFRelease(tmp_fmt);
    }
    if (att_cp) CFRelease(att_cp);
    if (att_tf) CFRelease(att_tf);
    if (att_mx) CFRelease(att_mx);
    if (st != noErr || !s->fmt) {
        v9_h264_enc_destroy(s->enc);
        s->enc = NULL;
        return -2;
    }
    return 0;
}

static OSStatus e_startSession(VTVideoEncoderRef e, VTEncoderSessionRef session, CMVideoDimensions dims) {
    V9VTState *s = vt_state(e);
    if (dims.width < 64 || dims.height < 64 || dims.width > 4096 || dims.height > 2304) {
        return kVTParameterErr;
    }
    pthread_mutex_lock(&s->lock);
    s->session = session;
    s->dims = dims;
    pthread_mutex_unlock(&s->lock);

    // Request NV12 pixel buffers from VideoToolbox (auto-converts BGRA/UYVY if needed)
    int32_t pf_v = kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange;
    int32_t pf_f = kCVPixelFormatType_420YpCbCr8BiPlanarFullRange;
    CFNumberRef n_v = CFNumberCreate(kCFAllocatorDefault, kCFNumberSInt32Type, &pf_v);
    CFNumberRef n_f = CFNumberCreate(kCFAllocatorDefault, kCFNumberSInt32Type, &pf_f);
    const void *pfs[2] = { n_v, n_f };
    CFArrayRef pf_arr = CFArrayCreate(kCFAllocatorDefault, pfs, 2, &kCFTypeArrayCallBacks);
    CFNumberRef n_w = CFNumberCreate(kCFAllocatorDefault, kCFNumberSInt32Type, &dims.width);
    CFNumberRef n_h = CFNumberCreate(kCFAllocatorDefault, kCFNumberSInt32Type, &dims.height);
    const void *ak[] = {
        kCVPixelBufferPixelFormatTypeKey,
        kCVPixelBufferWidthKey,
        kCVPixelBufferHeightKey
    };
    const void *av[] = { pf_arr, n_w, n_h };
    CFDictionaryRef attrs = CFDictionaryCreate(kCFAllocatorDefault, ak, av, 3,
                                               &kCFTypeDictionaryKeyCallBacks,
                                               &kCFTypeDictionaryValueCallBacks);
    OSStatus st = session ? VTEncoderSessionSetPixelBufferAttributes(session, attrs) : kVTParameterErr;
    CFRelease(attrs);
    CFRelease(n_w);
    CFRelease(n_h);
    CFRelease(pf_arr);
    CFRelease(n_v);
    CFRelease(n_f);
    return st;
}

static OSStatus e_encodeFrame(VTVideoEncoderRef e, VTEncoderFrameRef frame, CVImageBufferRef img,
                              CMTime pts, CMTime dur, CFDictionaryRef frameProps,
                              VTEncodeInfoFlags *infoFlagsOut) {
    V9VTState *s = vt_state(e);
    if (infoFlagsOut) *infoFlagsOut = 0;

    int force_idr = 0;
    if (frameProps) {
        CFBooleanRef fk = (CFBooleanRef)CFDictionaryGetValue(frameProps, kVTEncodeFrameOptionKey_ForceKeyFrame);
        if (fk && CFGetTypeID(fk) == CFBooleanGetTypeID() && CFBooleanGetValue(fk)) {
            force_idr = 1;
        }
    }

    CVPixelBufferRef pb = (CVPixelBufferRef)img;
    if (!pb) {
        pthread_mutex_lock(&s->lock);
        VTEncoderSessionRef ses = s->session;
        pthread_mutex_unlock(&s->lock);
        if (ses) VTEncoderSessionEmitEncodedFrame(ses, frame, kVTParameterErr, 0, NULL);
        return kVTParameterErr;
    }
    OSType pixFmt = CVPixelBufferGetPixelFormatType(pb);
    if (pixFmt != kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange &&
        pixFmt != kCVPixelFormatType_420YpCbCr8BiPlanarFullRange) {
        pthread_mutex_lock(&s->lock);
        VTEncoderSessionRef ses = s->session;
        pthread_mutex_unlock(&s->lock);
        if (ses) VTEncoderSessionEmitEncodedFrame(ses, frame, kVTPixelTransferNotSupportedErr, 0, NULL);
        return kVTPixelTransferNotSupportedErr;
    }

    pthread_mutex_lock(&s->lock);
    VTEncoderSessionRef ses = s->session;
    if (s->dims.width <= 0 || s->dims.height <= 0 ||
        CVPixelBufferGetPlaneCount(pb) < 2 ||
        CVPixelBufferGetWidth(pb) < (size_t)s->dims.width ||
        CVPixelBufferGetHeight(pb) < (size_t)s->dims.height ||
        CVPixelBufferGetWidthOfPlane(pb, 0) < (size_t)s->dims.width ||
        CVPixelBufferGetHeightOfPlane(pb, 0) < (size_t)s->dims.height ||
        CVPixelBufferGetWidthOfPlane(pb, 1) < (size_t)((s->dims.width + 1) / 2) ||
        CVPixelBufferGetHeightOfPlane(pb, 1) < (size_t)(s->dims.height / 2)) {
        pthread_mutex_unlock(&s->lock);
        if (ses) VTEncoderSessionEmitEncodedFrame(ses, frame, kVTParameterErr, 0, NULL);
        return kVTParameterErr;
    }
    if (ensure_encoder_open(s, pb) != 0) {
        pthread_mutex_unlock(&s->lock);
        if (ses) VTEncoderSessionEmitEncodedFrame(ses, frame, kVTVideoEncoderMalfunctionErr, 0, NULL);
        return kVTVideoEncoderMalfunctionErr;
    }

    uint32_t eff_keyint = (s->keyint_set || s->keyint_sec > 0.0) ? s->keyint : 60u;
    if (s->frames_encoded == 0 || !s->allow_temporal) {
        force_idr = 1;
    } else {
        if (eff_keyint > 0 && s->frames_since_idr >= eff_keyint) {
            force_idr = 1;
        }
        if (s->keyint_sec > 0.0 && s->has_last_idr_pts &&
            CMTIME_IS_NUMERIC(s->last_idr_pts) && CMTIME_IS_NUMERIC(pts)) {
            double dt = CMTimeGetSeconds(CMTimeSubtract(pts, s->last_idr_pts));
            if (dt >= s->keyint_sec - 1e-5 || dt < -1e-5) {
                force_idr = 1;
            }
        }
    }

    CVReturn lret = CVPixelBufferLockBaseAddress(pb, kCVPixelBufferLock_ReadOnly);
    if (lret != kCVReturnSuccess) {
        pthread_mutex_unlock(&s->lock);
        if (ses) VTEncoderSessionEmitEncodedFrame(ses, frame, kVTVideoEncoderMalfunctionErr, 0, NULL);
        return kVTVideoEncoderMalfunctionErr;
    }
    const uint8_t *y_ptr = (const uint8_t *)CVPixelBufferGetBaseAddressOfPlane(pb, 0);
    size_t y_stride_sz = CVPixelBufferGetBytesPerRowOfPlane(pb, 0);
    const uint8_t *uv_ptr = (const uint8_t *)CVPixelBufferGetBaseAddressOfPlane(pb, 1);
    size_t uv_stride_sz = CVPixelBufferGetBytesPerRowOfPlane(pb, 1);
    size_t need_uv_row = (size_t)((s->dims.width + 1) & ~1);
    if (!y_ptr || !uv_ptr ||
        y_stride_sz < (size_t)s->dims.width || y_stride_sz > UINT32_MAX ||
        uv_stride_sz < need_uv_row || uv_stride_sz > UINT32_MAX) {
        CVPixelBufferUnlockBaseAddress(pb, kCVPixelBufferLock_ReadOnly);
        pthread_mutex_unlock(&s->lock);
        if (ses) VTEncoderSessionEmitEncodedFrame(ses, frame, kVTParameterErr, 0, NULL);
        return kVTParameterErr;
    }

    V9H264EncFrameOut fout;
    memset(&fout, 0, sizeof(fout));
    int rc = v9_h264_enc_encode_nv12(s->enc, y_ptr, (uint32_t)y_stride_sz, uv_ptr, (uint32_t)uv_stride_sz, force_idr, &fout);
    CVPixelBufferUnlockBaseAddress(pb, kCVPixelBufferLock_ReadOnly);

    if (rc != 0 || !fout.slice || fout.slice_len == 0) {
        pthread_mutex_unlock(&s->lock);
        if (ses) VTEncoderSessionEmitEncodedFrame(ses, frame, kVTVideoEncoderMalfunctionErr, 0, NULL);
        return kVTVideoEncoderMalfunctionErr;
    }

    // Wrap slice NAL as 4-byte length-prefixed AVCC CMBlockBuffer
    size_t avcc_len = 4 + fout.slice_len;
    CMBlockBufferRef bb = NULL;
    OSStatus st = CMBlockBufferCreateWithMemoryBlock(
        kCFAllocatorDefault, NULL, avcc_len, kCFAllocatorDefault,
        NULL, 0, avcc_len, kCMBlockBufferAssureMemoryNowFlag, &bb);
    if (st == noErr && bb) {
        uint8_t len_be[4] = {
            (uint8_t)((fout.slice_len >> 24) & 0xff),
            (uint8_t)((fout.slice_len >> 16) & 0xff),
            (uint8_t)((fout.slice_len >> 8) & 0xff),
            (uint8_t)(fout.slice_len & 0xff)
        };
        st = CMBlockBufferReplaceDataBytes(len_be, bb, 0, 4);
        if (st == noErr) st = CMBlockBufferReplaceDataBytes(fout.slice, bb, 4, fout.slice_len);
    }

    CMSampleBufferRef sb = NULL;
    if (st == noErr && bb) {
        CMSampleTimingInfo timing = { dur, pts, pts }; // no B-frames: dts == pts
        st = CMSampleBufferCreateReady(kCFAllocatorDefault, bb, s->fmt, 1, 1, &timing, 1, &avcc_len, &sb);
    }
    if (bb) CFRelease(bb);

    if (st == noErr && sb) {
        CFArrayRef attachments = CMSampleBufferGetSampleAttachmentsArray(sb, true);
        if (attachments && CFArrayGetCount(attachments) > 0) {
            CFMutableDictionaryRef att = (CFMutableDictionaryRef)CFArrayGetValueAtIndex(attachments, 0);
            if (fout.is_idr) {
                CFDictionarySetValue(att, kCMSampleAttachmentKey_NotSync, kCFBooleanFalse);
                CFDictionarySetValue(att, kCMSampleAttachmentKey_DependsOnOthers, kCFBooleanFalse);
            } else {
                CFDictionarySetValue(att, kCMSampleAttachmentKey_NotSync, kCFBooleanTrue);
                CFDictionarySetValue(att, kCMSampleAttachmentKey_DependsOnOthers, kCFBooleanTrue);
            }
        }
        s->frames_encoded++;
        if (fout.is_idr) {
            s->frames_since_idr = 1;
            if (CMTIME_IS_NUMERIC(pts)) {
                s->last_idr_pts = pts;
                s->has_last_idr_pts = 1;
            } else {
                s->has_last_idr_pts = 0;
            }
        } else {
            s->frames_since_idr++;
        }
    }

    pthread_mutex_unlock(&s->lock);

    if (ses) VTEncoderSessionEmitEncodedFrame(ses, frame, st, 0, (st == noErr) ? sb : NULL);
    if (sb) CFRelease(sb);
    return st;
}

static OSStatus e_completeFrames(VTVideoEncoderRef e, CMTime until) {
    (void)e; (void)until;
    return noErr; // Synchronous zero-delay encoding: every frame is emitted immediately
}

static OSStatus e_copySupported(VTVideoEncoderRef e, CFDictionaryRef *out) {
    (void)e;
    *out = CFRetain(supported_properties_dict());
    return noErr;
}

static OSStatus b_copyProperty(CMBaseObjectRef o, CFStringRef key, CFAllocatorRef al, void *out) {
    V9VTState *s = vt_state(o);
    (void)al;
    if (!key || !out) return kVTParameterErr;

    if (CFEqual(key, kVTCompressionPropertyKey_UsingHardwareAcceleratedVideoEncoder)) {
        *(CFTypeRef *)out = CFRetain(kCFBooleanTrue);
        return noErr;
    }
    if (CFEqual(key, CFSTR("EncoderID"))) {
        *(CFTypeRef *)out = CFRetain(CFSTR(V9H264_ENCODER_ID));
        return noErr;
    }
    if (CFEqual(key, kVTCompressionPropertyKey_AllowFrameReordering)) {
        *(CFTypeRef *)out = CFRetain(kCFBooleanFalse);
        return noErr;
    }

    // Hold s->lock while snapshotting and retaining mutable fields (fixes V1 race with setProperty/invalidate).
    if (!s) return kVTPropertyNotSupportedErr;
    OSStatus st = noErr;
    CFTypeRef val = NULL;
    pthread_mutex_lock(&s->lock);
    if (CFEqual(key, kVTCompressionPropertyKey_AverageBitRate)) {
        int32_t v = (int32_t)s->bitrate_bps;
        val = CFNumberCreate(kCFAllocatorDefault, kCFNumberSInt32Type, &v);
    } else if (CFEqual(key, kVTCompressionPropertyKey_RealTime)) {
        val = CFRetain(s->real_time ? kCFBooleanTrue : kCFBooleanFalse);
    } else if (CFEqual(key, kVTCompressionPropertyKey_H264EntropyMode)) {
        int cabac = (s->profile_idc != 66 && s->entropy_mode != 1);
        val = CFRetain(cabac ? kVTH264EntropyMode_CABAC : kVTH264EntropyMode_CAVLC);
    } else if (CFEqual(key, kVTCompressionPropertyKey_ExpectedFrameRate)) {
        double v = (double)(s->fps_num ? s->fps_num : 30u);
        val = CFNumberCreate(kCFAllocatorDefault, kCFNumberFloat64Type, &v);
    } else if (CFEqual(key, kVTCompressionPropertyKey_MaxKeyFrameInterval)) {
        uint32_t eff_ki = (s->keyint_set || s->keyint_sec > 0.0) ? s->keyint : 60u;
        int32_t v = (int32_t)eff_ki;
        val = CFNumberCreate(kCFAllocatorDefault, kCFNumberSInt32Type, &v);
    } else if (CFEqual(key, kVTCompressionPropertyKey_MaxKeyFrameIntervalDuration)) {
        double v = s->keyint_sec;
        val = CFNumberCreate(kCFAllocatorDefault, kCFNumberFloat64Type, &v);
    } else if (CFEqual(key, kVTCompressionPropertyKey_Quality)) {
        double v = s->quality_set ? s->quality : 0.5;
        val = CFNumberCreate(kCFAllocatorDefault, kCFNumberFloat64Type, &v);
    } else if (CFEqual(key, kVTCompressionPropertyKey_DataRateLimits)) {
        if (!s->data_rate_limits) st = kVTPropertyNotSupportedErr;
        else val = CFRetain(s->data_rate_limits);
    } else if (CFEqual(key, kVTCompressionPropertyKey_MaxFrameDelayCount)) {
        int32_t v = s->max_frame_delay;
        val = CFNumberCreate(kCFAllocatorDefault, kCFNumberSInt32Type, &v);
    } else if (CFEqual(key, kVTCompressionPropertyKey_AllowTemporalCompression)) {
        val = CFRetain(s->allow_temporal ? kCFBooleanTrue : kCFBooleanFalse);
    } else if (CFEqual(key, kVTCompressionPropertyKey_PrioritizeEncodingSpeedOverQuality)) {
        val = CFRetain(s->speed_over_quality ? kCFBooleanTrue : kCFBooleanFalse);
    } else if (CFEqual(key, kVTCompressionPropertyKey_ColorPrimaries) && s->color_primaries) {
        val = CFRetain(s->color_primaries);
    } else if (CFEqual(key, kVTCompressionPropertyKey_TransferFunction) && s->transfer_function) {
        val = CFRetain(s->transfer_function);
    } else if (CFEqual(key, kVTCompressionPropertyKey_YCbCrMatrix) && s->ycbcr_matrix) {
        val = CFRetain(s->ycbcr_matrix);
    } else {
        st = kVTPropertyNotSupportedErr;
    }
    pthread_mutex_unlock(&s->lock);
    if (st == noErr) *(CFTypeRef *)out = val;
    return st;
}

static OSStatus b_setProperty(CMBaseObjectRef o, CFStringRef key, CFTypeRef val) {
    V9VTState *s = vt_state(o);
    if (!key) return kVTParameterErr;

    OSStatus st = noErr;
    pthread_mutex_lock(&s->lock);
    if (CFEqual(key, kVTCompressionPropertyKey_AverageBitRate)) {
        if (!val || CFGetTypeID(val) != CFNumberGetTypeID()) { st = kVTParameterErr; goto done; }
        int64_t bps = 0;
        CFNumberGetValue((CFNumberRef)val, kCFNumberSInt64Type, &bps);
        if (bps < 0 || bps > (int64_t)UINT32_MAX) { st = kVTParameterErr; goto done; }
        s->bitrate_bps = (uint32_t)bps;
        s->bitrate_set = (bps > 0) ? 1 : 0;
        if (s->enc) {
            v9_h264_enc_set_bitrate(s->enc, s->bitrate_bps);
            if (!s->bitrate_set && s->quality_set) {
                v9_h264_enc_set_qp(s->enc, qp_from_quality(s->quality));
            }
        }
    } else if (CFEqual(key, kVTCompressionPropertyKey_DataRateLimits)) {
        if (val && CFGetTypeID(val) != CFArrayGetTypeID()) { st = kVTParameterErr; goto done; }
        if (s->data_rate_limits) CFRelease(s->data_rate_limits);
        s->data_rate_limits = val ? (CFArrayRef)CFRetain(val) : NULL;
        if (s->data_rate_limits && CFArrayGetCount(s->data_rate_limits) >= 2 && !s->bitrate_set) {
            CFTypeRef c0 = CFArrayGetValueAtIndex(s->data_rate_limits, 0);
            CFTypeRef c1 = CFArrayGetValueAtIndex(s->data_rate_limits, 1);
            if (c0 && c1 && CFGetTypeID(c0) == CFNumberGetTypeID() && CFGetTypeID(c1) == CFNumberGetTypeID()) {
                double bytes = 0.0, sec = 0.0;
                CFNumberGetValue((CFNumberRef)c0, kCFNumberFloat64Type, &bytes);
                CFNumberGetValue((CFNumberRef)c1, kCFNumberFloat64Type, &sec);
                if (isfinite(bytes) && isfinite(sec) && bytes > 0.0 && sec > 0.0) {
                    double rate = bytes * 8.0 / sec;
                    if (!isfinite(rate) || rate > (double)UINT32_MAX) rate = (double)UINT32_MAX;
                    s->bitrate_bps = (uint32_t)rate;
                    if (s->enc) v9_h264_enc_set_bitrate(s->enc, s->bitrate_bps);
                }
            }
        }
    } else if (CFEqual(key, kVTCompressionPropertyKey_ExpectedFrameRate)) {
        if (!val || CFGetTypeID(val) != CFNumberGetTypeID()) { st = kVTParameterErr; goto done; }
        double fps = 30.0;
        CFNumberGetValue((CFNumberRef)val, kCFNumberDoubleType, &fps);
        if (!isfinite(fps) || fps < 1.0 || fps > 240.0) { st = kVTParameterErr; goto done; }
        s->fps_num = (uint32_t)(fps + 0.5);
        if (s->enc) v9_h264_enc_set_fps(s->enc, s->fps_num, 1);
    } else if (CFEqual(key, kVTCompressionPropertyKey_MaxKeyFrameInterval)) {
        if (!val || CFGetTypeID(val) != CFNumberGetTypeID()) { st = kVTParameterErr; goto done; }
        int32_t ki = 0;
        CFNumberGetValue((CFNumberRef)val, kCFNumberSInt32Type, &ki);
        if (ki < 0) { st = kVTParameterErr; goto done; }
        s->keyint = (uint32_t)ki;
        s->keyint_set = 1;
    } else if (CFEqual(key, kVTCompressionPropertyKey_MaxKeyFrameIntervalDuration)) {
        if (!val || CFGetTypeID(val) != CFNumberGetTypeID()) { st = kVTParameterErr; goto done; }
        double sec = 0.0;
        CFNumberGetValue((CFNumberRef)val, kCFNumberDoubleType, &sec);
        if (!isfinite(sec) || sec < 0.0) { st = kVTParameterErr; goto done; }
        s->keyint_sec = sec;
    } else if (CFEqual(key, kVTCompressionPropertyKey_Quality)) {
        if (!val || CFGetTypeID(val) != CFNumberGetTypeID()) { st = kVTParameterErr; goto done; }
        double q = 0.5;
        CFNumberGetValue((CFNumberRef)val, kCFNumberFloat64Type, &q);
        if (!isfinite(q) || q < 0.0 || q > 1.0) { st = kVTParameterErr; goto done; }
        s->quality = q;
        s->quality_set = 1;
        if (s->enc && !s->bitrate_set) {
            v9_h264_enc_set_bitrate(s->enc, 0);
            v9_h264_enc_set_qp(s->enc, qp_from_quality(q));
        }
    } else if (CFEqual(key, kVTCompressionPropertyKey_RealTime)) {
        if (!val || CFGetTypeID(val) != CFBooleanGetTypeID()) { st = kVTParameterErr; goto done; }
        s->real_time = CFBooleanGetValue((CFBooleanRef)val) ? 1 : 0;
    } else if (CFEqual(key, kVTCompressionPropertyKey_AllowFrameReordering)) {
        if (!val || CFGetTypeID(val) != CFBooleanGetTypeID()) { st = kVTParameterErr; goto done; }
        s->allow_reorder = 0; // IDR+P low-delay profile does not emit B-frames
    } else if (CFEqual(key, kVTCompressionPropertyKey_MaxFrameDelayCount)) {
        if (!val || CFGetTypeID(val) != CFNumberGetTypeID()) { st = kVTParameterErr; goto done; }
        int32_t d = 0;
        CFNumberGetValue((CFNumberRef)val, kCFNumberSInt32Type, &d);
        s->max_frame_delay = d;
    } else if (CFEqual(key, kVTCompressionPropertyKey_AllowTemporalCompression)) {
        if (!val || CFGetTypeID(val) != CFBooleanGetTypeID()) { st = kVTParameterErr; goto done; }
        s->allow_temporal = CFBooleanGetValue((CFBooleanRef)val) ? 1 : 0;
    } else if (CFEqual(key, kVTCompressionPropertyKey_PrioritizeEncodingSpeedOverQuality)) {
        if (!val || CFGetTypeID(val) != CFBooleanGetTypeID()) { st = kVTParameterErr; goto done; }
        s->speed_over_quality = CFBooleanGetValue((CFBooleanRef)val) ? 1 : 0;
    } else if (CFEqual(key, kVTCompressionPropertyKey_ProfileLevel)) {
        if (!val || CFGetTypeID(val) != CFStringGetTypeID()) { st = kVTParameterErr; goto done; }
        s->profile_idc = parse_profile_idc((CFStringRef)val);
    } else if (CFEqual(key, kVTCompressionPropertyKey_H264EntropyMode)) {
        if (!val || CFGetTypeID(val) != CFStringGetTypeID()) { st = kVTParameterErr; goto done; }
        if (CFEqual(val, kVTH264EntropyMode_CAVLC)) {
            s->entropy_mode = 1;
        } else if (CFEqual(val, kVTH264EntropyMode_CABAC)) {
            s->entropy_mode = 2;
        } else {
            st = kVTParameterErr;
        }
    } else if (CFEqual(key, kVTCompressionPropertyKey_ColorPrimaries)) {
        if (val && CFGetTypeID(val) != CFStringGetTypeID()) { st = kVTParameterErr; goto done; }
        if (s->color_primaries) CFRelease(s->color_primaries);
        s->color_primaries = val ? (CFStringRef)CFRetain(val) : NULL;
    } else if (CFEqual(key, kVTCompressionPropertyKey_TransferFunction)) {
        if (val && CFGetTypeID(val) != CFStringGetTypeID()) { st = kVTParameterErr; goto done; }
        if (s->transfer_function) CFRelease(s->transfer_function);
        s->transfer_function = val ? (CFStringRef)CFRetain(val) : NULL;
    } else if (CFEqual(key, kVTCompressionPropertyKey_YCbCrMatrix)) {
        if (val && CFGetTypeID(val) != CFStringGetTypeID()) { st = kVTParameterErr; goto done; }
        if (s->ycbcr_matrix) CFRelease(s->ycbcr_matrix);
        s->ycbcr_matrix = val ? (CFStringRef)CFRetain(val) : NULL;
    } else {
        st = kVTPropertyNotSupportedErr;
    }
done:
    pthread_mutex_unlock(&s->lock);
    return st;
}

static OSStatus b_invalidate(CMBaseObjectRef o) {
    V9VTState *s = vt_state(o);
    if (!s) return noErr;
    pthread_mutex_lock(&s->lock);
    if (s->enc) {
        v9_h264_enc_destroy(s->enc);
        s->enc = NULL;
    }
    if (s->fmt) {
        CFRelease(s->fmt);
        s->fmt = NULL;
    }
    if (s->data_rate_limits) { CFRelease(s->data_rate_limits); s->data_rate_limits = NULL; }
    if (s->color_primaries) { CFRelease(s->color_primaries); s->color_primaries = NULL; }
    if (s->transfer_function) { CFRelease(s->transfer_function); s->transfer_function = NULL; }
    if (s->ycbcr_matrix) { CFRelease(s->ycbcr_matrix); s->ycbcr_matrix = NULL; }
    s->session = NULL; // R3-P1-E1: prevent post-invalidate callbacks/encodes
    s->frames_encoded = 0;
    s->frames_since_idr = 0;
    s->last_idr_pts = kCMTimeInvalid;
    s->has_last_idr_pts = 0;
    pthread_mutex_unlock(&s->lock);
    return noErr;
}

static void b_finalize(CMBaseObjectRef o) {
    V9VTState *s = vt_state(o);
    if (!s) return;
    b_invalidate(o);
    pthread_mutex_destroy(&s->lock);
    free(s);
    *(V9VTState **)CMBaseObjectGetDerivedStorage(o) = NULL;
}

static CFStringRef b_desc(CMBaseObjectRef o) {
    (void)o;
    return CFSTR(V9H264_ENCODER_NAME);
}

static CMBaseClass gBase = {
    .version = 1,
    .derivedStorageSize = sizeof(void *),
    .invalidate = b_invalidate,
    .finalize = b_finalize,
    .copyDebugDescription = b_desc,
    .copyProperty = b_copyProperty,
    .setProperty = b_setProperty,
};

static const EncoderClass gEnc = {
    .version = 1,
    .startSession = e_startSession,
    .encodeFrame = e_encodeFrame,
    .completeFrames = e_completeFrames,
    .copySupportedPropertyDictionary = e_copySupported,
};

static const EncoderVTable gVT = {
    .base = { NULL, &gBase },
    .encoderClass = &gEnc,
};

__attribute__((visibility("default")))
OSStatus V9H264VT_CreateInstance(FourCharCode codec, CFAllocatorRef al, VTVideoEncoderRef *out) {
    if (codec != kCMVideoCodecType_H264) return kVTCouldNotFindVideoEncoderErr;
    CMBaseObjectRef obj = NULL;
    OSStatus st = CMDerivedObjectCreate(al, &gVT.base, VTVideoEncoderGetClassID(), &obj);
    if (st != noErr) return st;

    V9VTState *s = (V9VTState *)calloc(1, sizeof(V9VTState));
    if (!s) {
        CFRelease(obj);
        return kVTAllocationFailedErr;
    }
    pthread_mutex_init(&s->lock, NULL);
    s->fps_num = 30;
    s->keyint = 0;
    s->keyint_set = 0;
    s->keyint_sec = 0.0;
    s->quality = 0.5;
    s->quality_set = 0;
    s->real_time = 1;
    s->allow_temporal = 1;
    s->speed_over_quality = 1;
    s->max_frame_delay = 0;
    s->last_idr_pts = kCMTimeInvalid;
    s->profile_idc = 100;
    *(V9VTState **)CMBaseObjectGetDerivedStorage(obj) = s;
    *out = obj;
    return noErr;
}

__attribute__((visibility("default")))
int V9H264VT_Register(int rating) {
    if (rating <= 0) rating = 1000;
    CFNumberRef r = CFNumberCreate(kCFAllocatorDefault, kCFNumberIntType, &rating);
    const void *sk[] = { kVTCompressionPropertyKey_ProfileLevel };
    const void *sv[] = { supported_profiles() };
    CFDictionaryRef sel = CFDictionaryCreate(kCFAllocatorDefault, sk, sv, 1,
                                             &kCFTypeDictionaryKeyCallBacks,
                                             &kCFTypeDictionaryValueCallBacks);
    const void *k[] = {
        CFSTR("CMClassImplementationID"),
        CFSTR("CMClassImplementationName"),
        CFSTR("VTRating"),
        CFSTR("VTIsHardwareAccelerated"),
        kVTVideoEncoderList_SupportedSelectionProperties
    };
    const void *v[] = {
        CFSTR(V9H264_ENCODER_ID),
        CFSTR(V9H264_ENCODER_NAME),
        r,
        kCFBooleanTrue,
        sel
    };
    CFDictionaryRef info = CFDictionaryCreate(kCFAllocatorDefault, k, v, 5,
                                              &kCFTypeDictionaryKeyCallBacks,
                                              &kCFTypeDictionaryValueCallBacks);
    OSStatus st = VTRegisterVideoEncoderWithInfo(kCMVideoCodecType_H264, info, (void *)V9H264VT_CreateInstance);
    CFRelease(info);
    CFRelease(sel);
    CFRelease(r);
    return (st == noErr) ? 1 : (int)st;
}

__attribute__((visibility("default")))
int v9h264enc_version(void) {
    return 3;
}

__attribute__((constructor))
static void v9h264enc_v3_ctor(void) {
    if (getenv("V9H264ENC_V3_FORCE")) {
        (void)V9H264VT_Register(2000);
    }
}
