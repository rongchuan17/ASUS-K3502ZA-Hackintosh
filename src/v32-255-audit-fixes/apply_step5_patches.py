#!/usr/bin/env python3
"""Apply Round 1/2/3 audit fixes to v9_vcs (x3), H.264/HEVC encoders, ixdec_vt, and Vulkan ICD."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def replace_exact(rel: str, old: str, new: str, label: str, count: int = 1):
    p = ROOT / rel
    text = p.read_text()
    found = text.count(old)
    if found != count:
        raise RuntimeError(f"[{label}] {rel}: expected {count} match(es), found {found}\nOLD:\n{old[:240]}")
    p.write_text(text.replace(old, new, count))
    print(f"OK  {label} ({rel})")


def main():
    # =========================================================================
    # 1. v9_vcs.c (all 3 identical copies: h264, hevc, vulkan) — P1-U16
    # =========================================================================
    for rel in ["encoders/h264-source/v9_vcs.c", "encoders/hevc-source/v9_vcs.c", "vulkan/v9_vcs.c"]:
        replace_exact(
            rel,
            "    if (!out->cpu || out->res_id == 0) {",
            "    if (!out->cpu || out->res_id == 0 || out->size < aligned) {",
            "P1-U16 v9_vcs_alloc verify out->size >= aligned",
        )
        replace_exact(
            rel,
            """    memcpy(cmd, dwords, (size_t)n_dwords * 4);
    if (n > n_dwords) cmd[n_dwords] = 0;
    uint32_t fence_off = n;
    cmd[n++] = 0; // 8-byte zero terminator
    cmd[n++] = 0;

    uint32_t fence_id = c->next_fence++;
    if (c->next_fence > 60) c->next_fence = 1;

    // Safety validation before touching kernel sideband / 0x8200 patcher.
    // AppleIntelTGLGraphics IGAccelVideoContext::set_current_resource has an
    // unchecked 128-entry fixed array (flags[128] at +0x10f0..+0x12ef, right
    // before cmdBuf ptr at +0x1348). Cap n_patches <= 100 to prevent overflow!
    if (n_patches > 100u) {
        fprintf(stderr, "v9_vcs_submit: patch count %u exceeds kernel-safe cap 100\\n", n_patches);
        pthread_mutex_unlock(&c->lock);
        return -6;
    }
    uint32_t tok_dwords = (n_patches > 0) ? (2u + 1u + 5u * n_patches + 1u) : 0u;
    uint64_t need_sb_bytes = (uint64_t)(4u + 2u + 3u + tok_dwords + 5u) * 4ULL;
    if (need_sb_bytes > c->sbsz || tok_dwords > 0xffffu) {
        fprintf(stderr, "v9_vcs_submit: sideband overflow need=%llu cap=%llu n_patches=%u\\n",
                (unsigned long long)need_sb_bytes, (unsigned long long)c->sbsz, n_patches);
        pthread_mutex_unlock(&c->lock);
        return -4;
    }
    for (uint32_t i = 0; i < n_patches; i++) {
        if (patches[i].res_id == 0 || n_dwords < 2u ||
            patches[i].cmd_dw_off > n_dwords - 2u ||
            patches[i].cmd_dw_off > 0xfffffu) {
            fprintf(stderr, "v9_vcs_submit: invalid patch[%u] dw=%u/%u rid=%u\\n",
                    i, patches[i].cmd_dw_off, n_dwords, patches[i].res_id);
            pthread_mutex_unlock(&c->lock);
            return -5;
        }
    }""",
            """    // P1-U16: validate patches and sideband BEFORE mutating cmd buffer or advancing next_fence.
    if (n_patches > 100u || (n_patches > 0u && !patches)) {
        fprintf(stderr, "v9_vcs_submit: patch count %u exceeds kernel-safe cap 100\\n", n_patches);
        pthread_mutex_unlock(&c->lock);
        return -6;
    }
    uint32_t tok_dwords = (n_patches > 0) ? (2u + 1u + 5u * n_patches + 1u) : 0u;
    uint64_t need_sb_bytes = (uint64_t)(4u + 2u + 3u + tok_dwords + 5u) * 4ULL;
    if (need_sb_bytes > c->sbsz || tok_dwords > 0xffffu) {
        fprintf(stderr, "v9_vcs_submit: sideband overflow need=%llu cap=%llu n_patches=%u\\n",
                (unsigned long long)need_sb_bytes, (unsigned long long)c->sbsz, n_patches);
        pthread_mutex_unlock(&c->lock);
        return -4;
    }
    for (uint32_t i = 0; i < n_patches; i++) {
        if (patches[i].res_id == 0 || n_dwords < 2u ||
            patches[i].cmd_dw_off > n_dwords - 2u ||
            patches[i].cmd_dw_off > 0xfffffu) {
            fprintf(stderr, "v9_vcs_submit: invalid patch[%u] dw=%u/%u rid=%u\\n",
                    i, patches[i].cmd_dw_off, n_dwords, patches[i].res_id);
            pthread_mutex_unlock(&c->lock);
            return -5;
        }
    }

    memcpy(cmd, dwords, (size_t)n_dwords * 4);
    if (n > n_dwords) cmd[n_dwords] = 0;
    uint32_t fence_off = n;
    cmd[n++] = 0; // 8-byte zero terminator
    cmd[n++] = 0;

    uint32_t fence_id = c->next_fence++;
    if (c->next_fence > 60) c->next_fence = 1;""",
            "P1-U16 v9_vcs_submit_ex validate before mutating cmd/fence",
        )
        replace_exact(
            rel,
            "    int fr = (r == 0) ? (wait_fence ? c->vcFinishFence(c->ctx, fence_id) : 0) : -1;",
            "    int fr = (r == 0 && outStatus == 0 && !(outFlags & 0x20000000u)) ? (wait_fence ? c->vcFinishFence(c->ctx, fence_id) : 0) : -1;",
            "P1-U16 skip vcFinishFence on outStatus != 0",
        )

    # =========================================================================
    # 2. Encoders: HEVC (R2-P1-G1, R3-P1-E1, R3-P1-E3) & H.264 (R2-P2, R3-P1-E1, R3-P1-E3)
    # =========================================================================
    replace_exact(
        "encoders/hevc-source/v9_hevc_vdenc.cpp",
        "        s.Dwords25.DW1.SurfaceFormat = e->is_10bit ? 0xd : 4; // 0xd=P010, 4=PLANAR_420_8",
        "        s.Dwords25.DW1.SurfaceFormat = e->is_10bit ? 0x8 : 4; // R2-P1-G1: 0x8=P010 (VDEnc), 4=PLANAR_420_8",
        "R2-P1-G1 HEVC VDENC_SRC_SURFACE_STATE P010=0x8",
    )
    replace_exact(
        "encoders/hevc-source/v9_hevc_vdenc.cpp",
        "        s.Dwords25.DW1.SurfaceFormat = e->is_10bit ? 0x3 : 4; // 0x3=P010Variant, 4=PLANAR_420_8",
        "        s.Dwords25.DW1.SurfaceFormat = e->is_10bit ? 0xc : 4; // R2-P1-G1: 0xc=P010_VARIANT (VDEnc), 4=PLANAR_420_8",
        "R2-P1-G1 HEVC VDENC_REF_SURFACE_STATE P010_VARIANT=0xc",
    )
    replace_exact(
        "encoders/hevc-source/v9_hevc_vdenc.cpp",
        "    if (hw_bytes < 6 || hw_bytes > e->buf_bitstream.size || hw_nohdr == 0xdead0001u) {",
        "    if (hw_bytes < 6 || e->buf_bitstream.size <= 4096u || hw_bytes > e->buf_bitstream.size - 4096u || (hw_nohdr & 0xffff0000u) == 0xdead0000u) {",
        "R3-P1-E3 HEVC bitstream overflow & dead sentinel check",
    )
    replace_exact(
        "encoders/h264-source/v9_h264_vdenc.cpp",
        "        vpms.DW1.PakChromaSubSamplingType = 0; // Must be 0 for AVC",
        "        vpms.DW1.PakChromaSubSamplingType = 1; // R2-P2: 4:2:0 per Gen12 VDEnc spec",
        "R2-P2 H.264 PakChromaSubSamplingType=1",
    )
    replace_exact(
        "encoders/h264-source/v9_h264_vdenc.cpp",
        "    if (hw_bytes < 5 || hw_bytes > e->buf_bitstream.size || hw_err == 0xdead0001u) {",
        "    if (hw_bytes < 5 || e->buf_bitstream.size <= 4096u || hw_bytes > e->buf_bitstream.size - 4096u || (hw_err & 0xffff0000u) == 0xdead0000u) {",
        "R3-P1-E3 H.264 bitstream overflow & dead sentinel check",
    )
    # R3-P1-E1: clear s->session on b_invalidate in H.264 & HEVC VT
    replace_exact(
        "encoders/h264-source/v9_h264_vt.c",
        """    s->frames_encoded = 0;
    s->frames_since_idr = 0;""",
        """    s->session = NULL; // R3-P1-E1: prevent post-invalidate callbacks/encodes
    s->frames_encoded = 0;
    s->frames_since_idr = 0;""",
        "R3-P1-E1 H.264 VT clear s->session in b_invalidate",
    )
    replace_exact(
        "encoders/hevc-source/v9_hevc_vt.c",
        """    s->frames_encoded = 0;
    s->frames_since_idr = 0;""",
        """    s->session = NULL; // R3-P1-E1: prevent post-invalidate callbacks/encodes
    s->frames_encoded = 0;
    s->frames_since_idr = 0;""",
        "R3-P1-E1 HEVC VT clear s->session in b_invalidate",
    )

    # =========================================================================
    # 3. ixdec_vt.c (P1-U12, R3-P1-D6)
    # =========================================================================
    replace_exact(
        "ixdec/source/ixdec_vt.c",
        "    if (s->colour) { CFRelease(s->colour); s->colour = NULL; }\n    pthread_mutex_unlock(&s->lock);",
        "    if (s->colour) { CFRelease(s->colour); s->colour = NULL; }\n    s->session = NULL; // R3-P1-D6: clear session on invalidate\n    s->npend = 0;\n    pthread_mutex_unlock(&s->lock);",
        "R3-P1-D6 ixdec_vt clear session + npend in b_invalidate",
    )
    replace_exact(
        "ixdec/source/ixdec_vt.c",
        "    while (s->npend) { s->dropped++; emit_pending(s, 0, noErr, kVTDecodeInfo_FrameDropped, NULL); }",
        "    while (s->npend) { s->dropped++; if (!emit_pending(s, 0, noErr, kVTDecodeInfo_FrameDropped, NULL)) break; }",
        "P1-U12 ixdec_vt prevent infinite loop in d_finishDelayed",
    )
    replace_exact(
        "ixdec/source/ixdec_vt.c",
        "        while (s->npend && s->pend[0].id < id - 16) { s->dropped++; emit_pending(s, 0, noErr, kVTDecodeInfo_FrameDropped, NULL); }",
        "        while (s->npend && s->pend[0].id < id - 16) { s->dropped++; if (!emit_pending(s, 0, noErr, kVTDecodeInfo_FrameDropped, NULL)) break; }",
        "P1-U12 ixdec_vt prevent infinite loop in drain",
    )

    # =========================================================================
    # 4. v9_avp_gen12.cpp (R2-P0-1, R3-P1-D1..D5, P1-U15)
    # =========================================================================
    arel = "vulkan/v9_avp_gen12.cpp"
    # P1-U15 + R3-P1-D5: null-check frame_info, guard frame_w/h == 0, clamp coded_denom, check order_hint_bits_minus_1
    replace_exact(
        arel,
        "    if (!seq->flags.enable_order_hint) return 0;\n    int32_t m = 1 << seq->order_hint_bits_minus_1;",
        "    if (!seq->flags.enable_order_hint || seq->order_hint_bits_minus_1 > 7u) return 0;\n    int32_t m = 1 << seq->order_hint_bits_minus_1;",
        "R2-P1-G3 order_hint_bits_minus_1 bounds check",
    )
    replace_exact(
        arel,
        "    const VkVideoDecodeAV1PictureInfoKHR *av1_pic_info = nullptr;\n    for (const VkBaseInStructure *p = (const VkBaseInStructure *)frame_info->pNext; p; p = p->pNext) {",
        "    if (!s || !frame_info || !seq_hdr || !src_buf || !dst_img) return -1;\n    const VkVideoDecodeAV1PictureInfoKHR *av1_pic_info = nullptr;\n    for (const VkBaseInStructure *p = (const VkBaseInStructure *)frame_info->pNext; p; p = p->pNext) {",
        "P1-U15 null-check frame_info/inputs in v9_av1_decode_video",
    )
    replace_exact(
        arel,
        """    uint32_t frame_w = frame_info->dstPictureResource.codedExtent.width;
    uint32_t frame_h = frame_info->dstPictureResource.codedExtent.height;
    int denom = pic->coded_denom + 9;
    uint32_t downscaled_w = (frame_w * 8 + denom / 2) / denom;
    uint32_t coded_w = pic->flags.use_superres ? downscaled_w : frame_w;""",
        """    uint32_t frame_w = frame_info->dstPictureResource.codedExtent.width;
    uint32_t frame_h = frame_info->dstPictureResource.codedExtent.height;
    if (frame_w == 0u || frame_h == 0u || frame_w > s->max_width || frame_h > s->max_height) return -1;
    // R3-P1-D5: clamp coded_denom to valid AV1 range [0..7] so denom is in [9..16] and downscaled_w >= 1.
    int clamped_denom = (pic->coded_denom <= 7u) ? (int)pic->coded_denom : 7;
    int denom = clamped_denom + 9;
    uint32_t downscaled_w = (frame_w * 8u + (uint32_t)denom / 2u) / (uint32_t)denom;
    if (downscaled_w == 0u) downscaled_w = 1u;
    uint32_t coded_w = pic->flags.use_superres ? downscaled_w : frame_w;""",
        "P1-U15 / R3-P1-D5 frame bounds + clamp coded_denom",
    )
    # R3-P1-D3: reject unsupported 12-bit / 4:2:2 / 4:4:4 / monochrome
    replace_exact(
        arel,
        """    const bool is_10bit = (seq_hdr->pColorConfig->BitDepth == 10);
    const uint32_t surf_fmt = is_10bit
        ? 13u /* AVP_P010 */
        : mhw_vdbox_avp_g12_X::AVP_SURFACE_STATE_CMD::SURFACE_FORMAT_PLANAR4208;""",
        """    // R3-P1-D3: reject bit depth / chroma subsampling mismatches that overflow scratch rowstores.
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
        : mhw_vdbox_avp_g12_X::AVP_SURFACE_STATE_CMD::SURFACE_FORMAT_PLANAR4208;""",
        "R3-P1-D3 validate AV1 bit depth and 4:2:0 subsampling",
    )
    # R2-P0-1: populate Av1SegmentIdReadBufferAddress (DW33..34) & WriteBufferAddress (DW36..37)
    replace_exact(
        arel,
        "            patch_scratch(offsetof(BufCmd, DecodedFrameStatusErrorBufferBaseAddress), s->off_seg_r, true);",
        """            // R2-P0-1: bind AV1 segment ID read/write buffers to DW33..34 and DW36..37 (not DW176..177!).
            patch_scratch(offsetof(BufCmd, Av1SegmentIdReadBufferAddress), s->off_seg_r, false);
            patch_scratch(offsetof(BufCmd, Av1SegmentIdWriteBufferAddress), s->off_seg_w, true);""",
        "R2-P0-1 Av1SegmentIdRead/WriteBufferAddress DW33..37",
    )
    # R3-P1-D4: enable SegmentIdBufferStreamIn/OutEnableFlag in AVP_PIC_STATE::DW4
    replace_exact(
        arel,
        """            ps.DW4.SegmentationEnableFlag = pic->flags.segmentation_enabled;
            ps.DW4.SegmentationUpdateMapFlag = pic->flags.segmentation_update_map;
            ps.DW4.SegmentationTemporalUpdateFlag = ps.DW3.IntraonlyFlag ? 0 : pic->flags.segmentation_temporal_update;""",
        """            ps.DW4.SegmentationEnableFlag = pic->flags.segmentation_enabled;
            ps.DW4.SegmentationUpdateMapFlag = pic->flags.segmentation_update_map;
            ps.DW4.SegmentationTemporalUpdateFlag = ps.DW3.IntraonlyFlag ? 0 : pic->flags.segmentation_temporal_update;
            // R3-P1-D4: enable segment map stream-in/out on DW4 when segmentation is active.
            const bool seg_on = (pic->flags.segmentation_enabled != 0);
            const bool seg_stream_in = seg_on && !ps.DW3.IntraonlyFlag && (!pic->flags.segmentation_update_map || pic->flags.segmentation_temporal_update);
            const bool seg_stream_out = seg_on && pic->flags.segmentation_update_map;
            ps.DW4.Value |= (seg_stream_in ? (1u << 12) : 0u) | (seg_stream_out ? (1u << 13) : 0u);""",
        "R3-P1-D4 AVP_PIC_STATE::DW4 SegmentIdBufferStreamIn/OutEnableFlag",
    )
    # R3-P1-D1: FeatureEnabled[i] bit 6/7 for SegmentBlockSkipFlag / SegmentBlockGlobalmvFlag
    replace_exact(
        arel,
        """                seg.DW2.SegmentBlockSkipFlag = pic->pSegmentation->FeatureData[i][6] ? 1 : 0;
                seg.DW2.SegmentBlockGlobalmvFlag = pic->pSegmentation->FeatureData[i][7] ? 1 : 0;""",
        """                // R3-P1-D1: AV1 features 6/7 have 0 data bits; read FeatureEnabled mask bits 6/7.
                seg.DW2.SegmentBlockSkipFlag = (pic->pSegmentation->FeatureEnabled[i] & (1u << 6)) ? 1 : 0;
                seg.DW2.SegmentBlockGlobalmvFlag = (pic->pSegmentation->FeatureEnabled[i] & (1u << 7)) ? 1 : 0;""",
        "R3-P1-D1 SegmentBlockSkipFlag / SegmentBlockGlobalmvFlag",
    )
    # P1-U15: validate pTileOffsets/pTileSizes bounds against src_buf->buf.size
    replace_exact(
        arel,
        """            mhw_vdbox_avp_g12_X::AVP_BSD_OBJECT_CMD bsd;
            bsd.DW1.Value = av1_pic_info->pTileSizes[t];
            bsd.DW2.Value = (uint32_t)(frame_info->srcBufferOffset & 4095ULL) + av1_pic_info->pTileOffsets[t];""",
        """            if (!av1_pic_info->pTileSizes || !av1_pic_info->pTileOffsets) return -1;
            uint64_t t_off = frame_info->srcBufferOffset + (uint64_t)av1_pic_info->pTileOffsets[t];
            uint64_t t_sz  = (uint64_t)av1_pic_info->pTileSizes[t];
            if (t_sz == 0u || t_off > src_buf->buf.size || t_sz > src_buf->buf.size - t_off) return -1;
            mhw_vdbox_avp_g12_X::AVP_BSD_OBJECT_CMD bsd;
            bsd.DW1.Value = av1_pic_info->pTileSizes[t];
            bsd.DW2.Value = (uint32_t)(frame_info->srcBufferOffset & 4095ULL) + av1_pic_info->pTileOffsets[t];""",
        "P1-U15 validate AV1 tile offset/size bounds",
    )
    # R3-P1-D2: flush & wait fence on the final iteration of every tile_count call
    replace_exact(
        arel,
        "        bool last_tile = (col == tile_cols - 1) && (row == tile_rows - 1);",
        "        bool last_tile = ((col == tile_cols - 1) && (row == tile_rows - 1)) || (t == tile_count - 1);",
        "R3-P1-D2 always flush/wait on last tile of call",
    )

    # =========================================================================
    # 5. v9_vk_icd.cpp (P1-U13, P1-U14, R3-P1-D7..D10)
    # =========================================================================
    vrel = "vulkan/v9_vk_icd.cpp"
    replace_exact(
        vrel,
        """static VkResult VKAPI_CALL v9_vkBindBufferMemory(VkDevice, VkBuffer buf, VkDeviceMemory mem, VkDeviceSize off) {
    auto *b = reinterpret_cast<V9BufObj *>(buf);
    auto *m = reinterpret_cast<V9Mem *>(mem);
    b->mem = m;
    b->mem_off = off;
    b->b.buf = m->buf;
    b->b.buf.cpu = (uint8_t *)m->buf.cpu + off;
    return VK_SUCCESS;
}
static VkDeviceAddress VKAPI_CALL v9_vkGetBufferDeviceAddress(VkDevice, const VkBufferDeviceAddressInfo *info) {
    return (VkDeviceAddress)reinterpret_cast<uintptr_t>(info->buffer);
}""",
        """static VkResult VKAPI_CALL v9_vkBindBufferMemory(VkDevice, VkBuffer buf, VkDeviceMemory mem, VkDeviceSize off) {
    auto *b = reinterpret_cast<V9BufObj *>(buf);
    auto *m = reinterpret_cast<V9Mem *>(mem);
    if (!b || !m || off > m->buf.size) return VK_ERROR_INITIALIZATION_FAILED;
    b->mem = m;
    b->mem_off = off;
    b->b.buf = m->buf;
    b->b.buf.size = m->buf.size - off; // R3-P1-D7: subtract offset from visible buffer size
    b->b.buf.cpu = (uint8_t *)m->buf.cpu + off;
    return VK_SUCCESS;
}
static VkDeviceAddress VKAPI_CALL v9_vkGetBufferDeviceAddress(VkDevice, const VkBufferDeviceAddressInfo *info) {
    // R3-P1-D10: never leak host heap pointer as a GPU device address.
    (void)info;
    return 0;
}""",
        "P1-U13 / R3-P1-D7 / R3-P1-D10 vkBindBufferMemory & GetBufferDeviceAddress",
    )
    replace_exact(
        vrel,
        """static VkResult VKAPI_CALL v9_vkBindImageMemory2(VkDevice, uint32_t cnt, const VkBindImageMemoryInfo *infos) {
    for (uint32_t i = 0; i < cnt; i++) {
        auto *obj = reinterpret_cast<V9ImgObj *>(infos[i].image);
        auto *m = reinterpret_cast<V9Mem *>(infos[i].memory);
        obj->mem = m;
        obj->mem_off = infos[i].memoryOffset;
        obj->img.buf = m->buf;
        obj->img.buf.cpu = (uint8_t *)m->buf.cpu + infos[i].memoryOffset;
    }
    return VK_SUCCESS;
}""",
        """static VkResult VKAPI_CALL v9_vkBindImageMemory2(VkDevice, uint32_t cnt, const VkBindImageMemoryInfo *infos) {
    if (cnt > 0 && !infos) return VK_ERROR_INITIALIZATION_FAILED;
    for (uint32_t i = 0; i < cnt; i++) {
        auto *obj = reinterpret_cast<V9ImgObj *>(infos[i].image);
        auto *m = reinterpret_cast<V9Mem *>(infos[i].memory);
        if (!obj || !m || infos[i].memoryOffset > m->buf.size) return VK_ERROR_INITIALIZATION_FAILED;
        obj->mem = m;
        obj->mem_off = infos[i].memoryOffset;
        obj->img.buf = m->buf;
        obj->img.buf.size = m->buf.size - infos[i].memoryOffset;
        obj->img.buf.cpu = (uint8_t *)m->buf.cpu + infos[i].memoryOffset;
    }
    return VK_SUCCESS;
}""",
        "P1-U13 / R3-P1-D7 vkBindImageMemory2 bounds check",
    )
    replace_exact(
        vrel,
        """        for (uint32_t j = 0; j < subs[i].signalSemaphoreInfoCount; j++) {
            auto *sem = reinterpret_cast<V9Sem *>(subs[i].pSignalSemaphoreInfos[j].semaphore);
            if (sem && sem->is_timeline) sem->value = subs[i].pSignalSemaphoreInfos[j].value;
        }
    }
    if (fence) reinterpret_cast<V9Fence *>(fence)->signaled = true;
    return ret;""",
        """        // R3-P1-D8: only advance timeline semaphores and signal fence when submit succeeded.
        if (ret == VK_SUCCESS) {
            for (uint32_t j = 0; j < subs[i].signalSemaphoreInfoCount; j++) {
                auto *sem = reinterpret_cast<V9Sem *>(subs[i].pSignalSemaphoreInfos[j].semaphore);
                if (sem && sem->is_timeline) {
                    uint64_t nextVal = subs[i].pSignalSemaphoreInfos[j].value;
                    uint64_t curVal = __atomic_load_n(&sem->value, __ATOMIC_ACQUIRE);
                    while (nextVal > curVal && !__atomic_compare_exchange_n(&sem->value, &curVal, nextVal, false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {}
                }
            }
        }
    }
    if (ret == VK_SUCCESS && fence) reinterpret_cast<V9Fence *>(fence)->signaled = true;
    return ret;""",
        "R3-P1-D8 vkQueueSubmit2 monotonic semaphore & error gating",
    )
    replace_exact(
        vrel,
        """static VkResult VKAPI_CALL v9_vkCreateVideoSessionKHR(VkDevice dev, const VkVideoSessionCreateInfoKHR *info, const VkAllocationCallbacks *, VkVideoSessionKHR *out) {
    auto *d = reinterpret_cast<V9Device *>(dev);
    auto *vs = new V9VidSess{};
    vs->op = info->pVideoProfile ? info->pVideoProfile->videoCodecOperation
                                 : VK_VIDEO_CODEC_OPERATION_DECODE_AV1_BIT_KHR;""",
        """static VkResult VKAPI_CALL v9_vkCreateVideoSessionKHR(VkDevice dev, const VkVideoSessionCreateInfoKHR *info, const VkAllocationCallbacks *, VkVideoSessionKHR *out) {
    if (!dev || !info || !out || !info->pVideoProfile) return VK_ERROR_INITIALIZATION_FAILED;
    const auto op = info->pVideoProfile->videoCodecOperation;
    if (op != VK_VIDEO_CODEC_OPERATION_DECODE_AV1_BIT_KHR &&
        op != VK_VIDEO_CODEC_OPERATION_DECODE_VP9_BIT_KHR) {
        return VK_ERROR_VIDEO_PROFILE_OPERATION_NOT_SUPPORTED_KHR;
    }
    auto *d = reinterpret_cast<V9Device *>(dev);
    auto *vs = new V9VidSess{};
    vs->op = op;""",
        "R3-P1-D9 validate codec operation and null checks in vkCreateVideoSessionKHR",
    )

    print("ALL Step 5 patches applied cleanly!")


if __name__ == "__main__":
    main()
