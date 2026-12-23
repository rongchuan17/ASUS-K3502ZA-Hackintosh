from pathlib import Path
s=next(Path('..').glob('119-*/longer.mm')).read_text()
s=s.replace(' for(int i=0;', ''' if(![dev supportsCounterSampling:MTLCounterSamplingPointAtDispatchBoundary])return 10;
 auto cd=[MTLCounterSampleBufferDescriptor new];
 for(id<MTLCounterSet> cs in dev.counterSets)if([cs.name isEqual:MTLCommonCounterSetTimestamp])cd.counterSet=cs;
 cd.sampleCount=2;cd.storageMode=MTLStorageModeShared;
 id<MTLCounterSampleBuffer> sb[3];
 for(int j=0;j<3;j++){sb[j]=[dev newCounterSampleBufferWithDescriptor:cd error:&err];if(!sb[j])return 11;}
 for(int i=0;''')
for enc,op in [('ce','dispatchThreads'),('e','drawPrimitives')]:
 s=s.replace('['+enc+' '+op, f'[{enc} sampleCountersInBuffer:sb[j] atSampleIndex:0 withBarrier:YES];[{enc} '+op).replace('['+enc+' endEncoding]',f'[{enc} sampleCountersInBuffer:sb[j] atSampleIndex:1 withBarrier:YES];[{enc} endEncoding]')
s=s.replace('  auto t=now();','''  MTLTimestamp c,g0,g1;
  auto l=now();[dev sampleTimestamps:&c gpuTimestamp:&g0];auto h=now();
  auto t=now();''').replace('  printf("%d %d','''  auto L=now();[dev sampleTimestamps:&c gpuTimestamp:&g1];auto H=now();
  printf("%llu %llu %llu %llu %llu %llu ",l,h,g0,L,H,g1);
  for(int j=0;j<3;j++){
   auto data=[sb[j] resolveCounterRange:NSMakeRange(0,2)];
   if(data.length!=16)return 12;
   auto v=(const uint64_t*)data.bytes;
   printf("%llu %llu ",v[0],v[1]);
  }
  printf("%d %d''')
Path('probe.mm').write_text(s)
