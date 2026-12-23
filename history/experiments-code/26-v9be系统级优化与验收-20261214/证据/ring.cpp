
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <random>
#define ASUSRcsPriSched BC
#include "/Users/a123456/Documents/ASUS-K3502ZA-完整基线与记录-20261122/07-增量诊断/20261214-v9bc-审计20全栈系统性修复/kernel-v9bc/source/ASUSRcsPriSched.hpp"
#undef ASUSRcsPriSched
#include "ASUSRcsPriSched.hpp"
struct FakeChannel {
	alignas(64) uint8_t mem[0x4080]{};
	void push(void *hwCtx, uint32_t flags) {
		uint64_t &tail = *reinterpret_cast<uint64_t *>(mem + ASUSRcsPriSched::kChanTailOff);
		uint64_t idx = tail & ASUSRcsPriSched::kChanRingMask;
		*reinterpret_cast<void **>(mem + idx * 0x20) = hwCtx;
		*reinterpret_cast<uint32_t *>(mem + idx * 0x20 + 0x1c) = flags;
		tail = (tail + 1) & ASUSRcsPriSched::kChanRingMask;
	}
	uint64_t head() const { return *reinterpret_cast<const uint64_t *>(mem + ASUSRcsPriSched::kChanHeadOff); }
	uint64_t tail() const { return *reinterpret_cast<const uint64_t *>(mem + ASUSRcsPriSched::kChanTailOff); }
	uint32_t itemFlags(uint64_t idx) const {
		return *reinterpret_cast<const uint32_t *>(mem + (idx & 0x1ff) * 0x20 + 0x1c);
	}
};

struct FakeHwCtx {
	uint8_t pad[0xb8]{};
	uint8_t *channel{};
	uint8_t chanMem[0x40]{};
	void init(int chanIdx) {
		channel = chanMem;
		*reinterpret_cast<int32_t *>(chanMem + 0x20) = chanIdx;
	}
};

struct ExactRcsSched {
	uint64_t masks[4]{};
	int32_t cursors[4]{};
	int32_t credits[4]{4, 4, 4, 4};
	int32_t maxCredits[4]{4, 4, 4, 4};
	FakeChannel chans[64]{};
	uint8_t *chanPtrs[64]{};
	void *el0 = nullptr;
	void *el1 = nullptr;
	bool thr[4]{};
	int origCalls = 0;
	int throttleArms = 0;
	int resetCreditsCalls = 0;

	ExactRcsSched() {
		for (int i = 0; i < 64; ++i) chanPtrs[i] = chans[i].mem;
	}

	uint64_t nativeEvalWorkQueues(uint64_t waitMask) {
		origCalls++;
		int loopGuard = 0;
		for (;;) {
			assert(++loopGuard < 10 && "Infinite resetCredits loop detected!");
			bool sawZeroCredit = false;
			for (int p = 0; p < 4; ++p) {
				if (thr[p]) {
					throttleArms++;
					continue;
				}
				if (credits[p] <= 0) {
					sawZeroCredit = true;
					continue;
				}
				uint64_t m = masks[p] & ~waitMask;
				if (!m) continue;
				while (m) {
					int bit = __builtin_ctzll(m);
					m &= m - 1;
					FakeChannel &ch = chans[bit];
					uint64_t head = *reinterpret_cast<uint64_t *>(ch.mem + ASUSRcsPriSched::kChanHeadOff) & 0x1ff;
					uint64_t tail = *reinterpret_cast<uint64_t *>(ch.mem + ASUSRcsPriSched::kChanTailOff) & 0x1ff;
					while (head != tail) {
						uint8_t *item = ch.mem + head * 0x20;
						uint32_t &f = *reinterpret_cast<uint32_t *>(item + 0x1c);
						if (f & 0x8u) {
							head = (head + 1) & 0x1ff;
							continue;
						}
						if (!el0) {
							el0 = item;
							credits[p]--;
							head = (head + 1) & 0x1ff;
						} else if (!el1) {
							void *el0Ctx = *reinterpret_cast<void **>(el0);
							void *itCtx = *reinterpret_cast<void **>(item);
							if (el0Ctx == itCtx) {
								// Native 0x3d510: propagate bit 0x4 from old el0 into coalesced item
								uint32_t oldF = *reinterpret_cast<uint32_t *>(static_cast<uint8_t *>(el0) + 0x1c);
								f |= (oldF & 0x4u);
								el0 = item;
								credits[p]--;
								head = (head + 1) & 0x1ff;
							} else {
								// Native 0x3d5d0..0x3d5ec: check channel->index == bit && bit 0x4 on el0
								auto *c = static_cast<FakeHwCtx *>(el0Ctx);
								int chIdx = *reinterpret_cast<int32_t *>(c->channel + 0x20);
								uint32_t el0F = *reinterpret_cast<uint32_t *>(static_cast<uint8_t *>(el0) + 0x1c);
								if (chIdx == bit && (el0F & 0x4u)) {
									*reinterpret_cast<uint64_t *>(ch.mem + ASUSRcsPriSched::kChanHeadOff) = head;
									goto done_channel;
								}
								if (credits[p] <= 0) {
									*reinterpret_cast<uint64_t *>(ch.mem + ASUSRcsPriSched::kChanHeadOff) = head;
									sawZeroCredit = true;
									goto done_channel;
								}
								el1 = item;
								credits[p]--;
								head = (head + 1) & 0x1ff;
							}
						} else {
							break;
						}
					}
					*reinterpret_cast<uint64_t *>(ch.mem + ASUSRcsPriSched::kChanHeadOff) = head;
				done_channel:
					if (el1) return 0x8;
				}
			}
			if (sawZeroCredit && !el0) {
				resetCreditsCalls++;
				for (int q = 0; q < 4; ++q) credits[q] = maxCredits[q];
				continue;
			}
			break;
		}
		return el0 ? 0x8 : 0;
	}
};


