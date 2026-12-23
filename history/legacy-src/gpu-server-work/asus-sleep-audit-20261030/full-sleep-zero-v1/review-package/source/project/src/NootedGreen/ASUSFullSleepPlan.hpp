#pragma once
#include "ASUSFbtDividePlan.hpp"

namespace ASUSFullSleep {
inline bool takeNative(bool admitted,uint32_t fb,uint32_t current,uint32_t requested) {
    return admitted && fb==0 && current<=2 && requested==0;
}
inline bool restoreShadow(bool fake,uint32_t current) { return fake && current<2; }
inline bool nativeCalls(const uint8_t *image,size_t size) {
    if(!image || size<ASUSFbtDivide::TextBytes)return false;
    constexpr uint32_t edges[][2]={
        {0x376b6,0x3788c},{0x3771f,0x3788c},{0x37727,0x37e44},
        {0x376da,0x396ae},{0x376e2,0x383a8},{0x37705,0x383a8},
        {0x37748,0x396ae},{0x37769,0x37e44}
    };
    for(const auto &e:edges) {
        const auto *p=image+e[0];
        const uint32_t raw=uint32_t(p[1])|uint32_t(p[2])<<8|uint32_t(p[3])<<16|uint32_t(p[4])<<24;
        if(p[0]!=0xe8 || int64_t(e[0])+5+int32_t(raw)!=e[1])return false;
    }
    return true;
}
inline bool preflight(const uint8_t *image,size_t size) {
    return ASUSFbtDivide::identity(image,size) && nativeCalls(image,size);
}
}
