#pragma once
#include <stdint.h>

// Offline contract core, NOT linked into a kext. No hardware/IOKit/timers.
// A serialized PM owner must supply verified event ordering and power proofs.
class WorkerSleepContract {
    static constexpr uint64_t Closed=1ULL<<63,Count=0xffff,ModeMask=7ULL<<16;
    static constexpr uint64_t Engine=1ULL<<19,Display=1ULL<<20,Returned=1ULL<<21,Ready=Engine|Display|Returned;
    static constexpr uint32_t MaxEpoch=0x7fffffff;
    enum Mode:uint64_t {Active=0,Closing=1,Drained=2,Sleeping=3,Waking=4,Cancelling=5,Fault=6};
    uint64_t word=Closed|(Drained<<16);
    static uint32_t generation(uint64_t s){return uint32_t((s>>32)&MaxEpoch);}
    static Mode mode(uint64_t s){return Mode((s&ModeMask)>>16);}
    bool change(uint64_t &old,uint64_t value){return __atomic_compare_exchange_n(&word,&old,value,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE);}
    bool transition(uint32_t e,Mode from,Mode to,bool requireEmpty){
        auto s=state();
        do {
            if(!e || generation(s)!=e || mode(s)!=from || (requireEmpty && (s&Count)))return false;
        }while(!change(s,(s&~(ModeMask|Ready))|(uint64_t(to)<<16)));
        return true;
    }
    bool mark(uint32_t e,uint64_t bit){
        auto s=state();
        do {
            if(!e || generation(s)!=e || mode(s)!=Waking || (s&Count))return false;
            uint64_t next=s|bit;
            if((next&Ready)==Ready)next&=~(Closed|ModeMask|Ready);
            if(change(s,next))return true;
        }while(true);
    }
    void leave(){
        auto s=state();do {if(!(s&Count))return;}while(!change(s,s-1));
    }
public:
    class SleepTicket {friend class WorkerSleepContract;const WorkerSleepContract *owner=nullptr;uint32_t e=0;SleepTicket(const WorkerSleepContract *o,uint32_t n):owner(o),e(n){}public:SleepTicket()=default;bool valid()const{return owner && e!=0;}};
    class WakeTicket {friend class WorkerSleepContract;const WorkerSleepContract *owner=nullptr;uint32_t e=0;WakeTicket(const WorkerSleepContract *o,uint32_t n):owner(o),e(n){}public:WakeTicket()=default;bool valid()const{return owner && e!=0;}};
    WorkerSleepContract()=default;
    WorkerSleepContract(const WorkerSleepContract&)=delete;
    WorkerSleepContract&operator=(const WorkerSleepContract&)=delete;
    class Permit {
        friend class WorkerSleepContract;WorkerSleepContract *owner=nullptr;
    public:
        Permit()=default;Permit(const Permit&)=delete;Permit&operator=(const Permit&)=delete;
        Permit(Permit&&p):owner(p.owner){p.owner=nullptr;}
        ~Permit(){reset();}
        bool valid()const{return owner!=nullptr;}
        bool reset(){if(!owner)return false;auto *o=owner;owner=nullptr;o->leave();return true;}
    };
    uint64_t state()const{return __atomic_load_n(&word,__ATOMIC_ACQUIRE);}
    uint32_t active()const{return uint32_t(state()&Count);}
    bool closed()const{return (state()&Closed)!=0;}
    bool initialHardwareReady(bool verified){
        if(!verified)return false;uint64_t expected=Closed|(Drained<<16);return change(expected,0);
    }
    Permit enter(){
        Permit p;auto s=state();
        while(!(s&Closed) && mode(s)==Active && (s&Count)!=Count){if(change(s,s+1)){p.owner=this;break;}}
        return p;
    }
    SleepTicket close(){
        auto s=state();
        do {
            if(mode(s)!=Active || (s&Closed))return {};
            const auto e=generation(s);
            if(e==MaxEpoch){if(change(s,Closed|(uint64_t(e)<<32)|(Fault<<16)|(s&Count)))return {};continue;}
            const auto next=Closed|(uint64_t(e+1)<<32)|(Closing<<16)|(s&Count);
            if(change(s,next))return SleepTicket(this,e+1);
        }while(true);
    }
    // No waits or force-open-on-timeout; a caller must not acknowledge drainage
    // to PM unless this succeeds, and must prove PM cannot power down early.
    bool acknowledgeDrained(SleepTicket t){return t.owner==this && transition(t.e,Closing,Drained,true);}
    bool commitSleep(SleepTicket t){return t.owner==this && transition(t.e,Drained,Sleeping,true);}
    WakeTicket beginWake(SleepTicket t){return t.owner==this && transition(t.e,Sleeping,Waking,true)?WakeTicket(this,t.e):WakeTicket();}
    bool engineReady(WakeTicket t){return t.owner==this && mark(t.e,Engine);}
    bool displayReady(WakeTicket t){return t.owner==this && mark(t.e,Display);}
    bool wakeReturned(WakeTicket t){return t.owner==this && mark(t.e,Returned);}
    // The PM owner must positively verify SAME transition, no hardware power
    // loss. A generic WillNotSleep message alone is NOT such a proof.
    bool cancelWithoutPowerLoss(SleepTicket t,bool verified){
        if(!verified || t.owner!=this)return false;auto s=state();
        do {
            if(!t.e || generation(s)!=t.e || !(s&Closed) ||
                (mode(s)!=Closing && mode(s)!=Drained && mode(s)!=Sleeping))return false;
        }while(!change(s,(s&~(ModeMask|Ready))|(Cancelling<<16)));
        return true;
    }
    bool completeCancel(SleepTicket t){
        if(t.owner!=this)return false;
        auto s=state();
        do {if(!t.e || generation(s)!=t.e || mode(s)!=Cancelling || (s&Count))return false;}
        while(!change(s,s&~(Closed|ModeMask|Ready)));
        return true;
    }
};
