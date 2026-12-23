#pragma once
#include <stdint.h>
#include <stddef.h>
namespace ASUSDisplay13 {
struct Site { size_t offset; unsigned length; uint8_t expected[6]; };
static constexpr Site sites[] = {
    {0x67def,6,{0x41,0xbc,0x0f,0x00,0x00,0x00}}, // __ZN24AppleIntelBaseController10enablePipeEP21AppleIntelFramebufferP21AppleIntelDisplayPathPK29IODetailedTimingInformationV2
    {0x683ed,6,{0x41,0xbc,0x0f,0x00,0x00,0x00}}, // __ZN24AppleIntelBaseController12setColorModeEP21AppleIntelFramebufferP21AppleIntelDisplayPathjjbPK29IODetailedTimingInformationV2
    {0x685ee,5,{0xb8,0x0f,0x00,0x00,0x00}}, // __ZN24AppleIntelBaseController19getTranscoderOffsetEP14AppleIntelPortjj
    {0x6be85,5,{0xbb,0x0f,0x00,0x00,0x00}}, // __ZN24AppleIntelBaseController35hwCRTCToIODetailedTimingInformationEP21AppleIntelFramebufferP29IODetailedTimingInformationV2
    {0x6d4de,5,{0xbe,0x0f,0x00,0x00,0x00}}, // __ZN24AppleIntelBaseController15hwWaitForVBlankEP21AppleIntelFramebufferj
    {0x7012a,5,{0xbe,0x0f,0x00,0x00,0x00}}, // __ZN24AppleIntelBaseController28hwWaitForEndOfVerticalActiveEP21AppleIntelFramebufferj
    {0x70d49,5,{0xb9,0x0f,0x00,0x00,0x00}}, // __ZN24AppleIntelBaseController14disableDisplayEP21AppleIntelFramebufferP21AppleIntelDisplayPathh
    {0x7183c,5,{0xbb,0x0f,0x00,0x00,0x00}}, // __ZN24AppleIntelBaseController12hwDisableVRREP21AppleIntelFramebufferb
    {0x71a09,5,{0xbb,0x0f,0x00,0x00,0x00}}, // __ZN24AppleIntelBaseController12hwDisableVRREP21AppleIntelFramebufferb
    {0x71b53,6,{0x41,0xbe,0x0f,0x00,0x00,0x00}}, // __ZN24AppleIntelBaseController12hwDisableVRREP21AppleIntelFramebufferb
    {0x71d66,5,{0xbb,0x0f,0x00,0x00,0x00}}, // __ZN24AppleIntelBaseController12hwDisableVRREP21AppleIntelFramebufferb
    {0x7261a,2,{0x74,0x6c}}, // __ZN24AppleIntelBaseController11SetupParamsEP21AppleIntelFramebufferP21AppleIntelDisplayPathP10CRTCParamsPK29IODetailedTimingInformationV2
    {0x73db8,5,{0xbe,0x0f,0x00,0x00,0x00}}, // __ZN24AppleIntelBaseController33isVSCSDPSetForRequiredColorimetryEP21AppleIntelDisplayPathPK29IODetailedTimingInformationV2
    {0x74711,6,{0x41,0xbf,0x0f,0x00,0x00,0x00}}, // __ZN24AppleIntelBaseController11hwEnableVRREP21AppleIntelFramebufferPK29IODetailedTimingInformationV2
    {0x78688,5,{0xbb,0x0f,0x00,0x00,0x00}}, // __ZN24AppleIntelBaseController13disableVSCDIPEP21AppleIntelFramebufferP21AppleIntelDisplayPath
    {0x78825,5,{0xbb,0x0f,0x00,0x00,0x00}}, // __ZN24AppleIntelBaseController18disableDRMDIPforDPEP21AppleIntelFramebufferP21AppleIntelDisplayPath
    {0x789bf,5,{0xbb,0x0f,0x00,0x00,0x00}}, // __ZN24AppleIntelBaseController18disableAVIDIPforDPEP21AppleIntelFramebufferP21AppleIntelDisplayPath
    {0x78e9a,6,{0x41,0xbe,0x0f,0x00,0x00,0x00}}, // __ZN24AppleIntelBaseController12enableVSCDIPEP21AppleIntelFramebufferP21AppleIntelDisplayPathhhj
    {0x80608,6,{0x41,0xbc,0x0f,0x00,0x00,0x00}}, // __ZN24AppleIntelBaseController25setVSCSDPForPixelEncodingEP21AppleIntelFramebufferP21AppleIntelDisplayPathhhj
    {0x80a1b,6,{0x41,0xbe,0x0f,0x00,0x00,0x00}}, // __ZN24AppleIntelBaseController17enableAVIDIPforDPEP21AppleIntelFramebufferP21AppleIntelDisplayPathPK29IODetailedTimingInformationV2
    {0x80dbe,6,{0x41,0xbd,0x0f,0x00,0x00,0x00}}, // __ZN24AppleIntelBaseController17enableDRMDIPforDPEP21AppleIntelFramebufferP21AppleIntelDisplayPatht
};
inline uint32_t u32(const uint8_t *p) {
    return uint32_t(p[0]) | uint32_t(p[1])<<8 | uint32_t(p[2])<<16 | uint32_t(p[3])<<24;
}
inline bool donorUUID(const uint8_t *image,size_t size) {
    if(!image || size<32 || u32(image)!=0xfeedfacf || u32(image+4)!=0x01000007) return false;
    const auto commandBytes=u32(image+20),count=u32(image+16);
    if(commandBytes>size-32 || count>commandBytes/8) return false;
    const size_t limit=32+commandBytes;size_t off=32;bool found=false;
    constexpr uint8_t uuid[]={0xb9,0x6a,0x84,0x48,0x9d,0x17,0x3f,0x78,0xb7,0x6d,0x15,0xa0,0xb3,0x59,0xa9,0xa0};
    for(uint32_t i=0;i<count;++i) {
        if(off>limit || limit-off<8) return false;
        const auto command=u32(image+off),bytes=u32(image+off+4);
        if(bytes<8 || bytes>limit-off) return false;
        if(command==0x1b) {
            if(found || bytes!=24) return false;
            for(unsigned j=0;j<16;++j) if(image[off+8+j]!=uuid[j]) return false;
            found=true;
        }
        off+=bytes;
    }
    return found && off==limit;
}
inline bool preflight(const uint8_t *image,size_t size) {
    if(size!=3890328u || !donorUUID(image,size)) return false;
    for(const auto &s:sites) {
        if(s.length>size || s.offset>size-s.length) return false;
        for(unsigned i=0;i<s.length;++i) if(image[s.offset+i]!=s.expected[i]) return false;
    }
    return true;
}
// Caller supplies a detached byte buffer, never an address in the live driver.
// This data-only experiment deliberately has no KernelPatcher/IOKit integration.
inline bool applyToDetachedBuffer(uint8_t *image,size_t size) {
    if(!preflight(image,size)) return false;
    for(const auto &s:sites) for(unsigned i=0;i<s.length;++i) image[s.offset+i]=0x90;
    return true;
}
}
