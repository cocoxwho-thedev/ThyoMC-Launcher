#!/bin/sh
# Called inside rust:alpine3.22 by game-build.yml, without release credentials.
set -eu

apk add --no-cache build-base pkgconf linux-headers alsa-lib-dev eudev-dev python3 git bash
git config --global --add safe.directory /work
# Match the shared release/SDK pin, not the image's bundled Rust or the moving stable channel.
bash tools/ci/rustup_install.sh --profile minimal --component llvm-tools
export RUSTUP_TOOLCHAIN="$(cat tools/ci/rust-version)"

# Static musl cannot dlopen the graphics/window libraries. Keep audio and controllers,
# and link against Alpine's native libraries rather than Ubuntu's glibc libraries.
export RUSTFLAGS='-C target-feature=-crt-static'
target=x86_64-unknown-linux-musl
bin="target/$target/release"
cargo build --release --locked --target "$target" \
  -p cxw-x-thyo-official --bin cxw-x-thyo-official -p cxw-x-thyo-client-lib --bin cxw-x-thyo-ctl \
  -p cxw-x-thyo-prepare --bin cxw-x-thyo-prepare -p cxw-x-thyo-server --bin cxw-x-thyo-server
# The official game (cxw-x-thyo-client's with CxW X Thyo's own parts, docs/layers.md) is what players
# get, under the game's name.
cp -f "$bin/cxw-x-thyo-official" "$bin/cxw-x-thyo-client"
cp wasm-std/cxw-x-thyo-wasm-std.wasm "$bin/cxw-x-thyo-wasm-std.wasm"

set -- "$bin/cxw-x-thyo-client" "$bin/cxw-x-thyo-ctl" "$bin/cxw-x-thyo-prepare" "$bin/cxw-x-thyo-server"
python3 tools/check_imports.py --musl "$@"
python3 tools/check_cpu_baseline.py "$@"

# Even --help must never touch real player data.
export CXW_X_THYO_HOME="$(mktemp -d)"
export CXW_X_THYO_LAUNCHER_HOME="$(mktemp -d)"
export XDG_DATA_HOME="$(mktemp -d)"
export XDG_CONFIG_HOME="$(mktemp -d)"
export CXW_X_THYO_LAUNCHER_NO_SELF_UPDATE=1 CXW_X_THYO_NO_AUDIO=1
"$bin/cxw-x-thyo-client" --help > "$CXW_X_THYO_HOME/client-help"
grep -q -- '--resources' "$CXW_X_THYO_HOME/client-help"
"$bin/cxw-x-thyo-ctl" --help > /dev/null
"$bin/cxw-x-thyo-prepare" --help > "$CXW_X_THYO_HOME/prepare-help"
grep -q -- '--minecraft-dir' "$CXW_X_THYO_HOME/prepare-help"
for binary in cxw-x-thyo-prepare cxw-x-thyo-server; do
  test "$("$bin/$binary" --version)" = "$binary $CXW_X_THYO_VERSION"
done

cargo run --locked --target "$target" -p xtask -- package \
  "$bin/cxw-x-thyo-client" dist/cxw-x-thyo-linux-musl-x86_64
tar -C dist -czf dist/cxw-x-thyo-linux-musl-x86_64.tar.gz cxw-x-thyo-linux-musl-x86_64
