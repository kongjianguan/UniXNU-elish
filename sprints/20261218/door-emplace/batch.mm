#include <algorithm>
#include <array>
#include <atomic>
#include <cassert>
#include <cstdint>
#include <cstring>
#include <memory>
#include <mutex>
#include <thread>
#include <vector>
#include "bridge/NativeMetalObjects.h"

namespace LaunchProfile {
enum Kind { State, Make };
struct HostSample { uint64_t calls[2]{},cost[2]{}; } sample;
static bool enabled=true;
static std::atomic_uintptr_t currentCall{0};
}
static uint64_t mach_absolute_time() {static uint64_t ticks;return ++ticks;}
#include "batch.inc"

static thread_local EncodeBatch *tBatch;
static bool gEncodeThread=true;
static thread_local bool worker;
static bool onEncodeQueue() {return worker;}
struct EncodeThread {std::mutex lock;std::vector<EncodeBatch *> spare;};
static EncodeThread &encodeThread() {static EncodeThread state;return state;}
static std::vector<EncodeBatch *> &pending() {static std::vector<EncodeBatch *> batches;return batches;}
static void encodeFlush() {pending().push_back(tBatch);tBatch=nullptr;}
#include "queue.inc"

static std::atomic_int references;
static int owner;
extern "C" void *retainObject(void *value) asm("objc_retain");
extern "C" void *retainObject(void *value) {
 if(value){assert(value==&owner);++references;}
 return value;
}
extern "C" void releaseObject(void *value) asm("objc_release");
extern "C" void releaseObject(void *value) {
 if(value){assert(value==&owner && references>0);--references;}
}

static unsigned completed, built;
static std::array<NmbRenderPassDescriptor,129> original;
static void submit(unsigned index) {
 NmbRenderPassDescriptor pass{};
 pass.width=1638+index;
 pass.height=1024;
 pass.samples=index%2?4:1;
 pass.colors[0].level=index;
 for(unsigned slot=1;slot<8;++slot)pass.colors[slot].clear[2]=index+0.25;
 pass.depth.clear[0]=0.125;
 pass.stencil.clear[0]=index;
 original[index]=pass;
 assert(NBPassSnapshot::fits(pass));
 id current=(__bridge id)(void *)&owner;
 auto factory=[&]{
  ++built;
  return [=,snapshot=NBPassSnapshot(pass)]{
   assert(worker && index==completed++ && (__bridge void *)current==&owner);
   const auto restored=snapshot.restore();
   assert(!memcmp(&restored,&original[index],sizeof restored));
  };
 };
 enqueueFactory(factory,LaunchProfile::Make);
 memset(&pass,0,sizeof pass);
}

int main() {
 for(unsigned round=0;round<2;++round) {
  completed=built=0;
  for(unsigned index=0;index<original.size();++index)submit(index);
  assert(pending().size()==2 && tBatch && tBatch->count==1 && references==129);
  assert(built==129 && !completed);
  bool moved=false;
  encodeLaterRaw([token=std::make_unique<int>(42),&moved]{assert(*token==42 && completed==129);moved=true;});
  encodeFlush();
  std::thread consumer([]{
   worker=true;
   for(auto *batch:pending()) {
    batch->run(&LaunchProfile::sample);
    assert(!batch->count);
    encodeThread().spare.push_back(batch);
   }
   bool inlineCall=false;
   encodeLaterRaw([&]{inlineCall=true;});
   assert(inlineCall && !tBatch);
  });
  consumer.join();
  pending().clear();
  assert(moved && completed==129 && !references && encodeThread().spare.size()==3);
 }
 assert(LaunchProfile::sample.calls[LaunchProfile::Make]==258 && LaunchProfile::sample.calls[LaunchProfile::State]==2);
 gEncodeThread=false;
 bool immediate=false;
 encodeLaterRaw([&]{immediate=true;});
 assert(immediate && !tBatch);
 for(auto *batch:encodeThread().spare)delete batch;
}
