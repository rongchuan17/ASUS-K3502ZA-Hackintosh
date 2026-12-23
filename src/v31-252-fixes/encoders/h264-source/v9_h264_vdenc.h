#pragma once
#include <stdint.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct V9H264Enc V9H264Enc;

typedef struct V9H264EncConfig {
    uint32_t width;          // actual pixel width (e.g. 1280)
    uint32_t height;         // actual pixel height (e.g. 720)
    uint32_t fps_num;        // e.g. 30
    uint32_t fps_den;        // e.g. 1
    uint32_t bitrate_bps;    // target average bitrate in bps (0 = CQP mode)
    uint32_t keyint;         // max IDR interval in frames (e.g. 60)
    int      init_qp;        // initial/CQP QP (16..46, default 26)
    uint8_t  profile_idc;    // 0/100=High (CABAC+8x8), 77=Main (CABAC), 66=Constrained Baseline (CAVLC)
    uint8_t  entropy_mode;   // 0=auto (CABAC for Main/High, CAVLC for Baseline), 1=CAVLC, 2=CABAC
    uint8_t  color_primaries;          // ISO/IEC 23001-8 (1=BT.709, 6=SMPTE-C, 9=BT.2020, 12=P3-D65)
    uint8_t  transfer_characteristics; // ISO/IEC 23001-8 (1=BT.709, 13=sRGB, 16=PQ, 18=HLG)
    uint8_t  matrix_coeffs;            // ISO/IEC 23001-8 (1=BT.709, 6=BT.601, 9=BT.2020)
    uint8_t  video_full_range_flag;    // 0=video/limited, 1=full
    uint8_t  color_desc_present;       // 1=emit SPS VUI color description
} V9H264EncConfig;

typedef struct V9H264EncFrameOut {
    const uint8_t *sps;      // raw NAL (without 4-byte start code)
    size_t         sps_len;
    const uint8_t *pps;      // raw NAL (without 4-byte start code)
    size_t         pps_len;
    const uint8_t *slice;    // raw slice NAL (without 4-byte start code)
    size_t         slice_len;
    int            is_idr;
    int            qp_used;
    uint32_t       hw_error_flags;
    double         encode_ms;
} V9H264EncFrameOut;

V9H264Enc *v9_h264_enc_create(const V9H264EncConfig *cfg);
void       v9_h264_enc_destroy(V9H264Enc *enc);

void       v9_h264_enc_set_bitrate(V9H264Enc *enc, uint32_t bitrate_bps);
void       v9_h264_enc_set_qp(V9H264Enc *enc, int qp);
void       v9_h264_enc_set_keyint(V9H264Enc *enc, uint32_t keyint);
void       v9_h264_enc_set_fps(V9H264Enc *enc, uint32_t fps_num, uint32_t fps_den);
void       v9_h264_enc_get_sps_pps(V9H264Enc *enc,
                                   const uint8_t **sps, size_t *sps_len,
                                   const uint8_t **pps, size_t *pps_len);

// Encode one NV12 frame (linear Y plane + interleaved UV plane).
// If force_idr != 0, emits an IDR frame.
int v9_h264_enc_encode_nv12(V9H264Enc *enc,
                            const uint8_t *y_plane, uint32_t y_stride,
                            const uint8_t *uv_plane, uint32_t uv_stride,
                            int force_idr,
                            V9H264EncFrameOut *out);

#ifdef __cplusplus
}
#endif
