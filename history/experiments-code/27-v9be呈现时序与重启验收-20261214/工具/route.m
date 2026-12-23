// P1-03 60fps-on-120Hz Full-Pipeline Cadence Probe v4 (Addressing Report 16 Section 5)
// Fixes ALL v3 probe accounting gaps:
//   - Tracks monotonic tick_seq & coalesced_skipped_60hz_slots (never silently hidden!)
//   - Counts non_positive_intervals (dt <= 0 duplicate/backwards presentedTime) separately
//   - Reports BOTH hit_2x_valid_pct (nHit2x / nPosDt) AND hit_2x_expected_pct (nHit2x / expected_60hz_frames)
//   - Counts alternating_3_1_pairs (~25ms + ~8.33ms cadence jitter)
//   - Records BOTH host_to_present_ms (host_t -> presented_t) AND submit_to_present_ms (commit_t -> presented_t)
//     for P50/P95/P99
// Modes:
//   3  = m3_legacy (main thread, 3 buffers, afterMinimumDuration: 2*period - 0.002)
//   6  = m6_mindur_shallow (high-QoS serial queue, max 2 inflight, afterMinimumDuration: 1.5*period)
//   8  = m8_cametal_dl (CAMetalDisplayLink 60fps, 3 buffers, preferredFrameLatency=1, dedicated runloop)
//   9  = m9_3buf_1inf_mindur (3 buffers, max 1 inflight, high-QoS serial queue, afterMinimumDuration: 1.50*period)
//   10 = m10_3buf_1inf_anc (3 buffers, max 1 inflight, anchored presentAtTime: max(start+0.5p, lastPresented+1.5p))
//   11 = m11_3buf_1inf_actual_anchor (3 buffers, max 1 inflight, PLL presentedTime anchor with 2.0*period slack)
//   10 = m10_3buf_1inf_attime (3 buffers, max 1 inflight, atTime locked to lastShown + 1.50*period)

#import <AppKit/AppKit.h>
#import <CoreVideo/CoreVideo.h>
#import <Metal/Metal.h>
#import <QuartzCore/CAMetalLayer.h>
#import <QuartzCore/QuartzCore.h>
#include <mach/mach_time.h>
#include <math.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    int seq;
    int submitted;
    double tick;
    double target;
    double start;
    double drawable;
    double commit;
    double gpu0;
    double gpu1;
    double completed;
    double shown;
    double callback;
    double finalPresentAt;
    double anchorBefore;
    double anchorAfter;
    double pllOrigin;
    long long pllSlot;
    int anchorChanged;
    int skippedSlots;
    int status;
} FrameRow;

static FrameRow g_rows[16384];
static int skipped[16384];
static _Atomic int g_nTicks = 0;
static _Atomic int g_done = 0;
static _Atomic int g_shown = 0;
static _Atomic int g_alive = 1;
static _Atomic int g_haveAnchor = 0;
static _Atomic uint64_t g_anchorBits = 0;

static void storeDoubleAtomic(_Atomic uint64_t *dst, double v) {
    uint64_t b = 0;
    memcpy(&b, &v, sizeof(b));
    atomic_store(dst, b);
}

static double loadDoubleAtomic(_Atomic uint64_t *src) {
    uint64_t b = atomic_load(src);
    double v = 0.0;
    memcpy(&v, &b, sizeof(v));
    return v;
}

static dispatch_queue_t g_renderQ = nil;
static dispatch_source_t g_renderSrc = nil;

#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
static CVReturn displayLinkTick(CVDisplayLinkRef dl, const CVTimeStamp *now, const CVTimeStamp *next,
                                CVOptionFlags fi, CVOptionFlags *fo, void *ctx) {
    (void)dl; (void)now; (void)fi; (void)fo; (void)ctx;
    int i = atomic_load(&g_nTicks);
    if (i >= 16384 || !atomic_load(&g_alive)) return kCVReturnSuccess;
    double freq = CVGetHostClockFrequency();
    g_rows[i].seq = i;
    g_rows[i].tick = CACurrentMediaTime();
    g_rows[i].target = (double)next->hostTime / freq;
    atomic_store(&g_nTicks, i + 1);
    dispatch_source_merge_data(g_renderSrc, 1);
    return kCVReturnSuccess;
}
#pragma clang diagnostic pop

@interface V9CadenceDLDelegate : NSObject <CAMetalDisplayLinkDelegate>
@property (nonatomic, strong) id<MTLCommandQueue> q;
@property (nonatomic, strong) id<MTLRenderPipelineState> ps;
@property (nonatomic, strong) CAMetalLayer *layer;
@property (nonatomic, assign) double period;
@property (nonatomic, assign) int cbErrors;
@property (nonatomic, assign) int dropped;
@end

