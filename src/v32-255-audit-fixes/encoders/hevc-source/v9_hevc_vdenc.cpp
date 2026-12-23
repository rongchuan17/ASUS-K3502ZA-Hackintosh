#include "v9_hevc_vdenc.h"
#include "v9_vcs.h"

#include "mhw_mi_hwcmd_g12_X.h"
#include "mhw_vdbox_hcp_hwcmd_g12_X.h"
#include "mhw_vdbox_vdenc_hwcmd_g12_X.h"

// Gen12 VCS0 HCP MMIO register offsets (from ref/mhw_mmio_g12.h)
static constexpr uint32_t kHcpEncBitstreamByteCountFrameReg         = 0x1C28A0u;
static constexpr uint32_t kHcpEncBitstreamByteCountFrameNoHeaderReg = 0x1C28A4u;
static constexpr uint32_t kHcpEncImageStatusMaskReg                 = 0x1C28B8u;
static constexpr uint32_t kHcpEncImageStatusCtrlReg                 = 0x1C28BCu;
static constexpr uint32_t kHcpCabacStatusReg                        = 0x1C2804u;

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#ifdef __AVX2__
#include <immintrin.h>
#endif

namespace {

static inline uint32_t align_up(uint32_t v, uint32_t a) {
    return (v + a - 1u) & ~(a - 1u);
}

#ifdef __AVX2__
// Write one 4-row strip (ry .. ry+3) of a 128B-wide Tile-Y tile via 32B AVX2 WC-friendly stores.
static inline void swizzle_tiley_4rows_avx2(uint8_t *tile_dst, uint32_t ry,
                                            const uint8_t *src_row0, uint32_t src_stride) {
    const uint8_t *s0 = src_row0;
    const uint8_t *s1 = src_row0 + (size_t)src_stride;
    const uint8_t *s2 = src_row0 + (size_t)src_stride * 2u;
    const uint8_t *s3 = src_row0 + (size_t)src_stride * 3u;
    for (uint32_t ow2 = 0; ow2 < 4; ow2++) {
        uint32_t xoff = ow2 * 32u;
        __m256i v0 = _mm256_loadu_si256((const __m256i *)(s0 + xoff));
        __m256i v1 = _mm256_loadu_si256((const __m256i *)(s1 + xoff));
        __m256i v2 = _mm256_loadu_si256((const __m256i *)(s2 + xoff));
        __m256i v3 = _mm256_loadu_si256((const __m256i *)(s3 + xoff));

        __m256i lo01 = _mm256_permute2x128_si256(v0, v1, 0x20);
        __m256i lo23 = _mm256_permute2x128_si256(v2, v3, 0x20);
        __m256i hi01 = _mm256_permute2x128_si256(v0, v1, 0x31);
        __m256i hi23 = _mm256_permute2x128_si256(v2, v3, 0x31);

        uint8_t *dL = tile_dst + (size_t)(ow2 * 2u + 0u) * 512u + (size_t)ry * 16u;
        uint8_t *dR = tile_dst + (size_t)(ow2 * 2u + 1u) * 512u + (size_t)ry * 16u;
        _mm256_storeu_si256((__m256i *)(dL +  0), lo01);
        _mm256_storeu_si256((__m256i *)(dL + 32), lo23);
        _mm256_storeu_si256((__m256i *)(dR +  0), hi01);
        _mm256_storeu_si256((__m256i *)(dR + 32), hi23);
    }
}
#endif

// Fast linear -> Intel Gen12 Tile-Y (128B x 32-row 4KB tile) swizzle for 2D plane.
// Processes tile-by-tile with zero heap allocation and cache-line sequential WC stores.
static void copy_linear_to_tiley(uint8_t *dst, uint32_t dst_pitch,
                                 const uint8_t *src, uint32_t src_stride,
                                 uint32_t copy_w, uint32_t copy_h,
                                 uint32_t aligned_w, uint32_t aligned_h,
                                 uint8_t pad_byte, bool repeat_edge) {
    uint32_t tiles_x = dst_pitch >> 7; // / 128
    uint32_t tiles_y = (aligned_h + 31u) >> 5;
    alignas(32) uint8_t tile_tmp[32][128];

    for (uint32_t ty = 0; ty < tiles_y; ty++) {
        uint32_t y0 = ty * 32u;
        uint32_t rows = std::min(32u, aligned_h - y0);
        bool full_y = (rows == 32u) && (y0 + 32u <= copy_h);

        for (uint32_t tx = 0; tx < tiles_x; tx++) {
            uint32_t x0 = tx * 128u;
            uint8_t *tile_dst = dst + (size_t)ty * tiles_x * 4096u + (size_t)tx * 4096u;
            bool full_x = (x0 + 128u <= copy_w);

            if (full_x && full_y) {
#ifdef __AVX2__
                const uint8_t *sp = src + (size_t)y0 * src_stride + x0;
                for (uint32_t ry = 0; ry < 32u; ry += 4u) {
                    swizzle_tiley_4rows_avx2(tile_dst, ry, sp, src_stride);
                    sp += (size_t)src_stride * 4u;
                }
                continue;
#endif
            }

            // Build padded 128B x rows scratch tile on stack (only for edge tiles or non-AVX2)
            for (uint32_t ry = 0; ry < rows; ry++) {
                uint32_t sy = (y0 + ry < copy_h) ? (y0 + ry) : (copy_h - 1u);
                const uint8_t *srow = src + (size_t)sy * src_stride;
                uint8_t *trow = tile_tmp[ry];

                if (x0 + 128u <= copy_w) {
                    memcpy(trow, srow + x0, 128);
                } else {
                    uint32_t valid = (copy_w > x0) ? (copy_w - x0) : 0u;
                    if (valid > 0u) memcpy(trow, srow + x0, valid);

                    uint32_t aw_end = (aligned_w > x0) ? std::min(128u, aligned_w - x0) : 0u;
                    if (aw_end > valid) {
                        uint8_t pb = repeat_edge ? srow[copy_w - 1u] : pad_byte;
                        memset(trow + valid, pb, aw_end - valid);
                    }
                    uint32_t pitch_start = std::max(valid, aw_end);
                    if (pitch_start < 128u) {
                        memset(trow + pitch_start, pad_byte, 128u - pitch_start);
                    }
                }
            }

#ifdef __AVX2__
            if (rows == 32u) {
                for (uint32_t ry = 0; ry < 32u; ry += 4u) {
                    swizzle_tiley_4rows_avx2(tile_dst, ry, tile_tmp[ry], 128u);
                }
                continue;
            }
#endif
            for (uint32_t ry = 0; ry < rows; ry++) {
                const uint8_t *sp = (full_x && full_y)
                    ? (src + (size_t)(y0 + ry) * src_stride + x0)
                    : tile_tmp[ry];
                uint8_t *tp = tile_dst + (size_t)ry * 16u;
                for (uint32_t ow = 0; ow < 8u; ow++) {
                    memcpy(tp + (size_t)ow * 512u, sp + (size_t)ow * 16u, 16);
                }
            }
        }
    }
}

// Fast linear -> Intel Gen12 Tile-Y (128B x 32-row 4KB tile) swizzle for 16-bit/sample P010 planes.
// copy_w_px and aligned_w_px are counts of 16-bit elements (width for Y; width for interleaved UV pairs).
static void copy_linear_to_tiley_p010(uint8_t *dst, uint32_t dst_pitch,
                                      const uint16_t *src, uint32_t src_stride_bytes,
                                      uint32_t copy_w_px, uint32_t copy_h,
                                      uint32_t aligned_w_px, uint32_t aligned_h,
                                      uint16_t pad_val, bool repeat_edge) {
    uint32_t copy_w_bytes = copy_w_px * 2u;
    uint32_t aligned_w_bytes = aligned_w_px * 2u;
    uint32_t tiles_x = dst_pitch >> 7;
    uint32_t tiles_y = (aligned_h + 31u) >> 5;
    alignas(32) uint8_t tile_tmp[32][128];

    for (uint32_t ty = 0; ty < tiles_y; ty++) {
        uint32_t y0 = ty * 32u;
        uint32_t rows = std::min(32u, aligned_h - y0);
        bool full_y = (rows == 32u) && (y0 + 32u <= copy_h);

        for (uint32_t tx = 0; tx < tiles_x; tx++) {
            uint32_t x0 = tx * 128u;
            uint8_t *tile_dst = dst + (size_t)ty * tiles_x * 4096u + (size_t)tx * 4096u;
            bool full_x = (x0 + 128u <= copy_w_bytes);

            if (full_x && full_y) {
#ifdef __AVX2__
                const uint8_t *sp = (const uint8_t *)src + (size_t)y0 * src_stride_bytes + x0;
                for (uint32_t ry = 0; ry < 32u; ry += 4u) {
                    swizzle_tiley_4rows_avx2(tile_dst, ry, sp, src_stride_bytes);
                    sp += (size_t)src_stride_bytes * 4u;
                }
                continue;
#endif
            }

            uint32_t x0_px = x0 >> 1;
            for (uint32_t ry = 0; ry < rows; ry++) {
                uint32_t sy = (y0 + ry < copy_h) ? (y0 + ry) : (copy_h - 1u);
                const uint8_t *srow_b = (const uint8_t *)src + (size_t)sy * src_stride_bytes;
                uint16_t *trow16 = (uint16_t *)tile_tmp[ry];

                if (x0 + 128u <= copy_w_bytes) {
                    memcpy(trow16, srow_b + (size_t)x0_px * 2u, 128);
                } else {
                    uint32_t valid_px = (copy_w_px > x0_px) ? std::min(64u, copy_w_px - x0_px) : 0u;
                    if (valid_px > 0u) memcpy(trow16, srow_b + (size_t)x0_px * 2u, (size_t)valid_px * 2u);

                    uint32_t aw_end_px = (aligned_w_px > x0_px) ? std::min(64u, aligned_w_px - x0_px) : 0u;
                    uint16_t edge_px = pad_val;
                    if (repeat_edge && copy_w_px > 0u) {
                        memcpy(&edge_px, srow_b + (size_t)(copy_w_px - 1u) * 2u, sizeof(edge_px));
                    }
                    for (uint32_t k = valid_px; k < aw_end_px; k++) trow16[k] = edge_px;

                    uint32_t pitch_start_px = std::max(valid_px, aw_end_px);
                    for (uint32_t k = pitch_start_px; k < 64u; k++) trow16[k] = pad_val;
                }
            }

#ifdef __AVX2__
            if (rows == 32u) {
                for (uint32_t ry = 0; ry < 32u; ry += 4u) {
                    swizzle_tiley_4rows_avx2(tile_dst, ry, tile_tmp[ry], 128u);
                }
                continue;
            }
#endif
            for (uint32_t ry = 0; ry < rows; ry++) {
                const uint8_t *sp = (full_x && full_y)
                    ? ((const uint8_t *)src + (size_t)(y0 + ry) * src_stride_bytes + x0)
                    : tile_tmp[ry];
                uint8_t *tp = tile_dst + (size_t)ry * 16u;
                for (uint32_t ow = 0; ow < 8u; ow++) {
                    memcpy(tp + (size_t)ow * 512u, sp + (size_t)ow * 16u, 16);
                }
            }
        }
    }
}

// HEVC RBSP / Exp-Golomb bit writer
struct BitWriter {
    std::vector<uint8_t> bytes;
    uint32_t cur = 0;
    int bits = 0;

    void put_bits(uint32_t val, int n) {
        for (int i = n - 1; i >= 0; i--) {
            cur = (cur << 1) | ((val >> i) & 1u);
            bits++;
            if (bits == 8) {
                bytes.push_back((uint8_t)cur);
                cur = 0;
                bits = 0;
            }
        }
    }

