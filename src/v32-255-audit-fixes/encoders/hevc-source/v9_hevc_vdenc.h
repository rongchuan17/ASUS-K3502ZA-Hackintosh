#pragma once
#include <stdint.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct V9HevcEnc V9HevcEnc;

typedef struct V9HevcEncConfig {
    uint32_t width;          // actual pixel width (e.g. 1280)
    uint32_t height;         // actual pixel height (e.g. 720)
    uint32_t fps_num;        // e.g. 30
    uint32_t fps_den;        // e.g. 1
    uint32_t bitrate_bps;    // target average bitrate in bps (0 = CQP mode)
    uint32_t keyint;         // max IDR interval in frames (e.g. 60)
    int      init_qp;        // initial/CQP QP (14..48, default 26)
    uint8_t  color_primaries;          // ISO/IEC 23091-4 (1=BT.709, 5=BT.601 PAL, 6=NTSC, 9=BT.2020, 12=P3)
    uint8_t  transfer_characteristics; // ISO/IEC 23091-4 (1=BT.709, 6=BT.601, 8=Linear, 13=sRGB, 14=BT.2020, 16=PQ, 18=HLG)
    uint8_t  matrix_coeffs;            // ISO/IEC 23091-4 (1=BT.709, 6=BT.601, 7=240M, 9=BT.2020 NCL)
    uint8_t  video_full_range_flag;    // 0=limited/video range, 1=full range
    uint8_t  color_desc_present;       // 1=emit colour_description_present_flag=1 in SPS VUI
    uint8_t  bit_depth;                // 0/8=8-bit Main (NV12), 10=10-bit Main 10 (P010)
} V9HevcEncConfig;

typedef struct V9HevcEncFrameOut {
    const uint8_t *vps;      // raw NAL (without start code)
    size_t         vps_len;
    const uint8_t *sps;      // raw NAL (without start code)
    size_t         sps_len;
    const uint8_t *pps;      // raw NAL (without start code)
    size_t         pps_len;
    const uint8_t *slice;    // raw slice NAL (without start code)
    size_t         slice_len;
    int            is_idr;
    int            qp_used;
    uint32_t       hw_status_mask;
    uint32_t       hw_status_ctrl;
    double         encode_ms;
} V9HevcEncFrameOut;

V9HevcEnc *v9_hevc_enc_create(const V9HevcEncConfig *cfg);
void       v9_hevc_enc_destroy(V9HevcEnc *enc);

void       v9_hevc_enc_set_bitrate(V9HevcEnc *enc, uint32_t bitrate_bps);
void       v9_hevc_enc_set_qp(V9HevcEnc *enc, int qp);
void       v9_hevc_enc_set_keyint(V9HevcEnc *enc, uint32_t keyint);
void       v9_hevc_enc_set_gop_hint(V9HevcEnc *enc, uint32_t gop_hint);
void       v9_hevc_enc_set_fps(V9HevcEnc *enc, uint32_t fps_num, uint32_t fps_den);
void       v9_hevc_enc_get_vps_sps_pps(V9HevcEnc *enc,
                                       const uint8_t **vps, size_t *vps_len,
                                       const uint8_t **sps, size_t *sps_len,
                                       const uint8_t **pps, size_t *pps_len);

// Encode one NV12 frame (linear Y plane + interleaved UV plane).
// If force_idr != 0, emits an IDR frame.
int v9_hevc_enc_encode_nv12(V9HevcEnc *enc,
                            const uint8_t *y_plane, uint32_t y_stride,
                            const uint8_t *uv_plane, uint32_t uv_stride,
                            int force_idr,
                            V9HevcEncFrameOut *out);

// Encode one 10-bit P010 frame ('x420' / 'xf20': 16-bit MSB-aligned Y plane + interleaved U16/V16 plane).
// y_stride_bytes and uv_stride_bytes are in bytes. If force_idr != 0, emits an IDR frame.
int v9_hevc_enc_encode_p010(V9HevcEnc *enc,
                            const uint16_t *y_plane, uint32_t y_stride_bytes,
                            const uint16_t *uv_plane, uint32_t uv_stride_bytes,
                            int force_idr,
                            V9HevcEncFrameOut *out);

#ifdef __cplusplus
}
#endif
