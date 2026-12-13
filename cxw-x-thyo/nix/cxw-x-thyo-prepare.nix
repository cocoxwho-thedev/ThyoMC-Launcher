# cxw-x-thyo-prepare: builds the game files CxW X Thyo reads from the player's own Minecraft 26.3 and the
# server jar they downloaded themselves. Nothing of Mojang's is fetched or packaged here.
#
# It works in a "root": research-lock.json (the pinned jars' hashes), the exporters' Java sources it
# compiles against those jars, and a writable .local/ for its scratch files. The store is read-only, so
# the package keeps that root in share/cxw_x_thyo/prepare and bin/cxw-x-thyo-prepare (cxw-x-thyo-prepare.sh)
# copies it somewhere writable unless --root is given. The exporters need a JDK of the pinned Java
# version (25): the default JAVA_HOME.
{
  lib,
  stdenv,
  rustPlatform,
  callPackage,
  coreutils,
  jdk25_headless,
  version,
}:
rustPlatform.buildRustPackage {
  pname = "cxw-x-thyo-prepare";
  inherit version;
  src = callPackage ./source.nix { };
  cargoLock.lockFile = ../Cargo.lock;

  cargoBuildFlags = [
    "--package=cxw-x-thyo-prepare"
    "--bin=cxw-x-thyo-prepare"
  ];

  doCheck = false;

  postInstall = ''
    root=$out/share/cxw_x_thyo/prepare
    install -Dm444 research-lock.json -t $root
    install -Dm444 crates/cxw-x-thyo-prepare/src/exporters.rs -t $root/crates/cxw-x-thyo-prepare/src
    mkdir -p $root/mods/cxw-x-thyo/src/test
    cp -r mods/cxw-x-thyo/src/test/java $root/mods/cxw-x-thyo/src/test/

    mkdir -p $out/libexec
    mv $out/bin/cxw-x-thyo-prepare $out/libexec/cxw-x-thyo-prepare
    substitute ${./cxw-x-thyo-prepare.sh} $out/bin/cxw-x-thyo-prepare \
      --subst-var out \
      --subst-var-by shell ${stdenv.shell} \
      --subst-var-by coreutils ${coreutils} \
      --subst-var-by java ${jdk25_headless}
    chmod +x $out/bin/cxw-x-thyo-prepare
  '';

  passthru.java = jdk25_headless;

  meta = {
    description = "Prepare CxW X Thyo's game files from your own copy of Minecraft: Java Edition 26.3";
    homepage = "https://cxw-x-thyo.dev";
    license = lib.licenses.lgpl3Plus;
    mainProgram = "cxw-x-thyo-prepare";
    platforms = lib.platforms.linux ++ lib.platforms.darwin;
  };
}
