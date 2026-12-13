use super::*;
use cxw_x_thyo_core::nbt::Tag;
use cxw_x_thyo_world::native_load_context::{DataLoadOrigin, LoadContext, LoadInputs, LoopSide};

fn load() -> LoadContext {
    LoadContext::new(
        DataLoadOrigin::ServerDataLoad,
        std::sync::Arc::new(LoadInputs::new(Default::default(), Default::default())),
        [],
    )
}

fn parse(source: &str, items: &Items) -> Ingredient {
    Ingredient::parse(&serde_json::from_str(source).unwrap(), items).unwrap()
}

fn resources() -> Items {
    let root = std::path::PathBuf::from(
        std::env::var_os("CXW_X_THYO_TEST_RESOURCES").expect("prepared resources"),
    );
    let defaults = cxw_x_thyo_world::item_defaults::read(&root).unwrap();
    Items::catalog(&root, &cxw_x_thyo_world::loot::PackOverlay::NONE, &defaults).unwrap()
}

mod families {
    use super::*;
    include!(concat!(
        env!("OUT_DIR"),
        "/builtin_ingredient_test_modules.rs"
    ));
}
