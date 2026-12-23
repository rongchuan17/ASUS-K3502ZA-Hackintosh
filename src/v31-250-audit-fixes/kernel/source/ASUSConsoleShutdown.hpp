#pragma once

#include <stddef.h>
#include <stdint.h>

namespace ASUSConsoleShutdown {

constexpr uint32_t ConsoleMode = 0x80001000u;
constexpr uint32_t PanelWidth = 2880u;
constexpr uint32_t PanelHeight = 1620u;
constexpr uint32_t PanelDepth = 32u;
constexpr uint32_t PanelBpp = 4u;
constexpr uint32_t LinearRowBytes = 11520u;
constexpr uint32_t TiledRowBytes = 11776u;

// Audited macOS 26.7.1 (25G241) com.apple.iokit.IOGraphicsFamily (600) UUID
// and IOFramebuffer/Priv layout offsets verified against SystemKernelExtensions.kc.
constexpr uint8_t IOGraphicsUUID[16] = {
    0x74, 0xaa, 0x64, 0x83, 0x8a, 0xb4, 0x3a, 0x94,
    0x81, 0x43, 0x5e, 0x30, 0x6c, 0x16, 0xd7, 0xda
};
constexpr size_t OffsetVramBase = 0x140u;
constexpr size_t OffsetRowBytes = 0x14cu;
constexpr size_t OffsetVramMap = 0x158u;
constexpr size_t OffsetPriv = 0x1c8u;
constexpr size_t OffsetPrivBpp = 0x34u;
constexpr size_t OffsetPrivWidth = 0x248u;
constexpr size_t OffsetPrivHeight = 0x24cu;

// Pipe A Output CSC registers (Display 13 / ADL-P). Leaves planes, cursor,
// transcoder, DPLL, power wells, and modeset writes completely untouched.
constexpr uint32_t PipeSource = 0x0b3f0653u; // (2880 - 1) << 16 | (1620 - 1)
constexpr uint32_t ColorMode = 0x49028u;
constexpr uint32_t FirstOutputCoefficient = 0x49050u;
constexpr uint32_t LastOutputOffset = 0x4907cu;
constexpr uint32_t EnableOutputCsc = 1u << 30;

inline uint32_t readU32(const uint8_t *p) {
    return static_cast<uint32_t>(p[0]) |
           (static_cast<uint32_t>(p[1]) << 8) |
           (static_cast<uint32_t>(p[2]) << 16) |
           (static_cast<uint32_t>(p[3]) << 24);
}

inline bool matchIOGraphicsUUID(const uint8_t *image, size_t size) {
    if (!image || size < 32u || readU32(image) != 0xfeedfacfu ||
        readU32(image + 4u) != 0x01000007u)
        return false;
    const uint32_t ncmds = readU32(image + 16u);
    const uint32_t sizeofcmds = readU32(image + 20u);
    if (sizeofcmds > size - 32u || ncmds > sizeofcmds / 8u)
        return false;
    const size_t limit = 32u + static_cast<size_t>(sizeofcmds);
    size_t off = 32u;
    bool found = false;
    for (uint32_t i = 0; i < ncmds; ++i) {
        if (off > limit || limit - off < 8u)
            return false;
        const uint32_t cmd = readU32(image + off);
        const uint32_t cmdsize = readU32(image + off + 4u);
        if (cmdsize < 8u || cmdsize > limit - off)
            return false;
        if (cmd == 0x1bu) { // LC_UUID
            if (found || cmdsize != 24u)
                return false;
            for (size_t j = 0; j < 16u; ++j) {
                if (image[off + 8u + j] != IOGraphicsUUID[j])
                    return false;
            }
            found = true;
        }
        off += cmdsize;
    }
    return found && off == limit;
}

inline bool expectedConsoleInfo(uint64_t width, uint64_t height, uint64_t depth,
                                uint64_t pitch, uint64_t base) {
    return width == PanelWidth && height == PanelHeight && depth == PanelDepth &&
           base != 0 && (pitch == LinearRowBytes || pitch == TiledRowBytes);
}

inline bool shouldTriggerOnConsoleOp(unsigned int operation, unsigned int enableScreenOp,
                                     bool hasInfo, bool infoValid,
                                     bool fbMatches, bool shutdownActive) {
    if (!shutdownActive || !fbMatches || operation != enableScreenOp)
        return false;
    // IOFramebuffer::close() invokes setPlatformConsole(this, nullptr, kPEEnableScreen, 0xd).
    return !hasInfo || infoValid;
}

inline bool canZeroRowTails(uint32_t width, uint32_t height, uint32_t bpp,
                            uint32_t rowBytes, size_t mapLen,
                            size_t &activeRowBytes, size_t &tailBytes) {
    activeRowBytes = 0;
    tailBytes = 0;
    if (width != PanelWidth || height != PanelHeight || bpp != PanelBpp)
        return false;
    if (rowBytes != LinearRowBytes && rowBytes != TiledRowBytes)
        return false;
    const size_t active = static_cast<size_t>(width) * static_cast<size_t>(bpp);
    const size_t total = static_cast<size_t>(height) * static_cast<size_t>(rowBytes);
    if (rowBytes <= active || total > mapLen)
        return false;
    activeRowBytes = active;
    tailBytes = static_cast<size_t>(rowBytes) - active;
    return true;
}

inline void zeroRowTails(uint8_t *base, uint32_t height, uint32_t rowBytes,
                         size_t activeRowBytes, size_t tailBytes) {
    if (!base || tailBytes == 0)
        return;
    for (uint32_t y = 0; y < height; ++y) {
        uint8_t *dst = base + static_cast<size_t>(y) * static_cast<size_t>(rowBytes) + activeRowBytes;
        for (size_t i = 0; i < tailBytes; ++i)
            dst[i] = 0u;
    }
}

inline bool activeRgbPanel(uint32_t pipe, uint32_t source, uint32_t link,
                           uint32_t msa, uint32_t color) {
    return pipe != UINT32_MAX && (pipe & 0xc0000000u) == 0xc0000000u &&
           source == PipeSource && link != UINT32_MAX &&
           (link & 0x87000000u) == 0x82000000u &&
           msa != UINT32_MAX && (msa & 0x6u) == 0 && color != UINT32_MAX;
}

template <typename Write>
inline void applyOutputCscBlack(uint32_t color, Write write) {
    for (uint32_t reg = FirstOutputCoefficient; reg <= LastOutputOffset; reg += 4u)
        write(reg, 0u);
    write(ColorMode, color | EnableOutputCsc);
}

inline bool isOutputCscReg(unsigned long reg) {
    const uint32_t r = static_cast<uint32_t>(reg & 0xfffffu);
    return r == ColorMode || (r >= FirstOutputCoefficient && r <= LastOutputOffset);
}

inline uint32_t filterOutputCscWrite(unsigned long reg, uint32_t val, bool latched) {
    if (!latched)
        return val;
    const uint32_t r = static_cast<uint32_t>(reg & 0xfffffu);
    if (r == ColorMode)
        return val | EnableOutputCsc;
    if (r >= FirstOutputCoefficient && r <= LastOutputOffset)
        return 0u;
    return val;
}

// Kernel integration hooks implemented in kern_green.cpp / called from kern_gen11.cpp.
bool shutdownCommittedAndActive();
bool outputCscLatched();
void markOutputCscLatched();
void noteConsoleModeAndBlackout(void *framebuffer, bool beforeModeset);
void noteWsaaAttributeExit(void *framebuffer);
bool applyPipeAOutputCscBlackIfActive(const char *stage);
uint32_t filterPipeAOutputCscWrite(unsigned long reg, uint32_t val);

} // namespace ASUSConsoleShutdown
