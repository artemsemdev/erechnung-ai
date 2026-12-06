ARG WORKER_BASE
FROM ${WORKER_BASE}
COPY --from=scanner --chmod=755 / /opt/scanner-update/
ENV ERECHNUNG_SCANNER_SNAPSHOT=/opt/scanner-update
