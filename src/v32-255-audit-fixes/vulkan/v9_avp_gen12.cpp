#include "v9_avp_gen12.h"
#include "ref/mhw_mi_hwcmd_g12_X.h"
#include "ref/mhw_vdbox_avp_hwcmd_g12_X.h"
#include "ref/mhw_vdbox_vdenc_hwcmd_g12_X.h"
#include "ref/av1_tables.h"

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <vector>

#ifndef ARRAY_SIZE
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#endif

static inline uint32_t align_up(uint32_t v, uint32_t a) { return (v + a - 1) & ~(a - 1); }

static void init_single_av1_entry(const struct syntax_element_cdf_table_layout *entry, uint16_t *dst_ptr) {
    uint16_t per_cl = entry->entry_count_per_cl;
    uint16_t left = entry->entry_count_total;
    const uint16_t *src = entry->init_data;
    uint16_t *dst = dst_ptr + entry->start_cl * 32;
    while (left >= per_cl) {
        memcpy(dst, src, per_cl * sizeof(uint16_t));
        left -= per_cl;
        src += per_cl;
        dst += 32;
    }
    if (left > 0) memcpy(dst, src, left * sizeof(uint16_t));
}

#define INIT_CDF_TBL(x) do { for (size_t i_ = 0; i_ < ARRAY_SIZE(x); i_++) init_single_av1_entry(&(x)[i_], dst_ptr); } while (0)
static void init_all_av1_entry(uint16_t *dst_ptr, int idx) {
    INIT_CDF_TBL(av1_cdf_intra_part1);
    switch (idx) {
        case 0: INIT_CDF_TBL(av1_cdf_intra_coeffs_0); break;
        case 1: INIT_CDF_TBL(av1_cdf_intra_coeffs_1); break;
        case 2: INIT_CDF_TBL(av1_cdf_intra_coeffs_2); break;
        case 3: INIT_CDF_TBL(av1_cdf_intra_coeffs_3); break;
    }
    INIT_CDF_TBL(av1_cdf_intra_part2);
    INIT_CDF_TBL(av1_cdf_inter);
}
#undef INIT_CDF_TBL

static constexpr uint32_t V9_CDF_TABLE_SIZE = 16384; // >= align(av1_cdf_max_num_bytes, 64)

int v9_av1_session_init(V9Av1Session *s, V9VcsCtx *vcs, uint32_t max_w, uint32_t max_h, bool is_10bit) {
    memset(s, 0, sizeof(*s));
    s->vcs = vcs;
    s->max_width = std::max(max_w, 64u);
    s->max_height = std::max(max_h, 64u);
    s->is_10bit = is_10bit;

    uint32_t w = align_up(s->max_width, 128);
    uint32_t h = align_up(s->max_height, 128);
    uint32_t sb_w = w / 64; // conservative 64x64 SB count
    uint32_t sb_h = h / 64;
    uint32_t bpp = is_10bit ? 2 : 1;

    uint32_t off = 0;
    auto alloc_slice = [&](uint32_t sz) -> uint32_t {
        uint32_t cur = off;
        off = align_up(off + std::max(sz, 4096u), 4096u);
        return cur;
    };

    for (int i = 0; i < 4; i++) s->off_cdf[i] = alloc_slice(V9_CDF_TABLE_SIZE);
    s->off_btdl    = alloc_slice(sb_w * 512);
    s->off_btdtl   = alloc_slice(sb_w * 512);
    s->off_ipdl    = alloc_slice(sb_w * 512);
    s->off_ipdtl   = alloc_slice(sb_w * 512);
    s->off_smvl    = alloc_slice(sb_w * 512);
    s->off_smvtl   = alloc_slice(sb_w * 512);
    s->off_lrmtc   = alloc_slice(sb_h * 512);
    s->off_lrftly  = alloc_slice(sb_w * 1024 * bpp);
    s->off_lrftlu  = alloc_slice(sb_w * 1024 * bpp);
    s->off_lrftlv  = alloc_slice(sb_w * 1024 * bpp);
    s->off_dfly    = alloc_slice(sb_w * 1024 * bpp);
    s->off_dflu    = alloc_slice(sb_w * 512 * bpp);
    s->off_dflv    = alloc_slice(sb_w * 512 * bpp);
    s->off_dftly   = alloc_slice(sb_w * 1024 * bpp);
    s->off_dftlu   = alloc_slice(sb_w * 512 * bpp);
    s->off_dftlv   = alloc_slice(sb_w * 512 * bpp);
    s->off_dftcy   = alloc_slice(sb_h * 1024 * bpp);
    s->off_dftcu   = alloc_slice(sb_h * 512 * bpp);
    s->off_dftcv   = alloc_slice(sb_h * 512 * bpp);
    s->off_cdefl   = alloc_slice(sb_w * 1024 * bpp);
    s->off_cdeftl  = alloc_slice(sb_w * 1024 * bpp);
    s->off_cdeftc  = alloc_slice(sb_h * 1024 * bpp);
    s->off_cdefmtl = alloc_slice(sb_w * 512);
    s->off_cdefmtc = alloc_slice(sb_h * 512);
    s->off_cdeftlc = alloc_slice(16384);
    s->off_srtcy   = alloc_slice(sb_h * 1024 * bpp);
    s->off_srtcu   = alloc_slice(sb_h * 512 * bpp);
    s->off_srtcv   = alloc_slice(sb_h * 512 * bpp);
    s->off_lrftcy  = alloc_slice(sb_h * 1024 * bpp);
    s->off_lrftcu  = alloc_slice(sb_h * 512 * bpp);
    s->off_lrftcv  = alloc_slice(sb_h * 512 * bpp);
    s->off_dbd     = alloc_slice(sb_w * sb_h * 64);
    s->off_seg_r   = alloc_slice(sb_w * sb_h * 64);
    s->off_seg_w   = alloc_slice(sb_w * sb_h * 64);

    if (v9_vcs_alloc(vcs, off, &s->scratch) != 0) return -1;
    memset(s->scratch.cpu, 0, off);
    for (int i = 0; i < 4; i++) {
        init_all_av1_entry((uint16_t *)((uint8_t *)s->scratch.cpu + s->off_cdf[i]), i);
    }
    return 0;
}

void v9_av1_session_destroy(V9Av1Session *s) {
    if (!s || !s->vcs) return;
    v9_vcs_free(s->vcs, &s->scratch);
    memset(s, 0, sizeof(*s));
}

struct CmdBuilder {
    std::vector<uint32_t> dw;
    std::vector<V9VcsPatch> patches;

    template <typename T>
    uint32_t emit(const T &cmd) {
        static_assert(sizeof(T) % 4 == 0, "cmd must be 4-byte multiple");
        uint32_t base = (uint32_t)dw.size();
        const uint32_t *p = reinterpret_cast<const uint32_t *>(&cmd);
        dw.insert(dw.end(), p, p + sizeof(T) / 4);
        return base;
    }

    void add_patch(uint32_t cmd_base_dw, size_t field_byte_off, uint32_t res_id, uint32_t byte_off, bool is_write) {
        V9VcsPatch pt;
        pt.cmd_dw_off = cmd_base_dw + (uint32_t)(field_byte_off / 4);
        pt.res_id = res_id;
        pt.byte_off = byte_off;
        pt.is_write = is_write ? 1 : 0;
        patches.push_back(pt);
    }
};

static inline bool frame_is_key_or_intra(StdVideoAV1FrameType t) {
    return t == STD_VIDEO_AV1_FRAME_TYPE_KEY || t == STD_VIDEO_AV1_FRAME_TYPE_INTRA_ONLY;
}

static int32_t rel_dist(const StdVideoAV1SequenceHeader *seq, int32_t a, int32_t b) {
    if (!seq->flags.enable_order_hint || seq->order_hint_bits_minus_1 > 7u) return 0;
    int32_t m = 1 << seq->order_hint_bits_minus_1;
    int32_t diff = a - b;
    return (diff & (m - 1)) - (diff & m);
}

static uint32_t get_qindex(const StdVideoDecodeAV1PictureInfo *pic, unsigned seg_id) {
    if (pic->flags.segmentation_enabled && pic->pSegmentation &&
        (pic->pSegmentation->FeatureEnabled[seg_id] & (1u << 0))) {
        int q = (int)pic->pQuantization->base_q_idx + (int)pic->pSegmentation->FeatureData[seg_id][0];
        return (uint32_t)std::clamp(q, 0, 255);
    }
    return pic->pQuantization->base_q_idx;
}

