from pathlib import Path
s=next(Path('..').glob('122-*/batch24.mm')).read_text()
s=s.replace('  id<MTLCommandBuffer> cb[11];','''  constexpr int modes[]={0,0,0,0,1,2,4,3,3,4,2,1,2,3,1,4,4,1,3,2,0,0,0,0};
  int mode=modes[i];auto start=now();
  if(mode==1||mode==3)q=[dev newCommandQueue];
  if(mode==2||mode==3)q2=[dev newCommandQueue];
  if(!q||!q2)return 8;
  if(mode==4)for(auto& t:tex){t=[dev newTextureWithDescriptor:td];if(!t)return 9;}
  auto ready=now();uint64_t enc[11];
  id<MTLCommandBuffer> cb[11];''').replace('   cb[j]=','   enc[j]=now();cb[j]=').replace('   completed[j]=0;', '''   scheduled[j]=0;
   [cb[j] addScheduledHandler:^(id<MTLCommandBuffer>){scheduled[j]=now();}];
   completed[j]=0;''')
a=s.index('  printf("%d %llu')
s=s[:a]+'''  for(int j=0;j<11;j++){
   printf("%d %d %d %llu %llu %llu %llu %llu %llu %llu %llu %llu %llu %llu\\n",i,mode,j,start,ready,enc[j],ts[j],ts[j+1],(uint64_t)(cb[j].kernelStartTime*1e9),(uint64_t)(cb[j].kernelEndTime*1e9),scheduled[j].load(),completed[j].load(),f,(uint64_t)(cb[j].GPUStartTime*1e9));
  }
  fflush(stdout);
 }
 return 0;
}}
'''
Path('probe.mm').write_text(s)
s=next(Path('..').glob('136-*/panel.py')).read_text().split('for n in sys.argv')[0]+next(Path('..').glob('131-*/runc.py')).read_text().split("if __name__")[1].split(':\n',1)[1].join(['if __name__=="__main__":\n',''])
Path('run.py').write_text(s.replace("'./order'","'./probe'").replace('==24,','==264,'))
