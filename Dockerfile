FROM debian:bookworm-slim AS web-builder
ARG FLUTTER_VERSION=3.47.7
ARG FLUTTER_SHA256=af7455f540df951184c7953fbe3cf884766e7541dacf8571f9f582db03dd6230
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates curl git unzip xz-utils zip \
    && rm -rf /var/lib/apt/lists/* \
    && curl -fsSL "https://storage.googleapis.com/flutter_infra_release/releases/stable/linux/flutter_linux_${FLUTTER_VERSION}-stable.tar.xz" -o /tmp/flutter.tar.xz \
    && echo "${FLUTTER_SHA256}  /tmp/flutter.tar.xz" | sha256sum -c - \
    && mkdir -p /sdks \
    && tar --no-same-owner -xJf /tmp/flutter.tar.xz -C /sdks \
    && rm /tmp/flutter.tar.xz \
    && git config --global --add safe.directory /sdks/flutter
ENV PATH="/sdks/flutter/bin:/sdks/flutter/bin/cache/dart-sdk/bin:${PATH}" \
    CI=true
RUN flutter config --disable-analytics --enable-web && flutter precache --web
WORKDIR /app
COPY app/pubspec.yaml app/pubspec.lock ./
RUN flutter pub get
COPY app/ ./
RUN flutter build web --release --no-tree-shake-icons

FROM ghcr.io/astral-sh/uv:0.9.5 AS uv
FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /workspace/server
COPY server/pyproject.toml server/uv.lock ./
COPY server/shelfsight ./shelfsight
RUN uv sync --frozen --no-dev
COPY app/assets/defaults.json /workspace/app/assets/defaults.json
COPY --from=web-builder /app/build/web /workspace/app/build/web
RUN useradd --create-home --uid 10001 shelfsight
USER shelfsight
ENV SHELFSIGHT_RUNTIME_DIR=/tmp/shelfsight \
    SHELFSIGHT_CLOUD_MODE=true \
    PYTHONUNBUFFERED=1
EXPOSE 8080
CMD ["/workspace/server/.venv/bin/python", "-m", "shelfsight.cloud"]
