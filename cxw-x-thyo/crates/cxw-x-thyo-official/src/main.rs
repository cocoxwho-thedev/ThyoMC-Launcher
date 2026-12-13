//! The official game executable (docs/layers.md, "How a CxW X Thyo crate plugs in").
#![forbid(unsafe_code)]

/// The game identity marker for launcher imports, retained by `main`.
static GAME_IDENTITY: [u8; cxw_x_thyo_game::GAME_IDENTITY.len()] = cxw_x_thyo_game::GAME_IDENTITY;

fn main() {
    cxw_x_thyo_game::run_main(|| {
        std::hint::black_box(&GAME_IDENTITY);
        cxw_x_thyo_official::register();
        cxw_x_thyo_game::main();
    });
}
