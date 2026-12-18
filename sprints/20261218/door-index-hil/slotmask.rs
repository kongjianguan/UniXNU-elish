use std::sync::Arc;

type BindShape = ();
type Tables = [Vec<(SlotClass, u32, bool)>; 4];
const STAGES: [Stage; 4] = [Stage::Vertex, Stage::Fragment, Stage::Object, Stage::Mesh];

#[derive(PartialEq, Eq, Debug)]
enum ArgumentsStop {
    Slots,
}

#[derive(PartialEq, Eq, Debug)]
struct Snapshot(Vec<SlotRef>, u64, u64, bool, bool, [bool; 3]);

fn snapshot(slots: &[SlotRef], offsets: u64, whole: u64, moved: bool, images: bool,
            low: bool, high: bool, overflow: bool) -> Snapshot {
    Snapshot(slots.to_vec(), offsets, whole, moved, images, [low, high, overflow])
}

#[no_mangle]
#[inline(never)]
fn control(tables: &Tables) -> Result<Snapshot, ArgumentsStop> {
    control::run(tables)
}

#[no_mangle]
#[inline(never)]
fn candidate(tables: &Tables) -> Result<Snapshot, ArgumentsStop> {
    candidate::run(tables)
}

#[cfg(not(target_os = "ios"))]
fn elapsed(tables: &Tables, probe: fn(&Tables) -> Result<Snapshot, ArgumentsStop>) -> f64 {
    let start = std::time::Instant::now();
    for _round in 0..20000 {
        drop(std::hint::black_box(probe(std::hint::black_box(tables)).unwrap()));
    }
    start.elapsed().as_nanos() as f64 / 20000.0
}

#[cfg(not(target_os = "ios"))]
fn benchmark(label: &str, tables: &Tables) {
    assert_eq!(control(tables), candidate(tables));
    let mut baseline = Vec::new();
    let mut masked = Vec::new();
    for round in 0..12 {
        if round % 2 == 0 {
            baseline.push(elapsed(tables, control));
            masked.push(elapsed(tables, candidate));
        } else {
            masked.push(elapsed(tables, candidate));
            baseline.push(elapsed(tables, control));
        }
    }
    let median = |mut times: Vec<f64>| {
        times.sort_by(f64::total_cmp);
        (times[5] + times[6]) / 2.0
    };
    println!("{label} ns: {:.3} {:.3}", median(baseline), median(masked));
}

#[cfg(not(target_os = "ios"))]
fn main() {
    use SlotClass::*;
    let mut tested = 0;
    let mut verify = |tables: &Tables| {
        let reference = control(tables);
        assert_eq!(reference, candidate(tables));
        tested += 1;
        reference.is_ok()
    };
    let mut tables = Tables::default();
    assert!(verify(&tables));
    for stage in 0..4 {
        for class in [Buffer, Texture, Sampler] {
            for index in [0, 1, 15, 16, 30, 31, 63, 64, 65, 127, 128, u32::MAX] {
                tables = Tables::default();
                for offset in [true, false, true] {
                    tables[stage].push((class, index, offset));
                    assert!(verify(&tables));
                }
                for entries in &mut tables {
                    entries.extend([(class, index, false), (Texture, index, false), (Buffer, index, true)]);
                }
                assert!(verify(&tables));
            }
        }
    }
    for class in [Buffer, Texture, Sampler] {
        for base in [0, 64, 128] {
            tables = Tables::default();
            for index in base..base + 64 {
                tables[0].push((class, index, true));
                assert!(verify(&tables));
            }
            tables[0].push((class, base, false));
            assert!(verify(&tables));
            tables[1].push((class, base, false));
            assert!(!verify(&tables));
        }
    }
    let mut state = 0x38fe_4175u32;
    let mut random = || {
        state ^= state << 13;
        state ^= state >> 17;
        state ^= state << 5;
        state
    };
    for _case in 0..20000 {
        for entries in &mut tables {
            entries.clear();
            for _entry in 0..random() % 36 {
                let item = random();
                let class = [Buffer, Texture, Sampler][item as usize % 3];
                let index = (item >> 8) % [4, 32, 64, 128, 144][random() as usize % 5];
                entries.push((class, index, item & 128 != 0));
            }
        }
        verify(&tables);
    }
    println!("equivalent cases: {tested}");
    for count in [1, 4, 8, 15, 16, 32, 64] {
        tables = Tables::default();
        tables[1].extend((0..count).map(|index| (Texture, index, false)));
        benchmark(&format!("unique-{count}"), &tables);
    }
    tables[1] = vec![(Buffer, 1, true); 64];
    benchmark("repeated-64", &tables);
    for entries in &mut tables {
        *entries = (0..16).map(|index| (Texture, index, false)).collect();
    }
    benchmark("four-stages-16", &tables);
}
