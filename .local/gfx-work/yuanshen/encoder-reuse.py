from pathlib import Path
import difflib,sys
root=Path.cwd()
bridge=root/'drivers/AdrenoMetal/bridge'
sys.path.insert(0,str(bridge))
import rust_bridge as rust
inputs=rust.sources()
parts=[]
def change(path,old,new):
    before=inputs[path].read_text()
    if before==new or before!=old:raise ValueError(path)
    parts.extend(difflib.unified_diff(before.splitlines(True),new.splitlines(True),'a/'+str(path),'b/'+str(path),n=2))
def replace(text,a,b):
    assert text.count(a)==1,a
    return text.replace(a,b)
def read(name):
    loc,=[p for p in inputs if p.name==name and p.parent.name=='src' and p.parent.parent.name.endswith('-runtime')]
    return loc,inputs[loc].read_text()
path,old=read('tracker.rs')
text=replace(old,'        self.finish_parts()\n            .into_iter()','        self.into_summaries().1')
start=text.index('    pub(super) fn finish_parts(self)')
end=text.index('\n}',start)
text=text[:start]+'''    #[cfg(test)]
    pub(super) fn finish_parts(self) -> Vec<Summary<K>> {
        self.into_summaries().1.collect()
    }

    pub(super) fn into_summaries(self) -> (Vec<K>, impl Iterator<Item = Summary<K>>) {
        let EncoderUses {
            parts,
            mut waits,
            mut updates,
            held,
            first: (mut waiting, _),
            lone,
            ..
        } = self;
        let count = parts.len();
        let summaries = parts.into_iter().enumerate().map(move |(index, part)| {
            let last = index + 1 == count;
            let uses = if last && lone {
                debug_assert!(part.tracked.is_empty(), "a part of one command with a map");
                #[cfg(debug_assertions)]
                let noted = {
                    let mut noted = Part::new();
                    note_map(&mut noted, &waiting);
                    part_uses(&noted)
                };
                let uses = lone_summary(std::mem::take(&mut waiting));
                #[cfg(debug_assertions)]
                assert!(uses == noted, "a part of one command summarized otherwise than its map would be");
                uses
            } else {
                part_uses(&part)
            };
            Summary {
                uses,
                stages: part.stages,
                waits: if index == 0 { std::mem::take(&mut waits) } else { Vec::new() },
                updates: if last { std::mem::take(&mut updates) } else { Vec::new() },
            }
        });
        (held, summaries)
    }'''+text[end:]
change(path,old,text)
path,old=read('encoder.rs')
text=replace(old,'''    segments: Vec<Segment>,
    base: usize,
) -> Vec<(Vec<vk::CommandBuffer>, Vec<Segment>)> {
    let mut raws = raws.into_iter();''','''    mut segments: Vec<Segment>,
    base: usize,
) -> (usize, impl Iterator<Item = (Vec<vk::CommandBuffer>, Vec<Segment>)>) {
    let mut parts = Vec::new();
    if !segments.iter().any(|segment| segment.host) {
        for segment in &mut segments {
            segment.executions_at += base;
        }
        return (1, parts.into_iter().chain(std::iter::once((raws, segments))));
    }
    let mut raws = raws.into_iter();''')
text=replace(text,'    let mut taken = 0;\n    let mut parts = Vec::new();\n    let mut current = Vec::new();','    let mut taken = 0;\n    let mut current = Vec::new();')
text=replace(text,'''    parts.push((raws.collect(), current));
    parts
}''','''    let last = (raws.collect(), current);
    (parts.len() + 1, parts.into_iter().chain(std::iter::once(last)))
}''')
text=replace(text,'        state.encoder_holds(encoder, uses.held().to_vec());','        let (held, mut summaries) = uses.into_summaries();\n        state.encoder_holds(encoder, held);')
text=replace(text,'        let mut summaries = uses.finish_parts().into_iter();\n','')
text=replace(text,'        let parts = into_parts(ended, segments, base);','        let (count, parts) = into_parts(ended, segments, base);')
text=replace(text,'        let count = parts.len();\n','')
text=replace(text,'for (at, (raws, segments)) in parts.into_iter().enumerate()', 'for (at, (raws, segments)) in parts.enumerate()')
text=replace(text,'''        let held = uses.held().to_vec();
        let summaries = uses.finish_parts();
        ended.push(raw);
        let split = into_parts(ended, segments, 0);
        if split.len() != summaries.len() {''','''        let count = uses.parts();
        let (held, summaries) = uses.into_summaries();
        ended.push(raw);
        let (actual, split) = into_parts(ended, segments, 0);
        if actual != count {''')
text=replace(text,'''        let mut parts = Vec::with_capacity(split.len());
        for ((raws, mut segments), summary) in split.into_iter().zip(summaries) {''','''        let mut parts = Vec::with_capacity(count);
        for ((raws, mut segments), summary) in split.zip(summaries) {''')
change(path,old,text)
out=bridge/'translator-encoder-parts.patch'
new=''.join(parts).replace('\n \n','\n\n')
assert not out.exists() or out.read_text()==new
out.write_text(new)
print(out.name,len(new))
