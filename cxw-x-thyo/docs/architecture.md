# Architecture: feature → files → checks

The 40 areas changed most often in the 30 days to 2026-10-23 (commits on main touching the area; `game.rs` is
counted only for the game loop because nearly every gameplay change touches it). Rules and build/test commands are in [AGENTS.md](../AGENTS.md).

Gameplay lives in the `cxw-x-thyo-client` library; `main.rs` is a thin executable calling
`entry::main`. The reusable modules, control tool and probes belong to `cxw-x-thyo-client-lib`,
whose library root is `crates/cxw-x-thyo-client/src/client_lib.rs`. Source paths stay in place.
The gameplay library re-exports the reusable API, keeping existing mod targets unchanged, and gameplay keeps its
`cxw_x_thyo_client::<module>` imports through a self-crate alias.
Gameplay tests run in its library test target, separately from the reusable library's tests.
There is no copy of gameplay in the executable's test target. Tools and probes depend only
on the reusable library, so gameplay edits do not invalidate their builds.
Gameplay is moving out of it: `cxw-x-thyo-gameplay` takes the server side (vanilla's logical side) and
`cxw-x-thyo-client-gameplay` the client-only side, each module leaving a shim at its old path in `game/`.

Paths: `L/` (`L:` in the subsystem table below) = `crates/cxw-x-thyo-client/src/` (or `crates/cxw-x-thyo-client-render/src/`
for modules moved there under `cxw_x_thyo_client::<module>`), `G/` (`G:`) = `crates/cxw-x-thyo-client/src/game/`, `W/` =
`crates/cxw-x-thyo-world/src/`, `K/` = `crates/cxw-x-thyo-client-core/src/`, `C/` = `crates/cxw-x-thyo-command/src/`,
`I/` = `crates/cxw-x-thyo-items/src/`, `R/` = `crates/cxw-x-thyo-client-render/src/`, `N/` = `crates/cxw-x-thyo-client-input/src/`.
Checks: a bare name is a harness (`python3 tools/parity.py <name>`, script `tools/test_<name>_parity.py`);
`lan_e2e <check>` is `python3 tools/lan_e2e.py --check <check>`.

For the full set of harnesses a file can affect, ask the runner:
`printf '%s\n' <paths> > /tmp/p.txt && python3 tools/parity.py --changed-files /tmp/p.txt --list`.
Client probes are built with `-p cxw-x-thyo-client-lib`; the game with `-p cxw-x-thyo-game`.
Because the probe library does not compile gameplay, its dep-info does not include `game.rs`
or `game/`. Exact harness counts still depend on refreshed records and reachability; use the
command above to inspect the selection rather than relying on historical counts.

| # | Area (commits) | Files | Checks |
|---|---|---|---|
| 1 | Game loop, tick order, frame pacing (554) | `L/game.rs` (`fn tick`, `fn tick_world`, `fn render`), `G/runtime/window_handler.rs` (`about_to_wait`), `L/clock.rs`, `N/window.rs`, `R/spans.rs` | game_loop, frame_limiter, interaction_input, tick |
| 2 | Mobs in the game loop, spawning (166) | `G/creatures.rs`, `G/mobs/natural_spawning.rs`, `L/mobs/spawning.rs`, `L/mobs/spawn_rules.rs`, `L/mobs/spawn_selection.rs`, `L/mobs/finalize.rs`, `G/mobs/spawner.rs`, `G/mobs/trial_spawner.rs` | natural_spawn, spawn_rules, finalize_spawn, spawner, trial_spawner, mob_ai |
| 3 | World save and load (163) | `L/save.rs`, `G/world/saving.rs`, `G/world/persist.rs` (entities), `L/entity_nbt.rs`, `K/block_entity_nbt.rs`, `W/region.rs`, `crates/cxw-x-thyo-core/src/nbt.rs` | save_roundtrip, world_reopen, world, datafix; `cargo test -p cxw-x-thyo-client --test generation_saves` |
| 4 | World generation (153) | `W/worldgen.rs`, `W/worldgen/` (`generator*.rs`, `feature_graph.rs`, `structure/`, `placement/`), `L/vanillagen.rs` | chunk_generation, worldgen, server_world_gen, world_spawn, feature_graph, feature_placement, decoration and the other worldgen harnesses |
| 5 | Multiplayer client, packets in (145) | `G/network/remote/apply_packet.rs` (`fn apply_packet_body`), `G/network/remote/tick.rs` (`fn tick_remote_body`), `G/network/remote/`, `L/net.rs` | dedicated_server, server_entities, lan_e2e (all) |
| 6 | Agent control, cxw-x-thyo-ctl (145) | `L/control.rs`, `L/bin/cxw-x-thyo-ctl/`, `G/runtime/control.rs`, `G/agent.rs`, `G/events.rs`, `G/runtime/ui_control.rs` | `python3 tools/agent_control_e2e.py`; `cargo test -p cxw-x-thyo-client-lib --bin cxw-x-thyo-ctl` |
| 7 | CI and release (134) | `.github/workflows/` (`ci.yml`, `parity.yml`, `release.yml`, `launcher.yml`), `tools/ci/`, `tools/parity.py`, `tools/pr_ready.py` | `python3 -m unittest discover -s tests`; actionlint (`.github/actionlint.yaml`) |
| 8 | LAN host: connections, play state, tracking (133) | `L/lan/` (`conn.rs`, `hub.rs` + `hub/`, `chunks.rs`, `entity.rs`, `tracking.rs`, `guest.rs`, `playerdata.rs`), `G/lan.rs` | lan, lan_e2e (all), `cargo test -p cxw-x-thyo-client --test lan_bot` |
| 9 | Renderer core (132) | `R/gfx.rs` (`Renderer::new`, `Renderer::render`), `R/gfx/` (cull, occlusion, translucency, upload, timing, lod) | client_graphics, culling_rays, translucency; `cxw-x-thyo-client --benchmark standard` |
| 10 | Launcher (124) | `launcher/src/` (`main.rs`, `backend.rs`, `cli.rs`, `mcp.rs`, `servers_page.rs`) | `cd launcher && cargo test`; `python3 tools/launcher_mcp_e2e.py` |
| 11 | Mob types and species (117) | `L/mobs.rs`, `L/mobs/species.rs`, `L/mobs/data.rs`, `L/mobs/living.rs`, `L/mobs/drops.rs`, `L/mobs/gear.rs` | mob_attributes, entity_attribute, entity_death_loot, mob_ai |
| 12 | Guests' actions on a server (98) | `G/network/lan_actions/` (`turns.rs`: `fn as_guest`, `tick.rs`: `fn tick_guests`), `G/lan_{attributes,pvp,chat,crafting,stations,trading,mount_menu,waypoints}.rs` | server_player_combat, server_player_damage, server_player_targets, lan_e2e (all) |
| 13 | Modpack porting, mod content (97) | `crates/cxw-x-thyo-port-pack/`, `L/mod_content.rs`, `tools/port_*.py` | `cargo test -p cxw-x-thyo-port-pack`; `python3 tools/mod_port_harness.py` |
| 14 | Mob AI (96) | `L/mobs/ai.rs`, `goals.rs`, `brain.rs`, `*_brain.rs`, `nav.rs`, `path.rs`, `control.rs` | mob_ai (probe `examples/mob_ai_probe.rs`; known failure on main: drowned_*, #290) |
| 15 | Items and item use (96) | `I/items.rs`, `I/item_data.rs`, `G/items/hand.rs`, `G/items/consume.rs`, `G/items/using_item.rs`, `G/items/potions.rs`, `R/effects.rs`, `G/items/item_actions.rs` (`fn use_item`), `G/items/use_hand.rs` (`fn use_hand`) | use_item_on, item_use, item_use_lifecycle, consumable, consume_effect, status_effect |
| 16 | Options and settings screens (93) | `R/options_ui.rs`, `G/interface/options.rs`, `R/settings.rs`, `R/options_file.rs`, `R/graphics_ui.rs`, `R/graphics.rs` | options, toggle_keys |
| 17 | HUD, chat, tab list (93) | `R/hud.rs`, `R/hud_layout.rs`, `R/hud_overlays.rs`, `R/chat.rs`, `G/interface/chat.rs`, `R/tab_list.rs`, `L/locator_bar.rs`, `G/interface/locator_bar.rs`; CxW X Thyo's overlays around them: `R/hud_kit/` + `G/interface/hud_room.rs` ([ui-kit.md](ui-kit.md)) | hud, tab_list, locator_bar, chat_screen, secure_chat |
| 18 | Command execution (88) | `G/commands.rs`, `G/commands/*.rs`, `L/scoreboard_cmd.rs`, `L/data_cmd.rs`, `K/scoreboard.rs`, `G/administration/functions.rs` | command_exec (corpus `tools/command_exec_corpus.py`), scoreboard, server_ops_feedback, lan_e2e commands |
| 19 | Chunk streaming, light, tickets (85) | `R/streaming.rs`, `R/world.rs`, `R/chunk.rs`, `R/chunk_map.rs`, `R/light.rs`, `L/ticket_levels.rs`, `L/tick_chunk_membership.rs`, `G/world/world_loading.rs`, `G/world/world_entry.rs` | light, chunk_status, random_tick_sections; `cargo test -p cxw-x-thyo-client --test streaming_meshes` |
| 20 | Mob models and animation (78) | `L/mobs/render.rs`, `L/mobs/anim.rs`, `L/mobs/body_anim.rs`, `L/mobs/keyframes.rs`, `R/entity.wgsl` | entity_model |
| 21 | Block behaviour, server side (78) | `W/level/` (`mod.rs`, `tick.rs`, `hooks.rs`, `data.rs`, `redstone.rs`, `place.rs`), `G/blocks/block_entity_ticks.rs`, `G/blocks/moving_pistons.rs` | block_update, redstone, random_tick, simple_block, piston_movement, block_entity_tickers |
| 22 | Player movement and collision (75) | `L/motion.rs` + `L/motion/`, `R/collisions.rs`, `W/entity_move.rs`, `W/player_travel.rs`, `W/collision.rs` | collision, entity_move, player_travel, living_motion, climbing, swimming; `python3 tools/test_native_scene_motion.py` |
| 23 | Resource packs and models (65) | `R/packs.rs` + `R/packs/`, `R/pack_screen.rs`, `R/atlas_sources.rs`, `R/sprites.rs`, `R/model_library.rs`, `G/packs.rs`, `L/mobs/cem.rs`, `L/mobs/cem_anim.rs`, `R/block_entity_cem.rs`, `crates/cxw-x-thyo-assets/`, `crates/cxw-x-thyo-optifine/` | resource_pack, pack_selection, pack_screen, model_resolution, item_model, mipmap |
| 24 | Container menus and inventory (61) | `L/menu.rs`, `L/container_screen.rs`, `R/containers.rs`, `L/creative.rs`; `G/interface/menu_clicks.rs` (`fn menu_ops`, `fn click_inventory`), `G/interface/inventory_input.rs`, `G/interface/inventory_slots.rs` | menu_click, container_screen, creative, lan_e2e containers clicks |
| 25 | Workstations (60) | `L/stations.rs`, `G/blocks/stations.rs`, `I/enchant.rs`, `R/brewing.rs` | enchanting, screen_layout, lan_e2e brewing loom stonecutter grindstone anvil smithing |
| 26 | Crafting and the recipe book (59) | `L/crafting.rs`, `L/recipe_book.rs`, `L/recipe_book_screen.rs`, `G/items/recipe_book.rs`, `G/machines.rs`, `G/machines/crafter.rs` | recipe, recipe_book, recipe_book_view, place_recipe, ghost_recipe, crafter |
| 27 | Vehicles and mounts (54) | `G/boats.rs`, `G/entities/boat_passengers.rs`, `G/entities/minecarts.rs`, `G/mobs/mounts.rs`, `G/interface/mount_menu.rs`, `G/mobs/llamas.rs`, `G/entities/passengers.rs` | server_entities, lan_e2e boats minecarts riding mounts |
| 28 | Villagers, trading, raids (50) | `L/mobs/villager*.rs`, `L/merchant.rs`, `G/items/trading.rs`, `G/mobs/villagers.rs`, `L/raid.rs`, `G/raids.rs`, `L/gossip.rs` | trading, raid, mob_ai |
| 29 | Title, worlds, startup (49) | `L/title.rs` + `L/title/`, `G/interface/startup_menu.rs`, `R/title_edition.rs`, `G/runtime/loading_window.rs` (the first renderer, `start_game`), `G/runtime/resource_load.rs` (the startup resource load) | world_options; `cargo test -p cxw-x-thyo-client --lib title` |
| 30 | Dedicated server, cxw-x-thyo-server (48) | `G/dedicated.rs`, `G/dedicated/status.rs`, `crates/cxw-x-thyo-server/`, `crates/cxw-x-thyo-server-files/` | dedicated_server, server_files, user_cache, online_mode, server_ops_feedback |
| 31 | Particles and client effects (46) | `R/particles.rs`, `G/interface/render_tick.rs`, `G/interface/level_particles.rs`, `L/animate_tick.rs` | particle_providers, block_particles, entity_particles, emitter_particles, marker_particles |
| 32 | Bosses and the End (45) | `G/mobs/dragon.rs`, `G/mobs/wither.rs`, `G/world/end.rs` | server_dragon, forced_end, end_podium, end_gateway |
| 33 | Protocol and packets (44) | `crates/cxw-x-thyo-protocol/src/` (`packets/play.rs`, `entity_data.rs`, `connection.rs`) | dedicated_server, online_mode, secure_chat; `cargo test -p cxw-x-thyo-protocol` |
| 34 | Multiplayer and LAN screens, friends (44) | `L/multiplayer.rs`, `G/network/lan_screen.rs`, `G/network/friends.rs` + `G/friends/` (screen, tunnel), `crates/cxw-x-thyo-friends/`, `crates/cxw-x-thyo-relay/` | lan, world_options; `python3 tools/test_friends.py` |
| 35 | Dispensers (43) | `G/blocks/dispenser.rs`, `G/interface/dispense_fixture.rs` (the harness side) | dispenser |
| 36 | Audio and music (38) | `R/audio.rs`, `R/sound_engine.rs`, `R/sound_events.rs`, `L/music.rs`, `G/interface/music.rs`, `L/ambience.rs`, `G/interface/subtitle_hud.rs` | sound_engine, sound_event, music, situational_music, ambient_sound, subtitle |
| 37 | Integrated server and levels (34) | `G/world/integrated.rs`, `G/world/levels.rs`, `G/world/server_travel.rs` | server_dimension_players, server_dimension_item, `lan_e2e` (server-thread by default; portals, levels, distance, lava) |
| 38 | Command parsing (34) | `C/` (`args.rs`, `selector.rs`, `tree_*.rs`, `vanilla.rs`); `cargo test -p cxw-x-thyo-command` | command_parse (corpus `tools/command_parse_corpus.py`) |
| 39 | Benchmarks (34) | `L/benchmark.rs`, `tools/perf_bench.py`, `crates/cxw-x-thyo/`, `crates/cxw-x-thyo-bench/` | `python3 -m unittest tests.test_perf_bench`; [benchmark.md](benchmark.md) |
| 40 | Explosions and TNT (31) | `G/entities/explosion.rs`, `G/entities/tnt.rs`, `G/blocks/nether_portal.rs`, `G/entities/vehicle_teleport.rs` | sulfur_portal_blast (calculator oracle; actual portal, `/tp` and mod cross-level arrivals, immediate item merges, transient TNT portal protection and disk reset); lan_e2e blast |

Portal arrival regressions run with `python3 tools/test_sulfur_portal_blast_parity.py`
and prepared 26.3 resources in `CXW_X_THYO_TEST_RESOURCES`. The harness supplies private
game/XDG/launcher homes and serializes the gameplay tests. To use an already built
gameplay test binary in an equivalently isolated directory, select
`portal_arrival_effects_ --include-ignored --test-threads 1` (seven tests).
`ItemEntity.teleport` merges once immediately after recreation on both arrival
paths, using the existing item-cell index and preserving the surviving entity's
identity and age. `PrimedTnt.teleport` sets a live-only flag: its explosion ignores
Nether portal resistance and does not destroy those blocks. Fresh TNT and TNT
recreated from a chunk save use the ordinary calculator; `/data` updates of the
same live TNT do not clear the flag, as in 26.3.
Construction/join callback regressions also cover nested spawns and logically
removed incoming or neighbouring items, before the native removal sweep.

Controller glyphs (`R/pad_glyph.rs`, drawn by the gameplay guide, notices, splitscreen prompts and declared
buttons) are part of the same kit: [ui-kit.md](ui-kit.md) says how to ask for one and how to test it.

## Crates

Game workspace (root `Cargo.toml`); `launcher/` and `crates/cxw-x-thyo-telemetry-server` are separate workspaces.

| Crate | Owns |
|---|---|
| `cxw-x-thyo-client` | Gameplay library (`src/lib.rs`: `game.rs` + `game/`, `entry.rs`) and thin executable (`src/main.rs`). Also the dedicated server (`--dedicated`). Re-exports `cxw-x-thyo-client-lib` for existing mod paths. |
| `cxw-x-thyo-client-lib` | Reusable client systems, `cxw-x-thyo-ctl`, probes and their tests. Its manifest points to the existing sources under `crates/cxw-x-thyo-client/`; the library root is `src/client_lib.rs`. It never depends on gameplay. |
| `cxw-x-thyo-gameplay` | Vanilla's logical side, what the server jar holds (common code included), moved out of `cxw-x-thyo-client` module by module. Engine layer, not yet portable: `portable.pending` lets it take `cxw-x-thyo-client-lib` until the types it needs move down. No dependency on `cxw-x-thyo-client-gameplay` |
| `cxw-x-thyo-client-gameplay` | Client-only gameplay moved out of `cxw-x-thyo-client`: depends on `cxw-x-thyo-client-lib` and portable crates, never on `cxw-x-thyo-gameplay`. Engine layer, desktop |
| `cxw-x-thyo-items` | Blocks and items below gameplay: `blocks.rs` (block facts), `items.rs`, `item_data.rs` (components), `enchant.rs`, `cooldowns.rs`, `bundle.rs`, `item_nbt.rs`. Re-exported as `cxw_x_thyo_client::items`... |
| `cxw-x-thyo-command` | Command parsing (Brigadier): the vanilla tree, argument types, selectors, suggestions, the tree's network form. Re-exported as `cxw_x_thyo_client::command` |
| `cxw-x-thyo-client-core` | The client lib's bottom layer: `text.rs`, `lang.rs`, `snbt.rs`, `nbt_path.rs`, `component.rs`, `scoreboard.rs`, `bossbar.rs`, `gamerules.rs`, `block_entity_nbt.rs`, registry/particle/sound tables. Re-exported under the old paths (`cxw_x_thyo_client::text`...) |
| `cxw-x-thyo-client-input` | Key bindings and key names, toggle keys, mouse options, controller settings and glyphs, the clipboard, window options (`keybinds.rs`, `gamepad.rs`, `mouse.rs`, `window.rs`...). Re-exported under the old paths |
| `cxw-x-thyo-client-render` | The client's world data, rendering and screens (chunks, meshing, light, streaming, `gfx`, HUD, menus, settings), modules that cxw-x-thyo-client re-exports under the same paths. Nothing in it reaches gameplay |
| `cxw-x-thyo-world` | Vanilla world data with no gameplay loop: NBT, regions, chunks, `datafix/`, `worldgen/`, `level/` (server-side block behaviour, ticks, redstone), entity physics, items, effects, food, damage |
| `cxw-x-thyo-core` | Simulation primitives: Java `Random`s, `jmath` (HotSpot-exact `Math`), positions, noise, density, paletted storage, `version.rs` (the pinned version) |
| `cxw-x-thyo-protocol` | Network protocol 777: codecs, framing, encryption, `packets/{handshake,status,login,configuration,play}.rs`, `entity_data.rs` |
| `cxw-x-thyo-assets` | Resource decoding: block-state and item models, baking, atlases |
| `cxw-x-thyo-prepare` | Builds `.local/cxw-x-thyo/26.3` from the player's own Minecraft install (runs the Java exporters) |
| `cxw-x-thyo-server` | `cxw-x-thyo-server`: `server.toml`, CLI, supervisor of the headless game ([hosting.md](hosting.md)) |
| `cxw-x-thyo-server-files` | `server.properties`, eula, ops/whitelist/bans, usercache |
| `cxw-x-thyo-anticheat` | The dedicated server's anticheat, on by default (`combat` and `ground` act; `timer` and `prediction` log only): `[anticheat]` settings, violation levels, the checks' rules; the hub runs them (`lan/anticheat.rs`) ([anticheat.md](anticheat.md)) |
| `cxw-x-thyo-cosmetics` | Cosmetic items CxW X Thyo clients draw on players (off by default): the item format, bones and animations ([cosmetics.md](cosmetics.md)) |
| `cxw-x-thyo-addresses` | Every built-in address of an outside service vanilla doesn't contact (CxW X Thyo layer; [layers.md](layers.md#built-in-addresses)) |
| `cxw-x-thyo-friends`, `cxw-x-thyo-relay` | Play with Friends: invite codes, encrypted tunnel, the relay ([play-with-friends.md](play-with-friends.md)) |
| `cxw-x-thyo-mods`, `cargo-cxw-x-thyo-mod` | Content mods (`.hmod`: manifest, content fence, no code), the registry index and `.hpack`, and `cargo cxw-x-thyo-mod` (`new`, `build`, `run`, `check`, `registry`) ([mods.md](mods.md)). Code mods are native, built by the launcher ([native-mods.md](native-mods.md)) |
| `cxw-x-thyo-port-pack` | Porting Java modpacks ([modpacks.md](modpacks.md)) |
| `cxw-x-thyo-optifine` | OptiFine-format pack files below every feature that reads them: `.properties`, the name/range/block matchers, paths and `optifine/` folders, and custom entity models (`cem/`: `.jem`/`.jpm` parsing and baking) |
| `cxw-x-thyo-polytone` | Polytone-format pack files (`assets/*/polytone/`), read clean-room from the public wiki: targets, biome and dimension modifiers and their environment attribute layers (#11486) |
| `cxw-x-thyo-shader-api` | CxW X Thyo's own WGSL shader packs ([api/shaders.md](api/shaders.md)): `cxw-x-thyo-shaders.toml`, the `.hshader` package; shared by the game, the launcher and the registry |
| `cxw-x-thyo-shaders` | Shader packs (the `shaders/` folder format), rebuilt clean-room from a written spec of the format; no wgpu |
| `cxw-x-thyo-theme` | Design tokens and fonts for the launcher, the game's own menus and the website |
| `cxw-x-thyo-perf-format` | The `.hzperf` capture contract ([perf-platform.md](perf-platform.md) §3): `proto/cxw_x_thyo/perf/v1/capture.proto`, its generated types, the gzip writer and its thread. No CxW X Thyo dependencies; nothing in the game reads a capture |
| `cxw-x-thyo-telemetry`, `cxw-x-thyo-telemetry-server`, `cxw-x-thyo-bench` | Opt-in data collection, its ingest server, the benchmark report format |
| `cxw-x-thyo` | The machine the game runs on (OS, CPU, memory, drive, power, GPU maker and memory), for the crash report, the renderer's GPU info and telemetry |
| `cxw-x-thyo-platform` | The platform's public API: what the CxW X Thyo layer may use of the engine ([layers.md](layers.md)); re-exports `cxw-x-thyo` today |
| `cxw-x-thyo-hooks`, `cxw-x-thyo-game`, `cxw-x-thyo-official`, `cxw-x-thyo-heartbeat` | The layer seam: the engine's hooks for crates above it, the game an executable starts, the official executable (shipped as `cxw-x-thyo-client`) that registers CxW X Thyo's in-game parts, the first of them ([layers.md](layers.md#how-a-cxw-x-thyo-crate-plugs-in)) |
| `cxw-x-thyo-dualsense`, `cxw-x-thyo-threads`, `cxw-x-thyo-release-sign`, `cxw-x-thyo-bots`, `xtask` | DualSense and Xbox One output, thread priorities, signed release checksums, load-test bots, repo tasks |
| `launcher/` | GPUI launcher: `main.rs` (UI), `backend.rs` (installs, updates), `cli.rs`, `mcp.rs`, `*_page.rs` |

Other top-level folders: `tools/` (harnesses and dev scripts), `tests/` (Python unit tests: `python3 -m unittest discover -s tests`), `mods/cxw-x-thyo/src/test/java/dev/cxwxthyo/parity/` (Java oracles), `docs/`, `.github/workflows/`. The website (cxw-x-thyo.dev) is the private `cocoxwho-thedev/CxW X Thyo-site`: its build reads `README.md`, `launcher/links.json`, `docs/api/`, `roadmap/roadmap.json` and `crates/cxw-x-thyo-theme/tokens.css` from main.

## `cxw-x-thyo-client`: where things live

| Subsystem | Files |
|---|---|
| Game loop, tick, frame | `game.rs`: `fn run`, `fn tick`, `fn tick_world`, `fn render`; G: `runtime/window_handler.rs` (`impl ApplicationHandler for Game`: `window_event`, `about_to_wait`), `runtime/launch_options.rs` (the command line); L: `clock.rs`, `spans.rs`; `cxw-x-thyo-client-input/src/window.rs` |
| Rendering | L: `gfx.rs` (`Renderer::new`, `Renderer::render`), `gfx/` (cull, occlusion, translucency, upload, timing, lod, weather, stars, end_sky), `*.wgsl`, `particles.rs`, `block_entity_render.rs`, `item_render.rs`, `fog.rs`, `clouds.rs`, `camera.rs`, `first_person.rs`; G: `interface/render_tick.rs`, `interface/frame_geometry.rs` (cracks, sun and moon, first-person hand, rain and snow), `interface/item_draw.rs`, `interface/screen_backgrounds.rs` (panorama, menu blur, border wall) |
| Chunks, streaming, light | L: `streaming.rs` (worker pool: generate, light, mesh), `world.rs`, `chunk.rs`, `chunk_map.rs`, `light.rs`, `mesher.rs` + `mesher/`, `vanillagen.rs` (binds cxw-x-thyo-world's generator), `lod.rs` + `lod/`, `server_terrain.rs` (a server's kept chunks), `ticket_levels.rs`; G: `world/world_loading.rs`, `world/world_entry.rs`, `world/postprocess.rs`, `world/world_update.rs` (`fn update_world`, far terrain) |
| World generation | `crates/cxw-x-thyo-world/src/worldgen/` (`generator*.rs`, `feature_graph.rs`, `structure/`, `carver/`) |
| Block behaviour | `crates/cxw-x-thyo-world/src/level/` (`mod.rs`, `tick.rs`, `hooks.rs`, `redstone.rs`, `place.rs`, `interact.rs`); G: `blocks/block_ticks.rs` (`fn tick_blocks`); game.rs `fn process_level_events` |
| Mobs | L: `mobs.rs` (types), `mobs/` (`ai.rs`, `goals.rs`, `brain.rs`, `*_brain.rs`, `nav.rs`, `path.rs`, `species.rs`, `spawning.rs`, `render.rs`, `anim.rs`); G: `creatures.rs` (ticking, spawning, mob events), one file per mob family (`mobs/dragon.rs`, `mobs/wither.rs`, `mobs/villagers.rs`, `mobs/piglins.rs`, `mobs/golems.rs`...), `mobs/natural_spawning.rs` |
| Other entities | L: `entities.rs`, `projectiles.rs`, `arrows.rs`; G: `items/item_entities.rs` (dropped items, experience orbs), `boats.rs`, `entities/minecarts.rs`, `mobs/mounts.rs`, `entities/armor_stands.rs`, `entities/paintings.rs`, `frames.rs`, `entities/fireworks.rs`, `entities/tnt.rs`, `entities/explosion.rs` |
| Player actions | game.rs (`fn tick_mining`, `fn break_block`); G: `items/use_hand.rs` (`fn use_hand`), `items/item_actions.rs` (`fn use_item`), `entities/melee.rs` (`fn attack`), `items/hand.rs`, `items/combat.rs`, `items/consume.rs`, `items/using_item.rs` (an item in use, tick by tick), `items/potions.rs`, `items/shield.rs`, `items/crossbow.rs`, `items/trident.rs`, `items/fishing.rs`; L: `motion.rs` + `motion/` (movement), `collisions.rs`; crate `cxw-x-thyo-items`: `items.rs`, `item_data.rs`, `enchant.rs`, `blocks.rs` |
| Inventory and containers | L: `menu.rs` (`AbstractContainerMenu.clicked`), `container_screen.rs`, `containers.rs`, `creative.rs`, `crafting.rs`, `recipe_book*.rs`, `stations.rs`, `merchant.rs`; G: `interface/menu_clicks.rs` (`fn menu_ops`, `fn click_inventory`), `blocks/stations.rs`, `items/trading.rs`, `items/recipe_book.rs`, `machines.rs`, `interface/inventory_input.rs` (keys and clicks over a container), `interface/inventory_slots.rs` (slot layout and drawing) |
| Commands | parse: crate `cxw-x-thyo-command` (`args.rs`, `selector.rs`, `tree_*.rs`, `vanilla.rs`); run: G: `commands.rs` (dispatch) + `commands/*.rs` (`admin`, `execute`, `items`, `players`, `world_cmds`...); L: `scoreboard_cmd.rs`, `data_cmd.rs`; `cxw-x-thyo-client-core`: `nbt_path.rs`, `scoreboard.rs`; G: `administration/functions.rs`, `administration/command_blocks.rs` |
| UI screens | `Screen` enum in game.rs; L: `title.rs` + `title/`, `options_ui.rs`, `multiplayer.rs`, `pack_screen.rs`, `settings_shell.rs` (CxW X Thyo's settings screens on it: `extras_ui.rs`, `graphics_ui.rs`, `controller_ui.rs`, `shader_ui.rs`; a page list too long for its column collapses into one row), `screen_draw.rs`, `ui.rs` (widgets), `hud.rs`, `hud_layout.rs`, `hud_overlays.rs`, `hud_kit/` (CxW X Thyo overlays' `Room` and `Plate`, the collapsed page strip `tabs` the shell's page list uses, [ui-kit.md](ui-kit.md)), `pad_glyph.rs` (controller glyphs, by what the button does), `chat.rs`, `tab_list.rs`; G: `interface/startup_menu.rs`, `runtime/loading_screen.rs` (the loading screen, the pre-game `App`), `runtime/resource_loader.rs` (what a start loads, `run_loading`), `interface/screens.rs` (pause, death), `interface/options.rs`, `network/lan_screen.rs`, `interface/chat.rs`, `interface/sign_edit.rs`, `interface/books.rs`, `interface/creative_screen.rs` |
| Multiplayer client | L: `net.rs` (network thread); G: `network/remote/mod.rs` (each `Game` method's mod point, forwarding to `<name>_body` in its feature file), `network/remote/apply_packet.rs` (`fn apply_packet_body`), `network/remote/tick.rs` (`fn tick_remote_body`), `network/remote/` (mob data, objects, projectiles, vehicles, stations) |
| LAN host / server side | L: `lan/` (`conn.rs` handshake + login threads, `hub.rs` + `hub/` play state, `chunks.rs`, `entity.rs`, `tracking.rs`, `guest.rs`, `playerdata.rs`); G: `lan.rs` (`LanHost`), `lan_actions.rs` (`fn as_guest`, `fn tick_guests`), `lan_*.rs` per feature, `network/lan_entities.rs` (tracked entities) |
| Integrated server | G: `world/integrated.rs` (the server thread), `world/levels.rs` (one level per dimension, `fn tick_server`), `world/server_travel.rs` |
| Dedicated server | G: `dedicated.rs`, `dedicated/status.rs`; crates `cxw-x-thyo-server-files`, `cxw-x-thyo-server`, `cxw-x-thyo-anticheat` (L: `lan/anticheat.rs`) |
| Save and load | L: `save.rs` (level.dat, regions, playerdata), `entity_nbt.rs`, `options_file.rs`; `cxw-x-thyo-client-core/src/block_entity_nbt.rs`; G: `world/saving.rs`, `world/persist.rs` (entities), `world/world_session.rs` (opening and closing a world); `crates/cxw-x-thyo-world/src/{region.rs,nbt.rs,datafix/}` |
| Input | game.rs `fn window_event`; G: `interface/play_keys.rs` (`fn key_pressed`), `interface/play_input.rs` (`fn play_mouse`, toggled keys, the hotbar wheel); crate `cxw-x-thyo-client-input` (`keybinds.rs`, `keymapping.rs`, `key_names.rs`, `mouse.rs`, `input.rs`, `interaction_input.rs`, `gamepad.rs`, `clipboard.rs`); L: `osk.rs`; G: `pad.rs`, `interface/pad_menu.rs`, `interface/pad_craft.rs`, `interface/pointer_capture.rs` (mouse look, pointer grab) |
| Audio | L: `audio.rs` (mixer), `sound_engine.rs`, `sound_events.rs`, `music.rs`, `ambience.rs`; G: `interface/music.rs`, `interface/subtitle_hud.rs` |
| Resource packs | L: `packs.rs` + `packs/`, `pack_screen.rs`, `atlas_sources.rs`, `sprites.rs`, `mipmap.rs`, `model_library.rs`, `font.rs`, `mobs/cem.rs` + `mobs/cem_anim.rs` (OptiFine/EMF entity models and their animations); `cxw-x-thyo-client-core/src/lang.rs`; crates `cxw-x-thyo-assets`, `cxw-x-thyo-optifine`; G: `packs.rs` |
| Agent control | L: `control.rs` (socket), `bin/cxw-x-thyo-ctl/`; G: `runtime/control.rs`, `agent.rs`, `events.rs`, `runtime/ui_control.rs` ([agent-control.md](agent-control.md)) |
| Mods | crate `cxw-x-thyo-mods`; G: `runtime/hot_paths/mods.rs`; L: `mod_content.rs`, `mod_list.rs` |
| CxW X Thyo extras, settings | L: `extras.rs`, `graphics.rs`, `settings.rs`, `minimap.rs`; G: `interface/extras.rs` + `extras/` (each extra's glue: `interface/extras/mouse_tweaks.rs`, `interface/extras/sorting.rs`, `entities/pvp.rs`, `interface/extras/reconnect.rs`), `interface/options.rs` |

## How `Game` is organised

- `struct Game` (`game.rs`) holds everything. `game.rs` keeps the core (tick, render, input, inventory, world open/close) and each `game/<feature>.rs` adds an `impl Game<'_>` block for one feature, with its own state types. Fields stay private to the gameplay module and its descendants.
- Find a feature's code: `grep -rn "fn tick_<thing>\|fn <verb>_<thing>" crates/cxw-x-thyo-client/src/game*`; the file is usually `game/<thing>s.rs`. Who calls it: grep the name in `game.rs`'s `fn tick` / `fn tick_world`.
- Fields that say which mode runs: `remote` (this window is a client of a server: multiplayer, LAN guest, or single player on its server thread), `lan` (`LanHost`: this world is open to the network), `integrated` (the window's own server thread), `serving` (this `Game` *is* that server thread), `options.dedicated`. `fn tick` returns `tick_remote()` when `remote` is set; a server ticks its levels (`fn tick_world`).
- A server's players run through the shared gameplay code: `as_guest` swaps the guest's state (position, inventory, mode, mining, item use) into `Game` for one call (`game/lan_actions.rs`), and `levels.rs` swaps whole dimensions in the same way. Changes reach clients through the block log, level events and the entity tracker (`lan/tracking.rs`, `game/network/lan_entities.rs`).
- Shared read-only data: `Resources` (`res`: blocks, items, recipes, mob types, biomes) and `PackResources` (`pack`), both in `game.rs`, their methods in `game/runtime/resource_tables.rs`.

## Single player runs on a server thread

`game/world/integrated.rs` runs a second `Game` (`serving`) on a "Server thread" with one level per dimension; the window joins it as a client through memory (`remote`), exactly as a LAN guest or a dedicated server's player does. A window's `Game` never ticks a world itself: the old in-frame path is gone (`--in-frame` and `--no-server-thread` only print a notice; `CXW_X_THYO_SERVER_THREAD` is ignored). Open `[server-thread]` issues list the gaps left.

Single player, LAN guests and dedicated servers all run the server code, so a fix there serves all three. When you change how the server and its clients talk (packets, tracking, guests, the server thread itself), check it there:

```sh
cargo run --profile fast -p cxw-x-thyo-game -- --resources .local/cxw-x-thyo/26.3 --world T                 # server thread
python3 tools/lan_e2e.py --check <name>                  # host on its server thread, guest is a server client
python3 tools/parity.py dedicated_server server_entities server_player_damage
```
