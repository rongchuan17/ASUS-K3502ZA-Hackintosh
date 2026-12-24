#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <initializer_list>
#include <sys/mman.h>

#include "../kernel/source/ASUSVblDelayGuard.hpp"
#include "../kernel/source/ASUSStrandedChannelDiag.hpp"

struct PatchResult {
    uint64_t rdi;
    uint64_t savedSlot;
    uint64_t counter;
    uint64_t skipped;
    uint64_t calleeOk;
};

// Builds a small executable stub matching TimeCriticalDelayTillVBL's exact layout:
//   [0x00..0x34] 53-byte patch (kFindBytes or kReplaceBytes)
//   [0x35..0x4d] 25-byte gap (0x7069b..0x706b3 -> jmp done)
//   [0x4e..]     skip_sleep (0x706b4): sets skipped=1, xor eax,eax, mov rax,-0x40(rbp), jmp done
static uint8_t *buildStub(const uint8_t patch53[53], bool enterAtIncq, bool setOver89) {
    // Wait: allocate RWX page (mprotect RW->RX after write for Apple/macOS safety).
    auto *mem = static_cast<uint8_t *>(
        mmap(nullptr, 4096, PROT_READ | PROT_WRITE, MAP_ANON | MAP_PRIVATE, -1, 0));
    assert(mem != MAP_FAILED);
    memset(mem, 0x90, 4096);

    // Layout:
    //   0x000: entry(PatchResult *out, uint32_t targetLine, uint32_t curDsl, uint32_t usPerLine, uint64_t initRdi)
    //     SysV args: rdi=out, esi=targetLine, edx=curDsl, ecx=usPerLine, r8=initRdi
    //   0x100: patch start (matches 0x70666)
    //   0x135: normal_sleep landing (matches 0x7069b) -> records skipped=0, writes rdi/-0x40(rbp), epilogue
    //   0x14e: skip_sleep landing (matches 0x706b4)   -> records skipped=1, writes 0/-0x40(rbp), epilogue
    //   0x180: epilogue
    uint8_t *p = mem;
    auto emit = [&](std::initializer_list<uint8_t> bs) {
        for (uint8_t b : bs) *p++ = b;
    };
    // Prologue: save rbp + callee-saved + allocate 0x80 local frame (so -0x40(%rbp) is valid)
    emit({0x55, 0x48, 0x89, 0xe5});             // push rbp; mov rsp, rbp
    emit({0x41, 0x57, 0x41, 0x56, 0x41, 0x55, 0x41, 0x54, 0x53}); // push r15..r12, rbx
    emit({0x48, 0x81, 0xec, 0x80, 0x00, 0x00, 0x00}); // sub $0x80, rsp
    // Save PatchResult* in -0x50(%rbp)
    emit({0x48, 0x89, 0x7d, 0xb0});             // mov rdi, -0x50(%rbp)
    // Init -0x40(%rbp) and rdi to initRdi (r8)
    emit({0x4c, 0x89, 0x45, 0xc0});             // mov r8, -0x40(%rbp)
    // Load sentinel values into callee-saved regs (except r14 = usPerLine)
    emit({0x48, 0xbb, 0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77, 0x88}); // movabs rbx
    emit({0x49, 0xbc, 0xaa, 0xbb, 0xcc, 0xdd, 0xee, 0xff, 0x01, 0x02}); // movabs r12
    emit({0x49, 0xbd, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0a}); // movabs r13
    emit({0x49, 0xbf, 0x13, 0x14, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1a}); // movabs r15
    // Set up TimeCriticalDelayTillVBL inputs: r14d = usPerLine (ecx), ecx = curDsl (edx), edx = targetLine (esi), rsi = &out->counter (out+16), rdi = initRdi (r8)
    emit({0x41, 0x89, 0xce});                   // mov ecx, r14d
    emit({0x89, 0xd1});                         // mov edx, ecx
    emit({0x89, 0xf2});                         // mov esi, edx
    emit({0x48, 0x8d, 0x77, 0x10});             // lea 0x10(rdi), rsi
    emit({0x4c, 0x89, 0xc7});                   // mov r8, rdi
    // Set flags for 0x70666: if setOver89, cmp $1, $2 (CF=0,ZF=0 -> ja taken!); else cmp $2, $1 (CF=1 -> ja not taken)
    if (setOver89) {
        emit({0xb8, 0x02, 0x00, 0x00, 0x00});   // mov $2, eax
        emit({0x83, 0xf8, 0x01});               // cmp $1, eax  (2 > 1 -> ja taken)
    } else {
        emit({0xb8, 0x01, 0x00, 0x00, 0x00});   // mov $1, eax
        emit({0x83, 0xf8, 0x02});               // cmp $2, eax  (1 < 2 -> ja not taken)
    }
    // Jump to patch start (0x100) or 0x102 (incq (%rsi))
    uint8_t *jmpFrom = p;
    emit({0xe9, 0, 0, 0, 0});
    int32_t disp = static_cast<int32_t>((0x100 + (enterAtIncq ? 2 : 0)) - (jmpFrom + 5 - mem));
    memcpy(jmpFrom + 1, &disp, 4);

    // Place patch bytes at 0x100
    memcpy(mem + 0x100, patch53, 53);
    // For kFindBytes negative control, neutralize `incq 0xe68e0(%rip)` at offset 0x13 (7 bytes) with NOPs
    // so it doesn't fault on unmapped address in userspace while keeping arithmetic 100% identical!
    if (patch53 == ASUSVblDelayGuard::kFindBytes) {
        memset(mem + 0x100 + 0x13, 0x90, 7);
    }

    // 0x135 (normal_sleep, corresponds to 0x7069b):
    p = mem + 0x135;
    emit({0x48, 0x8b, 0x45, 0xb0});             // mov -0x50(rbp), rax (out)
    emit({0x48, 0x89, 0x38});                   // mov rdi, (rax)       (out->rdi)
    emit({0x48, 0xc7, 0x40, 0x18, 0, 0, 0, 0}); // movq $0, 0x18(rax)   (out->skipped = 0)
    uint8_t *jmpNorm = p;
    emit({0xeb, 0});
    jmpNorm[1] = static_cast<uint8_t>((mem + 0x180) - (jmpNorm + 2));

    // 0x14e (skip_sleep, corresponds to 0x706b4):
    p = mem + 0x14e;
    emit({0x31, 0xc0});                         // xor eax, eax
    emit({0x48, 0x89, 0x45, 0xc0});             // mov rax, -0x40(rbp)
    emit({0x48, 0x8b, 0x45, 0xb0});             // mov -0x50(rbp), rax (out)
    emit({0x48, 0xc7, 0x00, 0, 0, 0, 0});       // movq $0, (rax)       (out->rdi = 0)
    emit({0x48, 0xc7, 0x40, 0x18, 1, 0, 0, 0}); // movq $1, 0x18(rax)   (out->skipped = 1)
    uint8_t *jmpSkip = p;
    emit({0xeb, 0});
    jmpSkip[1] = static_cast<uint8_t>((mem + 0x180) - (jmpSkip + 2));

    // 0x180 (epilogue): save -0x40(rbp) -> out->savedSlot, check callee-saved regs (rbx, r12, r13, r15)
    p = mem + 0x180;
    emit({0x48, 0x8b, 0x45, 0xb0});
    emit({0x48, 0x8b, 0x4d, 0xc0});
    emit({0x48, 0x89, 0x48, 0x08});
    emit({0x48, 0xc7, 0x40, 0x20, 0, 0, 0, 0});
    uint8_t *jnes[4];
    const uint8_t sents[4][8] = {
        {0x11,0x22,0x33,0x44,0x55,0x66,0x77,0x88},
        {0xaa,0xbb,0xcc,0xdd,0xee,0xff,0x01,0x02},
        {0x03,0x04,0x05,0x06,0x07,0x08,0x09,0x0a},
        {0x13,0x14,0x15,0x16,0x17,0x18,0x19,0x1a},
    };
    const uint8_t cmps[4][3] = {
        {0x48,0x39,0xd3}, {0x49,0x39,0xd4}, {0x49,0x39,0xd5}, {0x49,0x39,0xd7},
    };
    for (int i = 0; i < 4; ++i) {
        emit({0x48, 0xba});
        for (uint8_t b : sents[i]) *p++ = b;
        for (uint8_t b : cmps[i]) *p++ = b;
        jnes[i] = p;
        emit({0x75, 0});
    }
    emit({0x48, 0xc7, 0x40, 0x20, 1, 0, 0, 0});
    uint8_t *failLabel = p;
    for (int i = 0; i < 4; ++i) jnes[i][1] = static_cast<uint8_t>(failLabel - (jnes[i] + 2));
    emit({0x48, 0x81, 0xc4, 0x80, 0x00, 0x00, 0x00});
    emit({0x5b, 0x41, 0x5c, 0x41, 0x5d, 0x41, 0x5e, 0x41, 0x5f});
    emit({0x5d, 0xc3});

    assert(mprotect(mem, 4096, PROT_READ | PROT_EXEC) == 0);
    return mem;
}

