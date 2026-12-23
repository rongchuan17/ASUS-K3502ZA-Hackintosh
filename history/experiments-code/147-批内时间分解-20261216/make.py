from pathlib import Path
s=next(Path('..').glob('141-*/meter.mm')).read_text()
s=s.replace('0,1,2,1,2,0,2,0,1,2,1,0,1,0,2,0,2,1','0,1,2,3,2,0,3,1,3,2,1,0')
a=s.index('  uint64_t ts[65]');b=s.index('  for(int j=0;j<N;j++){[cb',a)
s=s[:a]+'''  uint64_t ts[32],te[32],w0,t0,s0,d0,w1,t1,s1,d1;
  stats(nullptr,nullptr,nullptr,&w0,&t0);splitStats(&d0,&s0,nullptr);
  auto submit=[&](int j){ts[j]=now();[cb[j] commit];te[j]=now();};
  auto lane=[&](size_t k){@autoreleasepool{
    for(int j=k*split;j<(k+1)*split;j++)submit(j);
  }};
  auto launch=now();
  if(mode==3)dispatch_apply(2,dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^(size_t k){lane(k);});
  else for(int k=0;k<N;k++)submit(mode==0?k:mode==1?(k+split)%N:k/2+(k%2)*split);
  stats(nullptr,nullptr,nullptr,&w1,&t1);splitStats(&d1,&s1,nullptr);
  if(t1!=t0||s1!=s0||d1!=d0)return 12;
'''+s[b:]
s=s.replace('f-ts[0]','f-launch').replace('ts[order[j]],ts[order[j]+1]','ts[j],te[j]').replace('%llu\\n",i,mode,j','%llu %llu %llu %llu\\n",i,mode,j').replace('GPUStartTime*1e9));','GPUStartTime*1e9),(uint64_t)(cb[j].GPUEndTime*1e9),launch,w1-w0);')
s=s[:s.index('  for(int k=0;k<N;k++)fprintf')]+s[s.index('  fflush(stdout);'):]
Path('meter.mm').write_text(s)
