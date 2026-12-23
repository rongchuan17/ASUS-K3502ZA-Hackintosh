// ASUS K3502ZA only; preserve the previously validated wake/button configuration.
#pragma once
namespace K3502ZAS0ixDefaults {
constexpr bool EcWake = true;
constexpr bool PowerButtonWake = true;
constexpr bool PowerButtonSleep = true;
constexpr unsigned int EcGpe = 0x6e;
constexpr char Profile[] = "K3502ZA-20261122-builtin-v1";
}
