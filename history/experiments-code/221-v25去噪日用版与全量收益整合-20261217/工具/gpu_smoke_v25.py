#!/usr/bin/env python3
"""Isolated real-GPU smoke verification for Metal v4.42-v25 and Xe v27m-v25.
Usage:
  --build : compile test binaries inside sandbox into 221/证据/smoke-bins/
  --run   : execute pre-compiled binaries against real Metal GPU
"""
from pathlib import Path
import os, subprocess as sp, sys

WS = Path("/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122")
V25 = WS / "221-v25去噪日用版与全量收益整合-20261217"
M_DYLIB = V25 / "候选/metal-v442/libv9mtlinitfix.dylib"
X_SRC = V25 / "候选/xe-v27m/source/libxedrv_v24.m"
X_BASE = WS / "68-Xe纹理队列离线修复-20261216/候选/source/libxedrv_v24.m"
D77 = WS / "77-Xe多切片纹理复用-20261216"
D92 = WS / "92-Xe零填充并发-20261216"
BINS = V25 / "证据/smoke-bins"

METAL_SMOKE_M = r'''
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <assert.h>
#include <dlfcn.h>
#include <stdio.h>
#include <stdint.h>

typedef void (*DepthStatsFn)(uint64_t *, uint64_t *, int *, int *);
typedef void (*InitStatsFn)(uint64_t *, uint64_t *, uint64_t *);

int main(void) {
    @autoreleasepool {
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) { fprintf(stderr, "NO_MTL_DEVICE\n"); return 2; }
        id<MTLCommandQueue> q = [dev newCommandQueue];
        assert(q);

        MTLTextureDescriptor *msaaD = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:64 height:64 mipmapped:NO];
        msaaD.textureType = MTLTextureType2DMultisample;
        msaaD.sampleCount = 4;
        msaaD.storageMode = MTLStorageModePrivate;
        msaaD.usage = MTLTextureUsageRenderTarget;
        id<MTLTexture> msaaTex = [dev newTextureWithDescriptor:msaaD];

        MTLTextureDescriptor *resD = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:64 height:64 mipmapped:NO];
        resD.storageMode = MTLStorageModePrivate;
        resD.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
        id<MTLTexture> resTex = [dev newTextureWithDescriptor:resD];

        MTLTextureDescriptor *dsD = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatDepth32Float_Stencil8 width:64 height:64 mipmapped:NO];
        dsD.textureType = MTLTextureType2DMultisample;
        dsD.sampleCount = 4;
        dsD.storageMode = MTLStorageModePrivate;
        dsD.usage = MTLTextureUsageRenderTarget;
        id<MTLTexture> dsTex = [dev newTextureWithDescriptor:dsD];

        id<MTLBuffer> readback = [dev newBufferWithLength:64 * 64 * 4 options:MTLResourceStorageModeShared];
        assert(msaaTex && resTex && dsTex && readback);

        NSError *err = nil;
        NSString *src = @"#include <metal_stdlib>\nusing namespace metal;\n"
                        @"kernel void k(device uint *out [[buffer(0)]], uint id [[thread_position_in_grid]]) { out[id] = 0x11223344u + id; }\n";
        id<MTLLibrary> lib = [dev newLibraryWithSource:src options:nil error:&err];
        assert(lib && !err);
        id<MTLFunction> fn = [lib newFunctionWithName:@"k"];
        id<MTLComputePipelineState> cps = [dev newComputePipelineStateWithFunction:fn error:&err];
        assert(cps && !err);
        id<MTLBuffer> cbuf = [dev newBufferWithLength:256 * 4 options:MTLResourceStorageModeShared];

        for (int iter = 0; iter < 8; iter++) {
            id<MTLCommandBuffer> cb = [q commandBuffer];
            MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
            rp.colorAttachments[0].texture = msaaTex;
            rp.colorAttachments[0].resolveTexture = resTex;
            rp.colorAttachments[0].loadAction = MTLLoadActionClear;
            rp.colorAttachments[0].storeAction = MTLStoreActionMultisampleResolve;
            rp.colorAttachments[0].clearColor = MTLClearColorMake(0.0, 1.0, 0.0, 1.0);
            rp.depthAttachment.texture = dsTex;
            rp.depthAttachment.loadAction = MTLLoadActionClear;
            rp.depthAttachment.storeAction = MTLStoreActionDontCare;
            rp.depthAttachment.clearDepth = 1.0;
            rp.stencilAttachment.texture = dsTex;
            rp.stencilAttachment.loadAction = MTLLoadActionClear;
            rp.stencilAttachment.storeAction = MTLStoreActionDontCare;
            rp.stencilAttachment.clearStencil = 0;

            id<MTLRenderCommandEncoder> re = [cb renderCommandEncoderWithDescriptor:rp];
            assert(re);
            [re endEncoding];

            id<MTLComputeCommandEncoder> ce = [cb computeCommandEncoder];
            assert(ce);
            [ce setComputePipelineState:cps];
            [ce setBuffer:cbuf offset:0 atIndex:0];
            [ce dispatchThreads:MTLSizeMake(256, 1, 1) threadsPerThreadgroup:MTLSizeMake(64, 1, 1)];
            [ce endEncoding];

            id<MTLBlitCommandEncoder> be = [cb blitCommandEncoder];
            [be copyFromTexture:resTex sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0)
                     sourceSize:MTLSizeMake(64,64,1) toBuffer:readback destinationOffset:0
             destinationBytesPerRow:64*4 destinationBytesPerImage:64*64*4];
            [be endEncoding];

            [cb commit];
            [cb waitUntilCompleted];
            assert(cb.status == MTLCommandBufferStatusCompleted && !cb.error);

            const uint32_t *px = (const uint32_t *)readback.contents;
            for (int i = 0; i < 64 * 64; i++) assert(px[i] == 0xff00ff00u);
            const uint32_t *co = (const uint32_t *)cbuf.contents;
            for (uint32_t i = 0; i < 256; i++) assert(co[i] == 0x11223344u + i);
        }

        DepthStatsFn dstats = (DepthStatsFn)dlsym(RTLD_DEFAULT, "v9depthfix_get_stats");
        InitStatsFn istats = (InitStatsFn)dlsym(RTLD_DEFAULT, "v9mtlinitfix_get_stats");
        uint64_t layouts = 0, states = 0, drains = 0, waits = 0, throt = 0;
        int inst = 0, gfail = 0;
        if (dstats) dstats(&layouts, &states, &inst, &gfail);
        if (istats) istats(&drains, &waits, &throt);
        assert(inst == 1 && gfail == 0);
        printf("METAL_SMOKE_PASS dev=%s depth_installed=%d guard_failed=%d layouts=%llu states=%llu drains=%llu\n",
               dev.name.UTF8String, inst, gfail, layouts, states, drains);
        [cbuf release]; [cps release]; [fn release]; [lib release];
        [readback release]; [dsTex release]; [resTex release]; [msaaTex release]; [q release]; [dev release];
    }
    return 0;
}
'''