int v9_av1_decode_video(V9Av1Session *s,
                        const VkVideoDecodeInfoKHR *frame_info,
                        const StdVideoAV1SequenceHeader *seq_hdr,
                        V9Buffer *src_buf,
                        V9Image *dst_img,
                        V9Image *dpb_img,
                        V9Image *(*resolve_iv)(VkImageView)) {
    if (!s || !frame_info || !seq_hdr || !src_buf || !dst_img) return -1;
    const VkVideoDecodeAV1PictureInfoKHR *av1_pic_info = nullptr;
    for (const VkBaseInStructure *p = (const VkBaseInStructure *)frame_info->pNext; p; p = p->pNext) {
        if (p->sType == VK_STRUCTURE_TYPE_VIDEO_DECODE_AV1_PICTURE_INFO_KHR) {
            av1_pic_info = (const VkVideoDecodeAV1PictureInfoKHR *)p;
            break;
        }
    }
    if (!frame_info || !av1_pic_info || !av1_pic_info->pStdPictureInfo || !seq_hdr) return -1;
    const StdVideoDecodeAV1PictureInfo *pic = av1_pic_info->pStdPictureInfo;
    if (!pic->pQuantization || !seq_hdr->pColorConfig || pic->primary_ref_frame > 7u) return -1;
    V9Image *out_img = dpb_img ? dpb_img : dst_img;
    if (!out_img || !src_buf) return -1;

    // Tile positions in SB units
    uint32_t tile_cols = pic->pTileInfo ? pic->pTileInfo->TileCols : 1;
    uint32_t tile_rows = pic->pTileInfo ? pic->pTileInfo->TileRows : 1;
    if (tile_cols == 0 || tile_cols > 64u || tile_rows == 0 || tile_rows > 64u) return -1;
    if (pic->pTileInfo && (!pic->pTileInfo->pWidthInSbsMinus1 || !pic->pTileInfo->pHeightInSbsMinus1)) return -1;
    if (!av1_pic_info->pTileSizes || !av1_pic_info->pTileOffsets) return -1;
    uint16_t tile_col_start[64] = {0}, tile_row_start[64] = {0};
    if (pic->pTileInfo) {
        uint16_t acc = 0;
        for (uint32_t c = 0; c < tile_cols; c++) {
            tile_col_start[c] = acc;
            acc += pic->pTileInfo->pWidthInSbsMinus1[c] + 1;
        }
        acc = 0;
        for (uint32_t r = 0; r < tile_rows; r++) {
            tile_row_start[r] = acc;
            acc += pic->pTileInfo->pHeightInSbsMinus1[r] + 1;
        }
    }

    // Superres parameters
    uint32_t frame_w = frame_info->dstPictureResource.codedExtent.width;
    uint32_t frame_h = frame_info->dstPictureResource.codedExtent.height;
    if (frame_w == 0u || frame_h == 0u || frame_w > s->max_width || frame_h > s->max_height) return -1;
    // R3-P1-D5: clamp coded_denom to valid AV1 range [0..7] so denom is in [9..16] and downscaled_w >= 1.
    int clamped_denom = (pic->coded_denom <= 7u) ? (int)pic->coded_denom : 7;
    int denom = clamped_denom + 9;
    uint32_t downscaled_w = (frame_w * 8u + (uint32_t)denom / 2u) / (uint32_t)denom;
    if (downscaled_w == 0u) downscaled_w = 1u;
    uint32_t coded_w = pic->flags.use_superres ? downscaled_w : frame_w;
    uint32_t luma_xstep_qn = 0, chroma_xstep_qn = 0;
    uint32_t luma_x0_qn[256] = {0}, chroma_x0_qn[256] = {0};
    if (pic->flags.use_superres) {
        const uint32_t SCALE_BITS = 14;
        luma_xstep_qn = ((coded_w << SCALE_BITS) + frame_w / 2) / frame_w;
        uint32_t cw_c = (coded_w + 1) >> 1;
        uint32_t fw_c = (frame_w + 1) >> 1;
        chroma_xstep_qn = ((cw_c << SCALE_BITS) + fw_c / 2) / fw_c;
        int32_t luma_init = (((coded_w << SCALE_BITS) + frame_w / 2) / frame_w) * 0; // simplified
        (void)luma_init;
        for (uint32_t t = 0; t < av1_pic_info->tileCount && t < 256; t++) {
            luma_x0_qn[t] = 0;
            chroma_x0_qn[t] = 0;
        }
    }

    // Gather reference info (index 0 = INTRA/current, 1..7 = LAST..ALTREF)
    struct RefInfo {
        V9Image *img;
        int idx;
        StdVideoAV1FrameType frame_type;
        uint32_t frame_w, frame_h, coded_w;
        uint32_t order_hint;
        uint8_t  ref_order_hints[8];
        bool     disable_fe_cdf;
        uint32_t default_cdf_idx;
    } ref_info[8] = {};

    ref_info[0].img = out_img;
    ref_info[0].frame_w = frame_w;
    ref_info[0].frame_h = frame_h;
    ref_info[0].coded_w = coded_w;
    ref_info[0].order_hint = pic->OrderHint;
    ref_info[0].disable_fe_cdf = pic->flags.disable_frame_end_update_cdf;

    for (int i = 0; i < 7; i++) {
        uint8_t slot_idx = av1_pic_info->referenceNameSlotIndices[i];
        for (uint32_t j = 0; j < frame_info->referenceSlotCount; j++) {
            if (frame_info->pReferenceSlots[j].slotIndex == (int32_t)slot_idx) {
                V9Image *ri = resolve_iv(frame_info->pReferenceSlots[j].pPictureResource->imageViewBinding);
                const VkVideoDecodeAV1DpbSlotInfoKHR *dpb_slot = nullptr;
                for (const VkBaseInStructure *p = (const VkBaseInStructure *)frame_info->pReferenceSlots[j].pNext; p; p = p->pNext) {
                    if (p->sType == VK_STRUCTURE_TYPE_VIDEO_DECODE_AV1_DPB_SLOT_INFO_KHR) {
                        dpb_slot = (const VkVideoDecodeAV1DpbSlotInfoKHR *)p;
                        break;
                    }
                }
                ref_info[i + 1].img = ri;
                ref_info[i + 1].idx = slot_idx;
                ref_info[i + 1].frame_w = ri ? ri->width : frame_w;
                ref_info[i + 1].frame_h = ri ? ri->height : frame_h;
                ref_info[i + 1].coded_w = (slot_idx < 16 && s->prev_refs[slot_idx].coded_width) ? s->prev_refs[slot_idx].coded_width : ref_info[i + 1].frame_w;
                ref_info[i + 1].default_cdf_idx = ri ? ri->default_cdf_idx : 0;
                if (dpb_slot && dpb_slot->pStdReferenceInfo) {
                    ref_info[i + 1].frame_type = (StdVideoAV1FrameType)dpb_slot->pStdReferenceInfo->frame_type;
                    ref_info[i + 1].order_hint = dpb_slot->pStdReferenceInfo->OrderHint;
                    memcpy(ref_info[i + 1].ref_order_hints, dpb_slot->pStdReferenceInfo->SavedOrderHints, 8);
                    ref_info[i + 1].disable_fe_cdf = dpb_slot->pStdReferenceInfo->flags.disable_frame_end_update_cdf;
                }
            }
        }
    }

    int cdf_idx = 0;
    uint32_t base_q = pic->pQuantization->base_q_idx;
    if (base_q <= 20) cdf_idx = 0;
    else if (base_q <= 60) cdf_idx = 1;
    else if (base_q <= 120) cdf_idx = 2;
    else cdf_idx = 3;

    // R3-P1-D3: reject bit depth / chroma subsampling mismatches that overflow scratch rowstores.
    if (!seq_hdr->pColorConfig) return -1;
    const uint8_t bd = seq_hdr->pColorConfig->BitDepth;
    if (bd != 8u && bd != 10u) return -1;
    if (seq_hdr->pColorConfig->flags.mono_chrome ||
        seq_hdr->pColorConfig->subsampling_x != 1u ||
        seq_hdr->pColorConfig->subsampling_y != 1u) return -1;
    const bool is_10bit = (bd == 10u);
    if (is_10bit != s->is_10bit) return -1;
    const uint32_t surf_fmt = is_10bit
        ? 13u /* AVP_P010 */
        : mhw_vdbox_avp_g12_X::AVP_SURFACE_STATE_CMD::SURFACE_FORMAT_PLANAR4208;

    uint32_t tile_count = av1_pic_info->tileCount ? av1_pic_info->tileCount : 1;
    if (tile_count > tile_cols * tile_rows || tile_count > 256u) return -1;
    bool any_unwaited = false;

    // Emit full Gen12 AVP sequence per tile (matching Mesa anv_av1_decode_video_tile)
    // and submit 1 tile per v9_vcs_submit so each submit stays <= 56 patches
    // (well below AppleIntelTGLGraphics's unchecked 128-entry flags[128] array).
    for (uint32_t t = 0; t < tile_count; t++) {
        CmdBuilder cb;
        // 1. MI_FORCE_WAKEUP x2 (powers on HEVC/AVP power well on Gen12!) + MI_FLUSH_DW
        for (int w = 0; w < 2; w++) {
            mhw_mi_g12_X::MI_FORCE_WAKEUP_CMD wake;
            wake.DW1.HevcPowerWellControl = 1;
            wake.DW1.MaskBits = 768;
            cb.emit(wake);
        }
        {
            mhw_mi_g12_X::MI_FLUSH_DW_CMD fl;
            fl.DW0.VideoPipelineCacheInvalidate = 1;
            cb.emit(fl);
        }
        // 2. AVP_VD_CONTROL_STATE (PipelineInitialization = 1)
        {
            mhw_mi_g12_X::VD_CONTROL_STATE_CMD vd;
            vd.DW0.MediaInstructionCommand = 0x0A; // VD_CONTROL_STATE
            vd.DW0.MediaInstructionOpcode = 0x03;  // AVP = 3
            vd.DW1.PipelineInitialization = 1;
            cb.emit(vd);
        }
        // 3. MFX_WAIT
        {
            mhw_mi_g12_X::MFX_WAIT_CMD mw;
            mw.DW0.MfxSyncControlFlag = 1;
            cb.emit(mw);
        }
        // 4. AVP_PIPE_MODE_SELECT
        {
            mhw_vdbox_avp_g12_X::AVP_PIPE_MODE_SELECT_CMD sel;
            sel.DW1.Value = 0x40u; // CodecStandardSelect = AV1 (matches Mesa GFX120 0x4071800004)
            cb.emit(sel);
        }
        // 5. MFX_WAIT
        {
            mhw_mi_g12_X::MFX_WAIT_CMD mw;
            mw.DW0.MfxSyncControlFlag = 1;
            cb.emit(mw);
        }
        // 6. AVP_SURFACE_STATE (output + refs + intrabc)
        {
            mhw_vdbox_avp_g12_X::AVP_SURFACE_STATE_CMD ss;
            ss.DW1.SurfaceId = 0; // Current decoded output
            ss.DW1.SurfacePitchMinus1 = out_img->pitch - 1;
            ss.DW2.SurfaceFormat = surf_fmt;
            ss.DW2.YOffsetForUCbInPixel = out_img->uv_y_off;
            cb.emit(ss);
        }
        if (!frame_is_key_or_intra(pic->frame_type)) {
            for (int r = 0; r <= 7; r++) {
                if (ref_info[r].img && frame_info->referenceSlotCount) {
                    mhw_vdbox_avp_g12_X::AVP_SURFACE_STATE_CMD ss;
                    ss.DW1.SurfaceId = 0x6 + r;
                    ss.DW1.SurfacePitchMinus1 = ref_info[r].img->pitch - 1;
                    ss.DW2.SurfaceFormat = surf_fmt;
                    ss.DW2.YOffsetForUCbInPixel = ref_info[r].img->uv_y_off;
                    cb.emit(ss);
                }
            }
        }
        if (pic->flags.allow_intrabc) {
            mhw_vdbox_avp_g12_X::AVP_SURFACE_STATE_CMD ss;
            ss.DW1.SurfaceId = 0xE;
            ss.DW1.SurfacePitchMinus1 = out_img->pitch - 1;
            ss.DW2.SurfaceFormat = surf_fmt;
            ss.DW2.YOffsetForUCbInPixel = out_img->uv_y_off;
            cb.emit(ss);
        }

        // 7. AVP_PIPE_BUF_ADDR_STATE (all addresses patched via 0x8200 CodecHAL!)
        const uint32_t mocs_val = ((uint32_t)(getenv("V9_MOCS") ? atoi(getenv("V9_MOCS")) : 2) & 0x3fu) << 1;
        {
            using BufCmd = mhw_vdbox_avp_g12_X::AVP_PIPE_BUF_ADDR_STATE_CMD;
            BufCmd buf;
            static const uint32_t attr_dws[] = {
                17, 20, 26, 29, 32, 35, 38, 55, 58, 64, 67, 70, 73, 76, 79, 82,
                85, 88, 91, 94, 97, 100, 103, 106, 109, 112, 115, 118, 121, 130,
                139, 142, 145, 148, 151, 154, 157, 160, 163, 166, 178, 181
            };
            uint32_t *bdw = reinterpret_cast<uint32_t *>(&buf);
            for (uint32_t dw_i : attr_dws) bdw[dw_i] = mocs_val;
            const bool use_cache = (getenv("V9_NO_CACHE") == nullptr) && (frame_w <= 2048);
            if (use_cache) {
                bdw[62] = 0x00000u; bdw[64] |= 0x1000u; // BTDL
                bdw[68] = 0x06000u; bdw[70] |= 0x1000u; // IPDL
                bdw[74] = 0x02000u; bdw[76] |= 0x1000u; // SMVL
                bdw[92] = 0x0a000u; bdw[94] |= 0x1000u; // DFLY
                bdw[95] = 0x15000u; bdw[97] |= 0x1000u; // DFLU
                bdw[98] = 0x18000u; bdw[100] |= 0x1000u; // DFLV
                bdw[119] = 0x1b000u; bdw[121] |= 0x1000u; // CDEF
            }
            uint32_t base = cb.emit(buf);
            auto patch_scratch = [&](size_t field_off, uint32_t slice_off, bool wr) {
                cb.add_patch(base, field_off, s->scratch.res_id, slice_off, wr);
            };
            cb.add_patch(base, offsetof(BufCmd, DecodedOutputFrameBufferAddress), out_img->buf.res_id, 0, true);
            cb.add_patch(base, offsetof(BufCmd, CurrentFrameMotionVectorWriteBufferAddress), out_img->dmv_buf.res_id, 0, true);
            if (pic->flags.allow_intrabc) {
                cb.add_patch(base, offsetof(BufCmd, IntrabcDecodedOutputFrameBufferAddress), out_img->buf.res_id, 0, true);
            }

            if (!use_cache) patch_scratch(offsetof(BufCmd, BitstreamDecoderEncoderLineRowstoreReadWriteBufferAddress), s->off_btdl, true);
            patch_scratch(offsetof(BufCmd, BitstreamDecoderEncoderTileLineRowstoreReadWriteBufferAddress), s->off_btdtl, true);
            if (!use_cache) patch_scratch(offsetof(BufCmd, IntraPredictionLineRowstoreReadWriteBufferAddress), s->off_ipdl, true);
            patch_scratch(offsetof(BufCmd, IntraPredictionTileLineRowstoreReadWriteBufferAddress), s->off_ipdtl, true);
            if (!use_cache) patch_scratch(offsetof(BufCmd, SpatialMotionVectorLineReadWriteBufferAddress), s->off_smvl, true);
            patch_scratch(offsetof(BufCmd, SpatialMotionVectorCodingTileLineReadWriteBufferAddress), s->off_smvtl, true);
            patch_scratch(offsetof(BufCmd, LoopRestorationMetaTileColumnReadWriteBufferAddress), s->off_lrmtc, true);
            patch_scratch(offsetof(BufCmd, LoopRestorationFilterTileReadWriteLineYBufferAddress), s->off_lrftly, true);
            patch_scratch(offsetof(BufCmd, LoopRestorationFilterTileReadWriteLineUBufferAddress), s->off_lrftlu, true);
            patch_scratch(offsetof(BufCmd, LoopRestorationFilterTileReadWriteLineVBufferAddress), s->off_lrftlv, true);
            if (!use_cache) patch_scratch(offsetof(BufCmd, DeblockerFilterLineReadWriteYBufferAddress), s->off_dfly, true);
            if (!use_cache) patch_scratch(offsetof(BufCmd, DeblockerFilterLineReadWriteUBufferAddress), s->off_dflu, true);
            if (!use_cache) patch_scratch(offsetof(BufCmd, DeblockerFilterLineReadWriteVBufferAddress), s->off_dflv, true);
            patch_scratch(offsetof(BufCmd, DeblockerFilterTileLineReadWriteYBufferAddress), s->off_dftly, true);
            patch_scratch(offsetof(BufCmd, DeblockerFilterTileLineReadWriteUBufferAddress), s->off_dftlu, true);
            patch_scratch(offsetof(BufCmd, DeblockerFilterTileLineReadWriteVBufferAddress), s->off_dftlv, true);
            patch_scratch(offsetof(BufCmd, DeblockerFilterTileColumnReadWriteYBufferAddress), s->off_dftcy, true);
            patch_scratch(offsetof(BufCmd, DeblockerFilterTileColumnReadWriteUBufferAddress), s->off_dftcu, true);
            patch_scratch(offsetof(BufCmd, DeblockerFilterTileColumnReadWriteVBufferAddress), s->off_dftcv, true);
            if (!use_cache) patch_scratch(offsetof(BufCmd, CdefFilterLineReadWriteBufferAddress), s->off_cdefl, true);
            patch_scratch(offsetof(BufCmd, CdefFilterTileLineReadWriteBufferAddress), s->off_cdeftl, true);
            patch_scratch(offsetof(BufCmd, CdefFilterTileColumnReadWriteBufferAddress), s->off_cdeftc, true);
            patch_scratch(offsetof(BufCmd, CdefFilterMetaTileLineReadWriteBufferAddress), s->off_cdefmtl, true);
            patch_scratch(offsetof(BufCmd, CdefFilterMetaTileColumnReadWriteBufferAddress), s->off_cdefmtc, true);
            patch_scratch(offsetof(BufCmd, CdefFilterTopLeftCornerReadWriteBufferAddress), s->off_cdeftlc, true);
            patch_scratch(offsetof(BufCmd, SuperResTileColumnReadWriteYBufferAddress), s->off_srtcy, true);
            patch_scratch(offsetof(BufCmd, SuperResTileColumnReadWriteUBufferAddress), s->off_srtcu, true);
            patch_scratch(offsetof(BufCmd, SuperResTileColumnReadWriteVBufferAddress), s->off_srtcv, true);
            patch_scratch(offsetof(BufCmd, LoopRestorationFilterTileColumnReadWriteYBufferAddress), s->off_lrftcy, true);
            patch_scratch(offsetof(BufCmd, LoopRestorationFilterTileColumnReadWriteUBufferAddress), s->off_lrftcu, true);
            patch_scratch(offsetof(BufCmd, LoopRestorationFilterTileColumnReadWriteVBufferAddress), s->off_lrftcv, true);
            patch_scratch(offsetof(BufCmd, DecodedBlockDataStreamoutBufferAddress), s->off_dbd, true);
            // R2-P0-1: bind AV1 segment ID read/write buffers to DW33..34 and DW36..37 (not DW176..177!).
            patch_scratch(offsetof(BufCmd, Av1SegmentIdReadBufferAddress), s->off_seg_r, false);
            patch_scratch(offsetof(BufCmd, Av1SegmentIdWriteBufferAddress), s->off_seg_w, true);

            if (pic->frame_type != STD_VIDEO_AV1_FRAME_TYPE_KEY) {
                for (int r = 0; r <= 7; r++) {
                    if (ref_info[r].img) {
                        cb.add_patch(base, offsetof(BufCmd, ReferenceFrameBufferBaseAddressRefaddr07[r]),
                                     ref_info[r].img->buf.res_id, 0, false);
                        cb.add_patch(base, offsetof(BufCmd, CollocatedMotionVectorTemporalBufferBaseAddressTmvaddr07[r]),
                                     ref_info[r].img->dmv_buf.res_id, 0, false);
                    }
                }
            }

            bool use_default_cdf = (pic->primary_ref_frame == 7);
            int chosen_cdf = cdf_idx;
            if (!use_default_cdf) {
                int pr = pic->primary_ref_frame + 1;
                if (pr >= 1 && pr <= 7 && ref_info[pr].img && ref_info[pr].disable_fe_cdf) {
                    use_default_cdf = true;
                    chosen_cdf = (int)ref_info[pr].default_cdf_idx;
                }
            }
            if (use_default_cdf) {
                patch_scratch(offsetof(BufCmd, CdfTablesInitializationBufferAddress), s->off_cdf[chosen_cdf], false);
                out_img->default_cdf_idx = (uint32_t)chosen_cdf;
            } else {
                V9Image *pr_img = ref_info[pic->primary_ref_frame + 1].img;
                if (pr_img)
                    cb.add_patch(base, offsetof(BufCmd, CdfTablesInitializationBufferAddress), pr_img->cdf_buf.res_id, 0, false);
                else
                    patch_scratch(offsetof(BufCmd, CdfTablesInitializationBufferAddress), s->off_cdf[chosen_cdf], false);
            }
            if (!pic->flags.disable_frame_end_update_cdf) {
                cb.add_patch(base, offsetof(BufCmd, CdfTablesBackwardAdaptationBufferAddress), out_img->cdf_buf.res_id, 0, true);
            }
        }

        // 8. AVP_IND_OBJ_BASE_ADDR_STATE
        {
            using IndCmd = mhw_vdbox_avp_g12_X::AVP_IND_OBJ_BASE_ADDR_STATE_CMD;
            IndCmd ind;
            ind.AvpIndirectBitstreamObjectMemoryAddressAttributes.DW0.Value = mocs_val;
            uint32_t base = cb.emit(ind);
            uint32_t aligned_off = (uint32_t)(frame_info->srcBufferOffset & ~4095ULL);
            cb.add_patch(base, offsetof(IndCmd, AvpIndirectBitstreamObjectBaseAddress), src_buf->buf.res_id, aligned_off, false);
        }

        // 9. AVP_PIC_STATE
        uint32_t lr_type[3] = {0, 0, 0};
        if (pic->pLoopRestoration) {
            for (int i = 0; i < 3; i++) lr_type[i] = pic->pLoopRestoration->FrameRestorationType[i];
        }
        uint32_t ref_sign_bias = 0, ref_side = 0;
        if (seq_hdr->flags.enable_order_hint && !frame_is_key_or_intra(pic->frame_type)) {
            for (int r = 1; r <= 7; r++) {
                int32_t d = rel_dist(seq_hdr, ref_info[r].order_hint, ref_info[0].order_hint);
                if (d > 0) ref_sign_bias |= (1u << r);
                if (d > 0 || ref_info[r].order_hint == ref_info[0].order_hint) ref_side |= (1u << r);
            }
        }
        uint32_t ref_mask = 0;
        if (!frame_is_key_or_intra(pic->frame_type) && pic->flags.use_ref_frame_mvs && seq_hdr->flags.enable_order_hint) {
            uint8_t mfmv[7] = {0}, n_mfmv = 0;
            int total = 2;
            auto size_ok = [&](int r) { return ref_info[r].coded_w == ref_info[0].coded_w; };
            if (ref_info[1].ref_order_hints[7] != ref_info[4].order_hint) {
                if (!frame_is_key_or_intra(ref_info[1].frame_type) && size_ok(1)) { total = 3; mfmv[n_mfmv++] = 0; }
            }
            if (rel_dist(seq_hdr, ref_info[5].order_hint, ref_info[0].order_hint) > 0 && !frame_is_key_or_intra(ref_info[5].frame_type) && size_ok(5)) mfmv[n_mfmv++] = 4;
            if (rel_dist(seq_hdr, ref_info[6].order_hint, ref_info[0].order_hint) > 0 && !frame_is_key_or_intra(ref_info[6].frame_type) && size_ok(6)) mfmv[n_mfmv++] = 5;
            if (n_mfmv < total && rel_dist(seq_hdr, ref_info[7].order_hint, ref_info[0].order_hint) > 0 && !frame_is_key_or_intra(ref_info[7].frame_type) && size_ok(7)) mfmv[n_mfmv++] = 6;
            if (n_mfmv < total && !frame_is_key_or_intra(ref_info[2].frame_type) && size_ok(2)) mfmv[n_mfmv++] = 1;
            for (int i = 0; i < n_mfmv; i++) ref_mask |= (1u << mfmv[i]);
        }

        uint8_t preskip_seg = 0, last_seg = 0;
        bool frame_lossless = true, lossless[8] = {};
        for (unsigned i = 0; i < 8; i++) {
            if (pic->pSegmentation) {
                for (unsigned j = 0; j < 8; j++) {
                    if (pic->pSegmentation->FeatureEnabled[i] & (1u << j)) {
                        last_seg = i;
                        if (j >= 5) preskip_seg = 1;
                    }
                }
            }
            uint32_t qi = get_qindex(pic, i);
            lossless[i] = (qi == 0) &&
                          pic->pQuantization->DeltaQYDc == 0 &&
                          pic->pQuantization->DeltaQUAc == 0 && pic->pQuantization->DeltaQUDc == 0 &&
                          pic->pQuantization->DeltaQVAc == 0 && pic->pQuantization->DeltaQVDc == 0;
            frame_lossless &= lossless[i];
        }

        {
            mhw_vdbox_avp_g12_X::AVP_PIC_STATE_CMD ps;
            ps.DW1.FrameWidthInPixelMinus1 = coded_w - 1;
            ps.DW1.FrameHeightInPixelMinus1 = frame_h - 1;
            ps.DW2.SequencePixelBitDepthIdc = (seq_hdr->pColorConfig->BitDepth == 12) ? 2 : (is_10bit ? 1 : 0);
            ps.DW2.SequenceChromaSubsamplingFormat = 1; // 4:2:0
            ps.DW2.SequenceSuperblockSizeUsed = seq_hdr->flags.use_128x128_superblock;
            ps.DW2.SequenceEnableOrderHintFlag = seq_hdr->flags.enable_order_hint;
            ps.DW2.SequenceOrderHintBitsMinus1 = seq_hdr->flags.enable_order_hint ? seq_hdr->order_hint_bits_minus_1 : 0;
            ps.DW2.SequenceEnableFilterIntraFlag = seq_hdr->flags.enable_filter_intra;
            ps.DW2.SequenceEnableIntraEdgeFilterFlag = seq_hdr->flags.enable_intra_edge_filter;
            ps.DW2.SequenceEnableDualFilterFlag = seq_hdr->flags.enable_dual_filter;
            ps.DW2.SequenceEnableInterIntraCompoundFlag = seq_hdr->flags.enable_interintra_compound;
            ps.DW2.SequenceEnableMaskedCompoundFlag = seq_hdr->flags.enable_masked_compound;
            ps.DW2.SequenceEnableJointCompoundFlag = seq_hdr->flags.enable_jnt_comp;

            ps.DW3.AllowScreenContentToolsFlag = pic->flags.allow_screen_content_tools;
            ps.DW3.ForceIntegerMvFlag = pic->flags.force_integer_mv;
            ps.DW3.AllowWarpedMotionFlag = pic->flags.allow_warped_motion;
            ps.DW3.UseCdefFilterFlag = !frame_lossless && seq_hdr->flags.enable_cdef && !pic->flags.allow_intrabc;
            ps.DW3.UseSuperResFlag = pic->flags.use_superres;
            ps.DW3.FrameLevelLoopRestorationFilterEnableFlag = (lr_type[0] || lr_type[1] || lr_type[2]) ? 1 : 0;
            ps.DW3.FrameType = pic->frame_type;
            ps.DW3.IntraonlyFlag = frame_is_key_or_intra(pic->frame_type) ? 1 : 0;
            ps.DW3.ErrorResilientModeFlag = pic->flags.error_resilient_mode;
            ps.DW3.AllowIntrabcFlag = pic->flags.allow_intrabc;
            ps.DW3.PrimaryReferenceFrameIdx = pic->primary_ref_frame;

            ps.DW4.SegmentationEnableFlag = pic->flags.segmentation_enabled;
            ps.DW4.SegmentationUpdateMapFlag = pic->flags.segmentation_update_map;
            ps.DW4.SegmentationTemporalUpdateFlag = ps.DW3.IntraonlyFlag ? 0 : pic->flags.segmentation_temporal_update;
            // R3-P1-D4: enable segment map stream-in/out on DW4 when segmentation is active.
            const bool seg_on = (pic->flags.segmentation_enabled != 0);
            const bool seg_stream_in = seg_on && !ps.DW3.IntraonlyFlag && (!pic->flags.segmentation_update_map || pic->flags.segmentation_temporal_update);
            const bool seg_stream_out = seg_on && pic->flags.segmentation_update_map;
            ps.DW4.Value |= (seg_stream_in ? (1u << 12) : 0u) | (seg_stream_out ? (1u << 13) : 0u);
            ps.DW4.PreSkipSegmentIdFlag = preskip_seg;
            ps.DW4.LastActiveSegmentId = last_seg;
            ps.DW4.DeltaQPresentFlag = pic->flags.delta_q_present;
            ps.DW4.DeltaQRes = pic->delta_q_res;
            ps.DW4.FrameCodedLosslessMode = frame_lossless ? 1 : 0;
            ps.DW4.BaseQindex = pic->pQuantization->base_q_idx;
            ps.DW4.YDcDeltaQ = (uint32_t)pic->pQuantization->DeltaQYDc & 0x7fu;

            ps.DW5.UDcDeltaQ = (uint32_t)pic->pQuantization->DeltaQUDc & 0x7fu;
            ps.DW5.UAcDeltaQ = (uint32_t)pic->pQuantization->DeltaQUAc & 0x7fu;
            ps.DW5.VDcDeltaQ = (uint32_t)pic->pQuantization->DeltaQVDc & 0x7fu;
            ps.DW5.VAcDeltaQ = (uint32_t)pic->pQuantization->DeltaQVAc & 0x7fu;

            ps.DW6.AllowHighPrecisionMv = pic->flags.allow_high_precision_mv;
            ps.DW6.FrameLevelReferenceModeSelect = pic->flags.reference_select ? 1 : 0;
            ps.DW6.McompFilterType = pic->interpolation_filter;
            ps.DW6.MotionModeSwitchableFlag = pic->flags.is_motion_mode_switchable;
            ps.DW6.UseReferenceFrameMvSetFlag = pic->flags.use_ref_frame_mvs;
            ps.DW6.ReferenceFrameSignBiasI0To7 = ref_sign_bias;
            ps.DW6.CurrentFrameOrderHint = pic->OrderHint;

            ps.DW7.ReducedTxSetUsed = pic->flags.reduced_tx_set;
            ps.DW7.FrameTransformMode = pic->TxMode;
            ps.DW7.SkipModePresentFlag = pic->flags.skip_mode_present;
            ps.DW7.SkipModeFrame0 = pic->SkipModeFrame[0];
            ps.DW7.SkipModeFrame1 = pic->SkipModeFrame[1];
            ps.DW7.RefFrameSide = ref_side;

            if (pic->pGlobalMotion) {
                ps.DW8.GlobalMotionType1 = pic->pGlobalMotion->GmType[1];
                ps.DW8.GlobalMotionType2 = pic->pGlobalMotion->GmType[2];
                ps.DW8.GlobalMotionType3 = pic->pGlobalMotion->GmType[3];
                ps.DW8.GlobalMotionType4 = pic->pGlobalMotion->GmType[4];
                ps.DW8.GlobalMotionType5 = pic->pGlobalMotion->GmType[5];
                ps.DW8.GlobalMotionType6 = pic->pGlobalMotion->GmType[6];
                ps.DW8.GlobalMotionType7 = pic->pGlobalMotion->GmType[7];
                uint16_t *wp_dst = reinterpret_cast<uint16_t *>(&ps) + 9 * 2;
                int widx = 0;
                for (int r = 1; r <= 7; r++) {
                    unsigned gm = pic->pGlobalMotion->GmType[r];
                    int32_t wp[6];
                    for (int k = 0; k < 6; k++) wp[k] = pic->pGlobalMotion->gm_params[r][k];
                    if (gm >= 2) { wp[2] -= (1 << 16); wp[2] >>= 1; wp[3] >>= 1; }
                    if (gm == 3) { wp[4] >>= 1; wp[5] -= (1 << 16); wp[5] >>= 1; }
                    else { wp[4] = -wp[3]; wp[5] = wp[2]; }
                    if (gm >= 1) {
                        int sh = (gm == 1) ? (13 + (pic->flags.allow_high_precision_mv ? 0 : 1)) : 10;
                        wp[0] >>= sh; wp[1] >>= sh;
                    }
                    for (int k = 0; k < 6; k++) wp_dst[widx++] = (uint16_t)(wp[k] & 0xffff);
                }
            }

            ps.DW30.ReferenceFrameIdx0 = 0;
            ps.DW30.ReferenceFrameIdx1 = 1;
            ps.DW30.ReferenceFrameIdx2 = 2;
            ps.DW30.ReferenceFrameIdx3 = 3;
            ps.DW30.ReferenceFrameIdx4 = 4;
            ps.DW30.ReferenceFrameIdx5 = 5;
            ps.DW30.ReferenceFrameIdx6 = 6;
            ps.DW30.ReferenceFrameIdx7 = 7;

            if (!frame_is_key_or_intra(pic->frame_type)) {
                auto set_ref_dim = [&](int r, uint32_t &dw_wh, uint32_t &dw_sc) {
                    uint32_t rw = ref_info[r].frame_w ? ref_info[r].frame_w : frame_w;
                    uint32_t rh = ref_info[r].frame_h ? ref_info[r].frame_h : frame_h;
                    uint32_t hs = (r == 0) ? 16384u : ((rw * 16384u + (coded_w >> 1)) / coded_w);
                    uint32_t vs = (r == 0) ? 16384u : ((rh * 16384u + (frame_h >> 1)) / frame_h);
                    dw_wh = (((r == 0 ? coded_w : rw) - 1) & 0xffffu) | ((((r == 0 ? frame_h : rh) - 1) & 0xffffu) << 16);
                    dw_sc = (vs & 0xffffu) | ((hs & 0xffffu) << 16);
                };
                set_ref_dim(0, ps.DW31.Value, ps.DW39.Value);
                set_ref_dim(1, ps.DW32.Value, ps.DW40.Value);
                set_ref_dim(2, ps.DW33.Value, ps.DW41.Value);
                set_ref_dim(3, ps.DW34.Value, ps.DW42.Value);
                set_ref_dim(4, ps.DW35.Value, ps.DW43.Value);
                set_ref_dim(5, ps.DW36.Value, ps.DW44.Value);
                set_ref_dim(6, ps.DW37.Value, ps.DW45.Value);
                set_ref_dim(7, ps.DW38.Value, ps.DW46.Value);
            }
            ps.DW47.ReferenceFrameOrderHint0ForIntraFrame = ref_info[0].order_hint;
            ps.DW47.ReferenceFrameOrderHint1ForLastFrame  = ref_info[1].order_hint;
            ps.DW47.ReferenceFrameOrderHint2ForLast2Frame = ref_info[2].order_hint;
            ps.DW47.ReferenceFrameOrderHint3ForLast3Frame = ref_info[3].order_hint;
            ps.DW48.ReferenceFrameOrderHint4ForGoldenFrame  = ref_info[4].order_hint;
            ps.DW48.ReferenceFrameOrderHint5ForBwdrefFrame  = ref_info[5].order_hint;
            ps.DW48.ReferenceFrameOrderHint6ForAltref2Frame = ref_info[6].order_hint;
            ps.DW48.ReferenceFrameOrderHint7ForAltrefFrame  = ref_info[7].order_hint;
            cb.emit(ps);
        }

        // 10. AVP_INTER_PRED_STATE
        {
            mhw_vdbox_avp_g12_X::AVP_INTER_PRED_STATE_CMD ip;
            ip.DW2.ActiveReferenceBitmaskForMotionFieldProjection = ref_mask;
            auto pack_oh = [&](int r, uint32_t &lo, uint32_t &hi) {
                uint8_t *o = ref_info[r].ref_order_hints;
                lo = (uint32_t)o[1] | ((uint32_t)o[2] << 8) | ((uint32_t)o[3] << 16) | ((uint32_t)o[4] << 24);
                hi = (hi & 0xff000000u) | (uint32_t)o[5] | ((uint32_t)o[6] << 8) | ((uint32_t)o[7] << 16);
            };
            pack_oh(1, ip.DW1.Value, ip.DW2.Value);
            pack_oh(2, ip.DW3.Value, ip.DW4.Value);
            pack_oh(3, ip.DW5.Value, ip.DW6.Value);
            pack_oh(4, ip.DW7.Value, ip.DW8.Value);
            pack_oh(5, ip.DW9.Value, ip.DW10.Value);
            pack_oh(6, ip.DW11.Value, ip.DW12.Value);
            pack_oh(7, ip.DW13.Value, ip.DW14.Value);
            cb.emit(ip);
        }

        // 11. AVP_SEGMENT_STATE
        for (unsigned i = 0; i < 8; i++) {
            mhw_vdbox_avp_g12_X::AVP_SEGMENT_STATE_CMD seg;
            seg.DW1.SegmentId = i;
            if (pic->pSegmentation) {
                seg.DW2.SegmentFeatureMask = pic->pSegmentation->FeatureEnabled[i];
                seg.DW2.SegmentDeltaQindex = (uint32_t)pic->pSegmentation->FeatureData[i][0] & 0x1ffu;
                // R3-P1-D1: AV1 features 6/7 have 0 data bits; read FeatureEnabled mask bits 6/7.
                seg.DW2.SegmentBlockSkipFlag = (pic->pSegmentation->FeatureEnabled[i] & (1u << 6)) ? 1 : 0;
                seg.DW2.SegmentBlockGlobalmvFlag = (pic->pSegmentation->FeatureEnabled[i] & (1u << 7)) ? 1 : 0;
                seg.DW3.SegmentDeltaLoopFilterLevelLumaVertical   = (uint32_t)pic->pSegmentation->FeatureData[i][1] & 0x7fu;
                seg.DW3.SegmentDeltaLoopFilterLevelLumaHorizontal = (uint32_t)pic->pSegmentation->FeatureData[i][2] & 0x7fu;
                seg.DW3.SegmentDeltaLoopFilterLevelChromaU        = (uint32_t)pic->pSegmentation->FeatureData[i][3] & 0x7fu;
                seg.DW3.SegmentDeltaLoopFilterLevelChromaV        = (uint32_t)pic->pSegmentation->FeatureData[i][4] & 0x7fu;
                seg.DW3.SegmentReferenceFrame                     = (uint32_t)pic->pSegmentation->FeatureData[i][5] & 0x7u;
            }
            seg.DW2.SegmentLosslessFlag = lossless[i] ? 1 : 0;
            if (lossless[i] || !pic->pQuantization->flags.using_qmatrix) {
                seg.DW2.SegmentLumaYQmLevel = 15;
                seg.DW2.SegmentChromaUQmLevel = 15;
                seg.DW2.SegmentChromaVQmLevel = 15;
            } else {
                seg.DW2.SegmentLumaYQmLevel = pic->pQuantization->qm_y;
                seg.DW2.SegmentChromaUQmLevel = pic->pQuantization->qm_u;
                seg.DW2.SegmentChromaVQmLevel = pic->pQuantization->qm_v;
            }
            cb.emit(seg);
            if (!pic->flags.segmentation_enabled) break;
        }

        // 12. AVP_INLOOP_FILTER_STATE
        {
            mhw_vdbox_avp_g12_X::AVP_INLOOP_FILTER_STATE_CMD fil;
            const StdVideoAV1LoopFilter *lf = pic->pLoopFilter;
            const StdVideoAV1CDEF *cdef = pic->pCDEF;
            if (lf) {
                fil.DW1.LumaYDeblockerFilterLevelVertical = lf->loop_filter_level[0];
                fil.DW1.LumaYDeblockerFilterLevelHorizontal = lf->loop_filter_level[1];
                fil.DW1.ChromaUDeblockerFilterLevel = lf->loop_filter_level[2];
                fil.DW1.ChromaVDeblockerFilterLevel = lf->loop_filter_level[3];
                fil.DW1.DeblockerFilterSharpnessLevel = lf->loop_filter_sharpness;
                fil.DW1.DeblockerFilterModeRefDeltaEnableFlag = lf->flags.loop_filter_delta_enabled;
                fil.DW1.DeblockerDeltaLfResolution = pic->delta_lf_res;
                fil.DW1.DeblockerFilterDeltaLfMultiFlag = pic->flags.delta_lf_multi;
                fil.DW1.DeblockerFilterDeltaLfPresentFlag = pic->flags.delta_lf_present;
                fil.DW2.DeblockerFilterRefDeltas0 = (uint32_t)lf->loop_filter_ref_deltas[0] & 0x7fu;
                fil.DW2.DeblockerFilterRefDeltas1 = (uint32_t)lf->loop_filter_ref_deltas[1] & 0x7fu;
                fil.DW2.DeblockerFilterRefDeltas2 = (uint32_t)lf->loop_filter_ref_deltas[2] & 0x7fu;
                fil.DW2.DeblockerFilterRefDeltas3 = (uint32_t)lf->loop_filter_ref_deltas[3] & 0x7fu;
                fil.DW3.DeblockerFilterRefDeltas4 = (uint32_t)lf->loop_filter_ref_deltas[4] & 0x7fu;
                fil.DW3.DeblockerFilterRefDeltas5 = (uint32_t)lf->loop_filter_ref_deltas[5] & 0x7fu;
                fil.DW3.DeblockerFilterRefDeltas6 = (uint32_t)lf->loop_filter_ref_deltas[6] & 0x7fu;
                fil.DW3.DeblockerFilterRefDeltas7 = (uint32_t)lf->loop_filter_ref_deltas[7] & 0x7fu;
                fil.DW4.DeblockerFilterModeDeltas0 = (uint32_t)lf->loop_filter_mode_deltas[0] & 0x7fu;
                fil.DW4.DeblockerFilterModeDeltas1 = (uint32_t)lf->loop_filter_mode_deltas[1] & 0x7fu;
            }
            if (cdef) {
                uint32_t cbits = cdef->cdef_bits;
                if (cbits > 3u) return -1;
                uint32_t cy[8] = {}, cuv[8] = {};
                for (unsigned i = 0; i < (1u << cbits); i++) {
                    cy[i]  = (cdef->cdef_y_pri_strength[i] << 2) + cdef->cdef_y_sec_strength[i];
                    cuv[i] = (cdef->cdef_uv_pri_strength[i] << 2) + cdef->cdef_uv_sec_strength[i];
                }
                fil.DW5.CdefYStrength0 = cy[0]; fil.DW5.CdefYStrength1 = cy[1];
                fil.DW5.CdefYStrength2 = cy[2]; fil.DW5.CdefYStrength3 = cy[3];
                fil.DW5.CdefBits = cdef->cdef_bits;
                fil.DW5.CdefFilterDampingFactorMinus3 = cdef->cdef_damping_minus_3;
                fil.DW6.CdefYStrength4 = cy[4]; fil.DW6.CdefYStrength5 = cy[5];
                fil.DW6.CdefYStrength6 = cy[6]; fil.DW6.CdefYStrength7 = cy[7];
                fil.DW7.CdefUvStrength0 = cuv[0]; fil.DW7.CdefUvStrength1 = cuv[1];
                fil.DW7.CdefUvStrength2 = cuv[2]; fil.DW7.CdefUvStrength3 = cuv[3];
                fil.DW8.CdefUvStrength4 = cuv[4]; fil.DW8.CdefUvStrength5 = cuv[5];
                fil.DW8.CdefUvStrength6 = cuv[6]; fil.DW8.CdefUvStrength7 = cuv[7];
            }
            fil.DW9.SuperResUpscaledFrameWidthMinus1 = frame_w - 1;
            fil.DW9.SuperResDenom = pic->flags.use_superres ? (uint32_t)denom : 8u;
            fil.DW9.HorzSuperResEnableFlag = pic->flags.use_superres;
            fil.DW10.FrameLoopRestorationFilterTypeForLumaY = lr_type[0];
            fil.DW10.FrameLoopRestorationFilterTypeForChromaU = lr_type[1];
            fil.DW10.FrameLoopRestorationFilterTypeForChromaV = lr_type[2];
            bool lr_en = (lr_type[0] || lr_type[1] || lr_type[2]);
            if (lr_en && pic->pLoopRestoration) {
                fil.DW10.LoopRestorationUnitSizeForLumaY = pic->pLoopRestoration->LoopRestorationSize[0];
                if (lr_type[1] || lr_type[2])
                    fil.DW10.UseSameLoopRestorationUnitSizeForChromasUvFlag =
                        (pic->pLoopRestoration->LoopRestorationSize[0] == pic->pLoopRestoration->LoopRestorationSize[1]) ? 1 : 0;
            }
            fil.DW11.LumaPlaneXStepQn = luma_xstep_qn;
            fil.DW12.LumaPlaneX0Qn = luma_x0_qn[t];
            fil.DW13.ChromaPlaneXStepQn = chroma_xstep_qn;
            fil.DW14.ChromaPlaneX0Qn = chroma_x0_qn[t];
            cb.emit(fil);
        }

        // 13. AVP_TILE_CODING
        uint32_t col = t % tile_cols;
        uint32_t row = t / tile_cols;
        bool last_tile = ((col == tile_cols - 1) && (row == tile_rows - 1)) || (t == tile_count - 1);
        {
            mhw_vdbox_avp_g12_X::AVP_TILE_CODING_CMD til;
            til.DW1.FrameTileId = t;
            til.DW1.TgTileNum = t;
            til.DW1.TileGroupId = 0;
            til.DW2.TileColumnPositionInSbUnit = tile_col_start[col];
            til.DW2.TileRowPositionInSbUnit = tile_row_start[row];
            til.DW3.TileWidthInSuperblockUnitMinus1 = pic->pTileInfo ? pic->pTileInfo->pWidthInSbsMinus1[col] : 0;
            til.DW3.TileHeightInSuperblockUnitMinus1 = pic->pTileInfo ? pic->pTileInfo->pHeightInSbsMinus1[row] : 0;
            til.DW4.IslasttileofrowFlag = (col == tile_cols - 1) ? 1 : 0;
            til.DW4.IslasttileofcolumnFlag = (row == tile_rows - 1) ? 1 : 0;
            til.DW4.IsstarttileoftilegroupFlag = (t == 0) ? 1 : 0;
            til.DW4.IsendtileoftilegroupFlag = last_tile ? 1 : 0;
            til.DW4.IslasttileofframeFlag = last_tile ? 1 : 0;
            til.DW4.DisableCdfUpdateFlag = pic->flags.disable_cdf_update;
            til.DW4.DisableFrameContextUpdateFlag =
                (pic->flags.disable_frame_end_update_cdf || (pic->pTileInfo && t != pic->pTileInfo->context_update_tile_id)) ? 1 : 0;
            til.DW5.NumberOfActiveBePipes = 1;
            til.DW5.NumOfTileColumnsMinus1InAFrame = tile_cols - 1;
            til.DW5.NumOfTileRowsMinus1InAFrame = tile_rows - 1;
            cb.emit(til);
        }

        // 14. AVP_BSD_OBJECT
        {
            if (!av1_pic_info->pTileSizes || !av1_pic_info->pTileOffsets) return -1;
            uint64_t t_off = frame_info->srcBufferOffset + (uint64_t)av1_pic_info->pTileOffsets[t];
            uint64_t t_sz  = (uint64_t)av1_pic_info->pTileSizes[t];
            if (t_sz == 0u || t_off > src_buf->buf.size || t_sz > src_buf->buf.size - t_off) return -1;
            mhw_vdbox_avp_g12_X::AVP_BSD_OBJECT_CMD bsd;
            bsd.DW1.Value = av1_pic_info->pTileSizes[t];
            bsd.DW2.Value = (uint32_t)(frame_info->srcBufferOffset & 4095ULL) + av1_pic_info->pTileOffsets[t];
            cb.emit(bsd);
        }

        // 15. Flush on last tile
        if (last_tile) {
            mhw_mi_g12_X::VD_CONTROL_STATE_CMD vd;
            vd.DW0.MediaInstructionCommand = 0x0A;
            vd.DW0.MediaInstructionOpcode = 0x03; // AVP = 3
            vd.DW2.MemoryImplicitFlush = 1;
            cb.emit(vd);

            mhw_vdbox_vdenc_g12_X::VD_PIPELINE_FLUSH_CMD pf;
            pf.DW1.AvpPipelineDone = 1;
            pf.DW1.VdCommandMessageParserDone = 1;
            pf.DW1.AvpPipelineCommandFlush = 1;
            cb.emit(pf);
        }

        if (getenv("V9_FRAME_INFO")) {
            fprintf(stderr, "[v9f] t=%u/%u ft=%d oh=%u prf=%u np=%zu\n",
                    t, tile_count, (int)pic->frame_type, pic->OrderHint, pic->primary_ref_frame, cb.patches.size());
        }
        bool do_wait = last_tile || (tile_count > 32u && (t % 32u == 31u));
        int sr = v9_vcs_submit_ex(s->vcs, cb.dw.data(), (uint32_t)cb.dw.size(),
                                  cb.patches.data(), (uint32_t)cb.patches.size(),
                                  do_wait ? 1 : 0);
        if (sr != 0) {
            if (any_unwaited) {
                uint32_t noop_dw[2] = { 0u, 0u };
                (void)v9_vcs_submit_ex(s->vcs, noop_dw, 2u, nullptr, 0u, 1);
            }
            return sr;
        }
        any_unwaited = !do_wait;
    }

    // Track prev_ref coded width
    if (frame_info->pSetupReferenceSlot) {
        int32_t slot = frame_info->pSetupReferenceSlot->slotIndex;
        if (slot >= 0 && slot < 16) {
            s->prev_refs[slot].img = out_img;
            s->prev_refs[slot].coded_width = coded_w;
            s->prev_refs[slot].default_cdf_idx = out_img->default_cdf_idx;
        }
    }

    return 0;
}

