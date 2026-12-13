//! The game as the platform runs it, for an executable to start (docs/layers.md, "How a CxW X Thyo
//! crate plugs in"). The official executable (`cxw-x-thyo-official`, CxW X Thyo layer) registers its
//! hooks (`cxw_x_thyo_platform::hooks`) and then calls [`main`]; it never names an engine crate.
//!
//! An executable built on it:
//!
//! ```ignore
//! static GAME_IDENTITY: [u8; cxw_x_thyo_game::GAME_IDENTITY.len()] = cxw_x_thyo_game::GAME_IDENTITY;
//!
//! fn main() {
//!     cxw_x_thyo_game::run_main(|| {
//!         std::hint::black_box(&GAME_IDENTITY);
//!         my_crate::register();
//!         cxw_x_thyo_game::main();
//!     });
//! }
//! ```
//!
//! The platform's own parts register here, in [`main`], as they leave the engine (layer plan M6).
#![forbid(unsafe_code)]

mod look;

/// Identifies an executable as the game for launcher imports, without an API version or build id.
pub const GAME_IDENTITY: [u8; cxw_x_thyo_mod_package::game_identity::MARK.len()] =
    cxw_x_thyo_mod_package::game_identity::MARK;

/// Gives the windows an icon (a PNG). Call it before [`main`]; without it the windows keep the
/// system's default icon. The icon is branding, so the executable gives it, not the platform.
pub fn set_icon_png(png: &'static [u8]) {
    cxw_x_thyo_client::window::set_icon_png(png);
}

/// Gives the page where a player gets the newest launcher, named when the game refuses a folder
/// the launcher never registered. Call it before [`main`]; without it the refusal names no site.
/// The address is the product's, so the executable gives it, not the platform.
pub fn set_launcher_download(page: &'static str) {
    #[cfg(any(target_os = "linux", target_os = "macos", windows))]
    cxw_x_thyo_mod_package::holder::set_launcher_download(page);
    #[cfg(not(any(target_os = "linux", target_os = "macos", windows)))]
    let _ = page;
}

/// Gives the menus the platform's look (tokens and fonts of `cxw-x-thyo-theme`). [`main`] calls it;
/// an executable that starts the game another way (the launcher's native-mod build) calls it
/// before. A second call keeps the first look.
pub fn give_menu_look() {
    look::give_menus();
}

/// Runs the game with the hooks registered so far, and returns when it ends. Register hooks
/// (`cxw_x_thyo_platform::hooks::register`) before calling it. The menus get the platform's look
/// first ([`give_menu_look`]); the engine alone draws vanilla's neutral one.
pub fn main() {
    give_menu_look();
    cxw_x_thyo_guest_stack::prepare_main();
    cxw_x_thyo_mod_host::exit_if_compile_child();
    let startup = cxw_x_thyo_client::entry::prepare();
    #[cfg(any(target_os = "linux", target_os = "macos", windows))]
    std::hint::black_box(&cxw_x_thyo_mod_package::holder::CAPABILITY);
    cxw_x_thyo_mod_host::main_with(Vec::new(), &[], &[], startup);
}

/// Establish the executable main thread stack before initialization.
pub use cxw_x_thyo_guest_stack::prepare_main as prepare_main_stack;
/// Run an executable's whole `main` on a main thread stack the guest fits on.
pub use cxw_x_thyo_guest_stack::run_main;