@implementation V9CadenceDLDelegate
- (void)metalDisplayLink:(CAMetalDisplayLink *)link needsUpdate:(CAMetalDisplayLinkUpdate *)update {
    (void)link;
    if (!atomic_load(&g_alive)) return;
    int idx = atomic_fetch_add(&g_nTicks, 1);
    if (idx >= 16384) return;
    FrameRow *m = &g_rows[idx];
    m->seq = idx;
    m->tick = CACurrentMediaTime();
    m->target = update.targetPresentationTimestamp;
    m->start = CACurrentMediaTime();
    id<CAMetalDrawable> dr = update.drawable;
    m->drawable = CACurrentMediaTime();
    if (!dr) { self.dropped++; return; }

    m->submitted = 1;
    id<MTLCommandBuffer> c = [self.q commandBuffer];
    MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
    rp.colorAttachments[0].texture = dr.texture;
    rp.colorAttachments[0].loadAction = MTLLoadActionDontCare;
    rp.colorAttachments[0].storeAction = MTLStoreActionStore;
    id<MTLRenderCommandEncoder> re = [c renderCommandEncoderWithDescriptor:rp];
    float x = (float)((0.5 + 0.4 * sin(m->tick * 2.0)) * self.layer.drawableSize.width);
    [re setRenderPipelineState:self.ps];
    [re setFragmentBytes:&x length:4 atIndex:0];
    [re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
    [re endEncoding];

    [dr addPresentedHandler:^(id<MTLDrawable> p) {
        @synchronized(self.layer) {
            m->shown = p.presentedTime;
            m->callback = CACurrentMediaTime();
        }
        atomic_fetch_add(&g_shown, 1);
    }];
    [c addCompletedHandler:^(id<MTLCommandBuffer> b) {
        @synchronized(self.layer) {
            m->completed = CACurrentMediaTime();
            m->status = (int)b.status;
            if (b.status != MTLCommandBufferStatusCompleted) self.cbErrors++;
            m->gpu0 = b.GPUStartTime;
            m->gpu1 = b.GPUEndTime;
        }
        atomic_fetch_add(&g_done, 1);
    }];

    [c presentDrawable:dr];
    m->commit = CACurrentMediaTime();
    [c commit];
}
@end

static int cmpDouble(const void *a, const void *b) {
    double x = *(const double *)a, y = *(const double *)b;
    return (x > y) - (x < y);
}

static double pct(double *arr, int n, double q) {
    if (n <= 0) return 0.0;
    int idx = (int)floor(q * (double)(n - 1));
    if (idx < 0) idx = 0;
    if (idx >= n) idx = n - 1;
    return arr[idx];
}

int main(int argc, char **argv) {
    @autoreleasepool {
        setbuf(stdout, NULL);
        int mode = 9;
        double seconds = 30.0;
        int buffers = 3;
        int maxInflight = 1;
        const BOOL direct = argc>1 && strcmp(argv[argc-1],"--direct")==0;
        double minDurMult = 1.50;
        double settleSec = 0.0;
        double dlLatency = 1.0;
        double slackPeriods = 2.0;
        const char *csvPath = NULL;
        for (int i = 1; i < argc; i++) {
            if (strcmp(argv[i], "--mode") == 0 && i + 1 < argc) mode = atoi(argv[++i]);
            else if (strcmp(argv[i], "--seconds") == 0 && i + 1 < argc) seconds = atof(argv[++i]);
            else if (strcmp(argv[i], "--buffers") == 0 && i + 1 < argc) buffers = atoi(argv[++i]);
            else if (strcmp(argv[i], "--max-inflight") == 0 && i + 1 < argc) maxInflight = atoi(argv[++i]);
            else if (strcmp(argv[i], "--min-dur-mult") == 0 && i + 1 < argc) minDurMult = atof(argv[++i]);
            else if (strcmp(argv[i], "--settle-sec") == 0 && i + 1 < argc) settleSec = atof(argv[++i]);
            else if (strcmp(argv[i], "--dl-latency") == 0 && i + 1 < argc) dlLatency = atof(argv[++i]);
            else if (strcmp(argv[i], "--slack-periods") == 0 && i + 1 < argc) slackPeriods = atof(argv[++i]);
            else if (strcmp(argv[i], "--csv") == 0 && i + 1 < argc) csvPath = argv[++i];
        }

        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];
        [NSApp finishLaunching];

        NSScreen *s = [NSScreen mainScreen];
        NSRect a = s.visibleFrame;
        NSRect r = NSMakeRect(NSMaxX(a) - 260, NSMinY(a) + 20, 240, 72);
        NSPanel *panel = [[NSPanel alloc] initWithContentRect:r
                                                    styleMask:NSWindowStyleMaskNonactivatingPanel | NSWindowStyleMaskBorderless
                                                      backing:NSBackingStoreBuffered
                                                        defer:NO];
        panel.ignoresMouseEvents = YES;
        panel.releasedWhenClosed = NO;
        panel.hidesOnDeactivate = NO;
        panel.hasShadow = NO;

        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        id<MTLCommandQueue> q = [dev newCommandQueue];
        CAMetalLayer *layer = [CAMetalLayer layer];
        layer.device = dev;
        layer.framebufferOnly = YES;
        layer.pixelFormat = MTLPixelFormatBGRA8Unorm;
        layer.maximumDrawableCount = (NSUInteger)buffers;
        layer.displaySyncEnabled = YES;
        panel.contentView.wantsLayer = YES;
        panel.contentView.layer = layer;
        layer.contentsScale = s.backingScaleFactor;
        layer.drawableSize = CGSizeMake(240 * s.backingScaleFactor, 72 * s.backingScaleFactor);

        NSError *err = nil;
        id<MTLLibrary> lib = [dev newLibraryWithSource:
            @"#include <metal_stdlib>\nusing namespace metal;\n"
             "vertex float4 vert(uint i[[vertex_id]]){return float4(i==1?3.0:-1.0,i==2?3.0:-1.0,0,1);}\n"
             "fragment float4 frag(float4 p[[position]],constant float &x[[buffer(0)]]){float spot=smoothstep(0.0,18.0,18.0-abs(p.x-x));return float4(.04+.06*spot,.14+.16*spot,.21+.16*spot,1.0);}"
                                             options:nil error:&err];
        MTLRenderPipelineDescriptor *pd = [MTLRenderPipelineDescriptor new];
        pd.vertexFunction = [lib newFunctionWithName:@"vert"];
        pd.fragmentFunction = [lib newFunctionWithName:@"frag"];
        pd.colorAttachments[0].pixelFormat = layer.pixelFormat;
        id<MTLRenderPipelineState> ps = [dev newRenderPipelineStateWithDescriptor:pd error:&err];
        if (!ps || !q || mode!=12 || buffers!=3 || maxInflight!=1) return 3;
        // Same initialization in both arms. Acquire all three drawables before releasing any.
        // Test timing only. No claim about visual content persistence for recycled surfaces.
        @autoreleasepool {
            NSMutableArray *pool=[NSMutableArray array];
            for(int n=0;n<3;n++){
                id<CAMetalDrawable> dr=[layer nextDrawable];
                if(!dr)return 71;
                [pool addObject:dr];
                MTLRenderPassDescriptor *rp=[MTLRenderPassDescriptor renderPassDescriptor];
                rp.colorAttachments[0].texture=dr.texture;
                rp.colorAttachments[0].loadAction=MTLLoadActionClear;
                rp.colorAttachments[0].clearColor=MTLClearColorMake(.04,.14,.21,1.0);
                rp.colorAttachments[0].storeAction=MTLStoreActionStore;
                id<MTLCommandBuffer> initCB=[q commandBuffer];
                [[initCB renderCommandEncoderWithDescriptor:rp] endEncoding];
                [initCB commit];[initCB waitUntilCompleted];
                if(initCB.status!=MTLCommandBufferStatusCompleted)return 72;
            }
            [pool removeAllObjects];
        }
        fprintf(stderr,"diagnostic route=%s precleared=3\n",direct?"direct":"render");

#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
        CVDisplayLinkRef link = NULL;
        if (CVDisplayLinkCreateWithCGDisplay((CGDirectDisplayID)[s.deviceDescription[@"NSScreenNumber"] unsignedIntValue], &link)) return 4;
        CVTime cvp = CVDisplayLinkGetNominalOutputVideoRefreshPeriod(link);
#pragma clang diagnostic pop
        const double period = (double)cvp.timeValue / (double)cvp.timeScale;

        __block int droppedNoDrawable = 0;
        __block int skippedInflight = 0;
        __block int cbErrors = 0;
        __block int coalescedSlots = 0;
        double wallStart = [NSDate date].timeIntervalSince1970;
        const double mediaStart = CACurrentMediaTime();
        const double mediaToWall = wallStart - mediaStart;
        dispatch_semaphore_t inflightSem = nil;
        V9CadenceDLDelegate *dlDel = nil;

        if (mode == 8) {
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
            CVDisplayLinkRelease(link);
#pragma clang diagnostic pop
            link = NULL;
            [panel orderFrontRegardless];
            dlDel = [V9CadenceDLDelegate new];
            dlDel.q = q; dlDel.ps = ps; dlDel.layer = layer; dlDel.period = period;
            CAMetalDisplayLink *mdl = [[CAMetalDisplayLink alloc] initWithMetalLayer:layer];
            mdl.delegate = dlDel;
            mdl.preferredFrameRateRange = CAFrameRateRangeMake(60.0f, 60.0f, 60.0f);
            mdl.preferredFrameLatency = (float)dlLatency;

            __block BOOL threadDone = NO;
            NSThread *rt = [[NSThread alloc] initWithBlock:^{
                @autoreleasepool {
                    [NSThread setThreadPriority:1.0];
                    NSRunLoop *rl = [NSRunLoop currentRunLoop];
                    [mdl addToRunLoop:rl forMode:NSRunLoopCommonModes];
                    double endDL = CACurrentMediaTime() + seconds;
                    while (CACurrentMediaTime() < endDL) @autoreleasepool {
                        [rl runMode:NSDefaultRunLoopMode beforeDate:[NSDate dateWithTimeIntervalSinceNow:0.005]];
                    }
                    atomic_store(&g_alive, 0);
                    [mdl invalidate];
                    threadDone = YES;
                }
            }];
            rt.qualityOfService = NSQualityOfServiceUserInteractive;
            wallStart = [NSDate date].timeIntervalSince1970;
            [rt start];
            while (!threadDone) @autoreleasepool {
                NSEvent *ev = [NSApp nextEventMatchingMask:NSEventMaskAny
                                                 untilDate:[NSDate dateWithTimeIntervalSinceNow:0.01]
                                                    inMode:NSDefaultRunLoopMode
                                                   dequeue:YES];
                if (ev) [NSApp sendEvent:ev];
                [NSApp updateWindows];
            }
            cbErrors = dlDel.cbErrors;
            droppedNoDrawable = dlDel.dropped;
        } else {
            const BOOL useSem = (mode == 6 || mode == 7 || mode == 9 || mode == 10 || mode == 11 || mode == 12 || mode == 13);
            inflightSem = useSem ? dispatch_semaphore_create(maxInflight) : nil;
            if (useSem) {
                dispatch_queue_attr_t attr = dispatch_queue_attr_make_with_qos_class(DISPATCH_QUEUE_SERIAL, QOS_CLASS_USER_INTERACTIVE, 0);
                g_renderQ = dispatch_queue_create("v9az.cadence.render", attr);
            } else {
                g_renderQ = dispatch_get_main_queue();
            }

            __block long long lastConsumedTick = -1;
            __block double pllOrigin = 0.0;
            __block double pllPeriod = period;
            __block double pllLastAnc = 0.0;
            __block long long lastPllSlot = -1;
            __block BOOL parityInit = NO;
            __block long long lastParityGridSlot = 0;

            g_renderSrc = dispatch_source_create(DISPATCH_SOURCE_TYPE_DATA_ADD, 0, 0, g_renderQ);
            dispatch_source_set_event_handler(g_renderSrc, ^{
                @autoreleasepool {
                    int i = atomic_load(&g_nTicks) - 1;
                    if (i < 0 || i <= lastConsumedTick || !atomic_load(&g_alive)) return;

                    if (mode == 0 || mode == 3) {
                        if (lastConsumedTick >= 0) {
                            long long delta = i - lastConsumedTick;
                            if (delta > 2) coalescedSlots += (int)((delta - 1) / 2);
                        }
                        lastConsumedTick = i;
                        if (i % 2 != 0) return;
                    } else {
                        if (lastConsumedTick < 0) {
                            if (i % 2 != 0) return;
                            lastConsumedTick = i;
                        } else if ((i - lastConsumedTick) < 2) {
                            return;
                        } else {
                            long long delta = i - lastConsumedTick;
                            if (delta >= 4) coalescedSlots += (int)((delta - 2) / 2);
                            lastConsumedTick = i;
                        }
                        if (inflightSem && dispatch_semaphore_wait(inflightSem, DISPATCH_TIME_NOW) != 0) {
                            skipped[i] = 1; skippedInflight++;
                            return;
                        }
                    }

                    FrameRow *m = &g_rows[i];
                    m->start = CACurrentMediaTime();
                    id<CAMetalDrawable> dr = [layer nextDrawable];
                    m->drawable = CACurrentMediaTime();
                    if (!dr) {
                        skipped[i] = 2; droppedNoDrawable++;
                        if (inflightSem) dispatch_semaphore_signal(inflightSem);
                        return;
                    }

                    m->submitted = 1;
                    id<MTLCommandBuffer> c = nil;
                    if (!direct) {
                    c = [q commandBuffer];
                    MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
                    rp.colorAttachments[0].texture = dr.texture;
                    rp.colorAttachments[0].loadAction = MTLLoadActionDontCare;
                    rp.colorAttachments[0].storeAction = MTLStoreActionStore;
                    id<MTLRenderCommandEncoder> re = [c renderCommandEncoderWithDescriptor:rp];
                    float x = (float)((0.5 + 0.4 * sin(m->tick * 2.0)) * layer.drawableSize.width);
                    [re setRenderPipelineState:ps];
                    [re setFragmentBytes:&x length:4 atIndex:0];
                    [re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
                    [re endEncoding];
                    } else {m->status=-1;}

                    [dr addPresentedHandler:^(id<MTLDrawable> p) {
                        @synchronized(layer) {
                            m->shown = p.presentedTime;
                            m->callback = CACurrentMediaTime();
                            if (m->shown > 0.0) {
                                storeDoubleAtomic(&g_anchorBits, m->shown);
                                atomic_store(&g_haveAnchor, 1);
                            }
                        }
                        atomic_fetch_add(&g_shown, 1);
                    }];

                    if (!direct) [c addCompletedHandler:^(id<MTLCommandBuffer> b) {
                        @synchronized(layer) {
                            m->completed = CACurrentMediaTime();
                            m->status = (int)b.status;
                            if (b.status != MTLCommandBufferStatusCompleted) cbErrors++;
                            m->gpu0 = b.GPUStartTime;
                            m->gpu1 = b.GPUEndTime;
                        }
                        atomic_fetch_add(&g_done, 1);
                        if (inflightSem) dispatch_semaphore_signal(inflightSem);
                    }];

                    if (mode == 3) {
                        double tPresent = 2.0 * period - 0.002;
                        m->finalPresentAt = tPresent;
                        [c presentDrawable:dr afterMinimumDuration:tPresent];
                    } else if (mode == 6 || mode == 9) {
                        double tPresent = minDurMult * period;
                        m->finalPresentAt = tPresent;
                        [c presentDrawable:dr afterMinimumDuration:tPresent];
                    } else if (mode == 10) {
                        double tPresent = m->start + 0.5 * period;
                        if (atomic_load(&g_haveAnchor)) {
                            double lastAnc = loadDoubleAtomic(&g_anchorBits);
                            m->anchorBefore = lastAnc;
                            double candidate = lastAnc + 1.50 * period;
                            if (candidate > tPresent) tPresent = candidate;
                        }
                        m->finalPresentAt = tPresent;
                        [c presentDrawable:dr atTime:tPresent];
                    } else if (mode == 12 || mode == 13) {
                        double tPresent = m->target + slackPeriods * period;
                        double ancSnap = 0.0;
                        int ancChanged = 0;
                        int pllSkipped = 0;
                        if (atomic_load(&g_haveAnchor)) {
                            double anc = loadDoubleAtomic(&g_anchorBits);
                            ancSnap = anc;
                            m->anchorBefore = pllLastAnc;
                            if (!parityInit) {
                                pllOrigin = anc;
                                pllLastAnc = anc;
                                if (mode == 13) {
                                    // Opt-in deterministic phase lock (>= 2.0 periods ahead of m->start) avoiding the ~12ms scanout razor edge.
                                    double floorTarget = m->start + 2.0 * pllPeriod;
                                    long long pairIdx = (long long)ceil((floorTarget - (pllOrigin - 0.5 * pllPeriod)) / (2.0 * pllPeriod));
                                    lastParityGridSlot = pairIdx * 2;
                                } else {
                                    lastParityGridSlot = (long long)llround((m->start + slackPeriods * pllPeriod - pllOrigin) / pllPeriod);
                                }
                                parityInit = YES;
                                ancChanged = 1;
                            } else {
                                if (anc > pllLastAnc) {
                                    ancChanged = 1;
                                    double cycles = round((anc - pllOrigin) / pllPeriod);
                                    if (cycles >= 1.0) {
                                        double errSec = anc - (pllOrigin + cycles * pllPeriod);
                                        if (fabs(errSec) < 0.003) {
                                            pllOrigin += 0.03 * errSec;
                                            if (cycles >= 120.0 && ((long long)llround(cycles) % 2) == 0) {
                                                double estPeriod = (anc - pllLastAnc) / round((anc - pllLastAnc) / pllPeriod);
                                                if (fabs(estPeriod - period) < 0.00005) {
                                                    pllPeriod = 0.9 * pllPeriod + 0.1 * estPeriod;
                                                }
                                                pllLastAnc = anc;
                                            }
                                        }
                                    }
                                }
                                lastParityGridSlot += 2;
                            }
                            double minTarget = m->start + ((mode == 13) ? 2.0 : 0.75) * pllPeriod;
                            while ((pllOrigin + (double)lastParityGridSlot * pllPeriod - 0.5 * pllPeriod) < minTarget) {
                                lastParityGridSlot += 2;
                                pllSkipped += 2;
                            }
                            tPresent = pllOrigin + (double)lastParityGridSlot * pllPeriod - 0.5 * pllPeriod;
                        }
                        m->finalPresentAt = tPresent;
                        m->anchorAfter = ancSnap;
                        m->anchorChanged = ancChanged;
                        m->pllOrigin = pllOrigin;
                        m->pllSlot = lastParityGridSlot;
                        m->skippedSlots = pllSkipped;
                        if (direct) {
                            m->commit=CACurrentMediaTime();
                            [dr presentAtTime:tPresent];
                            if (inflightSem) dispatch_semaphore_signal(inflightSem);
                            return;
                        }
                        [c presentDrawable:dr atTime:tPresent];
                    } else if (mode == 7 || mode == 11) {
                        double tPresent = m->target + ((mode == 11) ? 2.0 * period : period);
                        if (atomic_load(&g_haveAnchor)) {
                            double anc = loadDoubleAtomic(&g_anchorBits);
                            m->anchorBefore = pllLastAnc;
                            m->anchorAfter = anc;
                            if (pllOrigin == 0.0) {
                                pllOrigin = anc; pllLastAnc = anc;
                                m->anchorChanged = 1;
                            } else if (anc > pllLastAnc) {
                                m->anchorChanged = 1;
                                double cycles = round((anc - pllOrigin) / pllPeriod);
                                if (cycles >= 1.0) {
                                    double errSec = anc - (pllOrigin + cycles * pllPeriod);
                                    if (fabs(errSec) < 0.004) {
                                        pllOrigin += 0.05 * errSec;
                                        if (cycles >= 120.0) {
                                            double estPeriod = (anc - pllLastAnc) / round((anc - pllLastAnc) / pllPeriod);
                                            if (fabs(estPeriod - period) < 0.00005) {
                                                pllPeriod = 0.9 * pllPeriod + 0.1 * estPeriod;
                                            }
                                            pllLastAnc = anc;
                                        }
                                    }
                                }
                            }
                            double minTarget = m->start + ((mode == 11) ? 2.0 : 1.25) * pllPeriod;
                            long long k = (long long)ceil((minTarget - pllOrigin) / (2.0 * pllPeriod));
                            if (k <= lastPllSlot) k = lastPllSlot + 1;
                            if (lastPllSlot >= 0 && (k - lastPllSlot) > 1) m->skippedSlots = (int)((k - lastPllSlot - 1) * 2);
                            lastPllSlot = k;
                            m->pllOrigin = pllOrigin;
                            m->pllSlot = k;
                            tPresent = pllOrigin + (double)k * (2.0 * pllPeriod) - 0.5 * pllPeriod;
                        }
                        m->finalPresentAt = tPresent;
                        [c presentDrawable:dr atTime:tPresent];
                    } else {
                        m->finalPresentAt = 0.0;
                        [c presentDrawable:dr];
                    }

                    m->commit = CACurrentMediaTime();
                    [c commit];
                }
            });
            dispatch_resume(g_renderSrc);
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
            CVDisplayLinkSetOutputCallback(link, displayLinkTick, NULL);
            [panel orderFrontRegardless];
            if (settleSec > 0.0) {
                double settleEnd = CACurrentMediaTime() + settleSec;
                while (CACurrentMediaTime() < settleEnd) @autoreleasepool {
                    NSEvent *ev = [NSApp nextEventMatchingMask:NSEventMaskAny
                                                     untilDate:[NSDate dateWithTimeIntervalSinceNow:0.005]
                                                        inMode:NSDefaultRunLoopMode
                                                       dequeue:YES];
                    if (ev) [NSApp sendEvent:ev];
                    [NSApp updateWindows];
                }
            }
            wallStart = [NSDate date].timeIntervalSince1970;
            double endDeadline = CACurrentMediaTime() + seconds;
            CVDisplayLinkStart(link);
            while (CACurrentMediaTime() < endDeadline) @autoreleasepool {
                NSEvent *ev = [NSApp nextEventMatchingMask:NSEventMaskAny
                                                 untilDate:[NSDate dateWithTimeIntervalSinceNow:0.005]
                                                    inMode:NSDefaultRunLoopMode
                                                   dequeue:YES];
                if (ev) [NSApp sendEvent:ev];
                [NSApp updateWindows];
            }
            atomic_store(&g_alive, 0);
            CVDisplayLinkStop(link);
            dispatch_source_cancel(g_renderSrc);
#pragma clang diagnostic pop
        }

        double drainEnd = CACurrentMediaTime() + 0.5;
        while (CACurrentMediaTime() < drainEnd) @autoreleasepool {
            [NSRunLoop.currentRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.01]];
        }
        if (inflightSem) {
            for (int k = 0; k < maxInflight; k++) dispatch_semaphore_wait(inflightSem, DISPATCH_TIME_FOREVER);
            for (int k = 0; k < maxInflight; k++) dispatch_semaphore_signal(inflightSem);
        }
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
        if (link) CVDisplayLinkRelease(link);
#pragma clang diagnostic pop
        [panel orderOut:nil];

        int totalTicks = atomic_load(&g_nTicks);
        if (csvPath && mode == 12) {
            char tickfile[4096];
            if (snprintf(tickfile,sizeof(tickfile),"%s.ticks",csvPath) >= (int)sizeof(tickfile)) return 81;
            FILE *details = fopen(tickfile,"wx");
            if (!details) return 82;
            fprintf(details,"seq,tick,target,start,drawable,commit,gpu0,gpu1,completed,requested,shown,callback,submitted,skip,status\n");
            for (int n=0;n<totalTicks;++n) {
                const FrameRow *m=&g_rows[n];
                fprintf(details,"%d,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%d,%d,%d\n",
                  n,m->tick,m->target,m->start,m->drawable,m->commit,m->gpu0,m->gpu1,
                  m->completed,m->finalPresentAt,m->shown,m->callback,m->submitted,skipped[n],m->status);
            }
            if (fclose(details)) return 83;
        }
        FILE *csv = csvPath ? fopen(csvPath, "w") : NULL;
        if (csv) {
            fprintf(csv, "frame,tick_seq,host_t,target_t,drawable_wait_ms,commit_t,gpu_start_t,gpu_end_t,pre_gpu_ms,gpu_ms,presented_t,host_to_present_ms,submit_to_present_ms,present_dt_ms,hit_2x,dropped_flag,final_present_at_t,anchor_before,anchor_after,anchor_changed,pll_origin,pll_slot,skipped_slots,commit_wall_s,gpu_start_wall_s,gpu_end_wall_s,shown_wall_s\n");
        }

        double *dts = (double *)calloc(16384, sizeof(double));
        double *rawDts = (double *)calloc(16384, sizeof(double));
        double *submitLags = (double *)calloc(16384, sizeof(double));
        double *hostLags = (double *)calloc(16384, sizeof(double));
        double *drWaits = (double *)calloc(16384, sizeof(double));
        double *preGpus = (double *)calloc(16384, sizeof(double));
        double *gpus = (double *)calloc(16384, sizeof(double));
        int nDt = 0, nRawDt = 0, nNonPosDt = 0, nLag = 0, nHostLag = 0, nSub = 0, nShown = 0, nHit2x = 0;
        int nDrop = droppedNoDrawable + skippedInflight;
        double prevShown = 0.0;
        int frameIdx = 0;
        int expected60 = (int)llround(seconds / (2.0 * period));
        if (expected60 <= 0) expected60 = 1;

        for (int i = 0; i < totalTicks; i++) {
            const FrameRow *m = &g_rows[i];
            if (!m->submitted) continue;
            nSub++;
            double drWaitMs = (m->drawable - m->start) * 1000.0;
            double preGpuMs = (m->gpu0 > 0.0 && m->commit > 0.0) ? (m->gpu0 - m->commit) * 1000.0 : -1.0;
            double gpuMs = (m->gpu1 > m->gpu0 && m->gpu0 > 0.0) ? (m->gpu1 - m->gpu0) * 1000.0 : -1.0;
            double submitLagMs = (m->shown > 0.0 && m->commit > 0.0) ? (m->shown - m->commit) * 1000.0 : -1.0;
            double hostLagMs = (m->shown > 0.0 && m->tick > 0.0) ? (m->shown - m->tick) * 1000.0 : -1.0;
            double dtMs = (m->shown > 0.0 && prevShown > 0.0) ? (m->shown - prevShown) * 1000.0 : -1.0;
            int hit2x = 0;
            int dropped = (m->shown <= 0.0 || (!direct && m->status != 4)) ? 1 : 0;
            if (m->shown > 0.0) {
                nShown++;
                if (prevShown > 0.0) {
                    rawDts[nRawDt++] = dtMs;
                    if (dtMs <= 0.0) {
                        nNonPosDt++;
                    } else {
                        dts[nDt++] = dtMs;
                        double target2xMs = 2.0 * period * 1000.0;
                        if (fabs(dtMs - target2xMs) <= 2.2) {
                            hit2x = 1;
                            nHit2x++;
                        }
                    }
                }
                if (submitLagMs >= 0.0) {
                    drWaits[nLag] = drWaitMs;
                    preGpus[nLag] = preGpuMs >= 0.0 ? preGpuMs : 0.0;
                    gpus[nLag] = gpuMs >= 0.0 ? gpuMs : 0.0;
                    submitLags[nLag++] = submitLagMs;
                }
                if (hostLagMs >= 0.0) {
                    hostLags[nHostLag++] = hostLagMs;
                }
                prevShown = m->shown;
            } else {
                nDrop++;
            }
            if (csv) {
                double cw = (m->commit > 0.0) ? (m->commit + mediaToWall) : 0.0;
                double gw0 = (m->gpu0 > 0.0) ? (m->gpu0 + mediaToWall) : 0.0;
                double gw1 = (m->gpu1 > 0.0) ? (m->gpu1 + mediaToWall) : 0.0;
                double sw = (m->shown > 0.0) ? (m->shown + mediaToWall) : 0.0;
                fprintf(csv, "%d,%d,%.6f,%.6f,%.3f,%.6f,%.6f,%.6f,%.3f,%.4f,%.6f,%.3f,%.3f,%.3f,%d,%d,%.6f,%.6f,%.6f,%d,%.6f,%lld,%d,%.6f,%.6f,%.6f,%.6f\n",
                        frameIdx, m->seq, m->tick, m->target, drWaitMs, m->commit, m->gpu0, m->gpu1,
                        preGpuMs, gpuMs, m->shown, hostLagMs, submitLagMs, dtMs, hit2x, dropped,
                        m->finalPresentAt, m->anchorBefore, m->anchorAfter, m->anchorChanged,
                        m->pllOrigin, m->pllSlot, m->skippedSlots, cw, gw0, gw1, sw);
            }
            frameIdx++;
        }
        if (csv) fclose(csv);

        int alt31Pairs = 0;
        double oneP = period * 1000.0;
        for (int k = 0; k + 1 < nRawDt; k++) {
            double aDt = rawDts[k], bDt = rawDts[k + 1];
            bool a3 = fabs(aDt - 3.0 * oneP) <= 2.5, b1 = fabs(bDt - 1.0 * oneP) <= 2.5;
            bool a1 = fabs(aDt - 1.0 * oneP) <= 2.5, b3 = fabs(bDt - 3.0 * oneP) <= 2.5;
            if ((a3 && b1) || (a1 && b3)) alt31Pairs++;
        }

        qsort(dts, nDt, sizeof(double), cmpDouble);
        qsort(submitLags, nLag, sizeof(double), cmpDouble);
        qsort(hostLags, nHostLag, sizeof(double), cmpDouble);
        qsort(drWaits, nLag, sizeof(double), cmpDouble);
        qsort(preGpus, nLag, sizeof(double), cmpDouble);
        qsort(gpus, nLag, sizeof(double), cmpDouble);

        double hitValidPct = (nDt > 0) ? (100.0 * nHit2x / nDt) : 0.0;
        double hitExpectedPct = (expected60 > 1) ? (100.0 * nHit2x / (double)(expected60 - 1)) : 0.0;
        printf("ROUTE_DIAGNOSTIC mode=%d buffers=%d max_inflight=%d dl_latency=%.2f slack_periods=%.2f sec=%.2f wall=%.6f media_to_wall=%.6f max_fps=%ld period_ms=%.4f "
               "ticks_120hz=%d expected_60hz=%d submitted=%d coalesced_60hz_slots=%d shown=%d "
               "valid_intervals=%d non_pos_intervals=%d hit_2x=%d hit_valid_pct=%.2f hit_expected_pct=%.2f "
               "alt_3_1_pairs=%d unsubmitted_or_dropped=%d cb_errs=%d "
               "dt_p50_ms=%.3f dt_p95_ms=%.3f dt_p99_ms=%.3f dt_max_ms=%.3f "
               "host_lag_p50_ms=%.3f host_lag_p95_ms=%.3f host_lag_p99_ms=%.3f "
               "submit_lag_p50_ms=%.3f submit_lag_p95_ms=%.3f submit_lag_p99_ms=%.3f "
               "drwait_p50_ms=%.3f drwait_p95_ms=%.3f pregpu_p50_ms=%.3f pregpu_p95_ms=%.3f pregpu_p99_ms=%.3f pregpu_max_ms=%.3f gpu_p95_ms=%.4f\n",
               mode, buffers, maxInflight, dlLatency, slackPeriods, seconds, wallStart, mediaToWall, (long)s.maximumFramesPerSecond, period * 1000.0,
               totalTicks, expected60, nSub, coalescedSlots, nShown,
               nDt, nNonPosDt, nHit2x, hitValidPct, hitExpectedPct,
               alt31Pairs, nDrop, cbErrors,
               pct(dts, nDt, 0.50), pct(dts, nDt, 0.95), pct(dts, nDt, 0.99), (nDt > 0 ? dts[nDt - 1] : 0.0),
               pct(hostLags, nHostLag, 0.50), pct(hostLags, nHostLag, 0.95), pct(hostLags, nHostLag, 0.99),
               pct(submitLags, nLag, 0.50), pct(submitLags, nLag, 0.95), pct(submitLags, nLag, 0.99),
               pct(drWaits, nLag, 0.50), pct(drWaits, nLag, 0.95),
               pct(preGpus, nLag, 0.50), pct(preGpus, nLag, 0.95), pct(preGpus, nLag, 0.99), (nLag > 0 ? preGpus[nLag - 1] : 0.0),
               pct(gpus, nLag, 0.95));

        free(dts); free(rawDts); free(submitLags); free(hostLags); free(drWaits); free(preGpus); free(gpus);
        return (cbErrors == 0 && nShown > 0) ? 0 : 1;
    }
}
