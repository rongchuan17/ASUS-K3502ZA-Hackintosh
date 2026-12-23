#include <cstdint>
#include <cstring>
#include <cstdlib>
#include <cassert>
#include <map>
#include <string>
#include <iostream>
#include "graphics/source/K3502ZADefaults.hpp"
#include "s0ix/S0ixStandby/K3502ZADefaults.hpp"
static std::map<std::string,std::string> args;
bool checkKernelArgument(const char*n){return args.count(n);}
bool PE_parse_boot_argn(const char*n,void*out,int len){auto i=args.find(n);if(i==args.end())return false;if(std::string(n)=="ngreen-dmc"){std::strncpy((char*)out,i->second.c_str(),len);((char*)out)[len-1]=0;}else{uint32_t v=std::strtoul(i->second.c_str(),nullptr,0);std::memcpy(out,&v,len<4?len:4);}return true;}
size_t strlcpy(char*d,const char*s,size_t n){if(n){std::strncpy(d,s,n);d[n-1]=0;}return std::strlen(s);}

namespace baseline {
static uint32_t gTopoSs = 12, gTopoL3 = 8;
static bool gTopoParsed=false;
static bool asusPanelEnabled() {
	return checkKernelArgument("-ngreenasuspanel");
}
static bool asusAuxBacklightEnabled() {
    return asusPanelEnabled() && checkKernelArgument("-ngreentglwithgfx") &&
        checkKernelArgument("-ngreenasusauxbl");
}
static int getV142SubmitBlitMode() {
	int parsed = 0;
	if (PE_parse_boot_argn("ngreenV142", &parsed, sizeof(parsed))) {
		return parsed;
	}

	if (checkKernelArgument("-ngreenV142orig"))
		return 3;
	if (checkKernelArgument("-ngreenV142pass"))
		return 2;
	if (checkKernelArgument("-ngreenV142ok"))
		return 1;
	if (checkKernelArgument("-ngreenV142hardunsupported"))
		return 0;
	if (checkKernelArgument("-ngreenV142unsupported"))
		return 1;

	// V170: RPL (and any non-TGL spoof) cannot execute the TGL-format 3D blit commands that
	// the original IGAccelBlit::submitBlit generates — the RCS EU stalls indefinitely
	// (INSTDONE=0xfffffffe, bit-0 stuck) causing an infinite hangcheck→reset→retry loop
	// that kills WindowServer within 120 s. Default to mode 1 (return 0 = success, no-op)
	// so the compositor initialises without hanging. Real TGL hardware still uses mode 3.
	// Override with -ngreenV142orig or ngreenV142=3 to restore original blit submission.
	return 1;
}
static bool xeFixEnabled() {
	static int v = -1;
	if (v < 0) v = checkKernelArgument("-ngreenxefix") ? 1 : 0;
	return v == 1;
}
static void xeTopoArgs() {
	if (gTopoParsed) return;
	gTopoParsed = true;
	uint32_t eu = 0, l3 = 0;
	if (PE_parse_boot_argn("ngreen-eu", &eu, sizeof(eu)) && (eu == 48 || eu == 64 || eu == 80 || eu == 96)) gTopoSs = eu / 8;
	if (PE_parse_boot_argn("ngreen-l3", &l3, sizeof(l3)) && l3 >= 2 && l3 <= 16 && !(l3 & 1)) gTopoL3 = l3;
}
std::string dmc(){char dmcArg[16] = {};
	PE_parse_boot_argn("ngreen-dmc", dmcArg, sizeof(dmcArg));return dmcArg;}
}

