FROM rust:1-bookworm AS builder
WORKDIR /build
COPY Cargo.toml Cargo.lock ./
COPY services/api/Cargo.toml services/api/Cargo.toml
COPY services/api/src services/api/src
RUN cargo build --release --locked --package littoral-api

FROM debian:bookworm-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --create-home littoral
WORKDIR /srv/littoral
COPY --from=builder /build/target/release/littoral-api /usr/local/bin/littoral-api
USER 10001:10001
ENV LITTORAL_API_BIND=0.0.0.0:8080 \
    LITTORAL_PROJECT_ROOT=/srv/littoral
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD curl --fail --silent http://127.0.0.1:8080/api/v1/health || exit 1
ENTRYPOINT ["/usr/local/bin/littoral-api"]
