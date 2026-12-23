from pathlib import Path
s=next(Path('..').glob('147-*/pack.mm')).read_text()
s=s.replace('  for(int k=0;k<split;k+=pack){submit(k);submit(k+split);}', '''  bool parallel=i && (((i-1)/4==1) != bool(atoi(argv[1])));
  if(parallel){
   auto lane=[&](size_t index){
    @autoreleasepool {for(int j=index*split;j<(index+1)*split;j+=pack)submit(j);}
   };
   dispatch_apply(2,dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^(size_t k){lane(k);});
  }else for(int k=0;k<split;k+=pack){submit(k);submit(k+split);}''').replace('seq[atoi(argv[1])?12-i:i-1]','seq[i-1]')
assert s.count('dispatch_apply')==2
Path('dual.mm').write_text(s)