using StubFn = void (*)(PatchResult *, uint32_t, uint32_t, uint32_t, uint64_t);

static PatchResult runPatch(const uint8_t patch53[53], uint32_t target, uint32_t dsl,
                            uint32_t usPerLine, bool enterAtIncq = false,
                            bool over89 = false, uint64_t initRdi = 0) {
    uint8_t *stub = buildStub(patch53, enterAtIncq, over89);
    PatchResult res{};
    reinterpret_cast<StubFn>(stub)(&res, target, dsl, usPerLine, initRdi);
    munmap(stub, 4096);
    return res;
}

int main() {
    using namespace ASUSVblDelayGuard;
    // 1. Negative control: original 259 bytes underflow when curDsl > targetLine!
    {
        auto bad1 = runPatch(kFindBytes, 3300, 0x1fff, 5);
        assert(bad1.skipped == 0 && bad1.rdi > 3000000000ULL);
        auto bad2 = runPatch(kFindBytes, 3300, 3301, 5);
        assert(bad2.skipped == 0 && bad2.rdi > 3000000000ULL);
        std::printf("CONTROL_259_UNDERFLOW_REPRODUCED dsl=0x1fff -> %llu us (~%.1f min), dsl=target+1 -> %llu us (~%.1f min)\n",
                    static_cast<unsigned long long>(bad1.rdi), bad1.rdi / 6e7,
                    static_cast<unsigned long long>(bad2.rdi), bad2.rdi / 6e7);
    }

    // 2. Verify 260 replacement machine code against Policy across all edge cases.
    struct Case {
        const char *name;
        uint32_t target, dsl, usPerLine;
        bool enterAtIncq, over89;
        uint64_t initRdi;
        bool expectRun;
        uint64_t expectRdi;
        uint64_t expectCnt;
    };
    const Case cases[] = {
        {"dsl=0x1fff underflow",      3300, 0x1fff, 5,       false, false, 0,      false, 0,     1},
        {"dsl=target+1 underflow",    3300, 3301,   5,       false, false, 0,      false, 0,     1},
        {"dsl==target zero",          3300, 3300,   5,       false, false, 0,      false, 0,     1},
        {"32-bit mul overflow",       1620, 0,      5000000, false, false, 0,      false, 0,     1},
        {"usPerLine==0",              1620, 100,    0,       false, false, 0,      false, 0,     1},
        {"over 25ms cap (30000)",     5000, 0,      6,       false, false, 0,      false, 0,     1},
        {"just over cap (25001)",     25001,0,      1,       false, false, 0,      false, 0,     1},
        {"exact cap (25000)",         2500, 0,      10,      false, false, 0,      true,  20000, 1},
        {"normal 120Hz",              1620, 500,    5,       false, false, 0,      true,  4480,  1},
        {"normal 60Hz",               1620, 100,    10,      false, false, 0,      true,  12160, 1},
        {"normal 60Hz full",          1680, 0,      10,      false, false, 0,      true,  13440, 1},
        {"min positive (1us)",        1,    0,      1,       false, false, 0,      true,  1,     1},
        {"enter at 0x70668",          1620, 620,    5,       true,  true,  0,      true,  4000,  1},
        {"active>89% skip",           1620, 1500,   5,       false, true,  999999, false, 0,     0},
    };
    for (const auto &c : cases) {
        auto r = runPatch(kReplaceBytes, c.target, c.dsl, c.usPerLine, c.enterAtIncq, c.over89, c.initRdi);
        assert(r.calleeOk == 1);
        assert(r.counter == c.expectCnt);
        assert((r.skipped == 0) == c.expectRun);
        assert(r.rdi == c.expectRdi);
        assert(r.savedSlot == c.expectRdi);

        uint32_t sw = 0;
        const bool swRun = Policy::computeClampedSleepUs(
            c.target, c.dsl, c.usPerLine, (!c.enterAtIncq && c.over89), &sw);
        assert(swRun == c.expectRun && sw == c.expectRdi);
        std::printf("  PASS %-25s -> run=%d sleep=%llu us cnt=%llu calleeOk=%llu\n",
                    c.name, !r.skipped, static_cast<unsigned long long>(r.rdi),
                    static_cast<unsigned long long>(r.counter),
                    static_cast<unsigned long long>(r.calleeOk));
    }

    // 3. Fuzz comparePolicy vs actual x86-64 bytes for corner values.
    const uint32_t dsls[] = {0, 1, 100, 1619, 1620, 1621, 3299, 3300, 3301, 4096, 8190, 8191};
    const uint32_t tgts[] = {0, 1, 1620, 3300, 8191};
    const uint32_t uss[] = {0, 1, 5, 10, 1000, 0x100000};
    for (uint32_t t : tgts) {
        for (uint32_t d : dsls) {
            for (uint32_t u : uss) {
                uint32_t sw = 0;
                bool swRun = Policy::computeClampedSleepUs(t, d, u, false, &sw);
                auto r = runPatch(kReplaceBytes, t, d, u);
                assert(r.calleeOk == 1);
                assert((r.skipped == 0) == swRun && r.rdi == sw && r.rdi <= 20000u);
            }
        }
    }

    // 4. Policy::validParams checks.
    assert(!Policy::validParams(0, 1620));
    assert(!Policy::validParams(-60, 1620));
    assert(!Policy::validParams(1001, 1620));
    assert(!Policy::validParams(60, 0));
    assert(Policy::validParams(60, 1620));
    assert(Policy::validParams(120, 1620));
    assert(Policy::validParams(1, 1));
    assert(Policy::validParams(1000, 2160));

    // 5. P1 ASUSStrandedChannelDiag ABI & all-channel log throttling (idx 7, 32, 39).
    static_assert(sizeof(ASUSStrandedChannelDiag::Observation) == 80);
    static_assert(sizeof(ASUSStrandedChannelDiag::State) == 1344);
    assert(ASUSStrandedChannelDiag::shouldLogNullTimeout(7, 10000000000ULL));
    assert(!ASUSStrandedChannelDiag::shouldLogNullTimeout(7, 10500000000ULL)); // throttled <2s
    assert(ASUSStrandedChannelDiag::shouldLogNullTimeout(32, 10500000000ULL));
    assert(ASUSStrandedChannelDiag::shouldLogNullTimeout(39, 10500000000ULL));
    assert(ASUSStrandedChannelDiag::shouldLogNullTimeout(7, 12500000000ULL));  // allowed >=2s
    // Exhaust cap (64/boot)
    uint64_t ts = 20000000000ULL;
    uint32_t emitted = 4;
    for (int i = 0; i < 100; ++i, ts += 3000000000ULL) {
        if (ASUSStrandedChannelDiag::shouldLogNullTimeout(i % 64, ts)) ++emitted;
    }
    assert(emitted == 64u);
    assert(!ASUSStrandedChannelDiag::shouldLogNullTimeout(7, ts + 99000000000ULL));

    std::printf("TEST_VBL_GUARD_AND_P1_DIAG_ALL_PASS\n");
    return 0;
}