#include <dispatch/dispatch.h>
#if defined(__AVX2__)
#include <immintrin.h>
#endif

static void v9_detile_y_band_scalar(const uint8_t *src, uint32_t tiles_per_row,
                                    uint8_t *dst, uint32_t dst_stride,
                                    uint32_t width_bytes, uint32_t height,
                                    uint32_t ty_begin, uint32_t ty_end) {
    uint32_t full_tiles = width_bytes >> 7;
    uint32_t rem = width_bytes & 127u;
    for (uint32_t ty = ty_begin; ty < ty_end; ty++) {
        uint32_t y0 = ty << 5;
        uint32_t rows = (y0 + 32u <= height) ? 32u : (height - y0);
        const uint8_t *tile_row = src + (size_t)ty * tiles_per_row * 4096u;
        uint8_t *dst_band = dst + (size_t)y0 * dst_stride;

        for (uint32_t tx = 0; tx < full_tiles; tx++) {
            const uint8_t *tile = tile_row + (size_t)tx * 4096u;
            uint8_t *dtile = dst_band + (size_t)tx * 128u;
            for (uint32_t ry = 0; ry < rows; ry++) {
                uint8_t *d = dtile + (size_t)ry * dst_stride;
                const uint8_t *s = tile + (size_t)ry * 16u;
                for (uint32_t col = 0; col < 8; col++) {
                    memcpy(d + col * 16u, s + col * 512u, 16);
                }
            }
        }
        if (rem) {
            const uint8_t *tile = tile_row + (size_t)full_tiles * 4096u;
            uint8_t *dtile = dst_band + (size_t)full_tiles * 128u;
            for (uint32_t ry = 0; ry < rows; ry++) {
                uint8_t *d = dtile + (size_t)ry * dst_stride;
                const uint8_t *s = tile + (size_t)ry * 16u;
                uint32_t x = 0, col = 0;
                for (; x + 16u <= rem; x += 16u, col++) {
                    memcpy(d + x, s + col * 512u, 16);
                }
                if (x < rem) {
                    memcpy(d + x, s + col * 512u, rem - x);
                }
            }
        }
    }
}

