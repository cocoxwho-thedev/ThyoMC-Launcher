//! Gives the Windows executable CxW X Thyo's icon and its stack, as cxw-x-thyo-client's
//! (`packaging/windows/exe.rs`).
#[path = "../../packaging/windows/exe.rs"]
mod windows_exe;

fn main() {
    windows_exe::resources("cxw-x-thyo-official");
}
