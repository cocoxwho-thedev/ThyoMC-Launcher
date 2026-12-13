# CxW X Thyo

**CxW X Thyo** is CoCo X Who?'s native Rust game system: Minecraft: Java
Edition 26.3 rewritten from scratch in Rust — one native program for Windows,
Linux, and macOS with **no JVM and no Java runtime** to play. This tree lives
in `cxw-x-thyo/` inside the
[ThyoMC Launcher](https://github.com/cocoxwho-thedev/ThyoMC-Launcher)
repository and is rebranded end-to-end as CxW X Thyo: binary names
(`cxw-x-thyo`, `cxw-x-thyo-prepare`), crate/module names (`cxw-x-thyo-*`,
`cxw_x_thyo_*`), window title, title-screen watermark, boot text, log
prefixes, user-agent, resource folders (`.local/cxw-x-thyo`), the resources
manifest (`cxw-x-thyo-resources.json`), the parity exporter package
(`dev.cxwxthyo.parity`), and environment variables (`CXW_X_THYO_*`, with the
older names still accepted where the code already accepted them).

> CxW X Thyo is an independent community project. It is not an official
> Minecraft product and is not affiliated with Mojang or Microsoft. It ships
> no Minecraft files: you must own Minecraft: Java Edition 26.3 — the
> launcher downloads the pinned 26.3 files from Mojang's public CDN at
> Install time and prepares resources locally from them.

## How the launcher uses this tree

[ThyoMC Launcher](../cxw-x-thyo-launcher/launcher.py) builds/runs two
binaries from this single source tree:

- `cxw-x-thyo` (`crates/cxw-x-thyo-game`) — the game.
- `cxw-x-thyo-prepare` (`crates/cxw-x-thyo-prepare`) — prepares resources
  from the pinned 26.3 files (`research-lock.json`): imports the version
  JSON, client/server jars and client libraries, runs the vanilla exporters
  with Java 25, and copies assets/data (with `--complete`, also the sounds).

The launcher's **Install** button downloads those pinned 26.3 files itself
(version JSON, client + server jars, libraries, asset index and objects,
in the official-launcher layout under `<install>/minecraft/`) together with
a managed Eclipse Temurin **JDK 25** (`<install>/runtime/jdk-25/`), then runs
the prepare tool with `--minecraft-dir`, `--server-jar` and `--java-home`
pointed at them. **Play** therefore needs no other launcher. The JDK (not a
JRE) is managed because the exporters are compiled on first prepare when no
precompiled `exporters/` bundle is shipped beside the binaries; the parity
sources under `mods/cxw-x-thyo/src/test/java/dev/cxwxthyo/parity/` and
`research-lock.json` are installed next to the binaries for that step.

## Build

Requirements: a stable Rust toolchain (see `rust-version` in the root
`Cargo.toml`). The bundled `.cargo/config.toml` enables rustc's parallel
front end (`-Zthreads=8` via `RUSTC_BOOTSTRAP=1`) for faster rebuilds of the
large client crates.

```sh
# Client + prepare tool
cargo build --locked --release -p cxw-x-thyo-game --bin cxw-x-thyo -p cxw-x-thyo-prepare --bin cxw-x-thyo-prepare

# Run the preparing step, then the game (Windows: add .exe)
./target/release/cxw-x-thyo-prepare --prepare --complete \
  --server-jar <path-to-26.3-server.jar> \
  --minecraft-dir <your .minecraft dir> \
  --java-home <jdk-25 home> \
  --root <your CxW X Thyo folder>
./target/release/cxw-x-thyo --resources <root>/.local/cxw-x-thyo/26.3
```

The prepare tool needs `research-lock.json` beside the prepare binary (the
launcher installs it into the game folder) and Java 25 (`--java-home`,
`JAVA_HOME`, or on `PATH`) for the vanilla exporters. Inside ThyoMC
Launcher all of this is handled for you by Install.

## Repository layout

The Rust workspace keeps the upstream crate layout under the `cxw-x-thyo-*`
names. Highlights:

- `crates/cxw-x-thyo-game` — builds the `cxw-x-thyo` binary.
- `crates/cxw-x-thyo-prepare` — builds `cxw-x-thyo-prepare` (resource
  preparation from the pinned 26.3 copy, `--check`, exporter compilation).
- `crates/cxw-x-thyo-client*` / `cxw-x-thyo-client-render` — the game client,
  renderer, and auth (including Ely.by session support).
- `mods/cxw-x-thyo/src/test/java/dev/cxwxthyo/parity/` — the vanilla
  exporter sources the prepare tool hashes and (when needed) compiles.
- `research-lock.json` — pinned 26.3 artifacts (hashes) used by the prepare
  step; ship a copy beside `cxw-x-thyo-prepare`.

## Attribution & license

Based on CxW Rust System
([kkerneldev/CxW-Rust-System](https://github.com/kkerneldev/CxW-Rust-System)),
the Ely.by-enabled distribution of CxW Rust System
([cocoxwho-thedev/CxW-Rust-System](https://github.com/cocoxwho-thedev/CxW-Rust-System)) — Minecraft:
Java Edition 26.3 rewritten from scratch in Rust. Vendored here as
**CxW X Thyo** under the **GNU LGPL-3.0**; see [`LICENSE`](LICENSE),
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md), and [`NOTICE`](NOTICE)
(preserved verbatim). Ely.by login support is retained.
