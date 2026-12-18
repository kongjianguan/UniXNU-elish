#include <array>
#include <atomic>
#include <cassert>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <new>

using NSUInteger=uint64_t;
#define nil nullptr
#include "table.inc"

static int owner;
static int balance;
extern "C" void *retainObject(void *value) asm("objc_retain");
extern "C" void *retainObject(void *value) {
 if(value)++balance;
 return value;
}
extern "C" void releaseObject(void *value) asm("objc_release");
extern "C" void releaseObject(void *value) {
 if(value)--balance;
}

__attribute__((noinline)) static void exercise() {
 std::unique_ptr<NBRenderBindings> table(new NBRenderBindings);
 id object=(__bridge id)(void *)&owner;
 for(auto &stage:table->stages) {
  stage.buffers[0].bind(object);
  stage.buffers[30].bind(object);
  stage.textures[31].bind(object);
  stage.samplers[15].bind(object);
 }
 table->pipeline.bind(object);
 table->depth.bind(object);
 asm volatile("" : : "r"(table.get()) : "memory");
 table->report();
}

int main(int argc,char **argv) {
 assert(argc==2);
 const bool busy=!strcmp(argv[1],"busy");
 assert(busy || !strcmp(argv[1],"serial"));
 std::unique_ptr<NBRenderBindings> held(busy?new NBRenderBindings:nullptr);
 constexpr unsigned warmup=2000,iterations=200000;
 for(unsigned repeat=0;repeat<warmup;++repeat)exercise();
 const auto start=std::chrono::steady_clock::now();
 for(unsigned repeat=0;repeat<iterations;++repeat)exercise();
 const auto elapsed=std::chrono::steady_clock::now()-start;
 assert(!balance);
 namespace Stats=LaunchProfile;
 assert(Stats::bindingCounts[Stats::Tables]==iterations+warmup);
 assert(Stats::bindingCounts[Stats::Touched]==8*(iterations+warmup));
#if TEST_CELL
 assert(Stats::cellTables==(busy?0:iterations+warmup));
#endif
 std::printf("%.3f\n",std::chrono::duration<double,std::nano>(elapsed).count()/iterations);
}
