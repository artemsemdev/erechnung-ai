FROM ghcr.io/astral-sh/uv:0.13.13@sha256:b22461f453ec935bce4a4c3f81f6a0b108868936a28d19ba268187a561bb27af AS uv
FROM docker:29-cli@sha256:4e60c31615e83523afbb59773b25d055c0da9edcd5f80a4c6a6eebad49de1a25 AS docker_cli
FROM python:3.13-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
RUN apt-get update && apt-get install -y --no-install-recommends openjdk-21-jre-headless fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
COPY --from=uv /uv /usr/local/bin/uv
COPY --from=docker_cli /usr/local/bin/docker /usr/local/bin/docker
ENV UV_PYTHON_DOWNLOADS=never UV_NO_CACHE=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp LANG=C.UTF-8
WORKDIR /app
COPY README.md pyproject.toml uv.lock ./
COPY src ./src
RUN uv sync --locked --no-dev --no-editable --extra review
COPY --from=validators /validator-1.6.3-standalone.jar /opt/validators/
COPY --from=validators /Mustang-CLI-2.26.0.jar /opt/validators/
COPY --from=validators /kosit/ /opt/validators/kosit/
COPY samples/kosit/ /opt/fixtures/kosit/
COPY samples/m2/ /opt/fixtures/m2/
COPY samples/m3/ /opt/fixtures/m3/
COPY scripts/offline_operations.py /opt/operations/offline_operations.py
COPY scripts/offline_probes.py /opt/operations/offline_probes.py
COPY scripts/m2_inference_relay.py /opt/operations/m2_inference_relay.py
USER 10001:10001
ENTRYPOINT ["/app/.venv/bin/erechnung-ai"]