    void put_ue(uint32_t v) {
        uint32_t code = v + 1u;
        int len = 0;
        for (uint32_t t = code; t > 0; t >>= 1) len++;
        put_bits(0, len - 1);
        put_bits(code, len);
    }

    void put_se(int32_t v) {
        uint32_t mapped = (v <= 0) ? (uint32_t)(-2 * v) : (uint32_t)(2 * v - 1);
        put_ue(mapped);
    }

    // HEVC rbsp_trailing_bits() and byte_alignment() have the exact same syntax:
    // 1 bit '1', followed by '0' bits until byte-aligned.
    void byte_align_one() {
        put_bits(1, 1);
        if (bits > 0) put_bits(0, 8 - bits);
    }

    size_t total_bits() const { return bytes.size() * 8 + (size_t)bits; }

    std::vector<uint8_t> finish_raw_partial() const {
        std::vector<uint8_t> out = bytes;
        if (bits > 0) {
            out.push_back((uint8_t)(cur << (8 - bits)));
        }
        return out;
    }

    // Add 2-byte HEVC NAL unit header + emulation prevention bytes (0x00 0x00 0x03)
    std::vector<uint8_t> to_hevc_ebsp_nal(uint8_t nal_unit_type) const {
        std::vector<uint8_t> out;
        out.reserve(bytes.size() + 12);
        out.push_back((uint8_t)((nal_unit_type & 0x3fu) << 1)); // forbidden_zero=0, nal_unit_type, nuh_layer_id[5:5]=0
        out.push_back(0x01); // nuh_layer_id[4:0]=0, nuh_temporal_id_plus1=1
        int zeros = 0;
        for (uint8_t b : bytes) {
            if (zeros == 2 && b <= 3) {
                out.push_back(0x03);
                zeros = 0;
            }
            out.push_back(b);
            zeros = (b == 0) ? (zeros + 1) : 0;
        }
        return out;
    }
};

static uint32_t choose_hevc_level_idc(uint32_t w, uint32_t h) {
    uint64_t luma = (uint64_t)w * h;
    if (luma <= 552960ULL)  return 93;  // Level 3.1 (<= 960x540 / 1280x432)
    if (luma <= 983040ULL)  return 93;  // Level 3.1 (<= 1280x720)
    if (luma <= 2228224ULL) return 120; // Level 4.0 (<= 1920x1080)
    if (luma <= 8912896ULL) return 150; // Level 5.0 (<= 4096x2160)
    return 153;                         // Level 5.1
}

static void write_profile_tier_level(BitWriter &bw, uint32_t level_idc, bool is_10bit) {
    uint32_t prof = is_10bit ? 2u : 1u; // 2=Main 10, 1=Main
    bw.put_bits(0, 2);      // general_profile_space
    bw.put_bits(0, 1);      // general_tier_flag (Main tier)
    bw.put_bits(prof, 5);   // general_profile_idc
    for (int i = 0; i < 32; i++) {
        bw.put_bits(i == (int)prof ? 1 : 0, 1); // general_profile_compatibility_flag[32]
    }
    bw.put_bits(1, 1);      // general_progressive_source_flag
    bw.put_bits(0, 1);      // general_interlaced_source_flag
    bw.put_bits(1, 1);      // general_non_packed_constraint_flag
    bw.put_bits(1, 1);      // general_frame_only_constraint_flag
    // general_reserved_zero_44bits
    bw.put_bits(0, 22);
    bw.put_bits(0, 22);
    bw.put_bits(level_idc, 8); // general_level_idc
}

struct CmdBuilder {
    std::vector<uint32_t> dw;
    std::vector<V9VcsPatch> patches;

    uint32_t pos() const { return (uint32_t)dw.size(); }

    template <typename T>
    uint32_t emit(const T &cmd) {
        uint32_t start = pos();
        static_assert(sizeof(T) % 4 == 0, "cmd size must be multiple of 4");
        const uint32_t *u = reinterpret_cast<const uint32_t *>(&cmd);
        dw.insert(dw.end(), u, u + sizeof(T) / 4);
        return start;
    }

    void emit_raw(const void *data, size_t n_bytes) {
        size_t n_dw = (n_bytes + 3) / 4;
        size_t old = dw.size();
        dw.resize(old + n_dw, 0);
        memcpy(dw.data() + old, data, n_bytes);
    }

    void add_patch(uint32_t cmd_dw_off, const V9VcsBuf &buf, uint32_t byte_off, uint8_t is_write) {
        V9VcsPatch p{};
        p.cmd_dw_off = cmd_dw_off;
        p.res_id = buf.res_id;
        p.byte_off = byte_off;
        p.is_write = is_write;
        patches.push_back(p);
    }
};

} // namespace

struct V9HevcEnc {
    V9HevcEncConfig cfg{};
    V9VcsCtx *vcs = nullptr;

    bool is_10bit = false;
    uint32_t aligned_w = 0;   // multiple of 8 (MinCB)
    uint32_t aligned_h = 0;   // multiple of 8 (MinCB)
    uint32_t ctb_w = 0;       // ceil(aligned_w / 64)
    uint32_t ctb_h = 0;       // ceil(aligned_h / 64)

    // Linear NV12 input surface
    uint32_t src_pitch = 0;
    uint32_t src_uv_y_off = 0;
    uint64_t src_size = 0;

    // Tile-Y Reconstructed NV12 surface (ping-pong x2)
    uint32_t recon_pitch = 0;
    uint32_t recon_uv_y_off = 0;
    uint64_t recon_size = 0;

    // 4x Downscaled Reconstructed Tile-Y NV12 surface (ping-pong x2)
    uint32_t ds4_w = 0;
    uint32_t ds4_h = 0;
    uint32_t ds4_pitch = 0;
    uint32_t ds4_uv_y_off = 0;
    uint64_t ds4_size = 0;

    // 8x Downscaled Reconstructed Tile-Y NV12 surface (ping-pong x2)
    uint32_t ds8_w = 0;
    uint32_t ds8_h = 0;
    uint32_t ds8_pitch = 0;
    uint32_t ds8_uv_y_off = 0;
    uint64_t ds8_size = 0;

    // GPU buffers
    V9VcsBuf buf_src{};
    V9VcsBuf buf_recon[2]{};
    V9VcsBuf buf_ds4[2]{};
    V9VcsBuf buf_ds8[2]{};
    V9VcsBuf buf_mv[2]{};
    V9VcsBuf buf_bitstream{};

    // HCP scratch / rowstore buffers
    V9VcsBuf buf_df_line{};
    V9VcsBuf buf_df_tile_line{};
    V9VcsBuf buf_df_tile_col{};
    V9VcsBuf buf_md_line{};
    V9VcsBuf buf_md_tile_line{};
    V9VcsBuf buf_md_tile_col{};
    V9VcsBuf buf_sao_line{};
    V9VcsBuf buf_sao_tile_line{};
    V9VcsBuf buf_sao_tile_col{};
    V9VcsBuf buf_sao_rowstore{};
    V9VcsBuf buf_sse_rowstore{};

    // VDEnc scratch buffers
    V9VcsBuf buf_vdenc_rowstore{};
    V9VcsBuf buf_vdenc_tile_rowstore{};
    V9VcsBuf buf_vdenc_coloc_mv{};
    V9VcsBuf buf_stats{};
    V9VcsBuf buf_status{};

    // Pre-built parameter set NALs (without start codes)
    std::vector<uint8_t> vps_nal;
    std::vector<uint8_t> sps_nal;
    std::vector<uint8_t> pps_nal;
    std::vector<uint8_t> last_slice_nal;

    // Sequence / RC state
    uint32_t frame_index = 0;
    uint32_t poc = 0;
    int      cur_recon_slot = 0;
    int      has_ref = 0;

    // Lightweight SW BRC state
    uint32_t gop_hint = 60;
    int      cqp_qp = 26;
    double   rc_qp = 26.0;
    double   rc_idr_qp = -1.0;
    double   rc_buf_fullness = 0.0;
    FILE    *trace_csv = nullptr;
};

static inline double hevc_estimate_init_qp(uint32_t w, uint32_t h, uint32_t fps_num, uint32_t fps_den, uint32_t bitrate_bps) {
    if (bitrate_bps == 0) return 26.0;
    double fps = std::max(1.0, (double)fps_num / std::max(1u, fps_den));
    double pps = std::max(1.0, (double)w * (double)h * fps);
    double bpp = (double)bitrate_bps / pps;
    double q = 26.0 - 4.8 * std::log2(std::max(bpp, 0.004) / 0.10);
    return std::clamp(q, 14.0, 46.0);
}

