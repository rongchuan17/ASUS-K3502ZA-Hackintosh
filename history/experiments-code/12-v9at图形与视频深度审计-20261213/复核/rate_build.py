from pathlib import Path
f=Path(__file__).resolve().parent
s=(f/'encode.m').read_text().replace('N=75','N=240').replace('int hevc,samples','CMSampleBufferRef saved[N]; int hevc,samples').replace('c->samples++;','c->samples++; c->saved[i]=(CMSampleBufferRef)CFRetain(sb);')
i=s.index('static void run')
s=s[:i]+r'''
static int mode=0;
static int targets[]={200000,500000,1000000,3000000,0};
static inline int pattern(int x,int y,int i,int pl){
 int b=(x+4*i)%W;
 if(mode==1)return pl?128:((b/80+y/60)&1?200:40);
 return pl?(x%2?90+(b/16)%80:150-y%48):16+((b/2+y+(b^y)%19+35*((b/32+y/32)&1))%220);
}
typedef struct { long long sq[2][N]; int got[N],errors; } Score;
static void decoded(void *opaque,void *ref,OSStatus st,VTDecodeInfoFlags flags,CVImageBufferRef img,CMTime pts,CMTime dur){
 Score*a=opaque;int i=(int)(intptr_t)ref-1;
 if(st||!img||CVPixelBufferGetWidth(img)!=W||CVPixelBufferGetHeight(img)!=H||CVPixelBufferGetPixelFormatType(img)!=kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange){a->errors++;return;}
 if(CVPixelBufferLockBaseAddress(img,kCVPixelBufferLock_ReadOnly)){a->errors++;return;}
 a->got[i]++;
 for(int pl=0;pl<2;pl++){
 const uint8_t*p=CVPixelBufferGetBaseAddressOfPlane(img,pl);size_t stride=CVPixelBufferGetBytesPerRowOfPlane(img,pl);long long se=0;
 for(int y=0;y<(pl?H/2:H);y++)for(int x=0;x<W;x++){int delta=p[stride*y+x]-pattern(x,y,i,pl); se+=delta*delta;}
 a->sq[pl][i]=se;
 }
 CVPixelBufferUnlockBaseAddress(img,kCVPixelBufferLock_ReadOnly);
}
static void score(Ctx *c,int target){
 if(!c->saved[0])exit(3);
 Score a={0};VTDecompressionSessionRef dec=NULL;
 NSDictionary*fmt=@{(__bridge NSString*)kCVPixelBufferPixelFormatTypeKey:@(kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange)};
 NSDictionary*options=@{(__bridge NSString*)kVTVideoDecoderSpecification_EnableHardwareAcceleratedVideoDecoder:@NO};
 VTDecompressionOutputCallbackRecord cb={decoded,&a};
 int create=VTDecompressionSessionCreate(NULL,CMSampleBufferGetFormatDescription(c->saved[0]),(__bridge CFDictionaryRef)options,(__bridge CFDictionaryRef)fmt,&cb,&dec);
 if(create){printf("decode_create=%d\n",create);exit(4);}
 for(int i=0;i<N;i++)@autoreleasepool{
 if(!c->saved[i])exit(5);
 if(VTDecompressionSessionDecodeFrame(dec,c->saved[i],0,(void*)(intptr_t)(i+1),NULL))a.errors++;
 CFRelease(c->saved[i]);}
 VTDecompressionSessionFinishDelayedFrames(dec);VTDecompressionSessionWaitForAsynchronousFrames(dec);
 CFTypeRef hw=NULL;int hrc=VTSessionCopyProperty(dec,kVTDecompressionPropertyKey_UsingHardwareAcceleratedVideoDecoder,NULL,&hw);
 int hv=hw&&CFEqual(hw,kCFBooleanTrue);if(hw)CFRelease(hw);
 VTDecompressionSessionInvalidate(dec);CFRelease(dec);
 int count=0;for(int i=0;i<N;i++)count+=a.got[i]==1;
 printf("score codec=%s pattern=%d target=%d dec_hw=%d property=%d decoded=%d errors=%d\n",c->hevc?"hevc":"h264",mode,target,hv,hrc,count,a.errors);
 for(int i=0;i<N;i++)printf("f %d %d %d %d %d %d %lld %lld\n",c->hevc,mode,target,i,c->frameBytes[i],c->idr[i],a.sq[0][i],a.sq[1][i]);
 if(count!=N||a.errors)exit(6);
}
'''+s[i:]
i=s.index(' if(test==1');j=s.index(' int prep=',i)
s=s[:i]+' if(targets[test])bit=prop(s,K(AverageBitRate),@(targets[test]));\n'+s[j:]
i=s.index('    int b=(x+4*i)');j=s.index('\n',i)
s=s[:i]+'    p[y*step+x]=pattern(x,y,i,pl);'+s[j:]
s=s.replace(' }}\nint main',' score(&c,targets[test]);\n }}\nint main')
i=s.index(' for(int h=0;')
s=s[:i]+''' mode=argc>1?atoi(argv[1]):0;
 for(int h=0;h<=1;h++) for(int i=0;i<5;i++)run(h,argc>2?4-i:i);
}}
'''
(f/'rate.m').write_text(s)
