from pathlib import Path
s=Path('工具/mock.m').read_text().split('int main(')[0].replace('id device;', 'id device; unsigned char bytes[131072];').replace('assert(n==XE_TMP_T0_SZ);','assert(n==XE_TMP_T0_SZ||n==XE_TMP_T1_SZ);')
s+='''
@interface Enc:NSObject { @public CB *owner; } @end
@implementation Enc
-(CB*)commandBuffer{return owner;}
@end
static unsigned calls;
static void copyImp(id e,SEL c,id source,NSUInteger so,id dest,NSUInteger to,NSUInteger n){
 Tmp *src=source,*dst=dest;
 assert(so+n<=sizeof src->bytes && to+n<=sizeof dst->bytes);
 assert((so-to)&63);calls++;
 memcpy(dst->bytes+to,src->bytes+so,n);
}
int main(){@autoreleasepool{
 Dev *d=[Dev new];CB *cb=[CB new]; Enc *e=[Enc new];e->owner=cb;
 Tmp *a=[Tmp new],*b=[Tmp new];a->device=b->device=d;
 g_sel_commandBuffer=@selector(commandBuffer);g_igblit=[Enc class];g_b2b=(IMP)copyImp;
 for(int i=0;i<131072;i++)a->bytes[i]=(i*131)^(i>>7);
 NSUInteger sizes[]={1,4,59,64,65,127,4096,16383,16384,16385,65536,65537};
 for(int i=0;i<64;i++){
  for(int j=0;j<12;j++){
   NSUInteger size=sizes[j];
   memset(b->bytes,0xcd,sizeof b->bytes);
   unsigned old=calls;
   w_b2b(e,NULL,(id)a,i,(id)b,i+64,size);
   assert(calls==old+2);
   assert(!memcmp(a->bytes+i,b->bytes+i+64,size));
   assert(b->bytes[i+63]==0xcd && b->bytes[i+64+size]==0xcd);
   old=calls;w_b2b(e,NULL,(id)b,i+64,(id)a,i+1,size);assert(calls==old+1);
   assert(!memcmp(a->bytes+i+1,b->bytes+i+64,size));
  }
  [cb finish];assert(!g_stat_tmp_inflight_bytes);
 }
 printf("PASS 768 aligned, 768 native, 64 offsets, 12 lengths, calls=%u\\n",calls);
 [a release];[b release];[cb release];[e release];[d release];
}}
'''
Path('工具/route.m').write_text(s)
