// ASUS K3502ZA only. Values preserve the working 2026-11-21 configuration.
// These replace REQUIRED boot switches; unselected experimental paths stay off.
// Use the original kext + original config for rollback; do not use on other PCs.
#pragma once
namespace K3502ZADefaults {
constexpr bool AsusDiag = true; // -ngreenasusdiag
constexpr bool AsusPanel = true; // -ngreenasuspanel
constexpr bool TglWithGraphics = true; // -ngreentglwithgfx
constexpr bool V189 = true; // -ngreenv189
constexpr bool KeepEfi = true; // -ngreenkeepefi
constexpr bool XeFix = true; // -ngreenxefix
constexpr bool FixBootMode = true; // -ngreenfixbootmode
constexpr bool NoPwmBacklightRestore = true; // -ngreennoblr
constexpr bool AsusAuxBacklight = true; // -ngreenasusauxbl
constexpr bool AsusNvramFix = true; // -ngreenasusnvramfix
constexpr bool CursorArbitration = true; // -ngreenasuscursorarb
constexpr bool LinearCursor = true; // -ngreenasuslinearcursor
constexpr bool Display13Transcoder = true; // -ngreenasusd13tc
constexpr bool BcsLegacyCopy = true; // -ngreenasusbcslegacy
constexpr bool FramebufferTimingDivideGuard = true; // -ngreenasusfbtdivguard
constexpr bool NativeFramebufferDpms = true; // -ngreenfbdpms
constexpr bool EdpWake = true; // -ngreenasusedpwake
constexpr bool EdpHbr3Gate = true; // -ngreenasusedphbr3
constexpr bool EdpHbr2Restore = true; // -ngreenasusedphbr2restore
constexpr bool EdpRateSelect = true; // -ngreenasusedprateselect
constexpr bool EdpDpll = true; // -ngreenasusedpdpll
constexpr bool EdpPhy = true; // -ngreenasusedpphy
constexpr bool EdpTransport = true; // -ngreenasusedptransport
constexpr bool EdpPlaneHold = true; // -ngreenasusedpplanehold
constexpr bool HdaWake = true; // -ngreenhdawake
constexpr bool FramebufferInterruptGuard = true; // -ngreenfbintrguard
constexpr int Scheduler = 4;
constexpr int SubmitBlitMode = 3;
constexpr unsigned int ExecutionUnits = 80;
constexpr unsigned int L3Banks = 6;
constexpr char Dmc[] = "adlp";
constexpr char Profile[] = "K3502ZA-20261122-builtin-v1";
}
