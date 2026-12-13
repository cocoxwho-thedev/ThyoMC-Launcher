# cxw-x-thyo-server: server.toml, the CLI and the supervisor. It finds the game beside itself, so the
# engine is linked into the same bin/ (crates/cxw-x-thyo-server/src/engine.rs `program_in`).
{
  lib,
  rustPlatform,
  pkg-config,
  callPackage,
  cxw-x-thyo-engine,
  version,
}:
rustPlatform.buildRustPackage {
  pname = "cxw-x-thyo-server";
  inherit version;
  src = callPackage ./source.nix { };
  cargoLock.lockFile = ../Cargo.lock;

  cargoBuildFlags = [
    "--package=cxw-x-thyo-server"
    "--bin=cxw-x-thyo-server"
  ];

  nativeBuildInputs = [ pkg-config ];

  doCheck = false;

  postInstall = ''
    ln -s ${lib.getExe cxw-x-thyo-engine} $out/bin/cxw-x-thyo-engine
  '';

  passthru.engine = cxw-x-thyo-engine;

  meta = {
    description = "Host a Minecraft: Java Edition 26.3 server with CxW X Thyo, the game rewritten in Rust";
    longDescription = ''
      Holds none of Mojang's files: the server reads the game files you prepare from your own copy of
      Minecraft 26.3 with cxw-x-thyo-prepare (docs/hosting.md).
    '';
    homepage = "https://cxw-x-thyo.dev";
    license = lib.licenses.lgpl3Plus;
    mainProgram = "cxw-x-thyo-server";
    platforms = lib.platforms.linux ++ lib.platforms.darwin;
  };
}