#if defined(__AVX2__)
template <bool UseStreamLoad, bool UseStreamStore>
static void v9_detile_y_band_avx2(const uint8_t *src, uint32_t tiles_per_row,
                                  uint8_t *dst, uint32_t dst_stride,
                                  uint32_t width_bytes, uint32_t height,
                                  uint32_t ty_begin, uint32_t ty_end) {
    uint32_t full_tiles = width_bytes >> 7;
    uint32_t rem = width_bytes & 127u;
    const bool src_aligned32 = (((uintptr_t)src & 31u) == 0);

    for (uint32_t ty = ty_begin; ty < ty_end; ty++) {
        uint32_t y0 = ty << 5;
        uint32_t rows = (y0 + 32u <= height) ? 32u : (height - y0);
        uint32_t pairs = rows >> 1;
        const uint8_t *tile_row = src + (size_t)ty * tiles_per_row * 4096u;
        uint8_t *dst_band = dst + (size_t)y0 * dst_stride;

        for (uint32_t tx = 0; tx < full_tiles; tx++) {
            const uint8_t *tile = tile_row + (size_t)tx * 4096u;
            uint8_t *dtile = dst_band + (size_t)tx * 128u;

            // Process 2 rows x 128 bytes per iteration using 2x2 128-bit AVX2 lane transposes.
            // Every 4 KB tile stays hot in L1D/DTLB; loads are 32-byte aligned, stores are 32-byte contiguous.
            uint8_t *d0 = dtile;
            for (uint32_t p = 0; p < pairs; p++) {
                uint8_t *d1 = d0 + dst_stride;
                const uint8_t *s = tile + (size_t)p * 32u;

                auto load256 = [src_aligned32](const uint8_t *ptr) -> __m256i {
                    if constexpr (UseStreamLoad) {
                        if (src_aligned32) return _mm256_stream_load_si256((const __m256i *)ptr);
                    }
                    return _mm256_loadu_si256((const __m256i *)ptr);
                };
                auto store256 = [](uint8_t *ptr, __m256i v) {
                    if constexpr (UseStreamStore) {
                        _mm256_stream_si256((__m256i *)ptr, v);
                    } else {
                        _mm256_storeu_si256((__m256i *)ptr, v);
                    }
                };

                __m256i a0 = load256(s + 0 * 512);
                __m256i b0 = load256(s + 1 * 512);
                __m256i a2 = load256(s + 2 * 512);
                __m256i b2 = load256(s + 3 * 512);
                __m256i a4 = load256(s + 4 * 512);
                __m256i b4 = load256(s + 5 * 512);
                __m256i a6 = load256(s + 6 * 512);
                __m256i b6 = load256(s + 7 * 512);

                store256(d0 +  0, _mm256_permute2x128_si256(a0, b0, 0x20));
                store256(d0 + 32, _mm256_permute2x128_si256(a2, b2, 0x20));
                store256(d0 + 64, _mm256_permute2x128_si256(a4, b4, 0x20));
                store256(d0 + 96, _mm256_permute2x128_si256(a6, b6, 0x20));

                store256(d1 +  0, _mm256_permute2x128_si256(a0, b0, 0x31));
                store256(d1 + 32, _mm256_permute2x128_si256(a2, b2, 0x31));
                store256(d1 + 64, _mm256_permute2x128_si256(a4, b4, 0x31));
                store256(d1 + 96, _mm256_permute2x128_si256(a6, b6, 0x31));

                d0 = d1 + dst_stride;
            }
            if (rows & 1u) {
                uint32_t ry = rows - 1u;
                const uint8_t *s = tile + (size_t)ry * 16u;
                for (uint32_t col = 0; col < 8; col++) {
                    _mm_storeu_si128((__m128i *)(d0 + col * 16u), _mm_loadu_si128((const __m128i *)(s + col * 512u)));
                }
            }
        }
        if (rem) {
            const uint8_t *tile = tile_row + (size_t)full_tiles * 4096u;
            uint8_t *dtile = dst_band + (size_t)full_tiles * 128u;
            for (uint32_t ry = 0; ry < rows; ry++) {
                uint8_t *d = dtile + (size_t)ry * dst_stride;
                const uint8_t *s = tile + (size_t)ry * 16u;
                uint32_t x = 0, col = 0;
                for (; x + 16u <= rem; x += 16u, col++) {
                    _mm_storeu_si128((__m128i *)(d + x), _mm_loadu_si128((const __m128i *)(s + col * 512u)));
                }
                if (x < rem) {
                    memcpy(d + x, s + col * 512u, rem - x);
                }
            }
        }
    }
    if constexpr (UseStreamStore) {
        _mm_sfence();
    }
}
#endif

