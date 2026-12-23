#include "WorkerSleepContract.hpp"
#include <atomic>
#include <thread>
#include <vector>
#include <cassert>
#include <cstdio>
#include <type_traits>
#include <chrono>
using Gate=WorkerSleepContract;
static_assert(!std::is_copy_constructible<Gate::Permit>::value,"permit must not be duplicated");
static_assert(!std::is_copy_constructible<Gate>::value,"gate identity must remain stable");
static_assert(!std::is_convertible<Gate::SleepTicket,Gate::WakeTicket>::value,"sleep and wake proof types differ");
int main(){
 Gate g;assert(!g.enter().valid());assert(!g.initialHardwareReady(false));assert(g.initialHardwareReady(true));
 {auto lease=g.enter();Gate::Permit moved(static_cast<Gate::Permit&&>(lease));assert(!lease.valid() && moved.valid());assert(!lease.reset());assert(moved.reset());assert(g.active()==0);}
 auto p=g.enter();assert(p.valid());auto t=g.close();assert(t.valid());assert(!g.close().valid());assert(!g.enter().valid());assert(!g.acknowledgeDrained(t));assert(!g.beginWake(t).valid());
 assert(!g.engineReady({}));assert(!g.cancelWithoutPowerLoss(t,false));assert(p.reset());assert(!p.reset());assert(g.active()==0);assert(g.acknowledgeDrained(t));assert(!g.acknowledgeDrained(t));assert(g.commitSleep(t));
 auto w=g.beginWake(t);assert(w.valid());assert(g.engineReady(w));assert(g.wakeReturned(w));assert(g.closed());assert(g.displayReady(w));assert(!g.closed());
 // Old S4 accepted an engine-ready event before wake entry. The typed API now
 // has no valid wake ticket until beginWake; an old-cycle ticket is rejected.
 auto newer=g.close();assert(newer.valid());assert(g.acknowledgeDrained(newer));assert(g.commitSleep(newer));assert(!g.engineReady(w));auto nw=g.beginWake(newer);assert(nw.valid());assert(g.wakeReturned(nw));assert(g.displayReady(nw));assert(g.closed());assert(g.engineReady(nw));assert(!g.closed());
 Gate other;assert(other.initialHardwareReady(true));auto ot=other.close();assert(!g.commitSleep(ot));assert(!other.cancelWithoutPowerLoss(newer,true));assert(other.acknowledgeDrained(ot));assert(other.commitSleep(ot));auto ow=other.beginWake(ot);assert(!g.engineReady(ow));assert(!other.engineReady(nw));
 // Cancellation never reopens with an outstanding worker, nor without proof.
 auto busy=g.enter();auto cancelled=g.close();assert(!g.cancelWithoutPowerLoss(cancelled,false));assert(g.cancelWithoutPowerLoss(cancelled,true));assert(!g.completeCancel(cancelled));assert(busy.reset());assert(g.completeCancel(cancelled));assert(!g.closed());assert(!g.beginWake(cancelled).valid());
 // Explicit no-power-loss recovery after a committed transition is supported,
 // conditional on proof from a future verified integration, not message names.
 auto retained=g.close();assert(g.acknowledgeDrained(retained));assert(g.commitSleep(retained));assert(g.cancelWithoutPowerLoss(retained,true));assert(g.completeCancel(retained));
 std::atomic<bool> stop{false};std::atomic<unsigned> inside{0},visits{0},started{0};std::vector<std::thread> workers;
 for(unsigned i=0;i<4;i++)workers.emplace_back([&]{started.fetch_add(1);while(!stop.load()){auto lease=g.enter();if(lease.valid()){inside.fetch_add(1);visits.fetch_add(1);std::this_thread::yield();inside.fetch_sub(1);}else std::this_thread::yield();}});
 while(started.load()!=4)std::this_thread::yield();
 for(unsigned round=0;round<200;round++){
  const auto admittedBefore=visits.load();const auto startDeadline=std::chrono::steady_clock::now()+std::chrono::seconds(5);
  while(visits.load()-admittedBefore<4){assert(std::chrono::steady_clock::now()<startDeadline);std::this_thread::yield();}
  auto cycle=g.close();assert(cycle.valid());const auto deadline=std::chrono::steady_clock::now()+std::chrono::seconds(5);
  while(!g.acknowledgeDrained(cycle)){assert(std::chrono::steady_clock::now()<deadline);std::this_thread::yield();}
  assert(g.active()==0 && inside.load()==0);auto before=visits.load();for(unsigned j=0;j<30;j++)std::this_thread::yield();assert(visits.load()==before);
  if(round%3==0){assert(g.cancelWithoutPowerLoss(cycle,true));assert(g.completeCancel(cycle));}
  else {assert(g.commitSleep(cycle));auto wake=g.beginWake(cycle);assert(wake.valid());assert(g.displayReady(wake));assert(g.wakeReturned(wake));assert(g.closed());assert(g.engineReady(wake));}
 }
 stop=true;for(auto &worker:workers)worker.join();assert(g.active()==0 && visits.load()>=800);
 printf("PASS: early/stale wake rejection, cancellation with outstanding work, exactly-once permit release, and200cycles with4concurrent workers; %u hardware-access stand-ins admitted. No hardware integration.\n",visits.load());
}
