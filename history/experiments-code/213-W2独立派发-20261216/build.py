from pathlib import Path
source=next(Path('..').glob('207-*/dual.mm')).read_text()
def edit(a,b):
 global source
 assert source.count(a)==1,a
 source=source.replace(a,b)
edit('parts=mode==2?4:1','parts=1,dispatches=mode==2?4:1')
edit('  for(int k=0;k<parts;k++){\n   cb[k]=[q2 commandBuffer];auto e=[cb[k] computeCommandEncoder];','''  cb[0]=[q2 commandBuffer];{
  auto e=[cb[0] computeCommandEncoder];
  for(int k=0;k<dispatches;k++){''')
edit('2048*k/parts','2048*k/dispatches')
edit('2048/parts','2048/dispatches')
edit('MTLSizeMake(16,8,1)];[e endEncoding];','MTLSizeMake(16,8,1)];\n  }[e endEncoding];')
edit('unsigned u[2]={loops,seed+64}', 'unsigned u[2]={loops/2,seed+64}')
edit('k<(loops);','k<(j?loops/2:loops);')
edit('''  auto launch=now();[cb[0] commit];
  if(mode==0)[cb[0] waitUntilCompleted];
  auto renderLaunch=now();
  [cb[4] commit];
  for(int k=1;k<parts;k++)[cb[k] commit];''','''  auto launch=now();
  if(mode!=1)[cb[0] commit];
  auto renderLaunch=now();
  [cb[4] commit];
  auto second=now();
  if(mode==1)[cb[0] commit];''')
edit('  printf("%d %d','  fprintf(stderr,"second %d %llu\\n",i,second);ownQueues(i);\n  printf("%d %d')
s=next(Path('..').glob('212-*/queues.c')).read_text()
edit('static NSString* shader=', '''#include <IOKit/IOKitLib.h>
'''+s[s.index('static long long num'):s.index('typedef struct {')]+'''
static void ownQueues(int idx){
 io_service_t root=IOServiceGetMatchingService(kIOMainPortDefault,IOServiceMatching("IntelAccelerator"));
 if(!root)return;
 io_iterator_t it=0;
 if(!IORegistryEntryGetChildIterator(root,kIOServicePlane,&it)){
  io_registry_entry_t obj;
  while((obj=IOIteratorNext(it))){
   uint64_t idnum=0;
   if(IOObjectConformsTo(obj,"IGAccelCommandQueue")&&!IORegistryEntryGetRegistryEntryID(obj,&idnum)){
    CFMutableDictionaryRef d=NULL;
    if(!IORegistryEntryCreateCFProperties(obj,&d,NULL,0)&&d){
     auto owner=(CFStringRef)CFDictionaryGetValue(d,CFSTR("IOUserClientCreator"));
     char name[160]={};int pid=-1;
     if(owner&&CFGetTypeID(owner)==CFStringGetTypeID()&&CFStringGetCString(owner,name,sizeof name,kCFStringEncodingUTF8)&&sscanf(name,"pid %d,",&pid)==1&&pid==getpid())
      fprintf(stderr,"queue %d %llu %lld %lld\\n",idx,idnum,num(d,CFSTR("lastSubmittedTime")),num(d,CFSTR("accumulatedGPUTime")));
     CFRelease(d);
    }
   }
   IOObjectRelease(obj);
  }
  IOObjectRelease(it);
 }
 IOObjectRelease(root);
}
static NSString* shader=''')
edit('CFNumberRef n=CFDictionaryGetValue', 'CFNumberRef n=(CFNumberRef)CFDictionaryGetValue')
Path("dual.mm").write_text(source)
