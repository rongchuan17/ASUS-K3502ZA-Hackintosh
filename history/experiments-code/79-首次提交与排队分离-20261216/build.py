from pathlib import Path
s=Path('kernel.mm').read_text()
s=s.replace('static void stage(','''#include "snapshot.h"
static std::atomic<U> scheduled[8][2];
static void stage(''').replace('  usleep(250000);','  usleep(30000);snapshot(which);usleep(210000);')
s=s.replace('kernel void sampleRed','''kernel void prepare(device uint *out [[buffer(0)]],constant uint &seed [[buffer(1)]]){out[0]=seed;}
kernel void sampleRed''').replace(' if(!rp||!cp)', ''' auto prep=[dev newComputePipelineStateWithFunction:[lib newFunctionWithName:@"prepare"] error:&err];
 bool reverse=getenv("KFIRST")!=NULL;
 fprintf(stderr,"KFIRST %d\\n",reverse);
 if(!rp||!cp||!prep)''')
i=s.index('  trace[j][0]=')
s=s[:i]+'''  @autoreleasepool{
   id<MTLCommandBuffer> render=[q commandBuffer];
   auto pass=[MTLRenderPassDescriptor renderPassDescriptor];
   pass.colorAttachments[0].texture=image;
   pass.colorAttachments[0].loadAction=MTLLoadActionClear;pass.colorAttachments[0].storeAction=MTLStoreActionStore;
   [[render renderCommandEncoderWithDescriptor:pass] endEncoding];
   id<MTLCommandBuffer> compute=[q commandBuffer];
   auto ce=[compute computeCommandEncoder];
   unsigned seed=17+j*13;
   [ce setComputePipelineState:prep];[ce setBuffer:h offset:0 atIndex:0];[ce setBytes:&seed length:4 atIndex:1];
   [ce dispatchThreads:MTLSizeMake(1,1,1) threadsPerThreadgroup:MTLSizeMake(1,1,1)];[ce endEncoding];
   stage(0,n);
   for(int m=0;m<2;m++){
    bool isCompute=(m==0)==reverse;
    auto cb=isCompute?compute:render;
    [cb addScheduledHandler:^(id<MTLCommandBuffer> b){scheduled[j][m]=ticks();}];
    U t0=ticks();[cb commit];U t1=ticks();[cb waitUntilCompleted];U t2=ticks();
    if(cb.status!=MTLCommandBufferStatusCompleted||cb.error||(isCompute&&history[0]!=seed))abort();
    fprintf(stderr,"CMD %d %d %d %llu %llu %llu %llu %llu %llu %llu %llu\\n",j,m,isCompute,t0,t1,(U)(cb.kernelStartTime*1e9),(U)(cb.kernelEndTime*1e9),(U)(cb.GPUStartTime*1e9),(U)(cb.GPUEndTime*1e9),scheduled[j][m].load(),t2);
    stage(m+1,n);
   }
  }
'''+s[i:]
s=s.replace('history[0]=17+j*13;', 'history[0]=0xdeadbeef;')
i=s.index('    if(k==0){\n#ifdef COMPUTE_FIRST')
j=s.index('    }else{',i)
s=s[:i]+'    {\n'+s[j+len('    }else{'):]
s=s.replace('    if(k==0){[a waitUntilCompleted];stage(2,n);}', '').replace('    if(k!=0){','    {').replace('    if(k==0)stage(3,n);','').replace('handoffs!=checked','handoffs!=checked+2*n')
Path('order.mm').write_text(s)
r=Path('kernel_run.py').read_text().replace("exe='./kernel'","exe='./order'").replace(" env['V9MTL_V430_FORCE'",''' env.pop("KFIRST",None)
 if int(name[:-6])%4 in (1,2):env["KFIRST"]="1"
 env['V9MTL_V430_FORCE' ''')
Path('run.py').write_text(r)
