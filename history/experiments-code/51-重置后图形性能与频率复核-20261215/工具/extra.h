static io_registry_entry_t root;
static unsigned prev[2];
static void extra(uint64_t now,int slow){
 uint64_t x[16]={}; size_t size=sizeof x;
 if(!sysctlbyname("debug.xepm.sensors",x,&size,0,0)&&size>=112)
 printf("E %llu %llu %u %llu %llu %llu\n",now,x[1]>>32,(unsigned)x[10],x[11],x[12],x[13]);
 const char *fields[]={"gt_cur_floor_mhz","gt_busy_pct","rcs_single_el_blocks","single_el_blocks","wait_pri_wins","async_hw_waits","csb_sem_fix_invalid","fw_grace_flushes","async_ccs_defers","async_defers"};
 printf("S %llu",clockns());
 for(int i=0;i<10;i++){
 char name[96];snprintf(name,96,"debug.xepm.%s",fields[i]);uint64_t val=0;size=8;
 if(sysctlbyname(name,&val,&size,0,0))printf(" -1");else printf(" %llu",val);
 }printf("\n");
}
static void links(void){
 CFTypeRef d=IORegistryEntryCreateCFProperty(root,CFSTR("asus-task-link-v1"),kCFAllocatorDefault,0);
 if(d&&CFGetTypeID(d)==CFDataGetTypeID()&&CFDataGetLength(d)==12352){
 const unsigned *p=(const unsigned*)CFDataGetBytePtr(d);
 if(p[0]==0x334b4c54&&p[1]==1&&p[2]==48&&!p[3])for(int i=0;i<2;i++){
 const unsigned *l=p+8+1540*i;unsigned n=l[1];if(l[0]||n<=prev[i])continue;
 for(unsigned j=(n-prev[i]>128?n-128:prev[i]);j<n;j++){
 const unsigned *r=l+4+(j%128)*12;
 if(r[0]==j+1&&r[11]==r[0])printf("L %d %u %u %llu %llu %u %u %u %u %u\n",28+4*i,*r,r[1],r[2]+((uint64_t)r[3]<<32),r[4]+((uint64_t)r[5]<<32),r[6],r[7],r[8],r[9],r[10]);
 }prev[i]=n;}
 }if(d)CFRelease(d);
}
