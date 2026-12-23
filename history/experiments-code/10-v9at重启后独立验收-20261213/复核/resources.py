from pathlib import Path
import sys,subprocess
z=Path(sys.argv[1])
p=Path(__file__).resolve().parent
src=(p/'extra.py').read_text()
exec(src[src.index('def compile_file'):src.index('stats=r')])
base=(z/'edges.mm').read_text()
code=base[:base.index('        uint64_t multiErr')]+r'''
    void *h=dlopen("/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib", RTLD_NOLOAD|RTLD_LAZY);
    if (!h) return 10;
    auto getStats=(void(*)(uint64_t*,uint64_t*,uint64_t*))dlsym(h,"v9mtlinitfix_get_stats");
    auto get49=(void(*)(uint64_t*,uint64_t*,uint64_t*,uint64_t*,uint64_t*))dlsym(h,"v9mtlinitfix_get_v49_stats");
    auto get410=(void(*)(uint64_t*))dlsym(h,"v9mtlinitfix_get_v410_stats");
    if(!getStats||!get49||!get410||!psoSingle||!q1||!q2||!ev||!rbB)return 11;
    IOSurfaceRef surf[6]; id<MTLTexture> t[6];
    for(int i=0;i<6;i++){
        surf[i]=makeSurf(256,256);t[i]=[dev newTextureWithDescriptor:tdM iosurface:surf[i] plane:0];
        if(!t[i])return 12;
    }
    int errs=0,seq=0;
    for(int count=4;count<=6;count++){
      for(int trial=0;trial<2;trial++){
        int skip=trial==0?count-1:0;
        uint64_t before=0,after=0,bd=0,ad=0,bs=0,as=0,w=0,denied=0,p1=0,p2=0,p3=0,p4=0;
        get410(&before);getStats(&bd,&w,&denied);get49(&bs,&p1,&p2,&p3,&p4);
        for(int k=0;k<16;k++)@autoreleasepool{
          ++seq;id<MTLCommandBuffer> send=[q1 commandBuffer];
          for(int i=0;i<count;i++){
            uint32_t seed=seq+17*i;
            MTLRenderPassDescriptor *rp=[MTLRenderPassDescriptor renderPassDescriptor];
            rp.colorAttachments[0].texture=t[i];rp.colorAttachments[0].loadAction=MTLLoadActionDontCare;rp.colorAttachments[0].storeAction=MTLStoreActionStore;
            id<MTLRenderCommandEncoder> re=[send renderCommandEncoderWithDescriptor:rp];
            [re setRenderPipelineState:psoSingle];[re setFragmentBytes:&seed length:sizeof(seed) atIndex:0];
            [re drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];[re endEncoding];
          }
          id<MTLBlitCommandEncoder> flush=[send blitCommandEncoder];
          for(int i=0;i<count;i++)if(i!=skip)[flush synchronizeResource:t[i]];
          [flush endEncoding];[send encodeSignalEvent:ev value:seq];[send commit];
          id<MTLCommandBuffer> recv=[q2 commandBuffer];[recv encodeWaitForEvent:ev value:seq];
          id<MTLBlitCommandEncoder> read=[recv blitCommandEncoder];
          [read copyFromTexture:t[skip] sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0) sourceSize:MTLSizeMake(256,256,1) toBuffer:rbB destinationOffset:0 destinationBytesPerRow:1024 destinationBytesPerImage:262144];
          [read endEncoding];[recv commit];[recv waitUntilCompleted];[send waitUntilCompleted];
          if(send.status!=MTLCommandBufferStatusCompleted||recv.status!=MTLCommandBufferStatusCompleted)errs++;
          const uint8_t *px=(const uint8_t*)rbB.contents;
          for(unsigned j=0;j<65536;j++,px+=4)if(px[0]!=191||px[1]!=64||px[2]!=seq+17*skip||px[3]!=255){errs++;break;}
        }
        get410(&after);getStats(&ad,&w,&denied);get49(&as,&p1,&p2,&p3,&p4);
        printf("textures=%d unsynced_ordinal=%d frames=16 drains=%llu skips=%llu retained=%llu throttled_total=%llu cumulative_errors=%d\n",count,skip+1,ad-bd,as-bs,after-before,denied,errs);
      }
    }
    for(auto i:surf)CFRelease(i);CFRelease(sA);CFRelease(sB);
    return errs?1:0;
  }
}
'''
changed('resources',code)
