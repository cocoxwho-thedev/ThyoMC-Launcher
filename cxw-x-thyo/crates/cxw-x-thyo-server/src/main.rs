//! Thin executable for the shared server CLI and supervisor library.
fn main() -> std::process::ExitCode {
    cxw_x_thyo_platform::run_main(cxw_x_thyo_server::main)
}
