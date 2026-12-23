#include "v9_h264_vdenc.h"
#include "v9_h264_vdenc_tables.h"
#include "v9_vcs.h"

#include "mhw_mi_hwcmd_g12_X.h"
#include "mhw_vdbox_mfx_hwcmd_g12_X.h"
#include "mhw_vdbox_vdenc_hwcmd_g12_X.h"

// Gen12 VCS0 MMIO register offsets (from ref/mhw_mmio_g12.h)
static constexpr uint32_t kMfcBitstreamBytecountFrameReg = 0x1C08A0u;
static constexpr uint32_t kMfxErrorFlagReg               = 0x1C0800u;

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

namespace {

static inline uint32_t align_up(uint32_t v, uint32_t a) {
    return (v + a - 1u) & ~(a - 1u);
}

// Minimal H.264 RBSP / Exp-Golomb bit writer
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

    void rbsp_trailing_bits() {
        put_bits(1, 1);
        if (bits > 0) put_bits(0, 8 - bits);
    }

    size_t total_bits() const { return bytes.size() * 8 + (size_t)bits; }

    // Flush partial byte (for slice header passed to MFX_PAK_INSERT_OBJECT with exact bit count)
    std::vector<uint8_t> finish_raw_partial() const {
        std::vector<uint8_t> out = bytes;
        if (bits > 0) {
            out.push_back((uint8_t)(cur << (8 - bits)));
        }
        return out;
    }

