from pathlib import Path
s=Path('工具/pixels.m').read_text().replace('static SEL g_sel_commandBuffer;', 'static SEL g_sel_commandBuffer;\nstatic _Thread_local uint32_t reference[32768];')
s=s.replace('px[j]=colors[sl];','px[j]=colors[sl] ^ ((j*0x1379u+sl*0xa93u+seed*0xf102u)&0xffffff);')
s=s.replace('g_sel_commandBuffer=sel_registerName("commandBuffer");assert','assert')
s=s.replace('checked++;if(px[j]!=colors[sl]){','''assert(checked<32768);
    if(version==25)reference[checked]=px[j];
    uint32_t want=l==0 ? (colors[sl] ^ ((j*0x1379u+sl*0xa93u+seed*0xf102u)&0xffffff)) : reference[checked];
    checked++;if(px[j]!=want || (px[j]>>24)!=255){''').replace('px[j],colors[sl]','px[j],want')
s=s[:s.index(' int calls=0;')]+'''
 g_sel_commandBuffer=sel_registerName("commandBuffer");
 id<MTLCommandQueue> qs[4]={q,[dev newCommandQueue],[dev newCommandQueue],[dev newCommandQueue]};
 id<MTLCommandQueue> *pool=qs;
 int (*suite)[4]=cases;
 __block int errors=0;
 dispatch_apply(4,dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^(size_t lane){
  for(int j=0;j<3;j++)for(int i=0;i<10;i++)for(int k=0;k<2;k++){
   if(__atomic_load_n(&errors,__ATOMIC_RELAXED))return;
   int *u=suite[(i+lane*3)%10];
   int ret=run(dev,pool[lane],25+k,u[0],u[1],u[2],u[3],j+lane*10+19,u[2]==6?MTLTextureTypeCube:u[2]==1?MTLTextureType2D:MTLTextureType2DArray);
   if(ret){__atomic_fetch_add(&errors,1,__ATOMIC_RELAXED);return;}
  }
 });
 for(int i=0;i<4;i++)[pool[i] release];
 [dev release];return errors||g_stat_mipfix_calls!=240||g_stat_mipfix_fallbacks;
}}
'''
Path('证据/pattern.m').write_text(s)
