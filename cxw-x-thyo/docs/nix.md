# Nix and NixOS

The repository is a flake (`flake.nix`, and the game's packages in `nix/`). It builds CxW X Thyo from source with nixpkgs'
`rustPlatform` and holds none of Mojang's files: the game files still come from `cxw-x-thyo-prepare` and your own
copy of Minecraft 26.3, as everywhere else ([hosting.md](hosting.md), step 2).

| Package | What | Systems |
|---|---|---|
| `cxw-x-thyo-server` | `cxw-x-thyo-server`, with `cxw-x-thyo-engine` (the game without sound or controllers) beside it | Linux, macOS (Apple Silicon) |
| `cxw-x-thyo-engine` | The server build of the game alone | Linux, macOS |
| `cxw-x-thyo-prepare` | `cxw-x-thyo-prepare`, with a JDK 25 for the exporters it compiles | Linux, macOS |
| `cxw-x-thyo-client` | The game and `cxw-x-thyo-ctl` | Linux, macOS |
| `cxw-x-thyo-launcher` | The launcher in an FHS environment (it builds native mods with Cargo) | Linux |

```sh
nix run github:cocoxwho-thedev/CxW X Thyo#cxw-x-thyo-server -- --version
nix profile install github:cocoxwho-thedev/CxW X Thyo#cxw-x-thyo-server
```

`overlays.default` adds them to `pkgs`; on Linux, `nix develop` gives the build environment of the workspace.

## Preparing the game files

`cxw-x-thyo-prepare` works in a writable folder (its pinned hashes, the exporters' sources, scratch files). The
Nix wrapper copies one to `$CXW_X_THYO_PREPARE_ROOT`, by default `~/.local/share/cxw-x-thyo-nix/prepare`, unless you
pass `--root`. Write the files where you want them with `--output`:

```sh
cxw-x-thyo-prepare --prepare --server-jar ~/Downloads/server.jar --output ~/cxw_x_thyo/26.3
```

## A server on NixOS: `services.cxw-x-thyo-server`

```nix
{
  inputs.cxw_x_thyo.url = "github:cocoxwho-thedev/CxW X Thyo";

  outputs = { nixpkgs, cxw_x_thyo, ... }: {
    nixosConfigurations.box = nixpkgs.lib.nixosSystem {
      system = "x86_64-linux";
      modules = [
        cxw_x_thyo.nixosModules.cxw-x-thyo-server
        {
          services.cxw-x-thyo-server = {
            enable = true;
            eula = true;                      # you agree to https://aka.ms/MinecraftEULA
            openFirewall = true;              # port 25565 by default
            resources = "/srv/cxw_x_thyo/26.3";  # the folder cxw-x-thyo-prepare wrote, copied here
            init = { world = "survival"; players = [ "Alex" ]; op = "Alex"; };
            settings = { "world.difficulty" = "hard"; "server.max_players" = 10; };
          };
        }
      ];
    };
  };
}
```

- The server folder is `/var/lib/cxw-x-thyo-server` (`dataDir`), owned by the `cxw-x-thyo-server` user. The first
  start writes `server.toml` from `init`, as `cxw-x-thyo-server init` would. Every start then sets `port`,
  `resources` and `settings` with `cxw-x-thyo-server config set`, which checks them and keeps the rest of the
  file: the settings you don't name stay yours to edit.
- Give paths as strings, not Nix paths: a Nix path would copy the game files into the world-readable store.
- The service runs `cxw-x-thyo-server run` and stops it with SIGTERM, which saves the world first. Manage it as
  that user: `sudo -u cxw-x-thyo-server cxw-x-thyo-server --dir /var/lib/cxw-x-thyo-server status` (or `cmd`, `logs`,
  `backup`...).
- Nix decides the release: the update check is off (`CXW_X_THYO_NO_UPDATE_CHECK=1`) and `cxw-x-thyo-server update`
  refuses, since this isn't an install.sh install.
- The unit is hardened (read-only system, no home folders, no capabilities, its own `/tmp` and devices). A
  `resources` folder under `/home` isn't visible to it: keep it elsewhere, such as `/srv`.

### Preparing on the server

Instead of `resources`, `prepare` runs `cxw-x-thyo-prepare` before the server starts, from files you put on the
machine yourself: the 26.3 `server.jar` and a copy of the official launcher's game folder with 26.3 played
once (`versions/26.3`, `libraries`, `assets`), readable by the `cxw-x-thyo-server` user.

```nix
services.cxw-x-thyo-server.prepare = {
  enable = true;
  serverJar = "/srv/cxw_x_thyo/server.jar";
  minecraftDir = "/srv/cxw_x_thyo/minecraft";
};
```

It writes `/var/lib/cxw-x-thyo-server/game-files`, and runs again only when the `cxw-x-thyo-prepare` package or
those paths change. The `cxw-x-thyo-server-prepare` unit has no network at all: nothing is ever downloaded.
