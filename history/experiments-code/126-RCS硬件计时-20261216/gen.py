from pathlib import Path
s=next(Path('..').glob('117-*/fixed.mm')).read_text()
s=s.replace(' unsigned loops=32;', ''' auto cd=[MTLCounterSampleBufferDescriptor new];
 for(id<MTLCounterSet> cs in dev.counterSets)if([cs.name isEqual:MTLCommonCounterSetTimestamp])cd.counterSet=cs;
 cd.sampleCount=2;cd.storageMode=MTLStorageModeShared;
 auto sb=[dev newCounterSampleBufferWithDescriptor:cd error:&err];
 if(!sb){NSLog(@"%@",err);return 8;}
 unsigned loops=32;''').replace('  auto b=', '''  MTLTimestamp c0,g0,c1,g1;
  auto l=now();[dev sampleTimestamps:&c0 gpuTimestamp:&g0];auto h=now();
  auto b=''').replace('  [e draw','  [e sampleCountersInBuffer:sb atSampleIndex:0 withBarrier:YES];\n  [e draw').replace(';[e endEncoding]', ';[e sampleCountersInBuffer:sb atSampleIndex:1 withBarrier:YES];[e endEncoding]').replace('  uint64_t gs=', '''  auto l1=now();[dev sampleTimestamps:&c1 gpuTimestamp:&g1];auto h1=now();
  auto data=[sb resolveCounterRange:NSMakeRange(0,2)];
  if(data.length!=16)return 9;
  const auto *v=(const uint64_t*)data.bytes;
  printf("%llu %llu %llu %llu %llu %llu %llu %llu %llu %llu ",l,h,c0,g0,l1,h1,c1,g1,v[0],v[1]);
  uint64_t gs=''')
Path('probe.mm').write_text(s)
s=next(Path('..').glob('125-*/panel.py')).read_text().split('for n in sys.argv')[0]
s+=next(Path('..').glob('117-*/short.py')).read_text().split("if __name__=='__main__':")[1].replace(" './fixed'"," './probe'").replace("'./fixed'","'./probe'").replace(" print('start'", " check(n+'-ready')\n if temp()>70:raise RuntimeError('warm after check')\n print('start'").join(["if __name__=='__main__':",""])
Path('run.py').write_text(s)
