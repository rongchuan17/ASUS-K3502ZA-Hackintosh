from pathlib import Path
p=Path(__file__).parent
s=(p/'resolve.m').read_text().replace('    MTLTextureDescriptor *td=',r'''
    NSString *src=@"#include <metal_stdlib>\nusing namespace metal; kernel void read1(texture2d<float,access::read> t [[texture(0)]], device uchar4 *o [[buffer(0)]],uint2 i [[thread_position_in_grid]]){o[i.y*64+i.x]=uchar4(round(255*t.read(i)));} kernel void read4(texture2d_ms<float,access::read> t [[texture(0)]], device uchar4 *o [[buffer(0)]],uint2 i [[thread_position_in_grid]]){o[i.y*64+i.x]=uchar4(round(63.75f*(t.read(i,0)+t.read(i,1)+t.read(i,2)+t.read(i,3))));}";
    NSError *err=nil;
    id<MTLLibrary> lib=[d newLibraryWithSource:src options:nil error:&err];
    if(!lib){NSLog(@"%@",err);return 2;}
    id<MTLComputePipelineState> ps1=[d newComputePipelineStateWithFunction:[lib newFunctionWithName:@"read1"] error:&err];
    id<MTLComputePipelineState> ps4=[d newComputePipelineStateWithFunction:[lib newFunctionWithName:@"read4"] error:&err];
    assert(ps1&&ps4);
    for(int mode=0;mode<=10;mode++) {
    MTLTextureDescriptor *td=''').replace('    id<MTLTexture> one=', '''
    if(mode&1)td.allowGPUOptimizedContents=NO;
    if(mode>=4)td.usage |= MTLTextureUsageShaderRead;
    if(mode==5)td.usage |= MTLTextureUsageShaderWrite;
    if(mode==6)td.storageMode=MTLStorageModeShared;
    if(mode==7)td.usage |= MTLTextureUsagePixelFormatView;
    id<MTLTexture> one=''').replace('    td.sampleCount=4;', '''
    td.sampleCount=4;
    td.storageMode=MTLStorageModePrivate;
    td.usage=MTLTextureUsageRenderTarget | (mode>=4?MTLTextureUsageShaderRead:0);
    td.allowGPUOptimizedContents=(mode&2)==0;''').replace('        id<MTLRenderCommandEncoder> enc=', '''
        BOOL avg=resolve && mode>=9;
        if(avg){ r.colorAttachments[0].storeAction=MTLStoreActionStore;r.colorAttachments[0].resolveTexture=nil; }
        id<MTLRenderCommandEncoder> enc=''').replace('        id<MTLBlitCommandEncoder> be=', '''
        if(mode>=8) {
            id<MTLComputeCommandEncoder> co=[cb computeCommandEncoder];
            [co setComputePipelineState:avg?ps4:ps1];
            [co setBuffer:buf offset:0 atIndex:0];
            [co setTexture:avg?multi:one atIndex:0];
            [co dispatchThreadgroups:MTLSizeMake(4,4,1) threadsPerThreadgroup:MTLSizeMake(8,8,1)];
            [co endEncoding];
        }else{
        id<MTLBlitCommandEncoder> be=''').replace('[be endEncoding];','[be endEncoding];}').split('    if(total)')[0]+'''    printf("mode=%d wrong=%d\\n",mode,total);
    }
    return 0;
}}
'''
(p/'layout.m').write_text(s)
(p/'layout.py').write_text((p/'modes.py').read_text().replace("'modes'","'layout'"))
