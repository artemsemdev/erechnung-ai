FROM ghcr.io/astral-sh/uv:0.13.13@sha256:b22461f453ec935bce4a4c3f81f6a0b108868936a28d19ba268187a561bb27af AS uv
FROM python:3.13-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7

RUN apt-get update && apt-get install -y --no-install-recommends \
      clamav openjdk-21-jre-headless poppler-utils tesseract-ocr tesseract-ocr-deu tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=never UV_NO_CACHE=1 PYTHONDONTWRITEBYTECODE=1 OMP_THREAD_LIMIT=1
WORKDIR /app
COPY README.md pyproject.toml uv.lock ./
COPY src ./src
RUN uv sync --locked --no-dev --no-editable
COPY --from=validators /validator-1.6.3-standalone.jar /opt/validators/
COPY --from=validators /Mustang-CLI-2.26.0.jar /opt/validators/
COPY --from=validators /kosit/ /opt/validators/kosit/
COPY --from=scanner / /opt/scanner/
RUN chmod -R a+rX /opt/validators /opt/scanner

USER 10001:10001
ENTRYPOINT ["/app/.venv/bin/python", "-m", "erechnung_ai.pilot.worker"]
