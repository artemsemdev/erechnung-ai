ARG POSTGRES_SOURCE=postgres:18-alpine@sha256:0115267ab5a509022df9319c77be365cef335adb71556c75f60f5360ee247e71
FROM golang:1.26.11-alpine@sha256:ecb67f987aa1a57794c91d19ade7ae0209f2f0f5496aaef9e6ae85ddf92d02ab AS gosu
ENV GOTOOLCHAIN=local GOBIN=/out CGO_ENABLED=0

# The upstream 1.20 executable embeds Go 1.24.6. Rebuild the same source with a patched toolchain.
RUN set -eu; \
    source=github.com/tianon/gosu@29b939aa5bd4dc588af765b8248f6e39150d2565; \
    go install -trimpath "$source"; \
    cp "$(go list -m -f '{{.Dir}}' "$source")/LICENSE" /out/LICENSE

FROM ${POSTGRES_SOURCE}
COPY --from=gosu --chmod=0755 /out/gosu /usr/local/bin/gosu
COPY --from=gosu /out/LICENSE /usr/share/doc/erechnung-gosu/LICENSE
RUN gosu --version | grep -F 'go1.26.11' && test "$(gosu postgres id -u)" = '70'
