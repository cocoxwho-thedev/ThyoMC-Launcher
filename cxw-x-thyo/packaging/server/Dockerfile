# cxw-x-thyo-server in a container (docs/server.md, section 3). Build context: the repository root:
#   docker build -f packaging/server/Dockerfile -t cxw-x-thyo-server .
#
# The image holds none of Minecraft's files. Prepare them on the host from your own Minecraft 26.3
# (cxw-x-thyo-prepare --prepare, see packaging/PLAY.txt) and mount the folder it writes, read-only:
#   docker run -d --name cxw_x_thyo -p 25565:25565 --stop-timeout 180 \
#     -v cxw-x-thyo-data:/data \
#     -v /path/to/.local/cxw-x-thyo/26.3:/opt/cxw_x_thyo/.local/cxw-x-thyo/26.3:ro \
#     -e CXW_X_THYO_EULA=true -e CXW_X_THYO_WHITELIST=true -e CXW_X_THYO_PLAYERS=Alex,Steve -e CXW_X_THYO_OP=Alex \
#     cxw-x-thyo-server
#
# CXW_X_THYO_EULA=true accepts the Minecraft EULA (https://aka.ms/MinecraftEULA) for this server. The first
# start writes /data/server.toml from CXW_X_THYO_* (EULA, WORLD, SEED, PORT, WHITELIST, PLAYERS, OP); later
# starts use the file. Manage it with `docker exec cxw_x_thyo cxw-x-thyo-server status|cmd|backup|logs ...`.
FROM rust:1-slim-bookworm AS build
WORKDIR /src
COPY . .
# Optional override for builds from a gitless source archive; git clones resolve HEAD from .git.
ARG CXW_X_THYO_GAME_BUILD_ID
# The server build of the game (no sound, no controllers: it needs neither ALSA nor udev) as cxw-x-thyo-engine.
RUN cargo build --release --locked -p cxw-x-thyo-game --no-default-features --bin cxw-x-thyo \
    && cargo build --release --locked -p cxw-x-thyo-server --bin cxw-x-thyo-server \
    && mkdir /out && cp target/release/cxw-x-thyo /out/cxw-x-thyo-engine && cp target/release/cxw-x-thyo-server /out/

FROM debian:bookworm-slim
RUN useradd --system --home-dir /data --shell /usr/sbin/nologin cxw_x_thyo \
    && mkdir -p /data /opt/cxw_x_thyo/.local/cxw-x-thyo \
    && chown cxw_x_thyo:cxw_x_thyo /data
COPY --from=build /out/ /opt/cxw_x_thyo/
ENV PATH=/opt/cxw_x_thyo:$PATH \
    CXW_X_THYO_NO_AUDIO=1
WORKDIR /data
VOLUME /data
EXPOSE 25565
USER cxw_x_thyo
# SIGTERM makes cxw-x-thyo-server stop the game cleanly (it saves first): give it --stop-timeout 180.
CMD ["sh", "-c", "test -f server.toml || cxw-x-thyo-server init --yes || exit 1; exec cxw-x-thyo-server run"]
