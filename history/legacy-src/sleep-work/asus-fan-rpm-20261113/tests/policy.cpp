#include "../src/LeasePolicy.hpp"
#include <assert.h>
#include <stdio.h>
#include <vector>

struct Fake {
    uint32_t mode = 0;
    int readCalls = 0, writeCalls = 0;
    int failReadFrom = -1, failWriteAt = -1, ignoreWriteAt = -1;
    bool partialFailure = false;
    std::vector<uint32_t> writes;
    bool readMode(uint32_t &v) {
        ++readCalls;
        if (failReadFrom >= 0 && readCalls >= failReadFrom) return false;
        v = mode;
        return true;
    }
    bool writeMode(uint32_t v) {
        ++writeCalls; writes.push_back(v);
        if (writeCalls != ignoreWriteAt && (writeCalls != failWriteAt || partialFailure)) mode = v;
        return writeCalls != failWriteAt;
    }
};

int main() {
    unsigned cases = 0;
    for (uint32_t original : {0u, 1u}) {
        Fake b; b.mode = original; K35Fan::Lease<Fake> p;
        assert(p.begin(b,120,100)==K35Fan::Ok && p.active && b.mode==2);
        assert(p.remaining(100)==120 && !p.expired(119000000100ULL));
        assert(p.expired(120000000100ULL));
        assert(p.restore(b)==K35Fan::Ok && b.mode==original && !p.active);
        assert((b.writes==std::vector<uint32_t>{2,original})); ++cases;
    }
    for (uint32_t duration : {0u,1u,29u,601u,0xffffffffu}) {
        Fake b; K35Fan::Lease<Fake> p;
        assert(p.begin(b,duration,0)==K35Fan::InvalidDuration && !b.readCalls && !b.writeCalls); ++cases;
    }
    for (uint32_t duration : {30u,600u}) {
        Fake b; K35Fan::Lease<Fake> p;
        assert(p.begin(b,duration,0)==K35Fan::Ok && p.remaining(0)==duration); ++cases;
    }
    { Fake b; b.mode=2; K35Fan::Lease<Fake> p;
      assert(p.begin(b,120,0)==K35Fan::AlreadyPerformance && !p.active && !b.writeCalls); ++cases; }
    { Fake b; b.mode=0xff; K35Fan::Lease<Fake> p;
      assert(p.begin(b,120,0)==K35Fan::ReadFailed && !b.writeCalls); ++cases; }
    { Fake b; b.failReadFrom=1; K35Fan::Lease<Fake> p;
      assert(p.begin(b,120,0)==K35Fan::ReadFailed && !p.active && !b.writeCalls); ++cases; }
    { Fake b; K35Fan::Lease<Fake> p;
      assert(p.restore(b)==K35Fan::NoLease && !b.readCalls && !b.writeCalls); ++cases; }
    { Fake b; K35Fan::Lease<Fake> p; assert(p.begin(b,120,0)==K35Fan::Ok);
      assert(p.begin(b,60,1)==K35Fan::Busy && p.original==0 && b.writeCalls==1); ++cases; }
    { Fake b; K35Fan::Lease<Fake> p; assert(p.begin(b,120,0)==K35Fan::Ok); b.mode=1;
      assert(p.restore(b)==K35Fan::ExternalChange && b.mode==1 && b.writeCalls==1 && !p.active); ++cases; }
    { Fake b; b.failWriteAt=1; K35Fan::Lease<Fake> p;
      assert(p.begin(b,120,0)==K35Fan::WriteFailed && !p.active && b.mode==0); ++cases; }
    { Fake b; b.failWriteAt=1; b.partialFailure=true; K35Fan::Lease<Fake> p;
      assert(p.begin(b,120,0)==K35Fan::WriteFailed && !p.active && b.mode==0 && b.writeCalls==2); ++cases; }
    { Fake b; b.ignoreWriteAt=1; K35Fan::Lease<Fake> p;
      assert(p.begin(b,120,0)==K35Fan::VerifyFailed && b.mode==0 && !p.active); ++cases; }
    { Fake b; b.failReadFrom=2; K35Fan::Lease<Fake> p;
      assert(p.begin(b,120,0)==K35Fan::VerifyFailed && p.active && p.expired(0) && p.original==0);
      b.failReadFrom=-1; assert(p.restore(b)==K35Fan::Ok && !p.active && b.mode==0); ++cases; }
    { Fake b; K35Fan::Lease<Fake> p; assert(p.begin(b,120,0)==K35Fan::Ok); b.failWriteAt=2;
      assert(p.restore(b)==K35Fan::RestoreFailed && p.active && p.original==0);
      b.failWriteAt=-1; assert(p.restore(b)==K35Fan::Ok && !p.active && b.mode==0); ++cases; }
    { Fake b; K35Fan::Lease<Fake> p; assert(p.begin(b,120,0)==K35Fan::Ok); b.failReadFrom=3;
      assert(p.restore(b)==K35Fan::ReadFailed && p.active && b.mode==2 && b.writeCalls==1); ++cases; }
    { Fake b; b.mode=1; K35Fan::Lease<Fake> p;
      assert(p.begin(b)==K35Fan::Ok && p.active && b.mode==2);
      assert(p.restore(b)==K35Fan::Ok && !p.active && b.mode==1); ++cases; }
    { Fake b; b.mode=2; K35Fan::Lease<Fake> p;
      assert(p.begin(b)==K35Fan::AlreadyPerformance);
      assert(p.restore(b)==K35Fan::NoLease && b.mode==2 && !b.writeCalls); ++cases; }
    printf("%u policy and fault-injection scenarios passed\n", cases);
}