namespace candidate {
static uint32_t gTopoSs = K3502ZADefaults::ExecutionUnits / 8, gTopoL3 = K3502ZADefaults::L3Banks;
static bool gTopoParsed=false;
static bool asusPanelEnabled() {
	return K3502ZADefaults::AsusPanel;
}
static bool asusAuxBacklightEnabled() {
    return asusPanelEnabled() && K3502ZADefaults::TglWithGraphics &&
        K3502ZADefaults::AsusAuxBacklight;
}
static int getV142SubmitBlitMode() {
	int parsed = 0;
	if (PE_parse_boot_argn("ngreenV142", &parsed, sizeof(parsed))) {
		return parsed;
	}

	if (checkKernelArgument("-ngreenV142orig"))
		return 3;
	if (checkKernelArgument("-ngreenV142pass"))
		return 2;
	if (checkKernelArgument("-ngreenV142ok"))
		return 1;
	if (checkKernelArgument("-ngreenV142hardunsupported"))
		return 0;
	if (checkKernelArgument("-ngreenV142unsupported"))
		return 1;

	// V170: RPL (and any non-TGL spoof) cannot execute the TGL-format 3D blit commands that
	// the original IGAccelBlit::submitBlit generates — the RCS EU stalls indefinitely
	// (INSTDONE=0xfffffffe, bit-0 stuck) causing an infinite hangcheck→reset→retry loop
	// that kills WindowServer within 120 s. Default to mode 1 (return 0 = success, no-op)
	// so the compositor initialises without hanging. Real TGL hardware still uses mode 3.
	// K3502ZA defaults to the already-tested original blit mode 3; explicit overrides remain supported.
	return K3502ZADefaults::SubmitBlitMode;
}
static bool xeFixEnabled() {
	static int v = -1;
	if (v < 0) v = K3502ZADefaults::XeFix ? 1 : 0;
	return v == 1;
}
static void xeTopoArgs() {
	if (gTopoParsed) return;
	gTopoParsed = true;
	uint32_t eu = 0, l3 = 0;
	if (PE_parse_boot_argn("ngreen-eu", &eu, sizeof(eu)) && (eu == 48 || eu == 64 || eu == 80 || eu == 96)) gTopoSs = eu / 8;
	if (PE_parse_boot_argn("ngreen-l3", &l3, sizeof(l3)) && l3 >= 2 && l3 <= 16 && !(l3 & 1)) gTopoL3 = l3;
}
std::string dmc(){char dmcArg[16] = {};
	strlcpy(dmcArg, K3502ZADefaults::Dmc, sizeof(dmcArg));
	PE_parse_boot_argn("ngreen-dmc", dmcArg, sizeof(dmcArg));return dmcArg;}
}
namespace oldS0ix{ bool bootArg(const char*n){return checkKernelArgument(n);} struct Driver{bool ecWake=false,powerButtonWake=false;uint32_t ecGpe=0;const char*ecGpeFrom="";
void load(){ecWake = bootArg("-s0ixecwake");powerButtonWake = bootArg("-s0ixpwrbtnwake");}
void find(){uint32_t forced = 0;
	if (PE_parse_boot_argn("s0ixecgpe", &forced, sizeof(forced)) && forced < 0x100) {
		ecGpe = forced;
		ecGpeFrom = "s0ixecgpe";
		return;
	}
	}
};}
namespace newS0ix{ bool bootArg(const char*n){return checkKernelArgument(n);} struct Driver{bool ecWake=false,powerButtonWake=false;uint32_t ecGpe=0;const char*ecGpeFrom="";
void load(){ecWake = K3502ZAS0ixDefaults::EcWake;powerButtonWake = K3502ZAS0ixDefaults::PowerButtonWake;}
void find(){uint32_t forced = K3502ZAS0ixDefaults::EcGpe;
	const bool overridden = PE_parse_boot_argn("s0ixecgpe", &forced, sizeof(forced));
	if (forced < 0x100) {
		ecGpe = forced;
		ecGpeFrom = overridden ? "s0ixecgpe" : K3502ZAS0ixDefaults::Profile;
		return;
	}
	}
};}
int main(){
args["-ngreenasusdiag"]="1";
args["-ngreenasuspanel"]="1";
args["-ngreentglwithgfx"]="1";
args["ngreen-dmc"]="adlp";
args["-ngreenv189"]="1";
args["-ngreenkeepefi"]="1";
args["-ngreenxefix"]="1";
args["-ngreenfixbootmode"]="1";
args["ngreenSched"]="4";
args["ngreenV142"]="3";
args["ngreen-eu"]="80";
args["ngreen-l3"]="6";
args["-ngreennoblr"]="1";
args["-ngreenasusauxbl"]="1";
args["-ngreenasusnvramfix"]="1";
args["-ngreenasuscursorarb"]="1";
args["-ngreenasuslinearcursor"]="1";
args["-ngreenasusd13tc"]="1";
args["-ngreenasusbcslegacy"]="1";
args["-ngreenasusfbtdivguard"]="1";
args["-ngreenfbdpms"]="1";
args["-ngreenasusedpwake"]="1";
args["-ngreenasusedphbr3"]="1";
args["-ngreenasusedphbr2restore"]="1";
args["-ngreenasusedprateselect"]="1";
args["-ngreenasusedpdpll"]="1";
args["-ngreenasusedpphy"]="1";
args["-ngreenasusedptransport"]="1";
args["-ngreenasusedpplanehold"]="1";
args["-ngreenhdawake"]="1";
args["-ngreenfbintrguard"]="1";
args["-s0ixecwake"]="1";
args["s0ixecgpe"]="0x6e";
args["-s0ixpwrbtnwake"]="1";
args["-s0ixpwrbtnsleep"]="1";
baseline::xeTopoArgs();
const auto eu=baseline::gTopoSs,l3=baseline::gTopoL3;
const int mode=baseline::getV142SubmitBlitMode();const auto dmc=baseline::dmc();
assert(baseline::asusPanelEnabled()&&baseline::asusAuxBacklightEnabled()&&baseline::xeFixEnabled());
oldS0ix::Driver old;old.load();old.find();assert(old.ecWake&&old.powerButtonWake&&old.ecGpe==0x6e);
args.clear();candidate::xeTopoArgs();
assert(candidate::gTopoSs==eu&&candidate::gTopoL3==l3);
assert(candidate::getV142SubmitBlitMode()==mode&&candidate::dmc()==dmc);
assert(candidate::asusPanelEnabled()&&candidate::asusAuxBacklightEnabled()&&candidate::xeFixEnabled());
newS0ix::Driver newer;newer.load();newer.find();assert(newer.ecWake==old.ecWake&&newer.powerButtonWake==old.powerButtonWake&&newer.ecGpe==old.ecGpe);
args["ngreenV142"]="1";assert(candidate::getV142SubmitBlitMode()==1);
args["ngreen-dmc"]="skip";assert(candidate::dmc()=="skip");
args["ngreen-eu"]="64";args["ngreen-l3"]="4";candidate::gTopoParsed=false;candidate::xeTopoArgs();assert(candidate::gTopoSs==8&&candidate::gTopoL3==4);
args["s0ixecgpe"]="0x6d";newer.find();assert(newer.ecGpe==0x6d);
std::cout<<"PASS: old boot arguments and new empty-argument defaults select the same graphics/topology/DMC/blit/EC/power-wake policy; explicit numeric overrides still work.\n";
}
