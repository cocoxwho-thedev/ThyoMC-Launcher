# Built from the repository root: docker build -f crates/cxw-x-thyo-telemetry-server/Dockerfile .
FROM rust:1-slim AS build
WORKDIR /src
# The root manifest only for the shared crate's workspace settings (edition, lints).
COPY Cargo.toml Cargo.toml
# Every crate the server's Cargo.lock builds from a path (tests/test_service_images.py checks the list).
COPY crates/cxw-x-thyo-addresses crates/cxw-x-thyo-addresses
COPY crates/cxw-x-thyo-bench crates/cxw-x-thyo-bench
COPY crates/cxw-x-thyo-core crates/cxw-x-thyo-core
COPY crates/cxw-x-thyo-guest-stack crates/cxw-x-thyo-guest-stack
COPY crates/cxw-x-thyo-hooks crates/cxw-x-thyo-hooks
COPY crates/cxw-x-thyo-perf-format crates/cxw-x-thyo-perf-format
COPY crates/cxw-x-thyo-platform crates/cxw-x-thyo-platform
COPY crates/cxw-x-thyo crates/cxw-x-thyo
COPY crates/cxw-x-thyo-telemetry crates/cxw-x-thyo-telemetry
COPY crates/cxw-x-thyo-telemetry-server crates/cxw-x-thyo-telemetry-server
RUN cargo build --release --locked --manifest-path crates/cxw-x-thyo-telemetry-server/Cargo.toml

FROM debian:stable-slim
COPY --from=build /src/crates/cxw-x-thyo-telemetry-server/target/release/cxw-x-thyo-telemetry-server /usr/local/bin/
# Behind Cloudflare (README "Hosting"): its edge sets CF-Connecting-IP to the client's address.
ENV CXW_X_THYO_TELEMETRY_DB=/data/telemetry.sqlite3 CXW_X_THYO_TELEMETRY_TRUST_PROXY=1 \
    CXW_X_THYO_TELEMETRY_CLIENT_IP_HEADER=cf-connecting-ip
CMD ["cxw-x-thyo-telemetry-server"]
