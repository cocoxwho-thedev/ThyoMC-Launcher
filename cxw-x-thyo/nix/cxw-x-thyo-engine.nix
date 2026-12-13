# The server build of the game (`cxw-x-thyo-client --no-default-features`): the game without sound,
# controllers or CxW X Thyo's online extras, so it links neither ALSA nor udev. cxw-x-thyo-server runs it
# headless as `cxw-x-thyo-engine` (docs/hosting.md, packaging/server/Dockerfile).
{
  lib,
  rustPlatform,
  pkg-config,
  callPackage,
  version,
}:
rustPlatform.buildRustPackage {
  pname = "cxw-x-thyo-engine";
  inherit version;
  src = callPackage ./source.nix { };
  cargoLock.lockFile = ../Cargo.lock;

  cargoBuildFlags = [
    "--package=cxw-x-thyo-client"
    "--bin=cxw-x-thyo-client"
  ];
  buildNoDefaultFeatures = true;

  nativeBuildInputs = [ pkg-config ];

  # The game's tests read the prepared vanilla files in .local/, which a build never has.
  doCheck = false;

  postInstall = ''
    mv $out/bin/cxw-x-thyo-client $out/bin/cxw-x-thyo-engine
  '';

  meta = {
    description = "CxW X Thyo's headless game engine, run by cxw-x-thyo-server";
    homepage = "https://cxw-x-thyo.dev";
    license = lib.licenses.lgpl3Plus;
    mainProgram = "cxw-x-thyo-engine";
    platforms = lib.platforms.linux ++ lib.platforms.darwin;
  };
}
