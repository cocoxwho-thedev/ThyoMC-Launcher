//! The fixed signature identifying a CxW X Thyo game executable to the launcher.
//! This is neither a mod API version nor a per-build id, and proves no authenticity.

/// Embedded by both the ordinary game and launcher-generated native game executables.
pub const MARK: [u8; 25] = *b"cxw-x-thyo-game-executable;";
