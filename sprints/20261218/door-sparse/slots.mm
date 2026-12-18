#include <array>
#include <atomic>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <new>
#include <thread>

using NSUInteger=uint64_t;
#define nil nullptr
namespace Control {
#include "control.inc"
}
namespace Experiment {
#include "experiment.inc"
}

static int objects[160];
static std::array<unsigned,160> references;
static std::array<int,160> order;
static unsigned released, empty;
static bool destroying;
#if TEST_CELL
static bool reenter;
static void checkReentry();
#endif

extern "C" void *retainObject(void *value) asm("objc_retain");
extern "C" void *retainObject(void *value) {
 if(value)++references[static_cast<int *>(value)-objects];
 return value;
}
extern "C" void releaseObject(void *value) asm("objc_release");
extern "C" void releaseObject(void *value) {
 if(!value) {
  if(destroying)++empty;
  return;
 }
 const auto index=static_cast<int *>(value)-objects;
 assert(index>=0 && index<160 && references[index]>0);
 --references[index];
#if TEST_CELL
 if(reenter)checkReentry();
#endif
 if(destroying) {
  assert(released<order.size());
  order[released++]=index;
 }
}

template<class Slot> static void visit(Slot &slot,unsigned index) {
 id object=(__bridge id)(void *)(objects+index);
 assert(!slot.set && !slot.object);
 assert(!slot.bind(nil) && slot.bind(nil));
 assert(!slot.bind(object) && slot.bind(object));
 slot.set=false;
 assert(!slot.bind(object));
 assert(!slot.bind(nil) && !slot.bind(object));
}

template<class Table> static void exercise(const std::array<bool,158> &selected) {
 released=empty=0;
 order.fill(-1);
 auto *table=new Table;
 for(unsigned stage=0;stage<2;++stage) {
  auto &group=table->stages[stage];
  for(unsigned position=0;position<79;++position) {
   const unsigned slot=(position*37)%79;
   const unsigned index=stage*79+slot;
   if(!selected[index])continue;
   if(slot<31)visit(group.buffers[slot],index);
   else if(slot<63)visit(group.textures[slot-31],index);
   else visit(group.samplers[slot-63],index);
  }
 }
 visit(table->pipeline,158);
 visit(table->depth,159);
 for(unsigned index=0;index<160;++index)assert(references[index]==(index>=158 || selected[index]));
 table->report();
 destroying=true;
 delete table;
 destroying=false;
 for(unsigned count:references)assert(!count);
}

#if TEST_CELL
#include "cell.inc"
#endif

int main() {
 namespace Stats=Experiment::LaunchProfile;
 unsigned total=0, baselineEmpty=0, sparseEmpty=0;
 for(unsigned iteration=0;iteration<161;++iteration) {
  std::array<bool,158> selected{};
  if(iteration<158)selected[iteration]=true;
  if(iteration==159)selected.fill(true);
  if(iteration==160)for(unsigned slot=0;slot<158;slot+=7)selected[slot]=true;
  unsigned used=0;
  for(bool active:selected)used+=active;
  total+=used;
  exercise<Control::NBRenderBindings>(selected);
  assert(released==used+2 && empty==(TEST_CELL?0:158-used));
  baselineEmpty+=empty;
  const auto original=order;
  exercise<Experiment::NBRenderBindings>(selected);
  assert(released==used+2 && empty==0 && order==original);
  sparseEmpty+=empty;
  assert(Stats::bindingCounts[Stats::Tables]==iteration+1 && Stats::bindingCounts[Stats::Touched]==total);
 }
 printf("tables=161 slots=%u empty_releases=%u/%u bytes=%zu/%zu\n",total,baselineEmpty,sparseEmpty,
        sizeof(Control::NBRenderBindings),sizeof(Experiment::NBRenderBindings));
#if TEST_CELL
 assert(Stats::cellTables==161);
 checkCell();
#endif
}
