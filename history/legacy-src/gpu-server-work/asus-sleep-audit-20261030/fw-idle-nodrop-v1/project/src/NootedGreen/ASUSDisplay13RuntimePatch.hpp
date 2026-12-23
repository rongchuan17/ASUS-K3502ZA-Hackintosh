#pragma once
#include "ASUSDisplay13TranscoderPlan.hpp"
// In-place CPU transcoder selection only. No entry routes, relocated code,
// power-state writes, firmware replacement or scheduler modification.
namespace ASUSDisplay13Runtime {
constexpr size_t TextBytes=0x138000;
struct Backup { uint8_t bytes[21][6]; };
inline const char *rejection(const uint8_t *image,size_t size) {
    if(size<TextBytes)return "text-size-rejected";
    if(!ASUSDisplay13::donorUUID(image,size))return "header-or-uuid-rejected";
    size_t off=32;bool text=false;
    const auto count=ASUSDisplay13::u32(image+16);
    for(uint32_t i=0;i<count;++i){
        const auto cmd=ASUSDisplay13::u32(image+off),bytes=ASUSDisplay13::u32(image+off+4);
        if(cmd==0x19 && bytes>=72 && image[off+8]=='_' && image[off+9]=='_' &&
           image[off+10]=='T' && image[off+11]=='E' && image[off+12]=='X' && image[off+13]=='T' && !image[off+14]){
            const uint64_t textVM=uint64_t(ASUSDisplay13::u32(image+off+24)) |
                (uint64_t(ASUSDisplay13::u32(image+off+28))<<32);
            const uint64_t textFile=uint64_t(ASUSDisplay13::u32(image+off+40)) |
                (uint64_t(ASUSDisplay13::u32(image+off+44))<<32);
            // Exact locally audited KC placement; other layouts still reject.
            if(text || (textFile!=0 && textFile!=0x16c000) ||
               (textVM!=textFile && textVM!=reinterpret_cast<uintptr_t>(image)) ||
               ASUSDisplay13::u32(image+off+32)!=TextBytes || ASUSDisplay13::u32(image+off+36) ||
               ASUSDisplay13::u32(image+off+48)!=TextBytes || ASUSDisplay13::u32(image+off+52) ||
               !(ASUSDisplay13::u32(image+off+60)&4))return "text-layout-rejected";
            text=true;
        }
        off+=bytes;
    }
    if(!text)return "text-missing-rejected";
    for(const auto &s:ASUSDisplay13::sites){
        if(s.offset>TextBytes || s.length>TextBytes-s.offset)return "site-bounds-rejected";
        for(unsigned j=0;j<s.length;++j)if(image[s.offset+j]!=s.expected[j])return "site-bytes-rejected";
    }
    return nullptr;
}
inline bool preflight(const uint8_t *image,size_t size) { return rejection(image,size)==nullptr; }
// Caller must hold Lilu's kernel-write lock and an open write window, during
// this driver's pre-start kext processing callback. No live runtime patching.
inline bool commit(uint8_t *image,size_t size,Backup &backup) {
    if(!preflight(image,size))return false;
    for(unsigned i=0;i<21;++i)for(unsigned j=0;j<ASUSDisplay13::sites[i].length;++j)
        backup.bytes[i][j]=image[ASUSDisplay13::sites[i].offset+j];
    for(const auto &s:ASUSDisplay13::sites)for(unsigned j=0;j<s.length;++j)image[s.offset+j]=0x90;
    for(const auto &s:ASUSDisplay13::sites)for(unsigned j=0;j<s.length;++j)if(image[s.offset+j]!=0x90){
        for(unsigned i=0;i<21;++i)for(unsigned k=0;k<ASUSDisplay13::sites[i].length;++k)
            image[ASUSDisplay13::sites[i].offset+k]=backup.bytes[i][k];
        return false;
    }
    return true;
}
}