struct V9DetileJob {
    const uint8_t *src;
    uint32_t tiles_per_row;
    uint8_t *dst;
    uint32_t dst_stride;
    uint32_t width_bytes;
    uint32_t height;
    uint32_t tile_rows;
    uint32_t n_chunks;
    int mode; // 0=scalar, 1=avx2, 2=avx2_ntload, 3=avx2_ntstore
};

static void v9_detile_worker(void *ctx, size_t chunk) {
    const auto *j = (const V9DetileJob *)ctx;
    uint32_t ty0 = (uint32_t)((chunk * j->tile_rows) / j->n_chunks);
    uint32_t ty1 = (uint32_t)(((chunk + 1) * j->tile_rows) / j->n_chunks);
    if (ty0 >= ty1) return;
#if defined(__AVX2__)
    if (j->mode == 3) {
        v9_detile_y_band_avx2<false, true>(j->src, j->tiles_per_row, j->dst, j->dst_stride, j->width_bytes, j->height, ty0, ty1);
        return;
    }
    if (j->mode == 2) {
        v9_detile_y_band_avx2<true, false>(j->src, j->tiles_per_row, j->dst, j->dst_stride, j->width_bytes, j->height, ty0, ty1);
        return;
    }
    if (j->mode == 1) {
        v9_detile_y_band_avx2<false, false>(j->src, j->tiles_per_row, j->dst, j->dst_stride, j->width_bytes, j->height, ty0, ty1);
        return;
    }
#endif
    v9_detile_y_band_scalar(j->src, j->tiles_per_row, j->dst, j->dst_stride, j->width_bytes, j->height, ty0, ty1);
}

