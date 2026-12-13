# The game (cxw-x-thyo-client, with sound, controllers and CxW X Thyo's extras) and cxw-x-thyo-ctl, the tool
# that drives it (docs/agent-control.md). Start it with `cxw-x-thyo-client --resources DIR`, DIR being
# what cxw-x-thyo-prepare wrote.
{
  lib,
  stdenv,
  rustPlatform,
  pkg-config,
  callPackage,
  alsa-lib,
  udev,
  vulkan-loader,
  wayland,
  libxkbcommon,
  libx11,
  libxcursor,
  libxi,
  libxrandr,
  libxcb,
  version,
}:
let
  # wgpu and winit open these with dlopen, so the linker never records them.
  dlopened = [
    vulkan-loader
    wayland
    libxkbcommon
    libx11
    libxcursor
    libxi
    libxrandr
    libxcb
  ];
in
rustPlatform.buildRustPackage {
  pname = "cxw-x-thyo-client";
  inherit version;
  src = callPackage ./source.nix { };
  cargoLock.lockFile = ../Cargo.lock;

  cargoBuildFlags = [
    "--package=cxw-x-thyo-client"
    "--bin=cxw-x-thyo-client"
    "--package=cxw-x-thyo-client-lib"
    "--bin=cxw-x-thyo-ctl"
  ];

  nativeBuildInputs = [ pkg-config ];
  buildInputs = lib.optionals stdenv.hostPlatform.isLinux [
    alsa-lib
    udev
  ];

  doCheck = false;

  postFixup = lib.optionalString stdenv.hostPlatform.isLinux ''
    patchelf --add-rpath ${lib.makeLibraryPath dlopened} $out/bin/cxw-x-thyo-client
  '';

  meta = {
    description = "CxW X Thyo, Minecraft: Java Edition 26.3 rewritten in Rust, and cxw-x-thyo-ctl";
    homepage = "https://cxw-x-thyo.dev";
    license = lib.licenses.lgpl3Plus;
    mainProgram = "cxw-x-thyo-client";
    platforms = lib.platforms.linux ++ lib.platforms.darwin;
  };
}
