# Vendored upstream snapshot — CxW X Thyo

This directory is a vendored copy of the CxW Rust System source tree, fully
rebranded as **CxW X Thyo** (the game system of ThyoMC Launcher). It is not a
git submodule: the copy lives in this repository so the launcher can be built
and shipped from one checkout.

- Source repository: https://github.com/cocoxwho-thedev/CxW-Rust-System
- Source commit: `64d4f009b2c150dcf0f85459af83cffee19728e7`
- Vendored: 2026-12-13 (`.git/` and build output `target/` excluded)

Rebranding applied to the whole tree (text and paths): `CxW Rust System` /
`CxW Rust` / `CxW-Rust-System` → `CxW X Thyo`, `cxw-rust*` → `cxw-x-thyo*`,
`CXW_RUST_*` → `CXW_X_THYO_*`, `cxw_rust_*` → `cxw_x_thyo_*`,
`dev.horizonlab.parity` / `dev.cxwrustlab.parity` → `dev.cxwxthyo.parity`.
Shipped binaries are now `cxw-x-thyo` and `cxw-x-thyo-prepare`; the resources
manifest is `cxw-x-thyo-resources.json`.

Preserved verbatim on purpose (legal attribution): `LICENSE`, `NOTICE`,
`THIRD_PARTY_NOTICES.md`, and `LICENSES/`. GitHub URLs that pointed at the
upstream repositories were repointed at ThyoMC-Launcher (which now hosts this
system) or restored to the exact upstream name where they identify the
original project (attribution links, the `-mixins` repository).

To refresh: clone the upstream repository, copy the tree over this folder
(excluding `.git/` and `target/`), re-run the same textual replacements, and
update the commit above.
