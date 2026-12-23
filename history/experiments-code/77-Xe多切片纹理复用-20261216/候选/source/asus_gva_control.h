#ifndef ASUS_GVA_CONTROL_H
#define ASUS_GVA_CONTROL_H
#include <CommonCrypto/CommonDigest.h>
#include <dlfcn.h>
#include <stdint.h>
#include <string.h>
#include <sys/sysctl.h>
// 这些指纹来自本机25G241共享缓存，只允许调用已经核对的原生控制分支。
typedef void (*asus_gva_native_fn)(uint32_t);
typedef struct { void*base; volatile unsigned char*flags; asus_gva_native_fn control; } asus_gva_control;
static int asus_sha_matches(const void*p,size_t size,const char*expected){
 unsigned char digest[CC_SHA256_DIGEST_LENGTH];char hex[65];CC_SHA256(p,(CC_LONG)size,digest);
 static const char digits[]="0123456789abcdef";
 for(int i=0;i<32;i++){hex[i*2]=digits[digest[i]>>4];hex[i*2+1]=digits[digest[i]&15];}hex[64]=0;return !strcmp(hex,expected);
}
static int asus_gva_locate(asus_gva_control*out){
 char build[64]={0};size_t n=sizeof(build);if(sysctlbyname("kern.osversion",build,&n,0,0)||strcmp(build,"25G241"))return 0;
 void*h=dlopen("/System/Library/PrivateFrameworks/SkyLight.framework/SkyLight",RTLD_NOW|RTLD_LOCAL);if(!h)return 0;
 void*symbol=dlsym(h,"SLSSetDebugOptions");Dl_info info={0};if(!symbol||!dladdr(symbol,&info)||!info.dli_fbase)return 0;
 const char*base=info.dli_fbase;
 if(!asus_sha_matches(base+0x1bb3ec,303,"e20b3ec45021f973edb444af4e9bf532d45657bf2e6c606c5e9c4fd9010f6f8a"))return 0;
 if(!asus_sha_matches(base+0x354179,203,"1595a65653aecacb5a34175493ca4a59c0bcea7f3e95142cb2d287946d726154"))return 0;
 const unsigned char gate[]={0x80,0x3d,0x58,0x8f,0x70,0x3a,0x00};if(memcmp(base+0x30dbe8,gate,sizeof(gate)))return 0;
 if(!asus_sha_matches(base+0x353b25,745,"0bdc3ce7af346647f234ee67be417c1ecaa9f0a9a1a458c06d22ef385940111f"))return 0;
 out->base=(void*)base;out->flags=(volatile unsigned char*)(base+0x3aa16b42ULL);out->control=(asus_gva_native_fn)(base+0x1bb3ec);return 1;
}
static void asus_gva_flags(const asus_gva_control*c,unsigned char out[8]){for(int i=0;i<8;i++)out[i]=c->flags[i];}
// 只调用系统函数；不使用写内存、mprotect或外部任务端口。
static int asus_gva_set(const asus_gva_control*c,int enabled){
 unsigned char before[8],after[8];asus_gva_flags(c,before);if(before[5]>1)return 0;
 c->control(enabled?0x80000122U:0x80000121U);asus_gva_flags(c,after);
 if(after[5]!=(unsigned char)enabled)return 0;
 for(int i=0;i<8;i++)if(i!=5&&before[i]!=after[i])return 0;
 return 1;
}
// 禁止独立图层，撤回上一版的强制格式准入，其他控制位保持原样。
static int asus_gva_disable_detachment(const asus_gva_control*c){
 unsigned char before[8],after[8];asus_gva_flags(c,before);if(before[0]>1||before[5]>1)return 0;
 c->control(0x80000072U);c->control(0x80000121U);asus_gva_flags(c,after);
 if(after[0]!=1||after[5]!=0)return 0;
 for(int i=0;i<8;i++)if(i!=0&&i!=5&&before[i]!=after[i])return 0;
 return 1;
}
static int asus_gva_restore_detachment(const asus_gva_control*c,unsigned char disable,unsigned char force){
 if(disable>1||force>1)return 0;
 unsigned char before[8],after[8];asus_gva_flags(c,before);
 // 清除禁止位的原生命令同时涉及相邻控制位，按当前值选择配套逆命令。
 c->control(disable?0x80000072U:(before[1]?0x80000110U:0x80000070U));
 c->control(force?0x80000122U:0x80000121U);asus_gva_flags(c,after);
 if(after[0]!=disable||after[5]!=force)return 0;
 for(int i=0;i<8;i++)if(i!=0&&i!=5&&before[i]!=after[i])return 0;
 return 1;
}
#endif