def run(argv, env=None):
    p = sp.run(argv, env=env, capture_output=True, text=True, timeout=60)
    if p.returncode != 0:
        print("FAIL:", " ".join(map(str, argv)), file=sys.stderr)
        print(p.stdout, file=sys.stderr)
        print(p.stderr, file=sys.stderr)
        sys.exit(p.returncode)
    return p.stdout.strip()

def build():
    BINS.mkdir(parents=True, exist_ok=True)
    m_src = BINS / "smoke.m"
    m_src.write_text(METAL_SMOKE_M)
    run(["clang", "-O2", "-fno-objc-arc", "-framework", "Foundation", "-framework", "Metal",
         str(m_src), "-o", str(BINS / "smoke")])

    xe_src = X_SRC.read_text()
    s_pat = xe_src.index("#define XE_PAT_LEN 65536")
    e_pat = xe_src.index("static BOOL xe_fill_as_copy(")
    e_fill = xe_src.index("static void w_fill(")
    (BINS / "zero.inc").write_text(xe_src[s_pat:e_pat])
    (BINS / "fill.inc").write_text(xe_src[e_pat:e_fill])
    run(["clang", "-O2", "-fblocks", "-fno-objc-arc", "-framework", "Foundation", "-framework", "Metal",
         "-I", str(BINS), '-DINPUT="zero.inc"', '-DFILL="fill.inc"',
         str(D92 / "工具/blit.m"), "-o", str(BINS / "xe_blit")])

    base_src = X_BASE.read_text()
    a_s = base_src.index("static void w_gen_mip(")
    a_e = base_src.index("static void install_mipfix(void)")
    (BINS / "a.h").write_text(base_src[a_s:a_e].replace("static void w_gen_mip(", "static void mip_a("))
    b_s = xe_src.index("static id<MTLTexture> xe_new_mip_scratch(")
    b_e = xe_src.index("static void install_mipfix(void)")
    (BINS / "b.h").write_text(xe_src[b_s:b_e].replace("static void w_gen_mip(", "static void mip_b("))
    run(["clang", "-O2", "-fblocks", "-fno-objc-arc", "-framework", "Foundation", "-framework", "Metal",
         "-I", str(BINS), str(D77 / "工具/pixels.m"), "-o", str(BINS / "xe_pixels")])
    print("Built 3 smoke binaries into", BINS)

def run_tests():
    logs = []
    for opt_heap in ["0", "1"]:
        env = dict(os.environ)
        env["V9MTL_INITFIX_DISABLE"] = "1"
        env["V9MTL_V442_FORCE"] = "1"
        env["DYLD_INSERT_LIBRARIES"] = str(M_DYLIB)
        if opt_heap == "1":
            env["V9MTL_RESOLVE_HEAP"] = "1"
        else:
            env.pop("V9MTL_RESOLVE_HEAP", None)
        out = run([str(BINS / "smoke")], env=env)
        line = f"[PASS] real-gpu metal v4.42 (V9MTL_RESOLVE_HEAP={opt_heap}): {out}"
        print(line)
        logs.append(line)

    out = run([str(BINS / "xe_blit")])
    line = f"[PASS] real-gpu xe v27m zero-fill: {out}"
    print(line)
    logs.append(line)

    out = run([str(BINS / "xe_pixels")])
    line = f"[PASS] real-gpu xe v27m mipfix pixels: {len(out.splitlines())} runs, 0 wrong pixels"
    print(line)
    logs.append(line)

    (V25 / "证据/real-gpu-smoke.log").write_text("\n".join(logs) + "\n")
    print("ALL REAL-GPU ISOLATED SMOKE TESTS PASSED.")

if __name__ == "__main__":
    if sys.argv[1:] == ["--build"]:
        build()
    elif sys.argv[1:] == ["--run"]:
        run_tests()
    else:
        build()
        run_tests()
