use std::io::{self, Write};
use std::process::ExitCode;

use cxw_x_thyo_perf::cli::{CliError, Env, run, usage};

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let stdout = io::stdout();
    let mut out = stdout.lock();
    let result = run(&args, &Env::from_process(), &mut out);
    let _ = out.flush();
    match result {
        Ok(()) => ExitCode::SUCCESS,
        Err(CliError::Usage(message)) => {
            eprintln!("cxw-x-thyo-perf: {message}\n{}", usage());
            ExitCode::from(2)
        }
        Err(CliError::Failed(message)) => {
            eprintln!("cxw-x-thyo-perf: {message}");
            ExitCode::FAILURE
        }
    }
}
