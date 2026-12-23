#pragma once
#include "v9_vcs.h"
#include <vulkan/vulkan.h>
#include <stdint.h>

struct V9Image {
    V9VcsBuf buf;       // Tile-Y NV12/P010 surface
    V9VcsBuf dmv_buf;   // Collocated MV temporal buffer
    V9VcsBuf cdf_buf;   // Backward-adapted CDF table (16 KB)
    uint32_t width;
    uint32_t height;
    uint32_t pitch;     // 128-byte aligned row pitch in bytes
    uint32_t uv_y_off;  // 32-row aligned Y offset (in rows) for UV plane
    uint32_t uv_byte_off;
    bool     is_10bit;
    uint32_t default_cdf_idx;
};

struct V9Buffer {
    V9VcsBuf buf;
    uint64_t req_size;
};

struct V9PrevRef {
    V9Image *img;
    uint32_t coded_width;
    uint32_t default_cdf_idx;
};

struct V9Av1Session {
    V9VcsCtx *vcs;
    uint32_t max_width;
    uint32_t max_height;
    bool     is_10bit;

    // Single scratch arena holding 4 default CDF tables + all AVP rowstore/tile buffers
    V9VcsBuf scratch;
    uint32_t off_cdf[4];
    uint32_t off_btdl;
    uint32_t off_btdtl;
    uint32_t off_ipdl;
    uint32_t off_ipdtl;
    uint32_t off_smvl;
    uint32_t off_smvtl;
    uint32_t off_lrmtc;
    uint32_t off_lrftly;
    uint32_t off_lrftlu;
    uint32_t off_lrftlv;
    uint32_t off_dfly;
    uint32_t off_dflu;
    uint32_t off_dflv;
    uint32_t off_dftly;
    uint32_t off_dftlu;
    uint32_t off_dftlv;
    uint32_t off_dftcy;
    uint32_t off_dftcu;
    uint32_t off_dftcv;
    uint32_t off_cdefl;
    uint32_t off_cdeftl;
    uint32_t off_cdeftc;
    uint32_t off_cdefmtl;
    uint32_t off_cdefmtc;
    uint32_t off_cdeftlc;
    uint32_t off_srtcy;
    uint32_t off_srtcu;
    uint32_t off_srtcv;
    uint32_t off_lrftcy;
    uint32_t off_lrftcu;
    uint32_t off_lrftcv;
    uint32_t off_dbd;
    uint32_t off_seg_r;
    uint32_t off_seg_w;

    V9PrevRef prev_refs[16];
};

int  v9_av1_session_init(V9Av1Session *s, V9VcsCtx *vcs, uint32_t max_w, uint32_t max_h, bool is_10bit);
void v9_av1_session_destroy(V9Av1Session *s);

int  v9_av1_decode_video(V9Av1Session *s,
                         const VkVideoDecodeInfoKHR *frame_info,
                         const StdVideoAV1SequenceHeader *seq_hdr,
                         V9Buffer *src_buf,
                         V9Image *dst_img,
                         V9Image *dpb_img,
                         V9Image *(*resolve_iv)(VkImageView));

void v9_detile_y_plane(const uint8_t *src, uint32_t src_pitch,
                       uint8_t *dst, uint32_t dst_stride,
                       uint32_t width_bytes, uint32_t height);
