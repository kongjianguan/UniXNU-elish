use std::collections::BTreeMap;
use std::sync::{Arc, Mutex, MutexGuard, OnceLock, atomic::{AtomicUsize, Ordering}};

type Error = &'static str;
type FunctionConstant = usize;
fn device_error(error: Error) -> Error { error }

struct Source {
    calls: AtomicUsize,
    fail: bool,
}

impl Source {
    fn function_constants_dictionary(&self) -> Result<BTreeMap<String, FunctionConstant>, Error> {
        self.calls.fetch_add(1, Ordering::SeqCst);
        if self.fail { return Err("reflection"); }
        Ok(BTreeMap::from([("second".into(), 22), ("first".into(), 11)]))
    }
}

#[derive(Clone)]
struct Function {
    specialized: bool,
    function: Arc<Source>,
    constants_dictionary: Arc<OnceLock<Result<Box<[(String, FunctionConstant)]>, Error>>>,
}

struct Slot<T> { object: Option<Arc<T>> }
struct Cell<T> { slot: Mutex<Slot<T>> }
impl<T> Cell<T> {
    fn place(&self, how: usize) -> Result<MutexGuard<'_, Slot<T>>, String> {
        assert_eq!(how, 1);
        Err("unplaced".into())
    }
}

include!("methods.rs");

fn main() {
    for (specialized, fail) in [(false, false), (false, true), (true, false)] {
        let function = Function {
            function: Arc::new(Source { calls: AtomicUsize::new(0), fail }),
            specialized, constants_dictionary: Arc::default(),
        };
        let barrier = std::sync::Barrier::new(8);
        std::thread::scope(|scope| {
            for _ in 0..8 {
                let copy = function.clone();
                let ready = &barrier;
                scope.spawn(move || {
                    ready.wait();
                    for _ in 0..128 {
                        let values = copy.function_constants_slice();
                        if specialized { assert!(values.unwrap().is_empty()); }
                        else if fail { assert_eq!(values.unwrap_err(), "reflection"); }
                        else {
                            let entries = values.unwrap();
                            assert_eq!(entries, &[("first".into(), 11), ("second".into(), 22)]);
                            assert!(entries.get(2).is_none());
                        }
                    }
                });
            }
        });
        assert_eq!(function.function.calls.load(Ordering::SeqCst), usize::from(!specialized));
    }
    struct Payload(usize);
    let original = Arc::new(Payload(19));
    let weak = Arc::downgrade(&original);
    let cell = Cell { slot: Mutex::new(Slot { object: Some(original) }) };
    let held = Live::Placed(cell.live().unwrap());
    std::thread::scope(|scope| {
        scope.spawn(|| { lock(&cell.slot).object.take(); });
    });
    assert!(cell.peek().is_none() && cell.live().is_err());
    lock(&cell.slot).object = Some(Arc::new(Payload(23)));
    assert_eq!(cell.peek().unwrap().0, 23);
    assert_eq!(held.0, 19);
    assert_eq!(weak.strong_count(), 1);
    drop(held);
    assert!(weak.upgrade().is_none());
    println!("reflection calls=1/1/0 readers=8 queries=3072 placement=19/23 retired=1");
}
