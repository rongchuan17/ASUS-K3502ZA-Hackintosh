from pathlib import Path
root=next(Path('..').glob('174-*'))
w=(root/'worker.m').read_text()
s=(root/'panel.mm').read_text()
p=w[:w.index('int main')]+'''static id<MTLBuffer> src,dst;
enum{stride=4224,amount=16,span=amount*stride,frames=96};
static int prepare(id<MTLDevice>d){
'''+w[w.index(' const char *expected'):w.index(' const NSUInteger len')].replace('=dlsym','=(decltype(stats))dlsym')+'''
 src=[d newBufferWithLength:span options:MTLResourceStorageModeShared];
 dst=[d newBufferWithLength:span*frames options:MTLResourceStorageModeShared];
 assert(src&&dst);
 for(int i=0;i<span;i++)((unsigned char*)src.contents)[i]=(i*17)^(i>>10);
 memset(dst.contents,165,span*frames);return 0;
}
static void workload(id<MTLCommandBuffer>b,int k){
 if(k<0||k>=frames)return;
 id<MTLBlitCommandEncoder>e=[b blitCommandEncoder];assert(e);
 for(int j=0;j<amount;j++){
  int off=j*stride+((k+j)%16)*4,to=span*k+off+64;
  [e copyFromBuffer:src sourceOffset:off toBuffer:dst destinationOffset:to size:4096];
  [e fillBuffer:dst range:NSMakeRange(to+2048,2048) value:1+(k*37+j*11)%255];
 }
 [e endEncoding];
}
static void verify(){
 unsigned char ref[span];
 for(int k=0;k<frames;k++){
  memset(ref,165,span);
  for(int j=0;j<amount;j++){
   int off=j*stride+((k+j)%16)*4;
   memcpy(ref+off+64,(char*)src.contents+off,2048);
   memset(ref+off+64+2048,1+(k*37+j*11)%255,2048);
  }
  assert(!memcmp(ref,(char*)dst.contents+k*span,span));
 }
}
'''
s=p+s.replace(' [[b renderCommand',' workload(b,n-25);\n [[b renderCommand').replace('if(!queue)return 2;','if(!queue)return 2; if(prepare(layer.device))return 51;').replace('spin(4.65);','double limit=CACurrentMediaTime()+4; while(n<132&&CACurrentMediaTime()<limit)spin(.004);').replace('return n<50;','if(n<132)return 53;verify();return 0;')
Path('front.mm').write_text(s)
