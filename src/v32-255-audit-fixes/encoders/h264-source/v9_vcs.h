#pragma once
#include <stdint.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct V9VcsCtx V9VcsCtx;

typedef struct V9VcsBuf {
    void *res;
    void *cpu;
    uint64_t size;
    uint32_t res_id;
} V9VcsBuf;

typedef struct V9VcsPatch {
    uint32_t cmd_dw_off;  // dword offset in command buffer where 64-bit addr_lo sits
    uint32_t res_id;      // target IOAccelResource res_id
    uint32_t byte_off;    // byte offset inside target resource
    uint8_t  is_write;    // 1 = GPU writes, 0 = GPU reads
} V9VcsPatch;

V9VcsCtx *v9_vcs_open(void);
void      v9_vcs_close(V9VcsCtx *ctx);

int  v9_vcs_alloc(V9VcsCtx *ctx, uint64_t size, V9VcsBuf *out);
void v9_vcs_free(V9VcsCtx *ctx, V9VcsBuf *buf);

// Submit raw Gen12 dwords to VCS0 (0x101) with 0x8200 CodecHAL 64-bit relocations.
// wait_fence=1 waits synchronously; wait_fence=0 pipelines onto VCS0 FIFO (caller waits on last tile).
int  v9_vcs_submit_ex(V9VcsCtx *ctx,
                      const uint32_t *dwords, uint32_t n_dwords,
                      const V9VcsPatch *patches, uint32_t n_patches,
                      int wait_fence);

int  v9_vcs_submit(V9VcsCtx *ctx,
                   const uint32_t *dwords, uint32_t n_dwords,
                   const V9VcsPatch *patches, uint32_t n_patches);

#ifdef __cplusplus
}
#endif