static void build_vps_sps_pps(V9HevcEnc *e) {
    uint32_t level_idc = choose_hevc_level_idc(e->aligned_w, e->aligned_h);

    // 1. VPS (NAL type 32)
    {
        BitWriter vps;
        vps.put_bits(0, 4);      // vps_video_parameter_set_id
        vps.put_bits(1, 1);      // vps_base_layer_internal_flag
        vps.put_bits(1, 1);      // vps_base_layer_available_flag
        vps.put_bits(0, 6);      // vps_max_layers_minus1
        vps.put_bits(0, 3);      // vps_max_sub_layers_minus1
        vps.put_bits(1, 1);      // vps_temporal_id_nesting_flag
        vps.put_bits(0xffff, 16);// vps_reserved_0xffff_16bits
        write_profile_tier_level(vps, level_idc, e->is_10bit);
        vps.put_bits(0, 1);      // vps_sub_layer_ordering_info_present_flag
        vps.put_ue(1);           // vps_max_dec_pic_buffering_minus1[0] = 1 (2 frames in DPB)
        vps.put_ue(0);           // vps_max_num_reorder_pics[0] = 0 (low delay)
        vps.put_ue(0);           // vps_max_latency_increase_plus1[0] = 0
        vps.put_bits(0, 6);      // vps_max_layer_id
        vps.put_ue(0);           // vps_num_layer_sets_minus1
        vps.put_bits(0, 1);      // vps_timing_info_present_flag
        vps.put_bits(0, 1);      // vps_extension_flag
        vps.byte_align_one();
        e->vps_nal = vps.to_hevc_ebsp_nal(32);
    }

    // 2. SPS (NAL type 33)
    {
        BitWriter sps;
        sps.put_bits(0, 4);      // sps_video_parameter_set_id
        sps.put_bits(0, 3);      // sps_max_sub_layers_minus1
        sps.put_bits(1, 1);      // sps_temporal_id_nesting_flag
        write_profile_tier_level(sps, level_idc, e->is_10bit);
        sps.put_ue(0);           // sps_seq_parameter_set_id
        sps.put_ue(1);           // chroma_format_idc = 1 (4:2:0)
        sps.put_ue(e->aligned_w);// pic_width_in_luma_samples
        sps.put_ue(e->aligned_h);// pic_height_in_luma_samples

        uint32_t crop_r = (e->aligned_w - e->cfg.width) / 2;
        uint32_t crop_b = (e->aligned_h - e->cfg.height) / 2;
        if (crop_r > 0 || crop_b > 0) {
            sps.put_bits(1, 1);  // conformance_window_flag
            sps.put_ue(0);       // conf_win_left_offset
            sps.put_ue(crop_r);  // conf_win_right_offset
            sps.put_ue(0);       // conf_win_top_offset
            sps.put_ue(crop_b);  // conf_win_bottom_offset
        } else {
            sps.put_bits(0, 1);
        }

        uint32_t bd_m8 = e->is_10bit ? 2u : 0u;
        sps.put_ue(bd_m8);       // bit_depth_luma_minus8
        sps.put_ue(bd_m8);       // bit_depth_chroma_minus8
        sps.put_ue(4);           // log2_max_pic_order_cnt_lsb_minus4 = 4 (8-bit POC LSB)
        sps.put_bits(0, 1);      // sps_sub_layer_ordering_info_present_flag
        sps.put_ue(1);           // sps_max_dec_pic_buffering_minus1[0] = 1
        sps.put_ue(0);           // sps_max_num_reorder_pics[0] = 0
        sps.put_ue(0);           // sps_max_latency_increase_plus1[0] = 0

        sps.put_ue(0);           // log2_min_luma_coding_block_size_minus3 = 0 (8x8)
        sps.put_ue(3);           // log2_diff_max_min_luma_coding_block_size = 3 (64x64 CTU)
        sps.put_ue(0);           // log2_min_luma_transform_block_size_minus2 = 0 (4x4)
        sps.put_ue(3);           // log2_diff_max_min_luma_transform_block_size = 3 (32x32)
        sps.put_ue(2);           // max_transform_hierarchy_depth_inter = 2 (required by Gen12 VDEnc)
        sps.put_ue(2);           // max_transform_hierarchy_depth_intra = 2 (required by Gen12 VDEnc)

        sps.put_bits(0, 1);      // scaling_list_enabled_flag = 0
        sps.put_bits(1, 1);      // amp_enabled_flag = 1 (required by Gen12 VDEnc AMP Inter search)
        sps.put_bits(0, 1);      // sample_adaptive_offset_enabled_flag = 0
        sps.put_bits(0, 1);      // pcm_enabled_flag = 0

        // num_short_term_ref_pic_sets = 1 (STRPS[0]: 1 negative ref at delta_poc = -1)
        sps.put_ue(1);
        sps.put_ue(1);           // num_negative_pics = 1
        sps.put_ue(0);           // num_positive_pics = 0
        sps.put_ue(0);           // delta_poc_s0_minus1[0] = 0 -> delta_poc = -1
        sps.put_bits(1, 1);      // used_by_curr_pic_s0_flag[0] = 1

        sps.put_bits(0, 1);      // long_term_ref_pics_present_flag = 0
        sps.put_bits(0, 1);      // sps_temporal_mvp_enabled_flag = 0
        sps.put_bits(1, 1);      // strong_intra_smoothing_enabled_flag = 1
        bool has_vui = (e->cfg.color_desc_present != 0 || e->cfg.video_full_range_flag != 0);
        sps.put_bits(has_vui ? 1 : 0, 1); // vui_parameters_present_flag
        if (has_vui) {
            sps.put_bits(0, 1);  // aspect_ratio_info_present_flag = 0
            sps.put_bits(0, 1);  // overscan_info_present_flag = 0
            sps.put_bits(1, 1);  // video_signal_type_present_flag = 1
            sps.put_bits(5, 3);  // video_format = 5 (Unspecified)
            sps.put_bits(e->cfg.video_full_range_flag ? 1 : 0, 1);
            sps.put_bits(e->cfg.color_desc_present ? 1 : 0, 1);
            if (e->cfg.color_desc_present) {
                sps.put_bits(e->cfg.color_primaries ? e->cfg.color_primaries : 2u, 8);
                sps.put_bits(e->cfg.transfer_characteristics ? e->cfg.transfer_characteristics : 2u, 8);
                sps.put_bits(e->cfg.matrix_coeffs ? e->cfg.matrix_coeffs : 2u, 8);
            }
            sps.put_bits(0, 1);  // chroma_loc_info_present_flag = 0
            sps.put_bits(0, 1);  // neutral_chroma_indication_flag = 0
            sps.put_bits(0, 1);  // field_seq_flag = 0
            sps.put_bits(0, 1);  // frame_field_info_present_flag = 0
            sps.put_bits(0, 1);  // default_display_window_flag = 0
            sps.put_bits(0, 1);  // vui_timing_info_present_flag = 0
            sps.put_bits(0, 1);  // bitstream_restriction_flag = 0
        }
        sps.put_bits(0, 1);      // sps_extension_present_flag = 0
        sps.byte_align_one();
        e->sps_nal = sps.to_hevc_ebsp_nal(33);
    }

    // 3. PPS (NAL type 34)
    {
        BitWriter pps;
        pps.put_ue(0);           // pps_pic_parameter_set_id
        pps.put_ue(0);           // pps_seq_parameter_set_id
        pps.put_bits(0, 1);      // dependent_slice_segments_enabled_flag
        pps.put_bits(0, 1);      // output_flag_present_flag
        pps.put_bits(0, 3);      // num_extra_slice_header_bits
        pps.put_bits(0, 1);      // sign_data_hiding_enabled_flag
        pps.put_bits(0, 1);      // cabac_init_present_flag
        pps.put_ue(0);           // num_ref_idx_l0_default_active_minus1 (1 ref)
        pps.put_ue(0);           // num_ref_idx_l1_default_active_minus1 (1 ref)
        pps.put_se(0);           // init_qp_minus26 = 0
        pps.put_bits(0, 1);      // constrained_intra_pred_flag = 0
        pps.put_bits(0, 1);      // transform_skip_enabled_flag = 0
        pps.put_bits(1, 1);      // cu_qp_delta_enabled_flag = 1 (required by Gen12 VDEnc)
        pps.put_ue(0);           // diff_cu_qp_delta_depth = 0 (CTU-level; avoids sub-CU delta QP mismatch without HuC)
        pps.put_se(0);           // pps_cb_qp_offset = 0
        pps.put_se(0);           // pps_cr_qp_offset = 0
        pps.put_bits(0, 1);      // pps_slice_chroma_qp_offsets_present_flag = 0
        pps.put_bits(0, 1);      // weighted_pred_flag = 0
        pps.put_bits(0, 1);      // weighted_bipred_flag = 0
        pps.put_bits(0, 1);      // transquant_bypass_enabled_flag = 0
        pps.put_bits(0, 1);      // tiles_enabled_flag = 0
        pps.put_bits(0, 1);      // entropy_coding_sync_enabled_flag = 0
        pps.put_bits(0, 1);      // pps_loop_filter_across_slices_enabled_flag = 0
        pps.put_bits(1, 1);      // deblocking_filter_control_present_flag = 1
        pps.put_bits(0, 1);      // deblocking_filter_override_enabled_flag = 0
        pps.put_bits(0, 1);      // pps_deblocking_filter_disabled_flag = 0
        pps.put_se(0);           // pps_beta_offset_div2 = 0
        pps.put_se(0);           // pps_tc_offset_div2 = 0
        pps.put_bits(0, 1);      // pps_scaling_list_data_present_flag = 0
        pps.put_bits(0, 1);      // lists_modification_present_flag = 0
        pps.put_ue(0);           // log2_parallel_merge_level_minus2 = 0
        pps.put_bits(0, 1);      // slice_segment_header_extension_present_flag = 0
        pps.put_bits(0, 1);      // pps_extension_present_flag = 0
        pps.byte_align_one();
        e->pps_nal = pps.to_hevc_ebsp_nal(34);
    }
}

static void build_hevc_slice_header(bool is_idr, uint32_t poc, int qp,
                                    std::vector<uint8_t> &out_bytes, uint32_t &out_bits) {
    BitWriter bw;
    // 3-byte Annex-B start code + 2-byte HEVC NAL header
    bw.put_bits(0x00, 8);
    bw.put_bits(0x00, 8);
    bw.put_bits(0x01, 8);
    uint8_t nal_type = is_idr ? 19u : 1u; // IDR_W_RADL (19) or TRAIL_R (1)
    bw.put_bits((nal_type << 1), 8);
    bw.put_bits(0x01, 8);

    bw.put_bits(1, 1);           // first_slice_segment_in_pic_flag = 1
    if (is_idr) {
        bw.put_bits(0, 1);       // no_output_of_prior_pics_flag = 0
    }
    bw.put_ue(0);                // slice_pic_parameter_set_id = 0
    bw.put_ue(is_idr ? 2 : 0);   // slice_type: 2=I, 0=B (Low-Delay B / GPB)

    if (!is_idr) {
        bw.put_bits(poc & 0xffu, 8); // slice_pic_order_cnt_lsb (8 bits)
        bw.put_bits(1, 1);       // short_term_ref_pic_set_sps_flag = 1 (num_strps=1 -> no idx bits)
        // sps_temporal_mvp_enabled_flag == 0
        // sample_adaptive_offset_enabled_flag == 0
        bw.put_bits(0, 1);       // num_ref_idx_active_override_flag = 0 (use PPS L0=1, L1=1)
        // lists_modification_present_flag == 0
        bw.put_bits(0, 1);       // mvd_l1_zero_flag = 0
        // cabac_init_present_flag == 0
        // weighted_bipred_flag == 0
        bw.put_ue(0);            // five_minus_max_num_merge_cand = 0 -> MaxNumMergeCand = 5
    }

    bw.put_se(qp - 26);          // slice_qp_delta
    // pps_slice_chroma_qp_offsets_present_flag == 0
    // deblocking_filter_override_enabled_flag == 0
    // pps_loop_filter_across_slices_enabled_flag == 0

    // HEVC slice_segment_header ends with byte_alignment() before CABAC slice data
    bw.byte_align_one();

    out_bits = (uint32_t)bw.total_bits();
    out_bytes = bw.finish_raw_partial();
}