    // Add emulation prevention bytes (0x00 0x00 0x03) for standalone NALs (SPS/PPS)
    std::vector<uint8_t> to_ebsp_nal(uint8_t nal_header) const {
        std::vector<uint8_t> out;
        out.reserve(bytes.size() + 8);
        out.push_back(nal_header);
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

// Gen12 4.4 floating LUT encoder (from CodecHal Map44LutValue)
static uint8_t map44_lut_value(uint32_t v, uint8_t max_lut) {
    if (v == 0) return 0;
    uint32_t max_exp = (max_lut >> 4) & 0xfu;
    uint32_t max_val = (uint32_t)(max_lut & 0xfu) << max_exp;
    if (v >= max_val) return max_lut;
    uint32_t d = 0;
    while ((v >> d) >= 16u && d < max_exp) d++;
    return (uint8_t)(((d & 0xfu) << 4) | ((v >> d) & 0xfu));
}

// Gen12 AVC VDEnc cost tables (from Intel media-driver codechal_vdenc_avc.cpp / _g12.cpp)
static void get_vdenc_costs(bool is_idr, int qp, uint8_t mode_cost[12], uint8_t mv_cost[8], uint8_t hme_cost[8]) {
    int q = std::clamp(qp, 0, 51);
    int pt = is_idr ? 0 : 1;
    memset(mode_cost, 0, 12);
    mode_cost[0] = map44_lut_value(kV9AvcModeCost[pt][0][q], 0x6f);
    mode_cost[1] = map44_lut_value(kV9AvcModeCost[pt][1][q], 0x8f);
    mode_cost[2] = map44_lut_value(kV9AvcModeCost[pt][2][q], 0x8f);
    mode_cost[3] = map44_lut_value(kV9AvcModeCost[pt][3][q], 0x8f);
    if (is_idr) {
        for (int i = 0; i < 8; i++) { mv_cost[i] = 0; hme_cost[i] = 0; }
    } else {
        mode_cost[4]  = map44_lut_value(kV9AvcModeCost[1][4][q],  0x8f);
        mode_cost[5]  = map44_lut_value(kV9AvcModeCost[1][5][q],  0x8f);
        mode_cost[6]  = map44_lut_value(kV9AvcModeCost[1][6][q],  0x6f);
        mode_cost[7]  = map44_lut_value(kV9AvcModeCost[1][7][q],  0x6f);
        mode_cost[8]  = map44_lut_value(kV9AvcModeCost[1][8][q],  0x6f);
        mode_cost[9]  = 0;
        mode_cost[10] = map44_lut_value(kV9AvcModeCost[1][10][q], 0x6f);
        int mv_row = (q >= 50) ? 2 : ((q >= 47) ? 1 : 0);
        for (int i = 0; i < 8; i++) {
            uint32_t mv_raw = (i < 3) ? kV9AvcMvCostSkipBias[0][i] : kV9AvcMvCostSkipBias[mv_row][i];
            mv_cost[i] = map44_lut_value(mv_raw, 0x6f);
            hme_cost[i] = map44_lut_value(kV9AvcHmeCost[i][q], 0x6f);
        }
    }
}

static uint32_t choose_level_idc(uint32_t mb_w, uint32_t mb_h) {
    uint32_t mbs = mb_w * mb_h;
    if (mbs <= 1620) return 30; // <= 720x576
    if (mbs <= 3600) return 31; // <= 1280x720
    if (mbs <= 8192) return 40; // <= 1920x1080
    return 51;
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

struct V9H264Enc {
    V9H264EncConfig cfg{};
    V9VcsCtx *vcs = nullptr;

    uint32_t mb_w = 0;
    uint32_t mb_h = 0;
    uint32_t aligned_w = 0;
    uint32_t aligned_h = 0;

    // Raw NV12 linear surface layout
    uint32_t src_pitch = 0;
    uint32_t src_uv_y_off = 0;
    uint64_t src_size = 0;

    // Reconstructed Tile-Y NV12 surface layout (ping-pong x2)
    uint32_t recon_pitch = 0;
    uint32_t recon_uv_y_off = 0;
    uint64_t recon_size = 0;

    // 4x Downscaled Reconstructed Tile-Y surface layout (ping-pong x2)
    uint32_t ds_w = 0;
    uint32_t ds_h = 0;
    uint32_t ds_pitch = 0;
    uint32_t ds_uv_y_off = 0;
    uint64_t ds_size = 0;

    // GPU buffers
    V9VcsBuf buf_src{};
    V9VcsBuf buf_recon[2]{};
    V9VcsBuf buf_ds[2]{};
    V9VcsBuf buf_bitstream{};
    V9VcsBuf buf_intra_rowstore{};
    V9VcsBuf buf_deblock_rowstore{};
    V9VcsBuf buf_bsd_mpc_rowstore{};
    V9VcsBuf buf_vdenc_rowstore{};
    V9VcsBuf buf_coloc_mv{};
    V9VcsBuf buf_stats{};
    V9VcsBuf buf_status{}; // stores HW bytecount + error_flag

    // Pre-built SPS/PPS NALs (without start codes)
    std::vector<uint8_t> sps_nal;
    std::vector<uint8_t> pps_nal;
    std::vector<uint8_t> last_slice_nal;

    // Profile / coding tools resolved at create time
    uint8_t profile_idc = 100;
    bool    use_cabac = true;
    bool    transform_8x8 = true;

    // Sequence / RC state
    uint32_t frame_index = 0;
    uint32_t frame_num = 0;
    uint32_t idr_pic_id = 0;
    int      cur_recon_slot = 0;
    int      has_ref = 0;

    // Lightweight SW BRC state (for video conferencing CBR/ABR without HuC)
    int      cqp_qp = 26;
    double   rc_qp = 26.0;
    double   rc_buf_fullness = 0.0;
};

static inline double h264_estimate_init_qp(uint32_t w, uint32_t h, uint32_t fps_num, uint32_t fps_den, uint32_t bitrate_bps) {
    if (bitrate_bps == 0) return 26.0;
    double fps = std::max(1.0, (double)fps_num / std::max(1u, fps_den));
    double pps = std::max(1.0, (double)w * (double)h * fps);
    double bpp = (double)bitrate_bps / pps;
    double q = 25.0 - 4.5 * std::log2(std::max(bpp, 0.004) / 0.12);
    return std::clamp(q, 14.0, 44.0);
}

static void build_sps_pps(V9H264Enc *e) {
    BitWriter sps;
    sps.put_bits(e->profile_idc, 8); // 66=Baseline, 77=Main, 100=High
    sps.put_bits((e->profile_idc == 66) ? 1 : 0, 1);  // constraint_set0_flag
    sps.put_bits((e->profile_idc == 66 || e->profile_idc == 77) ? 1 : 0, 1); // constraint_set1_flag
    sps.put_bits(0, 1);  // constraint_set2_flag
    sps.put_bits(0, 1);  // constraint_set3_flag
    sps.put_bits(0, 4);  // reserved_zero_4bits
    sps.put_bits(choose_level_idc(e->mb_w, e->mb_h), 8); // level_idc
    sps.put_ue(0);       // seq_parameter_set_id
    if (e->profile_idc >= 100) {
        sps.put_ue(1);      // chroma_format_idc = 1 (4:2:0)
        sps.put_ue(0);      // bit_depth_luma_minus8 = 0
        sps.put_ue(0);      // bit_depth_chroma_minus8 = 0
        sps.put_bits(0, 1); // qpprime_y_zero_transform_bypass_flag = 0
        sps.put_bits(0, 1); // seq_scaling_matrix_present_flag = 0
    }
    sps.put_ue(0);       // log2_max_frame_num_minus4 = 0 (max_frame_num = 16)
    sps.put_ue(2);       // pic_order_cnt_type = 2
    sps.put_ue(1);       // max_num_ref_frames = 1
    sps.put_bits(0, 1);  // gaps_in_frame_num_value_allowed_flag
    sps.put_ue(e->mb_w - 1); // pic_width_in_mbs_minus1
    sps.put_ue(e->mb_h - 1); // pic_height_in_map_units_minus1
    sps.put_bits(1, 1);  // frame_mbs_only_flag = 1
    sps.put_bits(1, 1);  // direct_8x8_inference_flag = 1

    uint32_t crop_r = (e->aligned_w - e->cfg.width) / 2;
    uint32_t crop_b = (e->aligned_h - e->cfg.height) / 2;
    if (crop_r > 0 || crop_b > 0) {
        sps.put_bits(1, 1); // frame_cropping_flag
        sps.put_ue(0);
        sps.put_ue(crop_r);
        sps.put_ue(0);
        sps.put_ue(crop_b);
    } else {
        sps.put_bits(0, 1);
    }

    if (e->cfg.color_desc_present) {
        sps.put_bits(1, 1); // vui_parameters_present_flag = 1
        sps.put_bits(0, 1); // aspect_ratio_info_present_flag
        sps.put_bits(0, 1); // overscan_info_present_flag
        sps.put_bits(1, 1); // video_signal_type_present_flag
        sps.put_bits(5, 3); // video_format = Unspecified
        sps.put_bits(e->cfg.video_full_range_flag ? 1u : 0u, 1);
        sps.put_bits(1, 1); // colour_description_present_flag
        sps.put_bits(e->cfg.color_primaries ? e->cfg.color_primaries : 2u, 8);
        sps.put_bits(e->cfg.transfer_characteristics ? e->cfg.transfer_characteristics : 2u, 8);
        sps.put_bits(e->cfg.matrix_coeffs ? e->cfg.matrix_coeffs : 2u, 8);
        sps.put_bits(0, 1); // chroma_loc_info_present_flag
        sps.put_bits(0, 1); // timing_info_present_flag
        sps.put_bits(0, 1); // nal_hrd_parameters_present_flag
        sps.put_bits(0, 1); // vcl_hrd_parameters_present_flag
        sps.put_bits(0, 1); // pic_struct_present_flag
        sps.put_bits(0, 1); // bitstream_restriction_flag
    } else {
        sps.put_bits(0, 1); // vui_parameters_present_flag = 0
    }
    sps.rbsp_trailing_bits();
    e->sps_nal = sps.to_ebsp_nal(0x67);

    // PPS: CAVLC/CABAC, 1 ref, deblocking filter control present, optional 8x8 transform (High)
    BitWriter pps;
    pps.put_ue(0);       // pic_parameter_set_id
    pps.put_ue(0);       // seq_parameter_set_id
    pps.put_bits(e->use_cabac ? 1u : 0u, 1); // entropy_coding_mode_flag
    pps.put_bits(0, 1);  // bottom_field_pic_order_in_frame_present_flag
    pps.put_ue(0);       // num_slice_groups_minus1
    pps.put_ue(0);       // num_ref_idx_l0_default_active_minus1 (1 ref)
    pps.put_ue(0);       // num_ref_idx_l1_default_active_minus1
    pps.put_bits(0, 1);  // weighted_pred_flag
    pps.put_bits(0, 2);  // weighted_bipred_idc
    pps.put_se(0);       // pic_init_qp_minus26
    pps.put_se(0);       // pic_init_qs_minus26
    pps.put_se(0);       // chroma_qp_index_offset
    pps.put_bits(1, 1);  // deblocking_filter_control_present_flag = 1
    pps.put_bits(0, 1);  // constrained_intra_pred_flag = 0
    pps.put_bits(0, 1);  // redundant_pic_cnt_present_flag = 0
    if (e->transform_8x8) {
        pps.put_bits(1, 1); // transform_8x8_mode_flag = 1
        pps.put_bits(0, 1); // pic_scaling_matrix_present_flag = 0
        pps.put_se(0);      // second_chroma_qp_index_offset = 0
    }
    pps.rbsp_trailing_bits();
    e->pps_nal = pps.to_ebsp_nal(0x68);
}

static void build_slice_header(bool is_idr, bool use_cabac, uint32_t frame_num, uint32_t idr_pic_id, int qp,
                               std::vector<uint8_t> &out_bytes, uint32_t &out_bits) {
    BitWriter bw;
    // Gen12 MFX SliceHeaderIndicator=1 requires a 3-byte Annex-B start code (00 00 01) + NAL header
    bw.put_bits(0x00, 8);
    bw.put_bits(0x00, 8);
    bw.put_bits(0x01, 8);
    bw.put_bits(is_idr ? 0x65 : 0x41, 8);

    bw.put_ue(0);               // first_mb_in_slice = 0
    bw.put_ue(is_idr ? 7 : 5);  // slice_type: 7=I (all I), 5=P (all P)
    bw.put_ue(0);               // pic_parameter_set_id = 0
    bw.put_bits(frame_num & 0xf, 4); // frame_num (log2_max_frame_num_minus4 = 0 -> 4 bits)
    if (is_idr) {
        bw.put_ue(idr_pic_id);  // idr_pic_id
    }
    // pic_order_cnt_type == 2 -> no POC fields in slice header
    if (!is_idr) {
        bw.put_bits(0, 1);      // num_ref_idx_active_override_flag = 0 (use PPS default = 1 ref)
        bw.put_bits(0, 1);      // ref_pic_list_modification_flag_l0 = 0
    }
    // dec_ref_pic_marking
    if (is_idr) {
        bw.put_bits(0, 1);      // no_output_of_prior_pics_flag
        bw.put_bits(0, 1);      // long_term_reference_flag
    } else {
        bw.put_bits(0, 1);      // adaptive_ref_pic_marking_mode_flag = 0 (sliding window)
    }
    if (!is_idr && use_cabac) {
        bw.put_ue(0);           // cabac_init_idc = 0 (P slice)
    }
    bw.put_se(qp - 26);         // slice_qp_delta
    bw.put_ue(0);               // disable_deblocking_filter_idc = 0 (enabled)
    bw.put_se(0);               // slice_alpha_c0_offset_div2 = 0
    bw.put_se(0);               // slice_beta_offset_div2 = 0

    out_bits = (uint32_t)bw.total_bits();
    out_bytes = bw.finish_raw_partial();
}

V9H264Enc *v9_h264_enc_create(const V9H264EncConfig *cfg) {
    if (!cfg || cfg->width < 64 || cfg->height < 64 || cfg->width > 4096 || cfg->height > 2304) {
        return nullptr;
    }

    V9H264Enc *e = new V9H264Enc();
    e->cfg = *cfg;
    if (e->cfg.fps_num == 0) { e->cfg.fps_num = 30; e->cfg.fps_den = 1; }
    if (e->cfg.fps_den == 0) { e->cfg.fps_den = 1; }
    // Allow keyint == 0 (no auto-periodic IDR in encoder; VT/caller controls keyframe cadence)
    if (e->cfg.init_qp < 10 || e->cfg.init_qp > 51) { e->cfg.init_qp = 26; }
    if (e->cfg.profile_idc == 66 || e->cfg.profile_idc == 77 || e->cfg.profile_idc == 100) {
        e->profile_idc = e->cfg.profile_idc;
    } else {
        e->profile_idc = 100; // Default to High Profile
    }
    if (e->profile_idc == 66) {
        e->use_cabac = false; // Baseline requires CAVLC
    } else if (e->cfg.entropy_mode == 1) {
        e->use_cabac = false;
    } else {
        e->use_cabac = true;
    }
    e->transform_8x8 = (e->profile_idc >= 100);
    e->cqp_qp = e->cfg.init_qp;
    e->rc_qp = (e->cfg.bitrate_bps > 0)
        ? h264_estimate_init_qp(e->cfg.width, e->cfg.height, e->cfg.fps_num, e->cfg.fps_den, e->cfg.bitrate_bps)
        : (double)e->cqp_qp;

    e->mb_w = (cfg->width + 15u) / 16u;
    e->mb_h = (cfg->height + 15u) / 16u;
    e->aligned_w = e->mb_w * 16u;
    e->aligned_h = e->mb_h * 16u;

    // Linear NV12 input buffer (64B pitch alignment, 16-row UV alignment)
    e->src_pitch = align_up(e->aligned_w, 64u);
    e->src_uv_y_off = align_up(e->aligned_h, 16u);
    e->src_size = (uint64_t)e->src_pitch * (e->src_uv_y_off + e->aligned_h / 2u + 16u);

    // Tile-Y Reconstructed NV12 buffer (128B pitch alignment, 32-row Tile-Y height alignment)
    e->recon_pitch = align_up(e->aligned_w, 128u);
    e->recon_uv_y_off = align_up(e->aligned_h, 32u);
    uint32_t recon_uv_h = align_up(e->aligned_h / 2u, 32u);
    e->recon_size = (uint64_t)e->recon_pitch * (e->recon_uv_y_off + recon_uv_h);

    // 4x Downscaled Reconstructed Tile-Y NV12 buffer
    e->ds_w = std::max(32u, align_up(e->aligned_w / 4u, 16u));
    e->ds_h = std::max(32u, align_up(e->aligned_h / 4u, 16u));
    e->ds_pitch = align_up(e->ds_w, 128u);
    e->ds_uv_y_off = align_up(e->ds_h, 32u);
    uint32_t ds_uv_h = align_up(e->ds_h / 2u, 32u);
    e->ds_size = (uint64_t)e->ds_pitch * (e->ds_uv_y_off + ds_uv_h);

    e->vcs = v9_vcs_open();
    if (!e->vcs) {
        delete e;
        return nullptr;
    }

    uint64_t bs_size = std::max<uint64_t>(2u * 1024u * 1024u, (uint64_t)e->aligned_w * e->aligned_h * 2u);
    uint64_t rowstore_sz = align_up(e->mb_w * 256u + 4096u, 4096u);
    uint64_t mv_sz = align_up(e->mb_w * e->mb_h * 64u + 4096u, 4096u);

    bool ok = true;
    ok &= (v9_vcs_alloc(e->vcs, e->src_size, &e->buf_src) == 0);
    ok &= (v9_vcs_alloc(e->vcs, e->recon_size, &e->buf_recon[0]) == 0);
    ok &= (v9_vcs_alloc(e->vcs, e->recon_size, &e->buf_recon[1]) == 0);
    ok &= (v9_vcs_alloc(e->vcs, e->ds_size, &e->buf_ds[0]) == 0);
    ok &= (v9_vcs_alloc(e->vcs, e->ds_size, &e->buf_ds[1]) == 0);
    ok &= (v9_vcs_alloc(e->vcs, bs_size, &e->buf_bitstream) == 0);
    ok &= (v9_vcs_alloc(e->vcs, rowstore_sz, &e->buf_intra_rowstore) == 0);
    ok &= (v9_vcs_alloc(e->vcs, rowstore_sz * 2u, &e->buf_deblock_rowstore) == 0);
    ok &= (v9_vcs_alloc(e->vcs, rowstore_sz * 2u, &e->buf_bsd_mpc_rowstore) == 0);
    ok &= (v9_vcs_alloc(e->vcs, rowstore_sz * 2u, &e->buf_vdenc_rowstore) == 0);
    ok &= (v9_vcs_alloc(e->vcs, mv_sz, &e->buf_coloc_mv) == 0);
    ok &= (v9_vcs_alloc(e->vcs, 65536, &e->buf_stats) == 0);
    ok &= (v9_vcs_alloc(e->vcs, 4096, &e->buf_status) == 0);

    if (!ok) {
        v9_h264_enc_destroy(e);
        return nullptr;
    }

    memset(e->buf_recon[0].cpu, 0x80, (size_t)e->recon_size);
    memset(e->buf_recon[1].cpu, 0x80, (size_t)e->recon_size);
    memset(e->buf_ds[0].cpu, 0x80, (size_t)e->ds_size);
    memset(e->buf_ds[1].cpu, 0x80, (size_t)e->ds_size);
    memset(e->buf_coloc_mv.cpu, 0, (size_t)mv_sz);

    build_sps_pps(e);
    return e;
}

void v9_h264_enc_destroy(V9H264Enc *e) {
    if (!e) return;
    if (e->vcs) {
        v9_vcs_free(e->vcs, &e->buf_src);
        v9_vcs_free(e->vcs, &e->buf_recon[0]);
        v9_vcs_free(e->vcs, &e->buf_recon[1]);
        v9_vcs_free(e->vcs, &e->buf_ds[0]);
        v9_vcs_free(e->vcs, &e->buf_ds[1]);
        v9_vcs_free(e->vcs, &e->buf_bitstream);
        v9_vcs_free(e->vcs, &e->buf_intra_rowstore);
        v9_vcs_free(e->vcs, &e->buf_deblock_rowstore);
        v9_vcs_free(e->vcs, &e->buf_bsd_mpc_rowstore);
        v9_vcs_free(e->vcs, &e->buf_vdenc_rowstore);
        v9_vcs_free(e->vcs, &e->buf_coloc_mv);
        v9_vcs_free(e->vcs, &e->buf_stats);
        v9_vcs_free(e->vcs, &e->buf_status);
        v9_vcs_close(e->vcs);
    }
    delete e;
}

void v9_h264_enc_set_bitrate(V9H264Enc *e, uint32_t bitrate_bps) {
    if (!e) return;
    uint32_t prev = e->cfg.bitrate_bps;
    e->cfg.bitrate_bps = bitrate_bps;
    if (bitrate_bps == 0) {
        e->rc_qp = (double)e->cqp_qp;
        e->rc_buf_fullness = 0.0;
    } else if (prev == 0 || bitrate_bps > prev + prev / 5u || prev > bitrate_bps + bitrate_bps / 5u) {
        e->rc_buf_fullness = 0.0;
        e->rc_qp = h264_estimate_init_qp(e->cfg.width, e->cfg.height, e->cfg.fps_num, e->cfg.fps_den, bitrate_bps);
    }
}

void v9_h264_enc_set_qp(V9H264Enc *e, int qp) {
    if (!e) return;
    e->cqp_qp = std::clamp(qp, 10, 51);
    if (e->cfg.bitrate_bps == 0) {
        e->rc_qp = (double)e->cqp_qp;
    }
}

void v9_h264_enc_set_keyint(V9H264Enc *e, uint32_t keyint) {
    if (e) e->cfg.keyint = keyint;
}

void v9_h264_enc_set_fps(V9H264Enc *e, uint32_t fps_num, uint32_t fps_den) {
    if (!e) return;
    e->cfg.fps_num = fps_num ? fps_num : 30u;
    e->cfg.fps_den = fps_den ? fps_den : 1u;
}

void v9_h264_enc_get_sps_pps(V9H264Enc *e,
                             const uint8_t **sps, size_t *sps_len,
                             const uint8_t **pps, size_t *pps_len) {
    if (!e) return;
    if (sps) *sps = e->sps_nal.data();
    if (sps_len) *sps_len = e->sps_nal.size();
    if (pps) *pps = e->pps_nal.data();
    if (pps_len) *pps_len = e->pps_nal.size();
}

int v9_h264_enc_encode_nv12(V9H264Enc *e,
                            const uint8_t *y_plane, uint32_t y_stride,
                            const uint8_t *uv_plane, uint32_t uv_stride,
                            int force_idr,
                            V9H264EncFrameOut *out) {
    if (!e || !y_plane || !uv_plane || !out) return -1;
    auto t0 = std::chrono::steady_clock::now();

    bool is_idr = (force_idr != 0) || !e->has_ref || (e->cfg.keyint > 0 && e->frame_index > 0 && (e->frame_index % e->cfg.keyint == 0));
    if (is_idr) {
        e->frame_num = 0;
        e->idr_pic_id = (e->idr_pic_id + 1u) & 0xffffu;
    }

    int qp = (int)std::lround((e->cfg.bitrate_bps == 0) ? (double)e->cqp_qp : e->rc_qp);
    if (is_idr && e->cfg.bitrate_bps > 0 && qp < 46) qp = std::max(12, qp - 2);
    qp = (e->cfg.bitrate_bps > 0) ? std::clamp(qp, 12, 51) : std::clamp(qp, 10, 51);

    // 1. Copy linear NV12 input into GPU linear source buffer (pad bottom/right edge if unaligned)
    uint8_t *dst_y = (uint8_t *)e->buf_src.cpu;
    for (uint32_t y = 0; y < e->cfg.height; y++) {
        memcpy(dst_y + (size_t)y * e->src_pitch, y_plane + (size_t)y * y_stride, e->cfg.width);
        if (e->aligned_w > e->cfg.width) {
            memset(dst_y + (size_t)y * e->src_pitch + e->cfg.width,
                   dst_y[(size_t)y * e->src_pitch + e->cfg.width - 1],
                   e->aligned_w - e->cfg.width);
        }
    }
    for (uint32_t y = e->cfg.height; y < e->aligned_h; y++) {
        memcpy(dst_y + (size_t)y * e->src_pitch,
               dst_y + (size_t)(e->cfg.height - 1) * e->src_pitch, e->aligned_w);
    }

    uint8_t *dst_uv = dst_y + (size_t)e->src_uv_y_off * e->src_pitch;
    uint32_t uv_h = e->cfg.height / 2u;
    uint32_t aligned_uv_h = e->aligned_h / 2u;
    for (uint32_t y = 0; y < uv_h; y++) {
        memcpy(dst_uv + (size_t)y * e->src_pitch, uv_plane + (size_t)y * uv_stride, e->cfg.width);
        if (e->aligned_w > e->cfg.width) {
            memset(dst_uv + (size_t)y * e->src_pitch + e->cfg.width, 0x80, e->aligned_w - e->cfg.width);
        }
    }
    for (uint32_t y = uv_h; y < aligned_uv_h; y++) {
        memcpy(dst_uv + (size_t)y * e->src_pitch,
               dst_uv + (size_t)(uv_h - 1) * e->src_pitch, e->aligned_w);
    }

    // Clear status feedback buffer & sentinel bitstream head
    uint32_t *status = (uint32_t *)e->buf_status.cpu;
    status[0] = 0xdead0000u; // frame bytecount
    status[1] = 0xdead0001u; // error_flags
    status[2] = 0xdead0002u; // slice bytecount
    status[3] = 0xdead0003u; // image status mask
    memset(e->buf_bitstream.cpu, 0xaa, 4096);

    int cur_slot = e->cur_recon_slot;
    int ref_slot = 1 - cur_slot;

    // 2. Build Gen12 MFX + VDEnc command stream (pure VCS0, zero HuC, zero RCS)
    CmdBuilder cb;

    // 2.1 VDENC_CONTROL_STATE (Initialize)
    {
        mhw_vdbox_vdenc_g12_X::VDENC_CONTROL_STATE_CMD ctrl;
        ctrl.DW1.VdencInitialization = 1;
        cb.emit(ctrl);
    }

    // 2.3 MFX_WAIT + MFX_PIPE_MODE_SELECT + MFX_WAIT
    auto emit_mfx_wait = [&]() {
        mhw_mi_g12_X::MFX_WAIT_CMD w;
        w.DW0.MfxSyncControlFlag = 1;
        cb.emit(w);
    };
    emit_mfx_wait();
    {
        mhw_vdbox_mfx_g12_X::MFX_PIPE_MODE_SELECT_CMD pms;
        pms.DW1.StandardSelect = 2; // AVC
        pms.DW1.CodecSelect = 1;    // Encode
        pms.DW1.DecoderShortFormatMode = 1; // Long format (required for encoder)
        pms.DW1.PostDeblockingOutputEnablePostdeblockoutenable = 1;
        pms.DW1.PreDeblockingOutputEnablePredeblockoutenable = 0;
        pms.DW1.VdencMode = 1;
        pms.DW1.ScaledSurfaceEnable = 1;
        pms.DW1.FrameStatisticsStreamoutEnable = 1;
        cb.emit(pms);
    }
    emit_mfx_wait();

    // 2.4 MFX_SURFACE_STATE x3 (Recon=0, Src=4, 4xDS=5)
    {
        // Recon (Tile-Y)
        mhw_vdbox_mfx_g12_X::MFX_SURFACE_STATE_CMD s;
        s.DW1.SurfaceId = 0;
        s.DW2.Width = e->aligned_w - 1;
        s.DW2.Height = e->aligned_h - 1;
        s.DW3.SurfaceFormat = 4; // PLANAR_420_8
        s.DW3.InterleaveChroma = 1;
        s.DW3.SurfacePitch = e->recon_pitch - 1;
        s.DW3.TiledSurface = 1;
        s.DW3.TileWalk = 1; // Y-major
        s.DW4.YOffsetForUCb = e->recon_uv_y_off;
        s.DW5.YOffsetForVCr = e->recon_uv_y_off;
        cb.emit(s);
    }
    {
        // Src (Linear NV12)
        mhw_vdbox_mfx_g12_X::MFX_SURFACE_STATE_CMD s;
        s.DW1.SurfaceId = 4;
        s.DW2.Width = e->cfg.width - 1;
        s.DW2.Height = e->cfg.height - 1;
        s.DW3.SurfaceFormat = 4; // PLANAR_420_8
        s.DW3.InterleaveChroma = 1;
        s.DW3.SurfacePitch = e->src_pitch - 1;
        s.DW3.TiledSurface = 0;
        s.DW3.TileWalk = 0;
        s.DW4.YOffsetForUCb = e->src_uv_y_off;
        s.DW5.YOffsetForVCr = e->src_uv_y_off;
        cb.emit(s);
    }
    {
        // 4x DS Recon (Tile-Y)
        mhw_vdbox_mfx_g12_X::MFX_SURFACE_STATE_CMD s;
        s.DW1.SurfaceId = 5;
        s.DW2.Width = e->ds_w - 1;
        s.DW2.Height = e->ds_h - 1;
        s.DW3.SurfaceFormat = 4; // PLANAR_420_8
        s.DW3.InterleaveChroma = 1;
        s.DW3.SurfacePitch = e->ds_pitch - 1;
        s.DW3.TiledSurface = 1;
        s.DW3.TileWalk = 1;
        s.DW4.YOffsetForUCb = e->ds_uv_y_off;
        s.DW5.YOffsetForVCr = e->ds_uv_y_off;
        cb.emit(s);
    }

    // 2.5 MFX_PIPE_BUF_ADDR_STATE
    {
        mhw_vdbox_mfx_g12_X::MFX_PIPE_BUF_ADDR_STATE_CMD pba;
        uint32_t base = cb.emit(pba);
        // DW4..5: PostDeblockingDestinationAddress (recon)
        cb.add_patch(base + 4, e->buf_recon[cur_slot], 0, 1);
        // DW7..8: OriginalUncompressedPictureSourceAddress (src)
        cb.add_patch(base + 7, e->buf_src, 0, 0);
        // DW10..11: StreamoutDataDestinationBaseAddress (PAK frame stats)
        cb.add_patch(base + 10, e->buf_stats, 32768, 1);
        // DW13..14: IntraRowStoreScratchBufferBaseAddress
        cb.add_patch(base + 13, e->buf_intra_rowstore, 0, 1);
        // DW16..17: DeblockingFilterRowStoreScratchBaseAddress
        cb.add_patch(base + 16, e->buf_deblock_rowstore, 0, 1);
        // DW19..50: RefPicBaseAddr[0..15] (each 2 dwords, starting at DW19)
        if (!is_idr) {
            cb.add_patch(base + 19, e->buf_recon[ref_slot], 0, 0);
        }
        // DW62..63: ScaledReferenceSurfaceBaseAddress (4x DS output)
        cb.add_patch(base + 62, e->buf_ds[cur_slot], 0, 1);
    }

    // 2.6 MFX_IND_OBJ_BASE_ADDR_STATE (PAK bitstream output buffer)
    {
        mhw_vdbox_mfx_g12_X::MFX_IND_OBJ_BASE_ADDR_STATE_CMD ind;
        uint32_t base = cb.emit(ind);
        // DW21..22: MfcIndirectPakBseObjectBaseAddressEncoderOnly
        cb.add_patch(base + 21, e->buf_bitstream, 0, 1);
        // DW24..25: MfcIndirectPakBseObjectAccessUpperBoundEecoderOnly
        cb.add_patch(base + 24, e->buf_bitstream, (uint32_t)(e->buf_bitstream.size - 4096), 1);
    }

    // 2.7 MFX_BSP_BUF_BASE_ADDR_STATE
    {
        mhw_vdbox_mfx_g12_X::MFX_BSP_BUF_BASE_ADDR_STATE_CMD bsp;
        uint32_t base = cb.emit(bsp);
        cb.add_patch(base + 1, e->buf_bsd_mpc_rowstore, 0, 1);
    }

    // 2.8 VDENC_PIPE_MODE_SELECT
    {
        mhw_vdbox_vdenc_g12_X::VDENC_PIPE_MODE_SELECT_CMD vpms;
        vpms.DW1.StandardSelect = 2; // AVC
        vpms.DW1.FrameStatisticsStreamOutEnable = 1;
        vpms.DW1.BitDepth = mhw_vdbox_vdenc_g12_X::VDENC_PIPE_MODE_SELECT_CMD::BIT_DEPTH_8BIT;
        vpms.DW1.PakChromaSubSamplingType = 1; // R2-P2: 4:2:0 per Gen12 VDEnc spec
        vpms.DW1.TlbPrefetchEnable = 1;
        vpms.DW3.PreFetchoffsetforsource = 7;
        cb.emit(vpms);
    }

    // 2.9 VDENC_SRC_SURFACE_STATE (Linear NV12)
    {
        mhw_vdbox_vdenc_g12_X::VDENC_SRC_SURFACE_STATE_CMD s;
        s.Dwords25.DW0.Width = e->cfg.width - 1;
        s.Dwords25.DW0.Height = e->cfg.height - 1;
        s.Dwords25.DW0.ColorSpaceSelection = (e->cfg.matrix_coeffs == 5 || e->cfg.matrix_coeffs == 6) ? 0 : 1; // 0=BT.601, 1=BT.709
        s.Dwords25.DW1.TiledSurface = 0;
        s.Dwords25.DW1.TileWalk = 0;
        s.Dwords25.DW1.SurfaceFormat = 4; // PLANAR_420_8
        s.Dwords25.DW1.SurfacePitch = e->src_pitch - 1;
        s.Dwords25.DW1.ChromaDownsampleFilterControl = 7;
        s.Dwords25.DW2.YOffsetForUCb = e->src_uv_y_off;
        s.Dwords25.DW3.YOffsetForVCr = e->src_uv_y_off;
        cb.emit(s);
    }

    // 2.10 VDENC_REF_SURFACE_STATE (Tile-Y Recon)
    {
        mhw_vdbox_vdenc_g12_X::VDENC_REF_SURFACE_STATE_CMD s;
        s.Dwords25.DW0.Width = e->aligned_w - 1;
        s.Dwords25.DW0.Height = e->aligned_h - 1;
        s.Dwords25.DW1.TiledSurface = 1;
        s.Dwords25.DW1.TileWalk = 1;
        s.Dwords25.DW1.SurfaceFormat = 4; // PLANAR_420_8
        s.Dwords25.DW1.SurfacePitch = e->recon_pitch - 1;
        s.Dwords25.DW2.YOffsetForUCb = e->recon_uv_y_off;
        s.Dwords25.DW3.YOffsetForVCr = e->recon_uv_y_off;
        cb.emit(s);
    }

    // 2.11 VDENC_DS_REF_SURFACE_STATE (Tile-Y 4x DS)
    {
        mhw_vdbox_vdenc_g12_X::VDENC_DS_REF_SURFACE_STATE_CMD s;
        s.Dwords25.DW0.Width = e->ds_w - 1;
        s.Dwords25.DW0.Height = e->ds_h - 1;
        s.Dwords25.DW1.TiledSurface = 1;
        s.Dwords25.DW1.TileWalk = 1;
        s.Dwords25.DW1.SurfaceFormat = 4;
        s.Dwords25.DW1.SurfacePitch = e->ds_pitch - 1;
        s.Dwords25.DW2.YOffsetForUCb = e->ds_uv_y_off;
        s.Dwords25.DW3.YOffsetForVCr = e->ds_uv_y_off;
        cb.emit(s);
    }

    // 2.12 VDENC_PIPE_BUF_ADDR_STATE
    {
        mhw_vdbox_vdenc_g12_X::VDENC_PIPE_BUF_ADDR_STATE_CMD vpba;
        uint32_t base = cb.emit(vpba);
        auto patch_field = [&](const void *field_ptr, const V9VcsBuf &b, uint8_t wr) {
            uint32_t dw_off = (uint32_t)((const uint8_t *)field_ptr - (const uint8_t *)&vpba) / 4u;
            cb.add_patch(base + dw_off, b, 0, wr);
        };
        patch_field(&vpba.OriginalUncompressedPicture.LowerAddress, e->buf_src, 0);
        patch_field(&vpba.RowStoreScratchBuffer.LowerAddress, e->buf_vdenc_rowstore, 1);
        patch_field(&vpba.ColocatedMv.LowerAddress, e->buf_coloc_mv, 1);
        patch_field(&vpba.VdencStatisticsStreamout.LowerAddress, e->buf_stats, 1);
        if (!is_idr) {
            patch_field(&vpba.FwdRef0.LowerAddress, e->buf_recon[ref_slot], 0);
            patch_field(&vpba.DsFwdRef0.LowerAddress, e->buf_ds[ref_slot], 0);
            patch_field(&vpba.DsFwdRef04X.LowerAddress, e->buf_ds[ref_slot], 0);
        }
    }

    // 2.13 VDENC_CONST_QPT_STATE (Gen12 TGL QP lambda, block skip, FTQ tables)
    {
        mhw_vdbox_vdenc_g12_X::VDENC_CONST_QPT_STATE_CMD cqpt;
        memcpy(cqpt.DW1_10.QpLambdaArrayIndex, kV9AvcQpLambda, 40);
        cqpt.DW11.QpLambdaArrayIndex40 = kV9AvcQpLambda[40];
        cqpt.DW11.QpLambdaArrayIndex41 = kV9AvcQpLambda[41];
        if (!is_idr) {
            memcpy(cqpt.DW12_24.SkipThresholdArrayIndex, kV9AvcSkipThreshold, 26 * sizeof(uint16_t));
            cqpt.DW25.SkipThresholdArrayIndex26 = kV9AvcSkipThreshold[26];
            memcpy(cqpt.DW26_38.SicForwardTransformCoeffThresholdMatrix0ArrayIndex, kV9AvcFtq0, 26 * sizeof(uint16_t));
            cqpt.DW39.SicForwardTransformCoeffThresholdMatrix0ArrayIndex26 = kV9AvcFtq0[26];
            memcpy(cqpt.DW40_45.SicForwardTransformCoeffThresholdMatrix135ArrayIndexN, kV9AvcFtq135, 24);
            cqpt.DW46.SicForwardTransformCoeffThresholdMatrix135ArrayIndex24 = kV9AvcFtq135[24];
            cqpt.DW46.SicForwardTransformCoeffThresholdMatrix135ArrayIndex25 = kV9AvcFtq135[25];
            cqpt.DW46.SicForwardTransformCoeffThresholdMatrix135ArrayIndex26 = kV9AvcFtq135[26];
            memcpy(cqpt.DW47_52.SicForwardTransformCoeffThresholdMatrix2ArrayIndex, kV9AvcFtq2, 24);
            cqpt.DW53.SicForwardTransformCoeffThresholdMatrix2ArrayIndex24 = kV9AvcFtq2[24];
            cqpt.DW53.SicForwardTransformCoeffThresholdMatrix2ArrayIndex25 = kV9AvcFtq2[25];
            cqpt.DW53.SicForwardTransformCoeffThresholdMatrix2ArrayIndex26 = kV9AvcFtq2[26];
            memcpy(cqpt.DW54_59.SicForwardTransformCoeffThresholdMatrix46ArrayIndexN, kV9AvcFtq46, 24);
            cqpt.DW60.SicForwardTransformCoeffThresholdMatrix46ArrayIndex24 = kV9AvcFtq46[24];
            cqpt.DW60.SicForwardTransformCoeffThresholdMatrix46ArrayIndex25 = kV9AvcFtq46[25];
            cqpt.DW60.SicForwardTransformCoeffThresholdMatrix46ArrayIndex26 = kV9AvcFtq46[26];
        }
        cb.emit(cqpt);
    }

    // 2.14 MFX_AVC_IMG_STATE
    {
        mhw_vdbox_mfx_g12_X::MFX_AVC_IMG_STATE_CMD img;
        img.DW1.FrameSize = e->mb_w * e->mb_h;
        img.DW2.FrameWidth = e->mb_w - 1;
        img.DW2.FrameHeight = e->mb_h - 1;
        img.DW3.ImgstructImageStructureImgStructure10 = 0; // Frame
        img.DW3.RhodomainRateControlEnable = 1; // Required for VDEnc
        img.DW4.Fieldpicflag = 0;
        img.DW4.Mbaffflameflag = 0;
        img.DW4.Framembonlyflag = 1;
        img.DW4.Transform8X8Flag = e->transform_8x8 ? 1u : 0u;
        img.DW4.Direct8X8Infflag = 1;
        img.DW4.Constrainedipredflag = 0;
        img.DW4.Imgdisposableflag = 0;
        img.DW4.Entropycodingflag = e->use_cabac ? 1u : 0u;
        img.DW4.Mbmvformatflag = 1;
        img.DW4.Chromaformatidc = 1; // 4:2:0
        img.DW4.Mvunpackedflag = 1;
        img.DW4.Loadslicepointerflag = 0;
        img.DW4.Mbstatenabled = 0;
        img.DW5.IntrambmaxbitflagIntrambmaxsizereportmask = 1;
        img.DW5.IntermbmaxbitflagIntermbmaxsizereportmask = 1;
        img.DW5.FrameszoverflagFramebitratemaxreportmask = 1;
        img.DW5.FrameszunderflagFramebitrateminreportmask = 1;
        img.DW5.IntraIntermbipcmflagForceipcmcontrolmask = 1;
        img.DW6.Intrambmaxsz = 2700;
        img.DW6.Intermbmaxsz = 4095;
        img.DW10.Framebitratemax = 0xfff;
        img.DW10.Framebitratemaxunit = 1;
        img.DW13.InitialQpValue = (uint32_t)qp;
        img.DW13.NumberOfActiveReferencePicturesFromL0 = is_idr ? 0 : 1;
        img.DW13.NumberOfActiveReferencePicturesFromL1 = 0;
        img.DW13.NumberOfReferenceFrames = 1;
        img.DW14.PicOrderCntType = 2;
        img.DW14.DeblockingFilterControlPresentFlag = 1;
        img.DW14.Log2MaxFrameNumMinus4 = 0;
        img.DW15.CurrPicFrameNum = e->frame_num & 0xf;
        cb.emit(img);
    }

    // 2.15 VDENC_IMG_STATE
    {
        mhw_vdbox_vdenc_g12_X::VDENC_IMG_STATE_CMD vimg;
        uint8_t mc[12], mvc[8], hmec[8];
        get_vdenc_costs(is_idr, qp, mc, mvc, hmec);

        vimg.DW1.VdencExtendedPakObjCmdEnable = 1;
        vimg.DW1.Transform8X8Flag = e->transform_8x8 ? 1u : 0u;
        vimg.DW2.UnidirectionalMixDisable = 0;
        vimg.DW3.PictureWidth = e->mb_w;
        vimg.DW4.IntraSadMeasureAdjustment = 2;
        vimg.DW4.ForwardTransformSkipCheckEnable = is_idr ? 0u : 1u;
        vimg.DW4.BlockBasedSkipEnabled = is_idr ? 0u : 1u;
        vimg.DW4.SubMacroblockSubPartitionMask = 0x70;
        vimg.DW5.PictureHeightMinusOne = e->mb_h - 1;
        vimg.DW5.PictureType = is_idr ? 0 : 1; // 0=I, 1=P
        vimg.DW5.CrePrefetchEnable = 1;
        vimg.DW5.HmeRef1Disable = is_idr ? 0 : 1; // only 1 L0 ref
        vimg.DW6.SliceMacroblockHeightMinusOne = e->mb_h - 1;
        vimg.DW8.LumaIntraPartitionMask = e->transform_8x8 ? 0u : 2u; // enable 8x8 intra for High, disable for Baseline/Main
        vimg.DW9.Mode0Cost = mc[0];
        vimg.DW9.Mode1Cost = mc[1];
        vimg.DW9.Mode2Cost = mc[2];
        vimg.DW9.Mode3Cost = mc[3];
        vimg.DW14.QpPrimeY = (uint32_t)qp;
        vimg.DW20.PenaltyForIntra16X16NondcPrediction = 36;
        vimg.DW20.PenaltyForIntra8X8NondcPrediction = 12;
        vimg.DW20.PenaltyForIntra4X4NondcPrediction = 4;
        vimg.DW22.Smallmbsizeinword = 0xff;
        vimg.DW22.Largembsizeinword = 0xff;
        vimg.DW27.MaxHmvR = 0x2000;
        vimg.DW27.MaxVmvR = 0x200;
        vimg.DW33.MaxQp = 0x33;
        vimg.DW33.MinQp = 0x0a;
        vimg.DW33.Maxdeltaqp = 0x0f;

        if (!is_idr) {
            vimg.DW2.BidirectionalWeight = 0x20;
            vimg.DW4.SubPelMode = 3; // quarter-pel
            vimg.DW4.BmeDisableForFbrMessage = 1;
            vimg.DW4.InterSadMeasureAdjustment = 2;
            vimg.DW8.NonSkipZeroMvCostAdded = 1;
            vimg.DW8.NonSkipMbModeCostAdded = 1;
            vimg.DW10.Mode4Cost = mc[4];
            vimg.DW10.Mode5Cost = mc[5];
            vimg.DW10.Mode6Cost = mc[6];
            vimg.DW10.Mode7Cost = mc[7];
            vimg.DW11.Mode8Cost = mc[8];
            vimg.DW11.Mode9Cost = mc[9];
            vimg.DW11.RefIdCost = mc[10];
            vimg.DW12.MvCost0 = mvc[0];
            vimg.DW12.MvCost1 = mvc[1];
            vimg.DW12.MvCost2 = mvc[2];
            vimg.DW12.MvCost3 = mvc[3];
            vimg.DW13.MvCost4 = mvc[4];
            vimg.DW13.MvCost5 = mvc[5];
            vimg.DW13.MvCost6 = mvc[6];
            vimg.DW13.MvCost7 = mvc[7];
            vimg.DW28.HmeMvCost0 = hmec[0];
            vimg.DW28.HmeMvCost1 = hmec[1];
            vimg.DW28.HmeMvCost2 = hmec[2];
            vimg.DW28.HmeMvCost3 = hmec[3];
            vimg.DW29.HmeMvCost4 = hmec[4];
            vimg.DW29.HmeMvCost5 = hmec[5];
            vimg.DW29.HmeMvCost6 = hmec[6];
            vimg.DW29.HmeMvCost7 = hmec[7];
            vimg.DW31.SadHaarThreshold0 = 800;
            vimg.DW32.SadHaarThreshold1 = 1600;
            vimg.DW32.SadHaarThreshold2 = 2400;
            vimg.DW34.MidpointSadHaar = 0x640;
        }
        cb.emit(vimg);
    }

    // 2.16 MFX_QM_STATE & MFX_FQM_STATE (Flat 4x4 Intra/Inter + 8x8 Intra/Inter when transform_8x8)
    int num_qm_lists = e->transform_8x8 ? 4 : 2;
    for (int list_type = 0; list_type < num_qm_lists; list_type++) {
        mhw_vdbox_mfx_g12_X::MFX_QM_STATE_CMD qm;
        qm.DW1.Value = (uint32_t)list_type; // 0=4x4 Intra, 1=4x4 Inter, 2=8x8 Intra, 3=8x8 Inter
        for (int i = 0; i < 16; i++) qm.ForwardQuantizerMatrix[i] = 0x10101010u;
        cb.emit(qm);

        mhw_vdbox_mfx_g12_X::MFX_FQM_STATE_CMD fqm;
        fqm.DW1.Value = (uint32_t)list_type;
        for (int i = 0; i < 32; i++) fqm.ForwardQuantizerMatrix[i] = 0x08000800u;
        cb.emit(fqm);
    }

    // 2.17 MFX_AVC_REF_IDX_STATE (P-frame L0 ref slot 0)
    if (!is_idr) {
        mhw_vdbox_mfx_g12_X::MFX_AVC_REF_IDX_STATE_CMD ridx;
        ridx.DW1.RefpiclistSelect = 0; // L0
        memset(ridx.ReferenceListEntry, 0x80, sizeof(ridx.ReferenceListEntry));
        // Entry 0: RefPicList=0 (frame index 0 in MFX_PIPE_BUF_ADDR_STATE RefPicBaseAddr[0])
        ridx.ReferenceListEntry[0] = (ridx.ReferenceListEntry[0] & ~0xffu) | 0x00u;
        cb.emit(ridx);
    }

    // 2.18 MFX_AVC_SLICE_STATE
    {
        mhw_vdbox_mfx_g12_X::MFX_AVC_SLICE_STATE_CMD slc;
        slc.DW1.SliceType = is_idr ? 2 : 0; // 2=I, 0=P
        slc.DW2.NumberOfReferencePicturesInInterPredictionList0 = is_idr ? 0 : 1;
        slc.DW2.NumberOfReferencePicturesInInterPredictionList1 = 0;
        slc.DW3.SliceQuantizationParameter = (uint32_t)qp;
        slc.DW3.CabacInitIdc10 = 0;
        slc.DW3.DisableDeblockingFilterIndicator = 0;
        slc.DW4.SliceStartMbNum = 0;
        slc.DW4.SliceHorizontalPosition = 0;
        slc.DW4.SliceVerticalPosition = 0;
        slc.DW5.NextSliceHorizontalPosition = 0;
        slc.DW5.NextSliceVerticalPosition = e->mb_h;
        slc.DW6.Cabaczerowordinsertionenable = e->use_cabac ? 1u : 0u;
        slc.DW6.Emulationbytesliceinsertenable = 1;
        slc.DW6.SlicedataInsertionPresentInBitstream = 1;
        slc.DW6.HeaderInsertionPresentInBitstream = 1;
        slc.DW6.IsLastSlice = 1;
        slc.DW7.IndirectPakBseDataStartAddressWrite = 0;
        slc.DW9.Roundintraenable = 1;
        slc.DW9.Roundintra = 5;
        slc.DW9.Roundinterenable = 1;
        slc.DW9.Roundinter = 2;
        cb.emit(slc);
    }

    // 2.19 MFX_PAK_INSERT_OBJECT (Slice Header)
    {
        std::vector<uint8_t> sh_bytes;
        uint32_t sh_bits = 0;
        build_slice_header(is_idr, e->use_cabac, e->frame_num, e->idr_pic_id, qp, sh_bytes, sh_bits);

        uint32_t n_data_dw = (uint32_t)((sh_bytes.size() + 3) / 4);
        uint32_t rem_bits = sh_bits % 32u;
        if (rem_bits == 0) rem_bits = 32u;

        mhw_vdbox_mfx_g12_X::MFX_PAK_INSERT_OBJECT_CMD ins;
        ins.DW0.DwordLength = mhw_vdbox_mfx_g12_X::GetOpLength(
            mhw_vdbox_mfx_g12_X::MFX_PAK_INSERT_OBJECT_CMD::dwSize + n_data_dw);
        ins.DW1.BitstreamstartresetResetbitstreamstartingpos = 1;
        ins.DW1.EndofsliceflagLastdstdatainsertcommandflag = 0;
        ins.DW1.LastheaderflagLastsrcheaderdatainsertcommandflag = 1;
        ins.DW1.EmulationflagEmulationbytebitsinsertenable = 1;
        ins.DW1.SkipemulbytecntSkipEmulationByteCount = 3; // skip 3-byte 00 00 01 start code
        ins.DW1.DatabitsinlastdwSrcdataendingbitinclusion50 = rem_bits;
        ins.DW1.SliceHeaderIndicator = 1;
        cb.emit(ins);
        cb.emit_raw(sh_bytes.data(), sh_bytes.size());
    }

    // 2.20 VDENC_WALKER_STATE (kick off HW macroblock encoding!)
    {
        mhw_vdbox_vdenc_g12_X::VDENC_WALKER_STATE_CMD walk;
        walk.DW1.MbLcuStartYPosition = 0;
        walk.DW2.NextsliceMbStartYPosition = e->mb_h;
        walk.DW5.TileWidth = e->cfg.width - 1;
        cb.emit(walk);
    }

    // 2.21 VD_PIPELINE_FLUSH + MI_FLUSH_DW (matching codechal_vdenc_avc.cpp L6550-6635)
    {
        mhw_vdbox_vdenc_g12_X::VD_PIPELINE_FLUSH_CMD flush;
        flush.DW1.VdCommandMessageParserDone = 1;
        flush.DW1.VdencPipelineDone = 1;
        flush.DW1.MfxPipelineDone = 1;
        flush.DW1.VdencPipelineCommandFlush = 1;
        cb.emit(flush);
    }
    {
        mhw_mi_g12_X::MI_FLUSH_DW_CMD fl;
        fl.DW0.VideoPipelineCacheInvalidate = 1;
        cb.emit(fl);
    }

    // 2.22 MI_STORE_REGISTER_MEM -> read frame/slice bytecount, error_flag, image_status_mask
    auto read_reg = [&](uint32_t reg_addr, uint32_t byte_off) {
        mhw_mi_g12_X::MI_STORE_REGISTER_MEM_CMD srm;
        srm.DW1.RegisterAddress = reg_addr >> 2;
        uint32_t base = cb.emit(srm);
        cb.add_patch(base + 2, e->buf_status, byte_off, 1);
    };
    read_reg(kMfcBitstreamBytecountFrameReg, 0);
    read_reg(kMfxErrorFlagReg, 4);
    read_reg(0x1C08D0u, 8);  // MFC_BITSTREAM_BYTECOUNT_SLICE
    read_reg(0x1C08B4u, 12); // MFC_IMAGE_STATUS_MASK

    // Pad to 8-byte alignment
    if (cb.dw.size() & 1u) cb.dw.push_back(0);

    // 3. Submit to VCS0 and wait for fence
    int rc = v9_vcs_submit(e->vcs, cb.dw.data(), (uint32_t)cb.dw.size(),
                           cb.patches.data(), (uint32_t)cb.patches.size());
    auto t1 = std::chrono::steady_clock::now();
    double ms = std::chrono::duration<double, std::milli>(t1 - t0).count();

    if (rc != 0) return -2;

    uint32_t hw_bytes = status[0];
    uint32_t hw_err = status[1];
    if (hw_bytes < 5 || e->buf_bitstream.size <= 4096u || hw_bytes > e->buf_bitstream.size - 4096u || (hw_err & 0xffff0000u) == 0xdead0000u) {
        const uint8_t *bs_dbg = (const uint8_t *)e->buf_bitstream.cpu;
        fprintf(stderr, "[v9h264enc] unexpected hw_bytes=%u slice_bytes=%u img_stat=0x%08x hw_err=0x%08x bs[0..15]=",
                hw_bytes, status[2], status[3], hw_err);
        for (int k = 0; k < 16; k++) fprintf(stderr, "%02x ", bs_dbg[k]);
        fprintf(stderr, "\n");
        return -3;
    }

    // Strip leading 00 00 00 01 start code so caller gets raw NAL (works for both AVCC & Annex-B)
    const uint8_t *bs = (const uint8_t *)e->buf_bitstream.cpu;
    size_t skip = 0;
    if (hw_bytes >= 4 && bs[0] == 0 && bs[1] == 0 && bs[2] == 0 && bs[3] == 1) {
        skip = 4;
    } else if (hw_bytes >= 3 && bs[0] == 0 && bs[1] == 0 && bs[2] == 1) {
        skip = 3;
    }
    e->last_slice_nal.assign(bs + skip, bs + hw_bytes);

    // 4. Update lightweight SW BRC (proportional-integral QP controller with IDR budget balance & anti-windup)
    if (e->cfg.bitrate_bps > 0) {
        double fps = std::max(1.0, (double)e->cfg.fps_num / std::max(1u, e->cfg.fps_den));
        double target_bits = (double)e->cfg.bitrate_bps / fps;
        double gop = (e->cfg.keyint >= 8u) ? (double)std::min(e->cfg.keyint, 120u) : 60.0;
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
        if (is_idr) step *= 0.25;
        step = std::clamp(step, -2.5, 2.5);
        e->rc_qp = std::clamp(e->rc_qp + step, 12.0, 51.0);
    }

    // Advance reference slot & frame counters
    e->cur_recon_slot = 1 - e->cur_recon_slot;
    e->has_ref = 1;
    e->frame_num = (e->frame_num + 1u) & 0xfu;
    e->frame_index++;

    out->sps = e->sps_nal.data();
    out->sps_len = e->sps_nal.size();
    out->pps = e->pps_nal.data();
    out->pps_len = e->pps_nal.size();
    out->slice = e->last_slice_nal.data();
    out->slice_len = e->last_slice_nal.size();
    out->is_idr = is_idr ? 1 : 0;
    out->qp_used = qp;
    out->hw_error_flags = hw_err;
    out->encode_ms = ms;
    return 0;
}
