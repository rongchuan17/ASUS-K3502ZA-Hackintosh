#pragma once
#include <stdint.h>

// Pure policy shared by the driver and host-side fault-injection tests.
// The backend only exposes the audited factory preset interface, never EC I/O.
namespace K35Fan {
enum Result : uint32_t {
    Ok, AlreadyPerformance, NoLease, InvalidDuration, Busy, ReadFailed,
    WriteFailed, VerifyFailed, ExternalChange, RestoreFailed
};
inline const char *resultName(Result r) {
    switch (r) {
        case Ok: return "ok";
        case AlreadyPerformance: return "already-performance";
        case NoLease: return "no-lease";
        case InvalidDuration: return "duration-must-be-30-to-600-awake-seconds";
        case Busy: return "lease-already-active";
        case ReadFailed: return "profile-read-failed";
        case WriteFailed: return "profile-write-failed";
        case VerifyFailed: return "profile-readback-mismatch";
        case ExternalChange: return "external-profile-change-preserved";
        case RestoreFailed: return "restore-not-confirmed";
    }
    return "unknown";
}

template<class Backend> class Lease {
public:
    static constexpr uint32_t Performance = 2; // VivoBook WMI 0x00110019, not ROG 0x00110018.
    bool active = false;
    uint32_t original = 0;
    uint64_t deadline = 0;

    Result restore(Backend &b) {
        if (!active) return NoLease;
        uint32_t current = 0;
        if (!b.readMode(current) || current > 2) return ReadFailed;
        if (current != Performance) {
            active = false;
            deadline = 0;
            return ExternalChange; // Do not overwrite another controller's selection.
        }
        bool wrote = b.writeMode(original);
        uint32_t after = 0;
        bool read = b.readMode(after);
        if (wrote && read && after == original) {
            active = false;
            deadline = 0;
            return Ok;
        }
        // A failed setter can still have changed the firmware. Accept the
        // original field being back, but keep the error visible to callers.
        if (read && after == original) {
            active = false;
            deadline = 0;
        }
        return RestoreFailed;
    }

    Result begin(Backend &b, uint32_t seconds, uint64_t now) {
        if (seconds < 30 || seconds > 600) return InvalidDuration;
        if (active) return Busy;
        const Result result = begin(b);
        if (active) {
            // Retry ambiguous failures immediately instead of waiting for expiry.
            deadline = result == Ok ? now + uint64_t(seconds) * 1000000000ULL : now;
        }
        return result;
    }

    // The caller ends this lease on Auto, a target change or a power transition.
    Result begin(Backend &b) {
        if (active) return Busy;
        uint32_t current = 0;
        if (!b.readMode(current) || current > 2) return ReadFailed;
        if (current == Performance) return AlreadyPerformance;
        original = current;
        active = true; // Record recovery state BEFORE any write can partially succeed.
        bool wrote = b.writeMode(Performance);
        uint32_t after = 0;
        bool read = b.readMode(after);
        if (wrote && read && after == Performance) return Ok;
        if (read && after <= 2 && after != Performance) {
            active = false;
            deadline = 0;
            return wrote ? VerifyFailed : WriteFailed;
        }
        // On an ambiguous/partial failure, attempt recovery immediately.
        // Keep the saved original when the caller still needs to retry.
        (void)restore(b);
        return wrote ? VerifyFailed : WriteFailed;
    }

    bool expired(uint64_t now) const { return active && now >= deadline; }
    uint32_t remaining(uint64_t now) const {
        if (!active || now >= deadline) return 0;
        return uint32_t((deadline - now + 999999999ULL) / 1000000000ULL);
    }
};
}