V9HevcEnc *v9_hevc_enc_create(const V9HevcEncConfig *cfg) {
    if (!cfg || cfg->width < 64 || cfg->height < 64 || cfg->width > 4096 || cfg->height > 2304) {
        return nullptr;
    }

    V9HevcEnc *e = new V9HevcEnc();
    e->cfg = *cfg;
    if (e->cfg.fps_num == 0) { e->cfg.fps_num = 30; e->cfg.fps_den = 1; }
    if (e->cfg.fps_den == 0) { e->cfg.fps_den = 1; }
    // Allow keyint == 0 (no auto-periodic IDR in encoder; VT/caller controls keyframe cadence)
    if (e->cfg.init_qp < 10 || e->cfg.init_qp > 51) { e->cfg.init_qp = 26; }
    e->is_10bit = (e->cfg.bit_depth == 10);
    e->cqp_qp = e->cfg.init_qp;
    e->rc_qp = (e->cfg.bitrate_bps > 0)
        ? hevc_estimate_init_qp(e->cfg.width, e->cfg.height, e->cfg.fps_num, e->cfg.fps_den, e->cfg.bitrate_bps)
        : (double)e->cqp_qp;

    uint32_t bpp = e->is_10bit ? 2u : 1u;
    e->aligned_w = align_up(cfg->width, 8u);
    e->aligned_h = align_up(cfg->height, 8u);
    e->ctb_w = (e->aligned_w + 63u) / 64u;
    e->ctb_h = (e->aligned_h + 63u) / 64u;

    // Tile-Y input buffer (NV12 for 8-bit, P010 for 10-bit)
    e->src_pitch = align_up(e->aligned_w * bpp, 128u);
    e->src_uv_y_off = align_up(e->aligned_h, 32u);
    uint32_t src_uv_h = align_up(e->aligned_h / 2u, 32u);
    e->src_size = (uint64_t)e->src_pitch * (e->src_uv_y_off + src_uv_h);

    // Tile-Y Reconstructed buffer (128B pitch, 32-row Tile-Y height align; P010Variant uses 2 bytes/sample)
    uint32_t recon_w_ctb = e->ctb_w * 64u;
    uint32_t recon_h_ctb = e->ctb_h * 64u;
    e->recon_pitch = align_up(recon_w_ctb * bpp, 128u);
    e->recon_uv_y_off = align_up(recon_h_ctb, 32u);
    uint32_t recon_uv_h = align_up(recon_h_ctb / 2u, 32u);
    e->recon_size = (uint64_t)e->recon_pitch * (e->recon_uv_y_off + recon_uv_h);

    // 4x Downscaled Tile-Y NV12 buffer
    e->ds4_w = std::max(32u, align_up(e->aligned_w / 4u, 16u));
    e->ds4_h = std::max(32u, align_up(e->aligned_h / 4u, 16u));
    e->ds4_pitch = align_up(e->ds4_w, 128u);
    e->ds4_uv_y_off = align_up(e->ds4_h, 32u);
    e->ds4_size = (uint64_t)e->ds4_pitch * (e->ds4_uv_y_off + align_up(e->ds4_h / 2u, 32u));

    // 8x Downscaled Tile-Y NV12 buffer
    e->ds8_w = std::max(32u, align_up(e->aligned_w / 8u, 16u));
    e->ds8_h = std::max(32u, align_up(e->aligned_h / 8u, 16u));
    e->ds8_pitch = align_up(e->ds8_w, 128u);
    e->ds8_uv_y_off = align_up(e->ds8_h, 32u);
    e->ds8_size = (uint64_t)e->ds8_pitch * (e->ds8_uv_y_off + align_up(e->ds8_h / 2u, 32u));

    e->vcs = v9_vcs_open();
    if (!e->vcs) {
        delete e;
        return nullptr;
    }

    uint64_t bs_size = std::max<uint64_t>(4u * 1024u * 1024u, (uint64_t)e->aligned_w * e->aligned_h * 2u * bpp);
    // Generous HCP rowstore/colstore allocations (scaled by bpp for 10-bit, 4KB-aligned)
    uint64_t line_sz = align_up(e->ctb_w * 4096u * bpp + 65536u, 4096u);
    uint64_t col_sz  = align_up(e->ctb_h * 4096u * bpp + 65536u, 4096u);
    uint64_t mv_sz   = align_up((uint64_t)e->ctb_w * e->ctb_h * 1024u + 65536u, 4096u);
    uint64_t sse_sz  = align_up((uint64_t)e->ctb_w * 16384u * bpp + 65536u, 4096u);

    bool ok = true;
    ok &= (v9_vcs_alloc(e->vcs, e->src_size, &e->buf_src) == 0);
    ok &= (v9_vcs_alloc(e->vcs, e->recon_size, &e->buf_recon[0]) == 0);
    ok &= (v9_vcs_alloc(e->vcs, e->recon_size, &e->buf_recon[1]) == 0);
    ok &= (v9_vcs_alloc(e->vcs, e->ds4_size, &e->buf_ds4[0]) == 0);
    ok &= (v9_vcs_alloc(e->vcs, e->ds4_size, &e->buf_ds4[1]) == 0);
    ok &= (v9_vcs_alloc(e->vcs, e->ds8_size, &e->buf_ds8[0]) == 0);
    ok &= (v9_vcs_alloc(e->vcs, e->ds8_size, &e->buf_ds8[1]) == 0);
    ok &= (v9_vcs_alloc(e->vcs, mv_sz, &e->buf_mv[0]) == 0);
    ok &= (v9_vcs_alloc(e->vcs, mv_sz, &e->buf_mv[1]) == 0);
    ok &= (v9_vcs_alloc(e->vcs, bs_size, &e->buf_bitstream) == 0);

    ok &= (v9_vcs_alloc(e->vcs, line_sz, &e->buf_df_line) == 0);
    ok &= (v9_vcs_alloc(e->vcs, line_sz, &e->buf_df_tile_line) == 0);
    ok &= (v9_vcs_alloc(e->vcs, col_sz,  &e->buf_df_tile_col) == 0);
    ok &= (v9_vcs_alloc(e->vcs, line_sz, &e->buf_md_line) == 0);
    ok &= (v9_vcs_alloc(e->vcs, line_sz, &e->buf_md_tile_line) == 0);
    ok &= (v9_vcs_alloc(e->vcs, col_sz,  &e->buf_md_tile_col) == 0);
    ok &= (v9_vcs_alloc(e->vcs, line_sz, &e->buf_sao_line) == 0);
    ok &= (v9_vcs_alloc(e->vcs, line_sz, &e->buf_sao_tile_line) == 0);
    ok &= (v9_vcs_alloc(e->vcs, col_sz,  &e->buf_sao_tile_col) == 0);
    ok &= (v9_vcs_alloc(e->vcs, line_sz, &e->buf_sao_rowstore) == 0);
    ok &= (v9_vcs_alloc(e->vcs, sse_sz,  &e->buf_sse_rowstore) == 0);

    ok &= (v9_vcs_alloc(e->vcs, line_sz, &e->buf_vdenc_rowstore) == 0);
    ok &= (v9_vcs_alloc(e->vcs, line_sz, &e->buf_vdenc_tile_rowstore) == 0);
    ok &= (v9_vcs_alloc(e->vcs, mv_sz,   &e->buf_vdenc_coloc_mv) == 0);
    ok &= (v9_vcs_alloc(e->vcs, 65536,   &e->buf_stats) == 0);
    ok &= (v9_vcs_alloc(e->vcs, 4096,    &e->buf_status) == 0);

    if (!ok) {
        v9_hevc_enc_destroy(e);
        return nullptr;
    }

    memset(e->buf_recon[0].cpu, e->is_10bit ? 0 : 0x80, (size_t)e->recon_size);
    memset(e->buf_recon[1].cpu, e->is_10bit ? 0 : 0x80, (size_t)e->recon_size);
    memset(e->buf_ds4[0].cpu, 0x80, (size_t)e->ds4_size);
    memset(e->buf_ds4[1].cpu, 0x80, (size_t)e->ds4_size);
    memset(e->buf_ds8[0].cpu, 0x80, (size_t)e->ds8_size);
    memset(e->buf_ds8[1].cpu, 0x80, (size_t)e->ds8_size);
    memset(e->buf_mv[0].cpu, 0, (size_t)mv_sz);
    memset(e->buf_mv[1].cpu, 0, (size_t)mv_sz);
    memset(e->buf_vdenc_coloc_mv.cpu, 0, (size_t)mv_sz);

    build_vps_sps_pps(e);
    return e;
}

void v9_hevc_enc_destroy(V9HevcEnc *e) {
    if (!e) return;
    if (e->vcs) {
        if (e->trace_csv) {
            fclose(e->trace_csv);
            e->trace_csv = nullptr;
        }
        v9_vcs_free(e->vcs, &e->buf_src);
        v9_vcs_free(e->vcs, &e->buf_recon[0]);
        v9_vcs_free(e->vcs, &e->buf_recon[1]);
        v9_vcs_free(e->vcs, &e->buf_ds4[0]);
        v9_vcs_free(e->vcs, &e->buf_ds4[1]);
        v9_vcs_free(e->vcs, &e->buf_ds8[0]);
        v9_vcs_free(e->vcs, &e->buf_ds8[1]);
        v9_vcs_free(e->vcs, &e->buf_mv[0]);
        v9_vcs_free(e->vcs, &e->buf_mv[1]);
        v9_vcs_free(e->vcs, &e->buf_bitstream);
        v9_vcs_free(e->vcs, &e->buf_df_line);
        v9_vcs_free(e->vcs, &e->buf_df_tile_line);
        v9_vcs_free(e->vcs, &e->buf_df_tile_col);
        v9_vcs_free(e->vcs, &e->buf_md_line);
        v9_vcs_free(e->vcs, &e->buf_md_tile_line);
        v9_vcs_free(e->vcs, &e->buf_md_tile_col);
        v9_vcs_free(e->vcs, &e->buf_sao_line);
        v9_vcs_free(e->vcs, &e->buf_sao_tile_line);
        v9_vcs_free(e->vcs, &e->buf_sao_tile_col);
        v9_vcs_free(e->vcs, &e->buf_sao_rowstore);
        v9_vcs_free(e->vcs, &e->buf_sse_rowstore);
        v9_vcs_free(e->vcs, &e->buf_vdenc_rowstore);
        v9_vcs_free(e->vcs, &e->buf_vdenc_tile_rowstore);
        v9_vcs_free(e->vcs, &e->buf_vdenc_coloc_mv);
        v9_vcs_free(e->vcs, &e->buf_stats);
        v9_vcs_free(e->vcs, &e->buf_status);
        v9_vcs_close(e->vcs);
    }
    delete e;
}

void v9_hevc_enc_set_bitrate(V9HevcEnc *e, uint32_t bitrate_bps) {
    if (!e) return;
    uint32_t prev = e->cfg.bitrate_bps;
    e->cfg.bitrate_bps = bitrate_bps;
    if (bitrate_bps == 0) {
        e->rc_qp = (double)e->cqp_qp;
        e->rc_idr_qp = -1.0;
        e->rc_buf_fullness = 0.0;
    } else if (prev == 0) {
        e->rc_buf_fullness = 0.0;
        e->rc_idr_qp = -1.0;
        e->rc_qp = hevc_estimate_init_qp(e->cfg.width, e->cfg.height, e->cfg.fps_num, e->cfg.fps_den, bitrate_bps);
    } else if (bitrate_bps != prev) {
        double ratio = std::clamp((double)bitrate_bps / (double)prev, 0.25, 4.0);
        e->rc_qp = std::clamp(e->rc_qp - 4.5 * std::log2(ratio), 14.0, 51.0);
        if (e->rc_idr_qp > 0.0) {
            e->rc_idr_qp = std::clamp(e->rc_idr_qp - 4.5 * std::log2(ratio), 14.0, 51.0);
        }
        e->rc_buf_fullness *= 0.25;
    }
}

void v9_hevc_enc_set_qp(V9HevcEnc *e, int qp) {
    if (!e) return;
    e->cqp_qp = std::clamp(qp, 10, 51);
    if (e->cfg.bitrate_bps == 0) {
        e->rc_qp = (double)e->cqp_qp;
    }
}

void v9_hevc_enc_set_keyint(V9HevcEnc *e, uint32_t keyint) {
    if (e) e->cfg.keyint = keyint;
}

void v9_hevc_enc_set_gop_hint(V9HevcEnc *e, uint32_t gop_hint) {
    if (e) e->gop_hint = gop_hint;
}

void v9_hevc_enc_set_fps(V9HevcEnc *e, uint32_t fps_num, uint32_t fps_den) {
    if (!e) return;
    e->cfg.fps_num = fps_num ? fps_num : 30u;
    e->cfg.fps_den = fps_den ? fps_den : 1u;
}

void v9_hevc_enc_get_vps_sps_pps(V9HevcEnc *e,
                                 const uint8_t **vps, size_t *vps_len,
                                 const uint8_t **sps, size_t *sps_len,
                                 const uint8_t **pps, size_t *pps_len) {
    if (!e) return;
    if (vps) *vps = e->vps_nal.data();
    if (vps_len) *vps_len = e->vps_nal.size();
    if (sps) *sps = e->sps_nal.data();
    if (sps_len) *sps_len = e->sps_nal.size();
    if (pps) *pps = e->pps_nal.data();
    if (pps_len) *pps_len = e->pps_nal.size();
}

