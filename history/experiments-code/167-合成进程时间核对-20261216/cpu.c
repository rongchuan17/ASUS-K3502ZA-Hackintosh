#include <libproc.h>
#include <stdio.h>
#include <stdlib.h>
int main(int argc,char **argv){
 if(argc!=2)return 1;
 struct proc_taskinfo p={0};
 if(proc_pidinfo(atoi(argv[1]),PROC_PIDTASKINFO,0,&p,sizeof p)!=sizeof p){perror("taskinfo");return 2;}
 printf("%llu %llu %d\n",p.pti_total_user,p.pti_total_system,p.pti_csw);
}
