from pathlib import Path
s=next(Path('..').glob('118-*/late.mm')).read_text()
a=s.index('fragment float4 work');b=s.index(')";',a)
s=s[:a]+'''inline float4 pixel(uint2 pos,uint2 u) {
 uint x=pos.x+(pos.y<<10)+u.y*1048576u;
 for(uint j=0;j<u.x;++j) x=(x^(x>>13))*1664525u+1013904223u;
 return float4(uint4(x,x>>8,x>>16,x>>24)&255u)/255.f;
}
fragment float4 work(float4 p [[position]],constant uint2 &u [[buffer(0)]]) {
 return pixel(uint2(p.xy),u);
}
kernel void other(texture2d<float,access::write> dst [[texture(0)]],constant uint2 &u [[buffer(0)]],uint2 pos [[thread_position_in_grid]]) {
 dst.write(pixel(pos,u),pos);
}
'''+s[b:]
s=s.replace('int main(){','static unsigned pixels[1024*1024],reference[2][1024*1024];\nint main(){')
s=s.replace(' auto desc=', ''' auto cp=[dev newComputePipelineStateWithFunction:[lib newFunctionWithName:@"other"] error:&err];
 if(!cp){NSLog(@"%@",err);return 6;}
 auto desc=''').replace('MTLTextureUsageRenderTarget;td.storageMode=MTLStorageModePrivate','MTLTextureUsageRenderTarget|MTLTextureUsageShaderWrite;td.storageMode=MTLStorageModeShared')
s=s.replace('split==2?[q2 commandBuffer]:split?[q commandBuffer]:first','split?[q2 commandBuffer]:first')
s=s.replace('   unsigned u[2]={j==2?1u:64u,unsigned(i)*3+unsigned(j)};','')
s=s.replace('   auto p=[MTLRenderPassDescriptor','''   unsigned u[2]={j==2?1u:48u,unsigned(i/3)*3+unsigned(j)};
   if(split==2 && j==1){
    auto ce=[cb computeCommandEncoder];[ce setComputePipelineState:cp];[ce setTexture:tex[j] atIndex:0];[ce setBytes:u length:sizeof(u) atIndex:0];
    [ce dispatchThreads:MTLSizeMake(1024,1024,1) threadsPerThreadgroup:MTLSizeMake(16,8,1)];[ce endEncoding];continue;
   }
   auto p=[MTLRenderPassDescriptor''')
s=s.replace('  if(f-t>40000000)return 5;', '''  if(f-t>40000000)return 5;
  for(unsigned j=0;j<2;j++){
   [tex[j] getBytes:pixels bytesPerRow:4096 fromRegion:MTLRegionMake2D(0,0,1024,1024) mipmapLevel:0];
   for(unsigned pos=(i*43+j)%239;pos<1024u*1024u;pos+=239){
    unsigned x=pos+((i/3)*3u+j)*1048576u;
    for(unsigned k=0;k<48;k++)x=(x^(x>>13))*1664525u+1013904223u;
    if(pixels[pos]!=x){fprintf(stderr,"wrong %d %u %u %x %x\\n",i,j,pos,x,pixels[pos]);return 7;}
   }
   if(i%3==0)memcpy(reference[j],pixels,sizeof pixels);
   else if(memcmp(reference[j],pixels,sizeof pixels))return 8;
  }''')
Path('late.mm').write_text(s)
