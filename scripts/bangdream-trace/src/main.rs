use macos_unifiedlogs::iterator::UnifiedLogIterator;
use serde_json::json;
use std::{env, fs};

fn main() {
    let mut count = 0;
    for path in env::args().skip(1) {
        let chunks = UnifiedLogIterator {
            data: fs::read(&path).unwrap(),
            header: Vec::new(),
            evidence: path,
        };
        for chunk in chunks {
            for part in chunk.catalog_data {
                for section in part.firehose {
                    let pid = part
                        .catalog
                        .get_pid(section.first_number_proc_id, section.second_number_proc_id);
                    for event in section.public_data {
                        let pc = event.firehose_non_activity.pc_id;
                        let fmt = event.format_string_location;
                        let unity = fmt == 0x8001_1978;
                        let metal_device = matches!(fmt, 0x0151_4fd4 | 0x0175_8000 | 0x0175_c000);
                        let metal_dump = matches!(fmt, 0x0175_8251 | 0x0175_c251);
                        let system = event.firehose_non_activity.firehose_formatters.shared_cache
                            && matches!(
                                (pc, fmt),
                                (791355088, 792788270)
                                    | (792698208, 792789470)
                                    | (2079694064, 2080564681)
                                    | (2079726260, 2080565228)
                            );
                        if !unity
                            && !metal_device
                            && !metal_dump
                            && !system
                            && !matches!(
                                (pc, fmt),
                                (0x8f723ec, 0x929279a)
                                    | (0x8f72788, 0x9292936 | 0x9292a86 | 0x9292bb9)
                            )
                        {
                            continue;
                        }
                        let timestamp = section.base_continous_time
                            + (u64::from(event.continous_time_delta_upper) << 32)
                            + u64::from(event.continous_time_delta);
                        let args = event.message.item_info;
                        assert_eq!(usize::from(event.number_items), args.len());
                        let fields = if metal_dump {
                            assert_eq!(args.len(), 4);
                            let number = |i: usize| args[i].message_strings.parse::<u64>().unwrap();
                            json!({
                                "entry": number(0), "part": number(1), "parts": number(2),
                                "line": args[3].message_strings.trim_end_matches('\0')
                            })
                        } else if metal_device {
                            assert_eq!(args.len(), 1);
                            let state = &args[0].message_strings;
                            json!({
                                "game": state.starts_with(&format!("proc=BanGDream pid={pid} ")),
                                "device_open": state.contains(" device=open failure="),
                                "failed": !state.trim_end_matches('\0').trim_end().ends_with(" failure=")
                            })
                        } else if unity {
                            let text = &args[0].message_strings;
                            json!({
                                "items": args.len(),
                                "master_error": text.contains("master data load error."),
                                "shader_error": text.contains("ERROR: Shader"),
                                "shader_unsupported": text.contains("shader is not supported on this GPU"),
                                "metal": text.contains("Initializing Metal device caps:"),
                                "null_device": text.contains("NullGfxDevice:"),
                                "game_start": text.contains("TitleController:GameStart()")
                            })
                        } else if system {
                            match pc {
                                791355088 => {
                                    let text = &args[0].message_strings;
                                    json!({"unfinalized": text.starts_with("unable to close due to unfinalized statement")})
                                }
                                792698208 => json!({"close_failed": true}),
                                _ => {
                                    json!({"audio": args.last().unwrap().message_strings.parse::<i64>().unwrap()})
                                }
                            }
                        } else {
                            let length = match fmt {
                                0x929279a => 19,
                                0x9292936 => 16,
                                0x9292a86 => 15,
                                0x9292bb9 => 7,
                                _ => unreachable!(),
                            };
                            assert_eq!(args.len(), length);
                            let number = |i: usize| args[i].message_strings.parse::<i64>().unwrap();
                            json!({
                                "outcome": args[3].message_strings, "duration_ms": number(4),
                                "response_status": number(5), "cache_hit": number(length - 1),
                                "response_bytes": (length > 7).then(|| number(length - 2))
                            })
                        };
                        let row = json!({
                            "boot": chunk.header[0].boot_uuid, "pid": pid, "thread": event.thread_id,
                            "timestamp": timestamp, "pc": pc, "format": fmt, "fields": fields
                        });
                        println!("{row}");
                        count += 1;
                    }
                }
            }
        }
    }
    assert!(count > 0);
}
