//! The mod's hooks for this native test binary, which drives no guest code of its own.
//!
//! In a workspace build `cxw-x-thyo-mod-wasm` turns `wasm-guest` on for `mod_api`, which then declares
//! `__cxw_x_thyo_mod_hooks` for `#[mod_api::cxw_x_thyo_mod]` to define in a real mod. MSVC's linker refuses
//! the unresolved symbol even though nothing calls it, where GNU ld drops the unused reference. The
//! same stub as `cxw-x-thyo-mod-api`'s `tests/support/no_hooks.rs`, kept here so this crate reads no
//! other crate's files.

#[unsafe(no_mangle)]
fn __cxw_x_thyo_mod_hooks() -> Box<dyn mod_api::Hooks> {
    struct Empty;
    impl mod_api::Hooks for Empty {
        fn subscribed(&self) -> &'static [Option<mod_api::HookId>] {
            &[]
        }
    }
    Box::new(Empty)
}