using namespace ASUSRcsPriSched;
static QueueSamples stats{};
static uint64_t eval(ExactRcsSched &s,bool old,int mode,FakeHwCtx *extra){
 uint64_t *tm[4]; int32_t *tc[4],*tcr[4];for(int i=0;i<4;i++){tm[i]=s.masks+i;tc[i]=s.cursors+i;tcr[i]=s.credits+i;}
 auto native=[&]()->uint64_t{
   if(mode==1)return 0;
   if(mode==2)s.chans[0].push(extra,4);
   return s.nativeEvalWorkQueues(0);
 };
 uint32_t a=0,b=0,c=0;
 if(old)return BC::evalRcsWorkQueuesSingleEl(&s.el0,&s.el1,tm,tc,tcr,s.maxCredits,s.chanPtrs,0,0,s.thr,16,native,&a,&b,&c);
 return evalRcsWorkQueuesSingleEl(&s.el0,&s.el1,tm,tc,tcr,s.maxCredits,s.chanPtrs,0,0,s.thr,16,native,&a,&b,&c,&stats);
}
int main(){
 auto old=std::make_unique<ExactRcsSched>();auto now=std::make_unique<ExactRcsSched>();
 auto &x=old->chans[0];auto &y=now->chans[0];FakeHwCtx a,b;a.init(0);b.init(0);
 auto reset=[&](int start){
  memset(&x,0,sizeof(x));*reinterpret_cast<uint64_t*>(x.mem+kChanHeadOff)=start;*reinterpret_cast<uint64_t*>(x.mem+kChanTailOff)=start;
  for(auto s:{old.get(),now.get()}){s->el0=s->el1=nullptr;s->masks[0]=1;s->credits[0]=s->maxCredits[0]=16;}
 };
 reset(511);x.push(&a,8);x.push(&a,0);x.push(&b,4);x.push(&a,0);y=x;
 eval(*old,true,1,&a);eval(*now,false,1,&a);
 printf("no progress, skipped prefix: original flags=0x0, bc=0x%x, be2=0x%x\n",x.itemFlags(2),y.itemFlags(2));
 assert(x.itemFlags(2)==4 && y.itemFlags(2)==0 && y.itemFlags(0)==0 && y.itemFlags(1)==4 && y.head()==511);
 reset(511);x.push(&a,0);y=x;eval(*old,true,2,&a);eval(*now,false,2,&a);
 printf("append genuine 0x4 at rollover: bc=0x%x be2=0x%x\n",x.itemFlags(0),y.itemFlags(0));
 assert(x.itemFlags(0)==0 && y.itemFlags(0)==4 && y.head()==1 && !now->el1);
 std::mt19937_64 r(149);
 for(int i=0;i<50000;i++){
   reset(i%512);int n=(i%19==0)?511:r()%40;
   for(int j=0;j<n;j++)x.push((r()%12||i%2)?&a:&b,(r()%5?0:8)|(r()%6?0:4)|1);
   y=x;
   auto u=eval(*old,true,0,&a),v=eval(*now,false,0,&a);
   assert(u==v && !old->el1 && !now->el1 && bool(old->el0)==bool(now->el0));
   assert(old->credits[0]==now->credits[0] && old->masks[0]==now->masks[0] && memcmp(x.mem,y.mem,sizeof(x.mem))==0);
 }
 printf("native model differential=50000 passed, EL1=0, empty=%u active=%u multi=%u stalled=%u pastTail=%u\n",stats.emptyProbes,stats.nonemptyCalls,stats.multipleQueued,stats.noProgress,stats.advancedPastSnapshot);
}