static int encode_frame_common(V9HevcEnc *e, int force_idr, V9HevcEncFrameOut *out,
                               std::chrono::steady_clock::time_point t0) {
    bool is_idr = (force_idr != 0) || !e->has_ref || (e->cfg.keyint > 0 && e->frame_index > 0 && (e->frame_index % e->cfg.keyint == 0));
    if (is_idr) {
        e->poc = 0;
    }

    int qp = (int)std::lround((e->cfg.bitrate_bps == 0) ? (double)e->cqp_qp : e->rc_qp);
    if (is_idr && e->cfg.bitrate_bps > 0) {
        if (e->rc_idr_qp > 0.0) {
            qp = std::max(qp, (int)std::lround(e->rc_idr_qp));
        }
        if (e->frame_index == 0) {
            // Avoid large frame-0 IDR burst when bpp budget is tight
            double fps = std::max(1.0, (double)e->cfg.fps_num / std::max(1u, e->cfg.fps_den));
            double bpp = (double)e->cfg.bitrate_bps / std::max(1.0, (double)e->cfg.width * (double)e->cfg.height * fps);
            if (bpp < 0.06 && qp < 42) {
                qp = std::min(44, qp + 4);
                e->rc_qp = std::max(e->rc_qp, (double)qp);
            }
        } else if (e->rc_idr_qp < 0.0 && e->rc_buf_fullness <= 0.0 && qp < 46) {
            qp = std::max(12, qp - 2);
        }
    }
    qp = (e->cfg.bitrate_bps > 0) ? std::clamp(qp, 12, 51) : std::clamp(qp, 10, 51);

    // Clear status feedback buffer & sentinel bitstream head
    uint32_t *status = (uint32_t *)e->buf_status.cpu;
    status[0] = 0xdead0000u; // frame bytecount
    status[1] = 0xdead0001u; // frame bytecount no header
    status[2] = 0xdead0002u; // image status mask
    status[3] = 0xdead0003u; // image status ctrl
    status[4] = 0xdead0004u; // cabac status
    memset(e->buf_bitstream.cpu, 0xaa, 4096);

    int cur_slot = e->cur_recon_slot;
    int ref_slot = 1 - cur_slot;

    // 2. Build Gen12 HCP + VDEnc HEVC command stream (pure VCS0, zero HuC, zero RCS)
    CmdBuilder cb;

    // 2.0 MI_FORCE_WAKEUP x2 (HEVC + MFX power well ON) + MI_FLUSH_DW
    for (int w = 0; w < 2; w++) {
        mhw_mi_g12_X::MI_FORCE_WAKEUP_CMD wake;
        wake.DW1.HevcPowerWellControl = 1;
        wake.DW1.MfxPowerWellControl = 1;
        wake.DW1.MaskBits = 768;
        cb.emit(wake);
    }
    {
        mhw_mi_g12_X::MI_FLUSH_DW_CMD fl;
        fl.DW0.VideoPipelineCacheInvalidate = 1;
        cb.emit(fl);
    }

    // 2.1 VD_CONTROL_STATE (HCP Pipe Initialization — paired with MemoryImplicitFlush at 2.20)
    {
        mhw_mi_g12_X::VD_CONTROL_STATE_CMD vd;
        vd.DW0.MediaInstructionCommand = 0x0A; // VD_CONTROL_STATE
        vd.DW0.MediaInstructionOpcode = 0x07;  // HCP
        vd.DW1.PipelineInitialization = 1;
        cb.emit(vd);
    }

    // 2.2 VDENC_CONTROL_STATE (VDEnc Initialization)
    {
        mhw_vdbox_vdenc_g12_X::VDENC_CONTROL_STATE_CMD ctrl;
        ctrl.DW1.VdencInitialization = 1;
        cb.emit(ctrl);
    }

    // 2.3 MFX_WAIT + HCP_PIPE_MODE_SELECT + MFX_WAIT
    auto emit_mfx_wait = [&]() {
        mhw_mi_g12_X::MFX_WAIT_CMD w;
        w.DW0.MfxSyncControlFlag = 1;
        cb.emit(w);
    };
    emit_mfx_wait();
    {
        mhw_vdbox_hcp_g12_X::HCP_PIPE_MODE_SELECT_CMD pms;
        pms.DW1.CodecSelect = pms.CODEC_SELECT_ENCODE;
        pms.DW1.CodecStandardSelect = pms.CODEC_STANDARD_SELECT_HEVC;
        pms.DW1.VdencMode = 1;
        pms.DW1.PakFrameLevelStreamoutEnable = 0;
        pms.DW1.PakPipelineStreamoutEnable = 0;
        pms.DW1.PipeWorkingMode = 0; // Legacy single pipe
        pms.DW1.MultiEngineMode = 0;
        cb.emit(pms);
    }
    emit_mfx_wait();

    // 2.4 HCP_SURFACE_STATE x3 (Recon=0, Src=1, Ref=5)
    // Gen12 HCP 10-bit 4:2:0 encode: Src=P010(13), Recon & Ref=P010VARIANT(3)
    {
        // Recon (Tile-Y)
        mhw_vdbox_hcp_g12_X::HCP_SURFACE_STATE_CMD s;
        s.DW1.SurfaceId = s.SURFACE_ID_HEVCFORCURRENTDECODEDPICTURE; // 0
        s.DW1.SurfacePitchMinus1 = e->recon_pitch - 1;
        s.DW2.SurfaceFormat = e->is_10bit ? s.SURFACE_FORMAT_P010VARIANT : s.SURFACE_FORMAT_PLANAR4208;
        s.DW2.YOffsetForUCbInPixel = e->recon_uv_y_off;
        s.DW3.YOffsetForVCr = e->recon_uv_y_off;
        cb.emit(s);
    }
    {
        // Src (Tile-Y NV12 / P010)
        mhw_vdbox_hcp_g12_X::HCP_SURFACE_STATE_CMD s;
        s.DW1.SurfaceId = s.SURFACE_ID_SOURCEINPUTPICTURE_ENCODER; // 1
        s.DW1.SurfacePitchMinus1 = e->src_pitch - 1;
        s.DW2.SurfaceFormat = e->is_10bit ? s.SURFACE_FORMAT_P010 : s.SURFACE_FORMAT_PLANAR4208;
        s.DW2.YOffsetForUCbInPixel = e->src_uv_y_off;
        s.DW3.YOffsetForVCr = e->src_uv_y_off;
        cb.emit(s);
    }
    {
        // Ref (Tile-Y)
        mhw_vdbox_hcp_g12_X::HCP_SURFACE_STATE_CMD s;
        s.DW1.SurfaceId = s.SURFACE_ID_HEVCREFERENCEPICTURES; // 5
        s.DW1.SurfacePitchMinus1 = e->recon_pitch - 1;
        s.DW2.SurfaceFormat = e->is_10bit ? s.SURFACE_FORMAT_P010VARIANT : s.SURFACE_FORMAT_PLANAR4208;
        s.DW2.YOffsetForUCbInPixel = e->recon_uv_y_off;
        s.DW3.YOffsetForVCr = e->recon_uv_y_off;
        cb.emit(s);
    }

    // 2.5 HCP_PIPE_BUF_ADDR_STATE
    {
        mhw_vdbox_hcp_g12_X::HCP_PIPE_BUF_ADDR_STATE_CMD pba;
        uint32_t base = cb.emit(pba);

        cb.add_patch(base + 1,  e->buf_recon[cur_slot], 0, 1); // DecodedPicture
        cb.add_patch(base + 4,  e->buf_df_line, 0, 1);
        cb.add_patch(base + 7,  e->buf_df_tile_line, 0, 1);
        cb.add_patch(base + 10, e->buf_df_tile_col, 0, 1);
        cb.add_patch(base + 13, e->buf_md_line, 0, 1);
        cb.add_patch(base + 16, e->buf_md_tile_line, 0, 1);
        cb.add_patch(base + 19, e->buf_md_tile_col, 0, 1);
        cb.add_patch(base + 22, e->buf_sao_line, 0, 1);
        cb.add_patch(base + 25, e->buf_sao_tile_line, 0, 1);
        cb.add_patch(base + 28, e->buf_sao_tile_col, 0, 1);
        cb.add_patch(base + 31, e->buf_mv[cur_slot], 0, 1);    // CurrentMotionVectorTemporalBuffer

        // Set all 8 RefPicBaseAddr[0..7] to valid addresses (per Intel MHW note)
        const V9VcsBuf &ref_buf = is_idr ? e->buf_recon[cur_slot] : e->buf_recon[ref_slot];
        for (uint32_t i = 0; i < 8; i++) {
            cb.add_patch(base + 37 + i * 2, ref_buf, 0, 0);
        }

        cb.add_patch(base + 54, e->buf_src, 0, 0);             // OriginalUncompressedPictureSource
        for (uint32_t i = 0; i < 8; i++) {
            cb.add_patch(base + 66 + i * 2, e->buf_mv[ref_slot], 0, 0);
        }
        cb.add_patch(base + 95,  e->buf_sao_rowstore, 0, 1);   // SaoRowstoreBuffer
        cb.add_patch(base + 98,  e->buf_stats, 32768, 1);      // FrameStatisticsStreamoutDataDestinationBuffer
        cb.add_patch(base + 101, e->buf_sse_rowstore, 0, 1);   // SseSourcePixelRowstoreBuffer
    }

    // 2.6 HCP_IND_OBJ_BASE_ADDR_STATE (PAK bitstream output buffer)
    {
        mhw_vdbox_hcp_g12_X::HCP_IND_OBJ_BASE_ADDR_STATE_CMD ind;
        uint32_t base = cb.emit(ind);
        cb.add_patch(base + 9,  e->buf_bitstream, 0, 1);
        cb.add_patch(base + 12, e->buf_bitstream, (uint32_t)(e->buf_bitstream.size - 4096), 1);
    }

    // 2.7 HCP_QM_STATE & HCP_FQM_STATE (Flat scaling matrices: QM=16, FQM=0x0800)
    // Flat 4x4 (sizeid=0), 8x8 (sizeid=1), 16x16 (sizeid=2), 32x32 (sizeid=3)
    for (uint32_t sizeid = 0; sizeid < 4; sizeid++) {
        uint32_t max_cc = (sizeid == 3) ? 1u : 3u; // 32x32 only has luma
        for (uint32_t pred = 0; pred <= 1; pred++) {
            for (uint32_t cc = 0; cc < max_cc; cc++) {
                mhw_vdbox_hcp_g12_X::HCP_QM_STATE_CMD qm;
                qm.DW1.PredictionType = pred;
                qm.DW1.Sizeid = sizeid;
                qm.DW1.ColorComponent = cc;
                qm.DW1.DcCoefficient = (sizeid >= 2) ? 16u : 0u;
                for (int i = 0; i < 16; i++) qm.Quantizermatrix[i] = 0x10101010u;
                cb.emit(qm);

                mhw_vdbox_hcp_g12_X::HCP_FQM_STATE_CMD fqm;
                fqm.DW1.IntraInter = pred;
                fqm.DW1.Sizeid = sizeid;
                fqm.DW1.ColorComponent = cc;
                fqm.DW1.FqmDcValue1Dc = (sizeid >= 2) ? 0x1000u : 0u;
                uint32_t n_dw = (sizeid == 0) ? 8u : 32u;
                for (uint32_t i = 0; i < n_dw; i++) fqm.Quantizermatrix[i] = 0x10001000u;
                cb.emit(fqm);
            }
        }
    }

    // 2.8 HCP_PIC_STATE
    {
        mhw_vdbox_hcp_g12_X::HCP_PIC_STATE_CMD pic;
        pic.DW1.Framewidthinmincbminus1  = (e->aligned_w / 8u) - 1u;
        pic.DW1.Frameheightinmincbminus1 = (e->aligned_h / 8u) - 1u;
        pic.DW1.PakTransformSkipEnable   = 0;

        pic.DW2.Mincusize        = 0; // 8x8
        pic.DW2.CtbsizeLcusize   = 3; // 64x64 CTU
        pic.DW2.Maxtusize        = 3; // 32x32
        pic.DW2.Mintusize        = 0; // 4x4
        pic.DW2.ChromaSubsampling = 1; // 4:2:0

        pic.DW4.SampleAdaptiveOffsetEnabledFlag = 0;
        pic.DW4.CuQpDeltaEnabledFlag            = 1; // Required in VDEnc mode
        pic.DW4.DiffCuQpDeltaDepthOrNamedAsMaxDqpDepth = 0;
        pic.DW4.TransformSkipEnabledFlag        = 0;
        pic.DW4.AmpEnabledFlag                  = 1; // Required by Gen12 VDEnc Inter AMP search
        pic.DW4.StrongIntraSmoothingEnableFlag  = 1;
        pic.DW4.TilesEnabledFlag                = 0;
        pic.DW4.WeightedPredFlag                = 0;
        pic.DW4.WeightedBipredFlag              = 0;

        pic.DW5.MaxTransformHierarchyDepthIntraOrNamedAsTuMaxDepthIntra = 2;
        pic.DW5.MaxTransformHierarchyDepthInterOrNamedAsTuMaxDepthInter = 2;
        pic.DW5.BitDepthLumaMinus8   = e->is_10bit ? 2u : 0u;
        pic.DW5.BitDepthChromaMinus8 = e->is_10bit ? 2u : 0u;

        pic.DW6.LcuMaxBitsizeAllowed = 0xFFFF;
        pic.DW6.LoadSlicePointerFlag = 0;

        pic.DW19.RdoqEnable                   = 0;
        pic.DW19.SseEnable                    = 0;
        pic.DW19.RhodomainRateControlEnable   = 0;
        pic.DW19.Rhodomainframelevelqp        = 0;
        pic.DW19.FractionalQpAdjustmentEnable = 0;
        pic.DW19.FirstSliceSegmentInPicFlag   = 1;
        pic.DW19.TemporalMvPredDisable        = 1;

        pic.DW35.LumaBitDepthEntryMinus8   = e->is_10bit ? 2u : 0u;
        pic.DW35.ChromaBitDepthEntryMinus8 = e->is_10bit ? 2u : 0u;
        cb.emit(pic);
    }

    // 2.9 VDENC_PIPE_MODE_SELECT
    {
        mhw_vdbox_vdenc_g12_X::VDENC_PIPE_MODE_SELECT_CMD vpms;
        vpms.DW1.StandardSelect = 0; // HEVC
        vpms.DW1.ScalabilityMode = 0;
        vpms.DW1.FrameStatisticsStreamOutEnable = 0;
        vpms.DW1.TlbPrefetchEnable = 0;
        vpms.DW1.BitDepth = e->is_10bit
            ? mhw_vdbox_vdenc_g12_X::VDENC_PIPE_MODE_SELECT_CMD::BIT_DEPTH_10BIT
            : mhw_vdbox_vdenc_g12_X::VDENC_PIPE_MODE_SELECT_CMD::BIT_DEPTH_8BIT;
        vpms.DW1.PakChromaSubSamplingType = mhw_vdbox_vdenc_g12_X::VDENC_PIPE_MODE_SELECT_CMD::PAK_CHROMA_SUB_SAMPLING_TYPE_420;
        vpms.DW1.OutputRangeControlAfterColorSpaceConversion = 1;
        vpms.DW2.HmeRegionPreFetchenable = 0;
        vpms.DW3.PreFetchoffsetforsource = 4;
        vpms.DW3.Numverticalreqminus1Src = 1;
        cb.emit(vpms);
    }

    // 2.10 VDENC_SRC_SURFACE_STATE (Tile-Y NV12 / P010, matching HCP_SURFACE_STATE)
    {
        mhw_vdbox_vdenc_g12_X::VDENC_SRC_SURFACE_STATE_CMD s;
        s.Dwords25.DW0.Width = e->aligned_w - 1;
        s.Dwords25.DW0.Height = e->aligned_h - 1;
        s.Dwords25.DW0.ColorSpaceSelection = (e->cfg.matrix_coeffs == 5 || e->cfg.matrix_coeffs == 6) ? 0 : 1; // 0=BT.601, 1=BT.709
        s.Dwords25.DW1.TiledSurface = 1;
        s.Dwords25.DW1.TileWalk = 1; // Tile-Y
        s.Dwords25.DW1.SurfaceFormat = e->is_10bit ? 0x8 : 4; // R2-P1-G1: 0x8=P010 (VDEnc), 4=PLANAR_420_8
        s.Dwords25.DW1.SurfacePitch = e->src_pitch - 1;
        s.Dwords25.DW1.ChromaDownsampleFilterControl = 7;
        s.Dwords25.DW2.YOffsetForUCb = e->src_uv_y_off;
        s.Dwords25.DW3.YOffsetForVCr = e->src_uv_y_off;
        cb.emit(s);
    }

    // 2.11 VDENC_REF_SURFACE_STATE (Tile-Y Recon)
    {
        mhw_vdbox_vdenc_g12_X::VDENC_REF_SURFACE_STATE_CMD s;
        s.Dwords25.DW0.Width = e->aligned_w - 1;
        s.Dwords25.DW0.Height = e->aligned_h - 1;
        s.Dwords25.DW1.TiledSurface = 1;
        s.Dwords25.DW1.TileWalk = 1;
        s.Dwords25.DW1.SurfaceFormat = e->is_10bit ? 0xc : 4; // R2-P1-G1: 0xc=P010_VARIANT (VDEnc), 4=PLANAR_420_8
        s.Dwords25.DW1.SurfacePitch = e->recon_pitch - 1;
        s.Dwords25.DW2.YOffsetForUCb = e->recon_uv_y_off;
        s.Dwords25.DW3.YOffsetForVCr = e->recon_uv_y_off;
        cb.emit(s);
    }

    // 2.12 VDENC_DS_REF_SURFACE_STATE (1st=8x DS, 2nd=4x DS, both Tile-Y)
    {
        mhw_vdbox_vdenc_g12_X::VDENC_DS_REF_SURFACE_STATE_CMD s;
        s.Dwords25.DW0.Width = e->ds8_w - 1;
        s.Dwords25.DW0.Height = e->ds8_h - 1;
        s.Dwords25.DW1.TiledSurface = 1;
        s.Dwords25.DW1.TileWalk = 1;
        s.Dwords25.DW1.SurfaceFormat = 4;
        s.Dwords25.DW1.SurfacePitch = e->ds8_pitch - 1;
        s.Dwords25.DW2.YOffsetForUCb = e->ds8_uv_y_off;
        s.Dwords25.DW3.YOffsetForVCr = e->ds8_uv_y_off;

        s.Dwords69.DW0.Width = e->ds4_w - 1;
        s.Dwords69.DW0.Height = e->ds4_h - 1;
        s.Dwords69.DW1.TiledSurface = 1;
        s.Dwords69.DW1.TileWalk = 1;
        s.Dwords69.DW1.SurfaceFormat = 4;
        s.Dwords69.DW1.SurfacePitch = e->ds4_pitch - 1;
        s.Dwords69.DW2.YOffsetForUCb = e->ds4_uv_y_off;
        s.Dwords69.DW3.YOffsetForVCr = e->ds4_uv_y_off;
        cb.emit(s);
    }

    // 2.13 VDENC_PIPE_BUF_ADDR_STATE
    {
        mhw_vdbox_vdenc_g12_X::VDENC_PIPE_BUF_ADDR_STATE_CMD vpba;
        vpba.DW61.WeightsHistogramStreamoutOffset = 3 * 64;
        uint32_t base = cb.emit(vpba);
        auto patch_field = [&](const void *field_ptr, const V9VcsBuf &b, uint8_t wr) {
            uint32_t dw_off = (uint32_t)((const uint8_t *)field_ptr - (const uint8_t *)&vpba) / 4u;
            cb.add_patch(base + dw_off, b, 0, wr);
        };
        patch_field(&vpba.OriginalUncompressedPicture.LowerAddress, e->buf_src, 0);
        patch_field(&vpba.RowStoreScratchBuffer.LowerAddress, e->buf_vdenc_rowstore, 1);
        patch_field(&vpba.VdencTileRowStoreBuffer.LowerAddress, e->buf_vdenc_tile_rowstore, 1);
        patch_field(&vpba.ColocatedMv.LowerAddress, e->buf_vdenc_coloc_mv, 1);
        patch_field(&vpba.VdencStatisticsStreamout.LowerAddress, e->buf_stats, 1);
        patch_field(&vpba.ScaledReferenceSurface8X.LowerAddress, e->buf_ds8[cur_slot], 1);
        patch_field(&vpba.ScaledReferenceSurface4X.LowerAddress, e->buf_ds4[cur_slot], 1);

        if (!is_idr) {
            patch_field(&vpba.FwdRef0.LowerAddress, e->buf_recon[ref_slot], 0);
            patch_field(&vpba.DsFwdRef0.LowerAddress, e->buf_ds8[ref_slot], 0);
            patch_field(&vpba.DsFwdRef04X.LowerAddress, e->buf_ds4[ref_slot], 0);
        }
    }

    // 2.14 VDENC_CMD1 (exact Gen12 HEVC LUT from mhw_vdbox_vdenc_g12_X.h)
    {
        mhw_vdbox_vdenc_g12_X::VDENC_CMD1_CMD cmd;
        cmd.DW22.Value = 0x10101010;
        cmd.DW23.Value = 0x10101010;
        cmd.DW24.Value = 0x10101010;
        cmd.DW25.Value = 0x10101010;
        cmd.DW26.Value = 0x10101010;
        cmd.DW27.Value = 0x10101010;
        cmd.DW28.Value = 0x10101010;
        cmd.DW29.Value = 0x10101010;

        cmd.DW1.Value = 0x05030200;
        cmd.DW2.Value = 0x0b090806;
        cmd.DW3.Value = 0x1c140c04;
        cmd.DW4.Value = 0x3c342c24;
        cmd.DW5.Value = 0x5c544c44;
        cmd.DW6.Value = 0x1c140c04;
        cmd.DW7.Value = 0x3c342c24;
        cmd.DW8.Value = 0x5c544c44;
        cmd.DW14.Value = 0x0;
        cmd.DW15.Value = 0x0;
        cmd.DW16.Value &= 0xffff0000;
        cmd.DW19.Value = (cmd.DW19.Value & 0xff0000ff) | 0x140400;
        cmd.DW20.Value = 0x14141414;
        cmd.DW21.Value = 0x14141414;

        if (is_idr) {
            cmd.DW10.Value = 0x23131f0f;
            cmd.DW11.Value = (cmd.DW11.Value & 0xffff0000) | 0x2313;
            cmd.DW12.Value = 0x3e5c445c;
            cmd.DW13.Value = (cmd.DW13.Value & 0xff00) | 0x1e040044;
            cmd.DW16.Value = (cmd.DW16.Value & 0xffff) | 0x70000;
            cmd.DW17.Value = 0x0d0e1007;
            cmd.DW18.Value = (cmd.DW18.Value & 0xffffff00) | 0x32;
            cmd.DW18.Value = (cmd.DW18.Value & 0xffff00ff) | 0x1e00;
            cmd.DW30.Value = (cmd.DW30.Value & 0xff000000) | 0x101010;
        } else {
            // B_TYPE (Low-Delay B)
            cmd.DW10.Value = 0x23131f0f;
            cmd.DW11.Value = 0x331b2313;
            cmd.DW12.Value = 0x476e4d6e;
            cmd.DW13.Value = 0x3604004d;
            cmd.DW16.Value = (cmd.DW16.Value & 0xffff) | 0x4150000;
            cmd.DW17.Value = 0x23231415;
            cmd.DW18.Value = (cmd.DW18.Value & 0xffffff00) | 0x3f;
            cmd.DW18.Value = (cmd.DW18.Value & 0xffff00ff) | 0x4400;
            cmd.DW30.Value = (cmd.DW30.Value & 0xff000000) | 0x232323;
        }
        cb.emit(cmd);
    }

    // 2.15 VDENC_CMD2 (exact Gen12 HEVC TU=4 Normal + Low-Delay B from mhw_vdbox_vdenc_g12_X.h)
    {
        mhw_vdbox_vdenc_g12_X::VDENC_CMD2_CMD cmd;
        cmd.DW2.Value  = (cmd.DW2.Value & 0xdff00000) | 0x2005aff3;
        cmd.DW3.Value  = 0xfe02ff01;
        cmd.DW4.Value  = 0xfc04fd03;
        cmd.DW5.Value  = (cmd.DW5.Value & 0xff7e03ff) | 0x80ac00;
        cmd.DW7.Value  = (cmd.DW7.Value & 0xffd90ff0) | 0x62003;
        cmd.DW9.Value  = (cmd.DW9.Value & 0xffff) | 0x43840000;
        cmd.DW12.Value = 0xffffffff;
        cmd.DW15.Value = 0x4e201f40;
        cmd.DW16.Value = (cmd.DW16.Value & 0xf0ff0000) | 0xf003300;
        cmd.DW17.Value = (cmd.DW17.Value & 0xfff00000) | 0x2710;
        cmd.DW19.Value = (cmd.DW19.Value & 0x80ffffff) | 0x18000000;
        cmd.DW21.Value &= 0xfffffff;
        cmd.DW22.Value = 0x1f001102;
        cmd.DW23.Value = 0xaaaa1f00;
        cmd.DW27.Value = (cmd.DW27.Value & 0xffff0000) | 0x1a1a;

        cmd.DW1.FrameWidthInPixelsMinusOne  = e->aligned_w - 1;
        cmd.DW1.FrameHeightInPixelsMinusOne = e->aligned_h - 1;
        cmd.DW2.PictureType                 = is_idr ? 0 : 3; // 0=I, 3=Low-Delay B
        cmd.DW2.TemporalMvpEnableFlag       = 0;
        cmd.DW2.TransformSkip               = 0;

        cmd.DW5.NumRefIdxL0Minus1 = 0; // 1 ref
        cmd.DW5.NumRefIdxL1Minus1 = 0; // 1 ref
        cmd.DW5.Value  = (cmd.DW5.Value & 0xff83ffff) | 0x400000;
        cmd.DW14.Value = (cmd.DW14.Value & 0xffff) | 0x7d00000;
        cmd.DW15.Value = 0x4e201f40;
        cmd.DW17.Value = (cmd.DW17.Value & 0xfff00000) | 0x2710;
        cmd.DW18.Value = (cmd.DW18.Value & 0xffff) | 0x600000;
        cmd.DW19.Value = (cmd.DW19.Value & 0xffff0000) | 0xc0;
        cmd.DW20.Value &= 0xfffeffff;
        cmd.DW7.TilingEnable = 0;
        cmd.DW37.TileReplayEnable = 0;

        if (!is_idr) {
            // diffPoc = refPoc - currPoc = -1 -> -diffPoc = +1
            cmd.DW3.PocNumberForRefid0InL0 = 1;
            cmd.DW3.PocNumberForRefid1InL0 = 1;
            cmd.DW4.PocNumberForRefid2InL0 = 1;
            cmd.DW3.PocNumberForRefid0InL1 = 1;
            cmd.DW3.PocNumberForRefid1InL1 = 1;
            cmd.DW4.PocNumberForRefid2InL1 = 1;
            cmd.DW2.LongTermReferenceFlagsL0 = 0;
            cmd.DW2.LongTermReferenceFlagsL1 = 0;
            cmd.DW5.SubPelMode = 3; // quarter-pel
        } else {
            cmd.DW3.Value = 0;
            cmd.DW4.Value = 0;
        }

        // TargetUsage = 4 (Normal mode)
        cmd.DW2.Value &= 0xdfffffff;
        cmd.DW7.Value &= 0xfffffeff;
        cmd.DW9.Value  = (cmd.DW9.Value & 0xfffff) | 0x43800000;
        cmd.DW12.Value = 0xce4014a0;
        cmd.DW34.Value = (cmd.DW34.Value & 0xffffff) | 0x21000000;

        // num_ref_idx_l0_active_minus1 == 0
        cmd.DW7.Value = (cmd.DW7.Value & 0xfff7ffff) | 0x80000;

        // Low-Delay B
        cmd.DW8.Value = 0;
        cmd.DW9.Value &= 0xffff0000;

        cmd.DW16.MinQp = 10;
        cmd.DW16.MaxQp = 51;
        cmd.DW17.TemporalMVEnableForIntegerSearch = 0;

        // QP lambda table (table1[I=0 / B=2][qp - 10])
        static const uint32_t kLambdaI[42] = {
            0x30002,0x30002,0x30002,0x30003,0x40004,0x40005,0x50006,0x60008,0x6000a,0x7000c,
            0x8000f,0x90013,0xa0018,0xb001e,0xc0026,0xe0030,0x10003d,0x12004d,0x140061,0x16007a,
            0x19009a,0x1c00c2,0x1f00f4,0x230133,0x270183,0x2c01e8,0x320266,0x380306,0x3e03cf,0x4604cd,
            0x4f060c,0x58079f,0x63099a,0x6f0c18,0x7d0f3d,0x8c1333,0x9d1831,0xb11e7a,0xc62666,0xdf3062,
            0xfa3cf5,0x1184ccd
        };
        static const uint32_t kLambdaB[42] = {
            0x30003,0x30003,0x30003,0x40003,0x40004,0x50005,0x50007,0x60008,0x6000a,0x7000d,
            0x80011,0x90015,0xa001a,0xb0021,0xd002a,0xe0034,0x100042,0x120053,0x140069,0x170084,
            0x1a00a6,0x1d00d2,0x210108,0x24014d,0x2901a3,0x2e0210,0x34029a,0x3a0347,0x410421,0x490533,
            0x52068d,0x5c0841,0x670a66,0x740d1a,0x821082,0x9214cd,0xa41a35,0xb82105,0xce299a,0xe8346a,
            0x1044209,0x1245333
        };
        int qidx = std::clamp(qp - 10, 0, 41);
        cmd.DW26.Value = (cmd.DW26.Value & 0xfe000000) | (is_idr ? kLambdaI[qidx] : kLambdaB[qidx]);

        cmd.DW27.QpPrimeYDc = (uint32_t)qp;
        cmd.DW27.QpPrimeYAc = (uint32_t)qp;
        cmd.DW35.Value = (cmd.DW35.Value & 0xfffff0ff) | 0x700;

        // Note: Do NOT enable VDEnc DefaultQpDeltas (DW13/14/16/18/19) when HuC RhoDomain RC is off,
        // otherwise VDEnc emits sub-CU QP deltas that diverge from PAK/decoder reconstruction.

        // Rounding (roundInter=4, roundIntra=10 -> idx [2][2])
        cmd.DW28.Value = 0x07d00fa0;
        cmd.DW29.Value = 0x02bc0bb8;
        cmd.DW30.Value = 0x032003e8;
        cmd.DW31.Value = 0x01f4012c;
        cmd.DW32.Value = 0xaa440190;
        cmd.DW33.Value = 0x44aa4444;
        cmd.DW34.Value = (cmd.DW34.Value & 0xff000000) | 0x44aa44;

        // DW11: RefIdx mapping (L0[0]=0, L0[1]=7, L0[2]=7, bit31=1)
        cmd.DW11.Value = 0x80070700u;
        cb.emit(cmd);
    }

    // 2.16 HCP_REF_IDX_STATE (L0 and L1 for Low-Delay B; dummy for I)
    if (!is_idr) {
        for (uint32_t list = 0; list < 2; list++) {
            mhw_vdbox_hcp_g12_X::HCP_REF_IDX_STATE_CMD ridx;
            ridx.DW1.Refpiclistnum = list;
            ridx.DW1.NumRefIdxLRefpiclistnumActiveMinus1 = 0; // 1 ref
            ridx.Entries[0].DW0.ListEntryLxReferencePictureFrameIdRefaddr07 = 0; // RefAddr[0]
            ridx.Entries[0].DW0.ReferencePictureTbValue = 1; // poc_curr - poc_ref = 1
            ridx.Entries[0].DW0.Longtermreference = 0;
            cb.emit(ridx);
        }
    } else {
        mhw_vdbox_hcp_g12_X::HCP_REF_IDX_STATE_CMD dummy;
        cb.emit(dummy);
    }

    // 2.17 HCP_SLICE_STATE
    {
        mhw_vdbox_hcp_g12_X::HCP_SLICE_STATE_CMD slc;
        slc.DW1.SlicestartctbxOrSliceStartLcuXEncoder = 0;
        slc.DW1.SlicestartctbyOrSliceStartLcuYEncoder = 0;
        slc.DW2.NextslicestartctbxOrNextSliceStartLcuXEncoder = 0;
        slc.DW2.NextslicestartctbyOrNextSliceStartLcuYEncoder = 0;
        slc.DW3.SliceType = is_idr ? slc.SLICE_TYPE_I_SLICE : slc.SLICE_TYPE_B_SLICE;
        slc.DW3.Lastsliceofpic = 1;
        slc.DW3.Lastsliceoftile = 1;
        slc.DW3.Lastsliceoftilecolumn = 1;
        slc.DW3.SliceqpSignFlag = 0;
        slc.DW3.DependentSliceFlag = 0;
        slc.DW3.SliceTemporalMvpEnableFlag = 0;
        slc.DW3.Sliceqp = (uint32_t)qp;
        slc.DW4.SliceHeaderDisableDeblockingFilterFlag = 0;
        slc.DW4.SliceLoopFilterAcrossSlicesEnabledFlag = 0;
        slc.DW4.Islowdelay = 1;
        slc.DW4.Maxmergeidx = 4; // MaxNumMergeCand - 1 = 4
        if (e->cfg.bitrate_bps > 0 && qp >= 44) {
            slc.DW6.Roundinter = 0;
            slc.DW6.Roundintra = 1;
        } else if (e->cfg.bitrate_bps > 0 && qp >= 36) {
            slc.DW6.Roundinter = 2;
            slc.DW6.Roundintra = 5;
        } else {
            slc.DW6.Roundinter = 4;
            slc.DW6.Roundintra = 10;
        }
        slc.DW7.Cabaczerowordinsertionenable = 0; // Per MHW: 0 for VDEnc
        slc.DW7.Emulationbytesliceinsertenable = 1;
        slc.DW7.TailInsertionEnable = 0;
        slc.DW7.SlicedataEnable = 1;
        slc.DW7.HeaderInsertionEnable = 1;
        slc.DW8.IndirectPakBseDataStartOffsetWrite = 0;
        cb.emit(slc);
    }

    // 2.18 HCP_PAK_INSERT_OBJECT (Slice Header)
    {
        std::vector<uint8_t> sh_bytes;
        uint32_t sh_bits = 0;
        build_hevc_slice_header(is_idr, e->poc, qp, sh_bytes, sh_bits);

        uint32_t n_data_dw = (uint32_t)((sh_bytes.size() + 3) / 4);
        uint32_t rem_bits = sh_bits % 32u;
        if (rem_bits == 0) rem_bits = 32u;

        mhw_vdbox_hcp_g12_X::HCP_PAK_INSERT_OBJECT_CMD ins;
        ins.DW0.DwordLength = mhw_vdbox_hcp_g12_X::GetOpLength(
            mhw_vdbox_hcp_g12_X::HCP_PAK_INSERT_OBJECT_CMD::dwSize + n_data_dw);
        ins.DW1.Headerlengthexcludefrmsize = 0;
        ins.DW1.EndofsliceflagLastdstdatainsertcommandflag = 0;
        ins.DW1.LastheaderflagLastsrcheaderdatainsertcommandflag = 1;
        ins.DW1.EmulationflagEmulationbytebitsinsertenable = 1;
        ins.DW1.SkipemulbytecntSkipEmulationByteCount = 5; // skip 3B start code + 2B HEVC NAL header
        ins.DW1.SliceHeaderIndicator = 1;
        ins.DW1.DatabitsinlastdwSrcdataendingbitinclusion50 = rem_bits;
        ins.DW1.DatabyteoffsetSrcdatastartingbyteoffset10 = 0;
        ins.DW1.IndirectPayloadEnable = 0;
        cb.emit(ins);
        cb.emit_raw(sh_bytes.data(), sh_bytes.size());
    }

    // 2.19 VDENC_WALKER_STATE (kick off HW CTU encoding!)
    {
        mhw_vdbox_vdenc_g12_X::VDENC_WALKER_STATE_CMD walk;
        walk.DW1.MbLcuStartXPosition = 0;
        walk.DW1.MbLcuStartYPosition = 0;
        walk.DW1.FirstSuperSlice = 0;
        walk.DW2.NextsliceMbLcuStartXPosition = 0;
        walk.DW2.NextsliceMbStartYPosition = e->ctb_h;
        walk.DW3.NumParEngine = 0;
        walk.DW4.TileStartCtbX = 0;
        walk.DW4.TileStartCtbY = 0;
        walk.DW5.TileWidth = e->aligned_w - 1;
        walk.DW5.TileHeight = e->aligned_h - 1;
        cb.emit(walk);
    }

    // 2.20 VD_CONTROL_STATE (MemoryImplicitFlush) + VD_PIPELINE_FLUSH + MI_FLUSH_DW
    {
        mhw_mi_g12_X::VD_CONTROL_STATE_CMD vd;
        vd.DW0.MediaInstructionCommand = 0x0A;
        vd.DW0.MediaInstructionOpcode = 0x07;
        vd.DW2.MemoryImplicitFlush = 1;
        cb.emit(vd);
    }
    {
        mhw_vdbox_vdenc_g12_X::VD_PIPELINE_FLUSH_CMD flush;
        flush.DW1.VdCommandMessageParserDone = 1;
        flush.DW1.VdencPipelineDone = 1;
        flush.DW1.HevcPipelineDone = 1;
        flush.DW1.HevcPipelineCommandFlush = 1;
        flush.DW1.VdencPipelineCommandFlush = 1;
        cb.emit(flush);
    }
    {
        mhw_mi_g12_X::MI_FLUSH_DW_CMD fl;
        fl.DW0.VideoPipelineCacheInvalidate = 1;
        cb.emit(fl);
    }

    // 2.21 MI_STORE_REGISTER_MEM -> read HCP bytecount & status registers
    auto read_reg = [&](uint32_t reg_addr, uint32_t byte_off) {
        mhw_mi_g12_X::MI_STORE_REGISTER_MEM_CMD srm;
        srm.DW1.RegisterAddress = reg_addr >> 2;
        uint32_t base = cb.emit(srm);
        cb.add_patch(base + 2, e->buf_status, byte_off, 1);
    };
    read_reg(kHcpEncBitstreamByteCountFrameReg, 0);
    read_reg(kHcpEncBitstreamByteCountFrameNoHeaderReg, 4);
    read_reg(kHcpEncImageStatusMaskReg, 8);
    read_reg(kHcpEncImageStatusCtrlReg, 12);
    read_reg(kHcpCabacStatusReg, 16);

    if (cb.dw.size() & 1u) cb.dw.push_back(0);

    // 3. Submit to VCS0 and wait for fence
    int rc = v9_vcs_submit(e->vcs, cb.dw.data(), (uint32_t)cb.dw.size(),
                           cb.patches.data(), (uint32_t)cb.patches.size());
    auto t1 = std::chrono::steady_clock::now();
    double ms = std::chrono::duration<double, std::milli>(t1 - t0).count();

    if (rc != 0) return -2;

    uint32_t hw_bytes = status[0];
    uint32_t hw_nohdr = status[1];
    uint32_t hw_mask  = status[2];
    uint32_t hw_ctrl  = status[3];
    uint32_t hw_cabac = status[4];

    if (hw_bytes < 6 || e->buf_bitstream.size <= 4096u || hw_bytes > e->buf_bitstream.size - 4096u || (hw_nohdr & 0xffff0000u) == 0xdead0000u) {
        const uint8_t *bs_dbg = (const uint8_t *)e->buf_bitstream.cpu;
        fprintf(stderr, "[v9hevcenc] unexpected hw_bytes=%u nohdr=%u mask=0x%08x ctrl=0x%08x cabac=0x%08x bs[0..15]=",
                hw_bytes, hw_nohdr, hw_mask, hw_ctrl, hw_cabac);
        for (int k = 0; k < 16; k++) fprintf(stderr, "%02x ", bs_dbg[k]);
        fprintf(stderr, "\n");
        return -3;
    }

    // Strip leading start code (00 00 00 01 or 00 00 01)
    const uint8_t *bs = (const uint8_t *)e->buf_bitstream.cpu;
    size_t skip = 0;
    if (hw_bytes >= 4 && bs[0] == 0 && bs[1] == 0 && bs[2] == 0 && bs[3] == 1) {
        skip = 4;
    } else if (hw_bytes >= 3 && bs[0] == 0 && bs[1] == 0 && bs[2] == 1) {
        skip = 3;
    }
    e->last_slice_nal.assign(bs + skip, bs + hw_bytes);

    // 4. Lightweight SW BRC (PI controller with IDR budget balance & anti-windup)
    if (e->cfg.bitrate_bps > 0) {
        double fps = std::max(1.0, (double)e->cfg.fps_num / std::max(1u, e->cfg.fps_den));
        double target_bits = (double)e->cfg.bitrate_bps / fps;
        uint32_t ki = (e->cfg.keyint >= 8u) ? e->cfg.keyint : e->gop_hint;
        double gop = (ki >= 8u) ? (double)std::min(ki, 120u) : 60.0;
        double idr_mult = 3.0;
        double p_mult = (gop > idr_mult) ? (gop - idr_mult) / (gop - 1.0) : 1.0;
        double budget_bits = is_idr ? (target_bits * idr_mult) : (target_bits * p_mult);
        double actual_bits = (double)hw_bytes * 8.0;
        double err = actual_bits - budget_bits;
        double max_buf = std::max(8000.0, (double)e->cfg.bitrate_bps * 1.0);
        bool sat_hi = (e->rc_qp >= 51.0 && err > 0.0);
        bool sat_lo = (e->rc_qp <= 12.0 && err < 0.0);
        if (!sat_hi && !sat_lo) {
            e->rc_buf_fullness = std::clamp(e->rc_buf_fullness + err, -max_buf, max_buf);
        }
        double err_ratio = std::clamp(err / std::max(1000.0, budget_bits), -1.0, 1.0);
        double buf_ratio = e->rc_buf_fullness / max_buf;
        double step = err_ratio * 0.7 + buf_ratio * 1.8;
        if (is_idr) {
            double idr_cap_bits = target_bits * std::min(12.0, std::max(3.0, gop * 0.20));
            if (actual_bits > idr_cap_bits * 1.15) {
                double ov = (actual_bits - idr_cap_bits) / std::max(1000.0, idr_cap_bits);
                double base_q = (e->rc_idr_qp > 0.0) ? std::max(e->rc_idr_qp, (double)qp) : (double)qp;
                e->rc_idr_qp = std::clamp(base_q + std::clamp(ov * 2.5, 1.5, 10.0), 16.0, 51.0);
            } else if (actual_bits < idr_cap_bits * 0.70 && e->rc_idr_qp > 0.0) {
                e->rc_idr_qp = std::max(14.0, e->rc_idr_qp - 1.5);
            }
            // Prevent post-IDR frame from dropping >5 QPs below IDR in one step (avoids IDR+1 residual spike)
            if (e->frame_index > 0 && e->rc_qp < (double)qp - 5.0) {
                e->rc_qp = std::max(e->rc_qp, (double)qp - 5.0);
            }
            step *= (e->frame_index == 0) ? 0.65 : 0.25;
        }
        double hi_cap = (e->frame_index < 12 && err_ratio > 0.35) ? 6.0 : 2.8;
        step = std::clamp(step, -2.5, hi_cap);
        e->rc_qp = std::clamp(e->rc_qp + step, 12.0, 51.0);
    }

    if (const char *csv_path = getenv("V9ENC_TRACE_CSV")) {
        if (*csv_path && !e->trace_csv && e->frame_index == 0) {
            e->trace_csv = fopen(csv_path, "w");
            if (e->trace_csv) {
                fprintf(e->trace_csv, "frame,is_idr,qp,hw_bytes,bitrate_bps,rc_qp_next,buf_fullness\n");
            }
        }
        if (e->trace_csv) {
            fprintf(e->trace_csv, "%u,%d,%d,%u,%u,%.2f,%.1f\n",
                    e->frame_index, is_idr ? 1 : 0, qp, hw_bytes, e->cfg.bitrate_bps, e->rc_qp, e->rc_buf_fullness);
        }
    }

    e->cur_recon_slot = 1 - e->cur_recon_slot;
    e->has_ref = 1;
    e->poc = (e->poc + 1u) & 0xffu;
    e->frame_index++;

    out->vps = e->vps_nal.data();
    out->vps_len = e->vps_nal.size();
    out->sps = e->sps_nal.data();
    out->sps_len = e->sps_nal.size();
    out->pps = e->pps_nal.data();
    out->pps_len = e->pps_nal.size();
    out->slice = e->last_slice_nal.data();
    out->slice_len = e->last_slice_nal.size();
    out->is_idr = is_idr ? 1 : 0;
    out->qp_used = qp;
    out->hw_status_mask = hw_mask;
    out->hw_status_ctrl = hw_ctrl;
    out->encode_ms = ms;
    return 0;
}

