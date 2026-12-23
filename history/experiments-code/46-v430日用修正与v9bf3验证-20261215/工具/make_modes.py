from pathlib import Path
p=Path('工具/resolve.m')
s=p.read_text().replace('int main(void)', 'int main(int argc, char **argv)').replace('    int total=0;', '''    NSError *error=nil;
    NSString *src=@"#include <metal_stdlib>\\nusing namespace metal; vertex float4 v(uint i [[vertex_id]]){return float4(i==1?3.0:-1.0,i==2?3.0:-1.0,0,1);} fragment float4 f(constant float4 &c [[buffer(0)]]){return c;}";
    id<MTLLibrary> lib=[d newLibraryWithSource:src options:nil error:&error];
    MTLRenderPipelineDescriptor *pd=[MTLRenderPipelineDescriptor new];
    pd.vertexFunction=[lib newFunctionWithName:@"v"];
    pd.fragmentFunction=[lib newFunctionWithName:@"f"];
    pd.rasterSampleCount=4;
    pd.colorAttachments[0].pixelFormat=MTLPixelFormatRGBA8Unorm;
    id<MTLRenderPipelineState> ps=[d newRenderPipelineStateWithDescriptor:pd error:&error];
    if(!ps){NSLog(@"%@", error);return 3;}
    for(int mode=0;mode<=6;mode++){
    int total=0;''').replace('    if(total)return 13;', '''    printf("mode=%d wrong=%d\\n",mode,total);
    }
    return 0;''').replace('    puts("PASS 4 single + 8 MSAA4 resolves, checked=12288");','')
s=s.replace('        id<MTLRenderCommandEncoder> enc=', '''        float color[]={i%2,1-i%2,0,1};
        if(resolve && mode==1)r.colorAttachments[0].storeAction=MTLStoreActionStoreAndMultisampleResolve;
        if(resolve && (mode==2||mode==3)){
            MTLRenderPassDescriptor *pre=[r copy];
            pre.colorAttachments[0].storeAction=MTLStoreActionStore;
            pre.colorAttachments[0].resolveTexture=nil;
            if(mode==3)pre.colorAttachments[0].loadAction=MTLLoadActionDontCare;
            id<MTLRenderCommandEncoder> e=[cb renderCommandEncoderWithDescriptor:pre];
            if(mode==3){
                [e setRenderPipelineState:ps];
                [e setFragmentBytes:color length:16 atIndex:0];
                [e drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
            }
            [e endEncoding];
            r.colorAttachments[0].loadAction=MTLLoadActionLoad;
        }
        if(resolve && mode==5)r.colorAttachments[0].loadAction=MTLLoadActionDontCare;
        id<MTLRenderCommandEncoder> enc=''').replace('assert(enc);[enc endEncoding];','''assert(enc);
        if(resolve && (mode==4||mode==5)){
            [enc setRenderPipelineState:ps];
            [enc setFragmentBytes:color length:16 atIndex:0];
            [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
        }
        [enc endEncoding];
        if(mode==6){
            [cb commit];[cb waitUntilCompleted];assert(!cb.error);
            cb=[q commandBuffer];
        }''')
Path('工具/modes.m').write_text(s)
s=Path('工具/resolve.py').read_text().split("    return p.returncode==0")[0].replace("    print(v,p.returncode,p.stdout,p.stderr[:750],flush=True)","    print(v,p.returncode,p.stdout,p.stderr[:750],flush=True)")
Path('工具/modes.py').write_text(s+"""run('v4.30','modes',[])
""")
