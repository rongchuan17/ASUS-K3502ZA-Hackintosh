from pathlib import Path
s=next(Path('..').glob('79-*/times.c')).read_text()
s=s.replace('q[16]','q[256]').replace('last[16],gpu[16]','last[256],gpu[256]').replace('nq<16&&\n      strstr(name,", WindowServer")','nq<256')
s=s.replace('int main(int argc','''static char labels[256][160];
static uint64_t base[256],deltas[256];
static uint64_t cumulative(int i){
 CFMutableDictionaryRef d=NULL;
 if(IORegistryEntryCreateCFProperties(q[i],&d,kCFAllocatorDefault,0)!=0||!d)return 0;
 long long g=num(d,CFSTR("accumulatedGPUTime"));CFRelease(d);return g>0?g:0;
}
int main(int argc''')
s=s.replace('printf("CLIENT %u %llu %s\\n",nq,id,name);','strlcpy(labels[nq],name,160);')
s=s.replace(' IOObjectRelease(it);',''' IOObjectRelease(it);
 for(unsigned i=0;i<nq;i++)base[i]=cumulative(i);
 usleep(600000);
 for(unsigned i=0;i<nq;i++){
  uint64_t cur=cumulative(i);
  if(cur>base[i])deltas[i]=cur-base[i];
 }
 unsigned total=nq;nq=0;
 for(unsigned k=0;k<4;k++){
  unsigned best=0;
  for(unsigned j=1;j<total;j++)if(deltas[j]>deltas[best])best=j;
  if(!deltas[best])break;
  printf("ACTIVE %u %llu %s\\n",nq,deltas[best],labels[best]);
  io_registry_entry_t temp=q[best];q[best]=q[nq];q[nq]=temp;
  deltas[best]=deltas[nq];deltas[nq]=0;
  strcpy(labels[best],labels[nq]);nq++;
 }
 for(unsigned j=nq;j<total;j++)IOObjectRelease(q[j]);
 if(!nq)return 6;
''').replace('strcpy(labels[best],labels[nq]);','if(best!=nq)strcpy(labels[best],labels[nq]);')
Path('observer.c').write_text(s)
