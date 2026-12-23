from pathlib import Path
p=Path('meter.mm')
s=Path('m0.mm').read_text().replace(' auto stats=', ''' auto handle=dlopen("/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib",RTLD_LAZY|RTLD_NOLOAD);
 if(!handle){fprintf(stderr,"no loaded handle %s\\n",dlerror());return 11;}
 auto stats=''').replace('dlsym(RTLD_DEFAULT','dlsym(handle')
p.write_text(s)
