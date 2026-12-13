//! The official game: the platform's game (`cxw-x-thyo-game`) with CxW X Thyo's own in-game parts
//! plugged in through the platform's hooks (docs/layers.md, "How a CxW X Thyo crate plugs in").
//! The release builds ship its executable under the game's name, `cxw-x-thyo-client`
//! (`game-build.yml`); cxw-x-thyo-client keeps its own plain executable.
//!
//! Each CxW X Thyo crate that runs in the game gives a `&'static` value implementing
//! `cxw_x_thyo_platform::hooks::Hooks`, and its settings store and pages if it has any, and
//! [`register`] adds them. Nothing here depends on an engine crate.
#![forbid(unsafe_code)]

use cxw_x_thyo_platform::hooks::{self, Hooks};
use cxw_x_thyo_platform::{mod_links, pages, settings};

/// Every CxW X Thyo part in the game, in the order its hooks run.
const PARTS: [&dyn Hooks; 6] = [
    // The anonymous "I'm playing" ping.
    &cxw_x_thyo_heartbeat::HOOKS,
    // Play with Friends: `friend:` addresses join through its tunnel.
    &cxw_x_thyo_friends::game::HOOKS,
    // The official server in the player's server list.
    &cxw_x_thyo_official_servers::HOOKS,
    // "Playing CxW X Thyo" on the player's Discord profile.
    &cxw_x_thyo_discord::HOOKS,
    // The player's own name over their head in third person (docs/extras.md).
    &cxw_x_thyo_name_tag::HOOKS,
    // Open and Share for saved performance captures.
    &cxw_x_thyo_perf_share::HOOKS,
];
/// Their settings, in the player's settings files.
const STORES: [&dyn settings::Store; 2] = [&cxw_x_thyo_discord::SETTING, &cxw_x_thyo_name_tag::SETTING];
/// Their rows and pages in the options screens.
const PAGES: [&dyn pages::Page; 2] = [&cxw_x_thyo_discord::SECTION, &cxw_x_thyo_name_tag::SECTION];

/// The product chooses the built-in Mods screen entries' outside links.
static MOD_LINKS: [mod_links::Links; 2] = [
    mod_links::Links {
        id: "minecraft",
        license: None,
        homepage: Some(cxw_x_thyo_addresses::MINECRAFT_WEBSITE),
        issues: Some(cxw_x_thyo_addresses::MINECRAFT_ISSUES),
    },
    mod_links::Links {
        id: "cxw_x_thyo",
        license: Some(cxw_x_thyo_addresses::LICENSE),
        homepage: Some(cxw_x_thyo_addresses::WEBSITE),
        issues: Some(cxw_x_thyo_addresses::ISSUES),
    },
];

/// Registers CxW X Thyo's in-game parts with the game. The executable calls it before it runs the
/// game, and so does the launcher's generated executable for native mods.
pub fn register() {
    // CxW X Thyo's mark in the windows and the taskbar (branding: the plain game keeps the default
    // icon), and the menus' look, here too for the native-mod executable, which starts the game
    // without `cxw_x_thyo_game::main`.
    cxw_x_thyo_game::set_icon_png(cxw_x_thyo_theme::ICON_PNG);
    cxw_x_thyo_game::set_launcher_download(cxw_x_thyo_addresses::LAUNCHER_DOWNLOAD);
    cxw_x_thyo_game::give_menu_look();
    let late = PARTS.into_iter().map(hooks::register);
    let late = late.chain(STORES.into_iter().map(settings::register));
    let late = late.chain(MOD_LINKS.iter().map(mod_links::register));
    for result in late.chain(PAGES.into_iter().map(pages::register)) {
        if let Err(e) = result {
            // The executable registered after starting the game: a bug, not a player's problem.
            log::warn!("CxW X Thyo: an in-game part did not register: {e}");
        }
    }
}