void v9_detile_y_plane(const uint8_t *src, uint32_t src_pitch,
                       uint8_t *dst, uint32_t dst_stride,
                       uint32_t width_bytes, uint32_t height) {
    if (!src || !dst || width_bytes == 0 || height == 0) return;
    uint32_t tiles_per_row = src_pitch >> 7;
    uint32_t tile_rows = (height + 31u) >> 5;

    static int detile_mode = -1;
    int dm = __atomic_load_n(&detile_mode, __ATOMIC_ACQUIRE);
    if (dm < 0) {
        if (getenv("V9_DETILE_SCALAR")) dm = 0;
#if defined(__AVX2__)
        else if (getenv("V9_DETILE_NT")) dm = 2;
        else if (getenv("V9_DETILE_WB")) dm = 1;
        else dm = 3; // default: AVX2 + non-temporal streaming stores when 32B aligned
#else
        else dm = 0;
#endif
        __atomic_store_n(&detile_mode, dm, __ATOMIC_RELEASE);
    }
    static int no_mt = -1;
    int nmt = __atomic_load_n(&no_mt, __ATOMIC_ACQUIRE);
    if (nmt < 0) {
        nmt = getenv("V9_DETILE_NOMT") ? 1 : 0;
        __atomic_store_n(&no_mt, nmt, __ATOMIC_RELEASE);
    }

    int eff_mode = dm;
    if (eff_mode == 3 && ((((uintptr_t)dst & 31u) != 0) || ((dst_stride & 31u) != 0))) {
        eff_mode = 1; // fall back safely to unaligned AVX2 stores
    }

    size_t total_bytes = (size_t)width_bytes * height;
    if (!nmt && total_bytes >= 512u * 1024u && tile_rows >= 4u) {
        uint32_t n_chunks = tile_rows < 8u ? tile_rows : 8u;
        V9DetileJob job = {src, tiles_per_row, dst, dst_stride, width_bytes, height, tile_rows, n_chunks, eff_mode};
        dispatch_apply_f(n_chunks, dispatch_get_global_queue(QOS_CLASS_USER_INTERACTIVE, 0), &job, v9_detile_worker);
    } else {
        V9DetileJob job = {src, tiles_per_row, dst, dst_stride, width_bytes, height, tile_rows, 1u, eff_mode};
        v9_detile_worker(&job, 0);
    }
}
