/// The structure box a piece's `bounding_box` answers, in world blocks.
pub use cxw_x_thyo_core::bounding_box::BoundingBox;
pub use cxw_x_thyo_core::equipment_slot::EquipmentSlot;
pub use cxw_x_thyo_core::identifier::Identifier;
/// A level's key (`LevelDimension::Custom`).
pub use cxw_x_thyo_core::level_key::LevelKey;
pub use cxw_x_thyo_core::nbt::Compound;
pub use cxw_x_thyo_core::nbt::Tag;
pub use cxw_x_thyo_core::use_animation::UseAnimation;
pub use {
    cxw_x_thyo_core::{
        connection_kind::ConnectionKind, dimension::Dimension as LevelDimension,
        neighbour_update::NeighbourUpdate,
    },
    cxw_x_thyo_mod_runtime::attachments::{
        AttachmentCodec, AttachmentError, AttachmentForm, AttachmentPolicy, AttachmentStore,
        AttachmentType, AttachmentValue, AttachmentWrite, Holder,
    },
};
// hidden: the game's maps behind the store, not part of the mod surface
#[doc(hidden)]
pub use cxw_x_thyo_mod_runtime::attachments::{AttachmentAccess, AttachmentHost, Attachments};
