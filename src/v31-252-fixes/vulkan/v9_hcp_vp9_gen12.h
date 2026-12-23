#pragma once
#include "v9_vcs.h"
#include "v9_avp_gen12.h"
#include <vulkan/vulkan.h>
#include <stdint.h>

struct V9Vp9RefInfo {
    V9Image *img;
    uint32_t coded_width;
    uint32_t coded_height;
};

struct V9Vp9Session {
    V9VcsCtx *vcs;
    uint32_t max_width;
    uint32_t max_height;
    bool     is_10bit;

    uint32_t sb_w;
    uint32_t sb_h;
    uint32_t seg_id_size;

    // Single scratch arena holding all HCP VP9 rowstore, prob, seg_id, and MV buffers
    V9VcsBuf scratch;
    uint32_t off_df_line;
    uint32_t off_df_tile_line;
    uint32_t off_df_tile_col;
    uint32_t off_meta_line;
    uint32_t off_meta_tile_line;
    uint32_t off_meta_tile_col;
    uint32_t off_hvd_line;
    uint32_t off_hvd_tile;
    uint32_t off_prob[4];
    uint32_t off_seg_id;
    uint32_t off_mv[2];

    uint8_t  cur_mv_idx;
    uint8_t  col_mv_idx;

    // Previous frame state
    bool     has_prev_frame;
    bool     prev_key_frame;
    bool     prev_intra_only;
    uint32_t prev_w;
    uint32_t prev_h;

    // Probability update state machine (matches Intel CodechalDecodeVp9)
    bool     pending_reset_partial;
    bool     save_inter_probs;
    bool     pending_reset_full[4];
    bool     pending_copy_seg[4];
    uint8_t  seg_tree_probs[7];
    uint8_t  seg_pred_probs[3];
    uint8_t  inter_prob_saved[343]; // 2010 - 1667 = 343

    V9Vp9RefInfo prev_refs[16];
};

int  v9_vp9_session_init(V9Vp9Session *s, V9VcsCtx *vcs, uint32_t max_w, uint32_t max_h, bool is_10bit);
void v9_vp9_session_destroy(V9Vp9Session *s);

int  v9_vp9_decode_video(V9Vp9Session *s,
                         const VkVideoDecodeInfoKHR *frame_info,
                         V9Buffer *src_buf,
                         V9Image *dst_img,
                         V9Image *dpb_img,
                         V9Image *(*resolve_iv)(VkImageView));
