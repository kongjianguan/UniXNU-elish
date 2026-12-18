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
template<class Snapshot> static void submit(unsigned index,unsigned count) {
 NmbRenderPassDescriptor pass{};
 auto *texture=reinterpret_cast<NmbTexture *>(&owner);
 pass.width=1638+index;
 pass.height=1024;
 pass.samples=index%2?4:1;
 pass.visibility=index%3?reinterpret_cast<NmbBuffer *>(&owner):nullptr;
 pass.threadgroup_memory_length=index+1024;
 for(unsigned slot=0;slot<count;++slot) {
  auto &color=pass.colors[slot];
  color.texture=texture;
  color.level=index+slot;
  color.slice=slot;
  color.store=slot+1;
  color.clear[slot]=index+0.5;
  color.resolve_texture=pass.samples==4?texture:nullptr;
  color.resolve_filter=index+slot;
 }
 for(unsigned slot=count;slot<8;++slot)pass.colors[slot].clear[2]=index+0.25;
 pass.depth.texture=texture;
 pass.depth.clear[0]=0.125;
 pass.stencil.texture=texture;
 pass.stencil.clear[0]=index;
 if(count==2)pass.colors[2].load=19;
 original[index]=pass;
 assert(Snapshot::fits(pass));
 assert(NBPassSnapshot::fits(pass)==(count==1));
 id current=(__bridge id)(void *)&owner;
 auto factory=[&]{
  ++built;
  return [=,snapshot=Snapshot(pass)]{
   assert(worker && index==completed++ && (__bridge void *)current==&owner);
   const auto restored=snapshot.restore();
   assert(!memcmp(&restored,&original[index],sizeof restored));
  };
 };
 enqueueFactory(factory,LaunchProfile::Make);
 memset(&pass,0,sizeof pass);
}

#if TEST_MRT
static void rejectInvalid() {
 NmbRenderPassDescriptor pass{};
 auto *texture=reinterpret_cast<NmbTexture *>(&owner);
 pass.colors[0].texture=pass.colors[1].texture=pass.colors[2].texture=texture;
 assert(NBMrtSnapshot::fits(pass));
 for(unsigned slot=0;slot<8;++slot) {
  auto changed=pass;
  if(slot<2)changed.colors[slot].texture=nullptr;
  else {
   if(slot>=3) {
    changed.colors[slot].texture=texture;
    assert(!NBMrtSnapshot::fits(changed));
    changed=pass;
    changed.colors[slot].clear[1]=-0.0;
    assert(!NBMrtSnapshot::fits(changed));
   }
   changed=pass;
   changed.colors[slot].texture=nullptr;
   changed.colors[slot].resolve_texture=texture;
  }
  assert(!NBMrtSnapshot::fits(changed));
 }
}
#endif

int main() {
#if TEST_MRT
 rejectInvalid();
#endif
 for(unsigned round=0;round<2;++round) {
  completed=built=0;
  for(unsigned index=0;index<original.size();++index) {
#if TEST_MRT
   if(index%3)submit<NBMrtSnapshot>(index,1+index%3);
   else
#endif
   submit<NBPassSnapshot>(index,1);
  }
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
