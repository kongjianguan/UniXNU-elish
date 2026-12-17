use macos_unifiedlogs::iterator::UnifiedLogIterator;
use serde_json::json;
use std::{env,fs};

fn main() {
    let mut argv = env::args().skip(1);
    let uuid = argv.next().unwrap();
    let targets: Vec<u64> = argv.next().unwrap().split(',').map(|s| s.parse().unwrap()).collect();
    for path in argv {
        let chunks = UnifiedLogIterator {data: fs::read(&path).unwrap(),header: Vec::new(),evidence: path};
        for chunk in chunks {
            if chunk.header[0].boot_uuid.replace('-',"").to_uppercase() != uuid { continue; }
            for part in chunk.catalog_data {
                for section in part.firehose {
                    let pid=part.catalog.get_pid(section.first_number_proc_id, section.second_number_proc_id);
                    if !targets.contains(&u64::from(pid)) {continue;}
                    for event in section.public_data {
                        let ticks=section.base_continous_time+(u64::from(event.continous_time_delta_upper)<<32)+u64::from(event.continous_time_delta);
                        let args:Vec<_>=event.message.item_info.iter().map(|arg|arg.message_strings.trim_end_matches('\0')).collect();
                        if args.is_empty() {continue;}
                        println!("{}",json!({"pid":pid,"ticks":ticks,"fmt":event.format_string_location,"pc":event.firehose_non_activity.pc_id,"thread":event.thread_id,"public":args}));
                    }
                }
            }
        }
    }
}
