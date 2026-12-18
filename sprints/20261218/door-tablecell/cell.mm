using Table=Experiment::NBRenderBindings;
namespace Stats=Experiment::LaunchProfile;

static void checkReentry() {
 reenter=false;
 std::unique_ptr<Table> nested(new Table);
 assert(!nested->inCell());
 nested->report();
}

static void checkFresh(const Table &table) {
 assert(!table.pipeline.set && !table.pipeline.object && !table.depth.set && !table.depth.object);
 assert(!table.hasViewport && !table.hasScissor && !table.hasBias && !table.hasRaster);
 for(const auto &stage:table.stages)assert(!stage.buffers.live && !stage.textures.live && !stage.samplers.live);
 for(auto count:table.counts)assert(!count);
}

static void checkCell() {
 static_assert(sizeof(Table)==sizeof(Control::NBRenderBindings));
 std::unique_ptr<Table> outer(new Table);
 assert(outer->inCell());
 checkFresh(*outer);
 visit(outer->stages[1].textures[31],31);
 outer->hasViewport=outer->hasScissor=outer->hasBias=outer->hasRaster=true;
 outer->record(Stats::Texture,true);
 std::unique_ptr<Table> overlap(new Table);
 assert(!overlap->inCell());
 checkFresh(*overlap);
 visit(overlap->stages[0].buffers[30],30);
 overlap->report();
 reenter=true;
 outer.reset();
 assert(!reenter && references[31]==0 && references[30]==1);
 std::unique_ptr<Table> reused(new Table);
 assert(reused->inCell());
 checkFresh(*reused);
 visit(reused->stages[1].textures[31],31);
 overlap.reset();
 assert(references[30]==0 && references[31]==1);
 std::thread worker([table=std::move(reused)]() mutable {
  assert(table->inCell());
  table->report();
  table.reset();
 });
 worker.join();
 assert(!references[31] && Stats::cellTables==162 && Stats::bindingCounts[Stats::Tables]==164);
 constexpr unsigned threads=8;
 std::array<std::thread,threads> workers;
 std::atomic_uint ready{0},owners{0};
 for(auto &thread:workers)thread=std::thread([&]{
  std::unique_ptr<Table> table(new Table);
  checkFresh(*table);
  if(table->inCell())++owners;
  ++ready;
  while(ready.load()!=threads)std::this_thread::yield();
  table->report();
 });
 for(auto &thread:workers)thread.join();
 assert(owners==1 && Stats::cellTables==163 && Stats::bindingCounts[Stats::Tables]==164+threads);
 std::unique_ptr<Table> finalTable(new Table);
 assert(finalTable->inCell());
 checkFresh(*finalTable);
 printf("serial=161 reentrant_heap=1 cross_thread=1 concurrent=%u exclusive=%u\n",threads,owners.load());
}
