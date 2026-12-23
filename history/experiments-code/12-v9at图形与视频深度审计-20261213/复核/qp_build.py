from pathlib import Path
f=Path(__file__).resolve().parent
s=(f/'rate.m').read_text().replace('for(int h=0;h<=1;h++)','for(int h=0;h<=0;h++)').replace(' mode=argc>1?atoi(argv[1]):0;', ' mode=0; entropy=argc>1?atoi(argv[1]):0;')
s=s.replace('static int mode=0;','static int mode=0,entropy=0;').replace(' if(targets[test])bit=', ''' if(entropy){ int rc1=prop(s,K(ProfileLevel),(__bridge id)kVTProfileLevel_H264_Main_AutoLevel);
 int rc2=prop(s,K(H264EntropyMode),(__bridge id)(entropy==1?kVTH264EntropyMode_CAVLC:kVTH264EntropyMode_CABAC));
 printf("mode=%d profile_rc=%d entropy_rc=%d\\n",entropy,rc1,rc2);}
 if(targets[test])bit=''')
s=s.replace(' if(!i){\n  NSDictionary',''' if(!i){
  for(int j=0;j<2;j++){const uint8_t *data;size_t len;
  if(CMVideoFormatDescriptionGetH264ParameterSetAtIndex(fmt,j,&data,&len,NULL,NULL))exit(9);
  printf("param %d ",j);for(int b=0;b<len;b++)printf("%02x",data[b]);printf("\\n");}
  NSDictionary''')
s=s.replace('if(c->hevc?(typ', '''if(typ==1||typ==5){printf("slice %d ",i);for(int x=0;x<MIN(sz,20);x++)printf("%02x",p[j+x]);printf("\\n");}
  if(c->hevc?(typ''')
(f/'qp.m').write_text(s)
