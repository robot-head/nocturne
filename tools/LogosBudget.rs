// The Vesper oracle owns every check and the hard bounds. Use its public
// Config entry point on hosts where the default replay deadline is too short.
#[path = "../build/vesper/crates/vesper-oracles/src/bin/logos42/mod.rs"]
pub mod logos;
use logos::{Config, Limits};
use std::path::PathBuf;
use std::process::ExitCode;

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.len() != 6 || args[0] != "--tool-root" || args[2] != "--lean"
        || args[4] != "--artifacts" || args.iter().any(|s| s.is_empty() || s.len() > 4096)
    {
        eprintln!("usage: nocturne-logos --tool-root ROOT --lean LEAN --artifacts DIR");
        return ExitCode::from(2);
    }
    let config = Config {
        tool_root: PathBuf::from(&args[1]),
        lean: PathBuf::from(&args[3]),
        artifacts: Some(PathBuf::from(&args[5])),
        limits: Limits {
            replay_timeout_ms: Limits::HARD.replay_timeout_ms,
            inventory_timeout_ms: Limits::HARD.inventory_timeout_ms,
            compile_timeout_ms: Limits::HARD.compile_timeout_ms,
            ..Limits::default()
        },
    };
    let mut out = std::io::stdout().lock();
    match logos::run(&config) {
        Ok(report) if serde_json::to_writer(&mut out, &report).is_ok() => ExitCode::SUCCESS,
        Ok(_) => ExitCode::FAILURE,
        Err(failure) => {
            let _ = serde_json::to_writer(&mut out, &failure);
            ExitCode::FAILURE
        }
    }
}
