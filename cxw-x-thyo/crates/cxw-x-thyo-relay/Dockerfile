# The Play with friends relay, for anyone to run (docs/play-with-friends.md, "Running your own relay").
# Build context: the repository root (the workspace's manifests and lockfile):
#   docker build -f crates/cxw-x-thyo-relay/Dockerfile -t cxw-x-thyo-relay .
FROM rust:1-slim-bookworm AS build
WORKDIR /src
COPY . .
RUN cargo build --release --locked -p cxw-x-thyo-relay \
    && cp target/release/cxw-x-thyo-relay /cxw-x-thyo-relay

FROM debian:bookworm-slim
COPY --from=build /cxw-x-thyo-relay /usr/local/bin/cxw-x-thyo-relay
ENV PORT=7000
EXPOSE 7000
USER nobody
CMD ["cxw-x-thyo-relay"]
