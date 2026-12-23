# Diagnostic fork only: draw+command-buffer presentation versus direct drawable presentation.
from lib import *
import difflib
v=h/'route.m';src=(h/'trace.m').read_text();s=src
def change(a,b):
 global s
 check(s.count(a)==1,a)
 s=s.replace(a,b)
change('int maxInflight = 1;', '''int maxInflight = 1;
        const BOOL direct = argc>1 && strcmp(argv[argc-1],"--direct")==0;''')
change('if (!ps || !q) return 3;', '''if (!ps || !q || mode!=12 || buffers!=3 || maxInflight!=1) return 3;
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
        fprintf(stderr,"diagnostic route=%s precleared=3\\n",direct?"direct":"render");''')
change('                    id<MTLCommandBuffer> c = [q commandBuffer];','''                    id<MTLCommandBuffer> c = nil;
                    if (!direct) {
                    c = [q commandBuffer];''')
change('                    [re endEncoding];','''                    [re endEncoding];
                    } else {m->status=-1;}''')
change('                    [c addCompletedHandler:', '                    if (!direct) [c addCompletedHandler:')
change('''                        m->pllSlot = lastParityGridSlot;
                        m->skippedSlots = pllSkipped;
                        [c presentDrawable:dr atTime:tPresent];''','''                        m->pllSlot = lastParityGridSlot;
                        m->skippedSlots = pllSkipped;
                        if (direct) {
                            m->commit=CACurrentMediaTime();
                            [dr presentAtTime:tPresent];
                            if (inflightSem) dispatch_semaphore_signal(inflightSem);
                            return;
                        }
                        [c presentDrawable:dr atTime:tPresent];''')
change('int dropped = (m->shown <= 0.0 || m->status != 4) ? 1 : 0;', 'int dropped = (m->shown <= 0.0 || (!direct && m->status != 4)) ? 1 : 0;')
change('printf("CADENCE_V7 mode=', 'printf("ROUTE_DIAGNOSTIC mode=')
v.write_text(s)
(h/'route.diff').write_text(''.join(difflib.unified_diff(src.splitlines(True),s.splitlines(True),fromfile='trace.m',tofile=v.name)))
sp.run(['/usr/bin/clang','-O2','-fobjc-arc','-fblocks',v,'-o',h/'route',*[a for n in ['AppKit','CoreVideo','Metal','QuartzCore','CoreGraphics','Foundation'] for a in ('-framework',n)]],check=True)
print(sha(h/'route'),sha(v))
