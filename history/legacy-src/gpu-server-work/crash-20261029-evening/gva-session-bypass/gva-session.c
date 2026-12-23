#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include <unistd.h>
#include <dlfcn.h>
#include <libproc.h>
#include <mach/mach.h>
#include <mach/mach_vm.h>
#include <mach-o/loader.h>
#include <sys/sysctl.h>
// 仅支持已静态核对的25G241。调用系统自带命令，不写进程内存。
typedef int (*set_fn)(uint32_t);
typedef int (*get_fn)(uint32_t*);
typedef kern_return_t (*read_task_fn)(mach_port_name_t,int,mach_port_name_t*);
static const uintptr_t file_base=0x7ff8091ea000ULL;
static const uintptr_t flag_address=0x7ff843c00b47ULL;
static int guard(void*base){
 char build[64]={0};size_t n=sizeof(build);if(sysctlbyname("kern.osversion",build,&n,0,0)||strcmp(build,"25G241"))return 0;
 // 同时校验命令分派与故障路径上的门控指令，防止跨版本误用。
 const unsigned char a[]={0x81,0xff,0x22,0x01,0x00,0x80};
 const unsigned char b[]={0xc6,0x05,0xc2,0xb6,0x85,0x3a,0x01};
 const unsigned char c[]={0x80,0x3d,0x58,0x8f,0x70,0x3a,0x00};
 return !memcmp((char*)base+(0x7ff8093a5472ULL-file_base),a,sizeof(a)) && !memcmp((char*)base+(0x7ff8093a547eULL-file_base),b,sizeof(b)) && !memcmp((char*)base+(0x7ff8094f7be8ULL-file_base),c,sizeof(c));
}
int main(int argc,char**argv){
 if(argc<2){fprintf(stderr,"用法：--status / --bypass / --restore / --read-server PID\n");return 2;}
 void*h=dlopen("/System/Library/PrivateFrameworks/SkyLight.framework/SkyLight",RTLD_NOW|RTLD_LOCAL);if(!h){fprintf(stderr,"无法加载SkyLight\n");return 3;}
 set_fn set=(set_fn)dlsym(h,"SLSSetDebugOptions");get_fn get=(get_fn)dlsym(h,"SLSGetDebugOptions");Dl_info di={0};if(!set||!get||!dladdr((void*)set,&di)||!guard(di.dli_fbase)){fprintf(stderr,"系统版本或指令签名不符，停止\n");return 4;}
 if(!strcmp(argv[1],"--read-server")&&argc==3){
  if(geteuid()!=0)return 5;int pid=atoi(argv[2]);char path[PROC_PIDPATHINFO_MAXSIZE]={0};if(proc_pidpath(pid,path,sizeof(path))<=0||strcmp(path,"/System/Library/PrivateFrameworks/SkyLight.framework/Versions/A/Resources/WindowServer")){fprintf(stderr,"目标不是WindowServer\n");return 6;}
  mach_port_t task=MACH_PORT_NULL;read_task_fn readtask=(read_task_fn)dlsym(RTLD_DEFAULT,"task_read_for_pid");kern_return_t kr=readtask?readtask(mach_task_self(),pid,&task):KERN_NOT_SUPPORTED;
  if(kr!=KERN_SUCCESS){fprintf(stderr,"只读任务端口不可用:%d；不绕过系统保护\n",kr);return 7;}
  uint32_t magic=0;mach_vm_size_t got=0;kr=mach_vm_read_overwrite(task,(mach_vm_address_t)di.dli_fbase,4,(mach_vm_address_t)&magic,&got);
  if(kr||got!=4||magic!=MH_MAGIC_64){fprintf(stderr,"共享缓存地址不匹配\n");mach_port_deallocate(mach_task_self(),task);return 8;}
  unsigned char values[8]={0};got=0;kr=mach_vm_read_overwrite(task,(mach_vm_address_t)di.dli_fbase+flag_address-file_base-5,8,(mach_vm_address_t)values,&got);mach_port_deallocate(mach_task_self(),task);
  if(kr||got!=8){fprintf(stderr,"读取状态失败:%d\n",kr);return 9;}
  printf("{\"pid\":%d,\"gva_bypass\":%u,\"nearby_flags\":\"",pid,values[5]);for(int i=0;i<8;i++)printf("%02x",values[i]);puts("\"}");return 0;
 }
 int (*main_connection)(void)=(int(*)(void))dlsym(h,"SLSMainConnectionID");int connection=main_connection?main_connection():0;fprintf(stderr,"桌面连接:%d\n",connection);
 uint32_t before=0,after=0;int e=get(&before);if(e){fprintf(stderr,"读取桌面选项失败:%d\n",e);return 10;}
 if(!strcmp(argv[1],"--status")){printf("{\"mask\":%u,\"signature_match\":true}\n",before);return 0;}
 uint32_t command;if(!strcmp(argv[1],"--bypass"))command=0x80000122U;else if(!strcmp(argv[1],"--restore"))command=0x80000121U;else return 2;
 e=set(command);int e2=get(&after);printf("{\"command\":\"0x%08x\",\"status\":%d,\"mask_before\":%u,\"mask_after\":%u}\n",command,e,before,after);if(e||e2||before!=after)return 11;return 0;
}
