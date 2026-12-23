#include <stdint.h>
#include <string.h>
// Scan a private copy, never a live producer array.
int suspect(const unsigned char *p, size_t len){
 if(!p || len!=163872)return -1;
 for(size_t j=36;j<len;j+=40){
  uint32_t code;
  memcpy(&code,p+j,4);
  if(code-5080u<4u)return 1;
 }
 return 0;
}
