#include <array>
#include <atomic>
#include <cassert>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <type_traits>
#include <vector>
#include "bridge/NativeMetalObjects.h"

namespace LaunchProfile {
#if CACHED
static std::atomic_uint64_t blankFilled{0},blankKept{0};
#endif
}
#include "snapshot.inc"

static constexpr std::array<unsigned,26> layout={1,1,2,3,2,0,1,1,1,1,1,1,2,1,2,1,2,1,1,1,1,1,1,1,1,1};
static std::vector<NBPassSnapshot> single;
static std::vector<NBMrtSnapshot> multi;
static std::array<NmbRenderPassDescriptor,layout.size()> original;

static void prepare(bool changing) {
 for(unsigned index=0;index<layout.size();++index) {
  auto &pass=original[index];
  const unsigned count=layout[index];
  const unsigned sequence=count>1?multi.size():single.size();
  for(unsigned slot=0;slot<count;++slot)pass.colors[slot].texture=reinterpret_cast<NmbTexture *>(&pass);
  for(unsigned slot=count;slot<8;++slot)pass.colors[slot].clear[3]=changing?(sequence%2):1;
  pass.samples=index%2?4:1;
  pass.stencil.clear[0]=index;
  pass.threadgroup_memory_length=index+1;
  if(count>1) {
   assert(NBMrtSnapshot::fits(pass));
   multi.emplace_back(pass);
  } else {
   assert(NBPassSnapshot::fits(pass));
   single.emplace_back(pass);
  }
 }
 assert(single.size()==20 && multi.size()==6);
}

__attribute__((noinline)) static NmbEncoder *consume(const NmbRenderPassDescriptor &pass) {
 asm volatile("" : : "m"(pass) : "memory");
 return nullptr;
}

template<class Snapshot,class Consumer> static void restore(const Snapshot &snapshot,Consumer consumer) {
#if CACHED
 snapshot.withDescriptor(consumer);
#else
 consumer(snapshot.restore());
#endif
}

template<class Consumer> static void frame(Consumer consumer) {
 size_t narrow=0,wide=0;
 for(unsigned count:layout) {
  if(count>1)restore(multi[wide++],consumer);
  else restore(single[narrow++],consumer);
 }
}

int main(int argc,char **argv) {
 assert(argc==2);
 const bool changing=!strcmp(argv[1],"changing");
 assert(changing || !strcmp(argv[1],"stable"));
 prepare(changing);
 size_t index=0;
 frame([&](const NmbRenderPassDescriptor &pass)->NmbEncoder *{
  assert(!memcmp(&pass,&original[index++],sizeof pass));
  return nullptr;
 });
 assert(index==layout.size());
 for(unsigned warm=0;warm<2000;++warm)frame(consume);
#if CACHED
 LaunchProfile::blankFilled=LaunchProfile::blankKept=0;
#endif
 constexpr unsigned iterations=100000;
 const auto start=std::chrono::steady_clock::now();
 for(unsigned repeat=0;repeat<iterations;++repeat)frame(consume);
 const auto elapsed=std::chrono::steady_clock::now()-start;
#if CACHED
 assert(LaunchProfile::blankFilled==(changing?170*iterations:0));
 assert(LaunchProfile::blankKept==(changing?0:170*iterations));
#endif
 std::printf("%.3f\n",std::chrono::duration<double,std::nano>(elapsed).count()/iterations);
}