int v9_hevc_enc_encode_nv12(V9HevcEnc *e,
                            const uint8_t *y_plane, uint32_t y_stride,
                            const uint8_t *uv_plane, uint32_t uv_stride,
                            int force_idr,
                            V9HevcEncFrameOut *out) {
    if (!e || e->is_10bit || !y_plane || !uv_plane || !out) return -1;
    auto t0 = std::chrono::steady_clock::now();

    uint8_t *dst_y = (uint8_t *)e->buf_src.cpu;
    copy_linear_to_tiley(dst_y, e->src_pitch,
                         y_plane, y_stride,
                         e->cfg.width, e->cfg.height,
                         e->aligned_w, e->aligned_h,
                         0x10, true);
    uint8_t *dst_uv = dst_y + (size_t)e->src_uv_y_off * e->src_pitch;
    copy_linear_to_tiley(dst_uv, e->src_pitch,
                         uv_plane, uv_stride,
                         e->cfg.width, e->cfg.height / 2u,
                         e->aligned_w, e->aligned_h / 2u,
                         0x80, false);

    return encode_frame_common(e, force_idr, out, t0);
}

int v9_hevc_enc_encode_p010(V9HevcEnc *e,
                            const uint16_t *y_plane, uint32_t y_stride_bytes,
                            const uint16_t *uv_plane, uint32_t uv_stride_bytes,
                            int force_idr,
                            V9HevcEncFrameOut *out) {
    if (!e || !e->is_10bit || !y_plane || !uv_plane || !out) return -1;
    auto t0 = std::chrono::steady_clock::now();

    uint8_t *dst_y = (uint8_t *)e->buf_src.cpu;
    copy_linear_to_tiley_p010(dst_y, e->src_pitch,
                              y_plane, y_stride_bytes,
                              e->cfg.width, e->cfg.height,
                              e->aligned_w, e->aligned_h,
                              0x1000u, true);
    uint8_t *dst_uv = dst_y + (size_t)e->src_uv_y_off * e->src_pitch;
    copy_linear_to_tiley_p010(dst_uv, e->src_pitch,
                              uv_plane, uv_stride_bytes,
                              e->cfg.width, e->cfg.height / 2u,
                              e->aligned_w, e->aligned_h / 2u,
                              0x8000u, false);

    return encode_frame_common(e, force_idr, out, t0);
}
