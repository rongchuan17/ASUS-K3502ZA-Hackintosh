// All IO is replaced by this plain CPU model. Subjects are extracted verbatim.
#include <cstdio>
#include <cassert>
#include <array>
#include <cstdint>
#include <vector>
#include "ASUSCcsRestoreCheck.hpp"
#include "ASUSResetPendingReplay.hpp"
constexpr uint32_t addr=0x40005000u, other=0x40009000u, bad=UINT32_MAX;
enum class Mode { Normal, Late, Drop, Zero, Other, Invalid, OtherAfter, InvalidAfter, RetryOther, RetryBad };
struct Device {
    Mode mode=Mode::Normal;
    uint32_t hws=0, rcu=1, enable=1, def=0, writes=0, reads=0;
    uint32_t reg=0x1a080u;
    bool masked=false;
    std::vector<std::pair<uint32_t,uint32_t>> history;
} m;
uint32_t def(void*,uint32_t reg) {return reg==m.reg?m.def:0;}
auto gRecGetDef=&def;
uint32_t kXeRecEx[]={0x14800u};
uint32_t xeRecReg(uint8_t*,uint64_t i){return i?uint32_t(0x2000+i*4):m.reg;}
bool xeRecMasked(uint8_t*,uint64_t i){return i?i==2:m.masked;}
uint32_t xeRecCcsOn(void*){return m.enable;}
void xeRecWr(volatile uint8_t*,uint32_t reg,uint32_t v) {
    m.history.push_back({reg,v});
    if(reg!=m.reg)return;
    ++m.writes;
    if(m.mode==Mode::Normal||(m.mode==Mode::Drop&&m.writes==2))m.hws=v;
    if(m.writes==2&&m.mode==Mode::RetryOther)m.hws=other;
    if(m.writes==2&&m.mode==Mode::RetryBad)m.hws=bad;
}
uint32_t xeRecRd(volatile uint8_t*,uint32_t r){
    if(r==kXeRecEx[0])return m.rcu;
    assert(r==m.reg);
    ++m.reads;
    if(m.mode==Mode::Late&&m.reads==2)m.hws=addr;
    if(m.mode==Mode::Other||(m.mode==Mode::OtherAfter&&m.reads==2))m.hws=other;
    if(m.mode==Mode::Invalid||(m.mode==Mode::InvalidAfter&&m.reads==2))m.hws=bad;
    return m.hws;
}
#include "subjects.inc"
int main() {
 using namespace ASUSCcsRestoreCheck;
 using ASUSResetPendingReplay::ResetClass;
 const uint32_t expected[]={Match,Delayed,Repaired,StillZero,Mismatch,Invalid,Mismatch,Invalid,RetryMismatch,RetryInvalid};
 uint64_t trials=0,extra=0;
 for(int i=0;i<10;i++)
 for(unsigned bits=0;bits<256;bits++)
 for(uint32_t pre:{addr,0u,bad,addr+1u})
 for(uint32_t post:{0u,addr,bad})
 for(uint32_t defv:{0u,addr,other})
 for(uint32_t rcu:{0u,1u,bad}) {
  ++trials;
  bool ok=bits&1, confirmed=bits&2, enabled=bits&4, masked=bits&8;
  int own=(bits>>4)&1;
  auto cls=confirmed?ResetClass::ConfirmedReset:((bits&32)?ResetClass::KickOnly:ResetClass::Unknown);
  Device start;
  start.mode=Mode(i);start.rcu=rcu;start.def=defv;start.enable=enabled;
  start.masked=masked;start.reg=own?0x2080u:((bits&64)?0x1a080u:0x1a084u);
  uint64_t sn=(bits&128)?4:1;
  m=start;
  orig::run(pre,post,ok,cls,own,sn);
  const auto base=m;
  m=start;
  auto result=lab::run(pre,post,ok,cls,own,sn);
  const bool eligible=ok&&pre==addr&&!post&&confirmed&&enabled&&!masked&&!own&&start.reg==0x1a080u&&rcu==1&&defv!=other;
  const bool retry=eligible&&(i==2||i==3||i==8||i==9);
  if(eligible)assert(result==expected[i]);
  if(result!=NotChecked&&!eligible)assert(result==Unqualified);
  assert(m.history.size()==base.history.size()+unsigned(retry));
  for(size_t j=0;j<base.history.size();j++)assert(m.history[j]==base.history[j]);
  if(retry){
    ++extra;
    assert(m.writes==2&&m.reads==3&&m.history.back()==std::make_pair(m.reg,addr));
    if(i==2)assert(base.hws==0&&m.hws==addr);
  }
  if(!own&&sn==4&&defv==0&&rcu==1&&bits==199&&pre==addr&&!post)
   printf("case %d result=%u oldWrites=%u newWrites=%u stateMatches=%d\n",i,result,base.writes,m.writes,m.hws==addr);
 }
 assert(trials==276480 && extra>0);
 assert(!validMode(bad,1)&&!validMode(bad,0)&&validMode(1,1)&&validMode(0,0));
 printf("PASS cases=%llu extraWrites=%llu\n",trials,extra);
}
