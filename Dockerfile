# Shared by development and the deployed image, so both use the same Python and packages.
FROM python:3.14-slim AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt /tmp/
RUN pip install --no-cache-dir --only-binary :all: -r /tmp/requirements.txt

# Development tools, used by the dev container and the pipeline checks.
FROM base AS dev
ARG BIOME_VERSION=2.6.12
ARG BIOME_SHA256=d28f1c467655b1e1dd0a90e3459d6f954c50a9e9f463838042fd82ddb2dee400
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl git openssh-client procps sqlite3 \
    && rm -rf /var/lib/apt/lists/* \
    && curl -fsSL -o /usr/local/bin/biome "https://github.com/biomejs/biome/releases/download/%40biomejs/biome%40${BIOME_VERSION}/biome-linux-x64" \
    && echo "${BIOME_SHA256}  /usr/local/bin/biome" | sha256sum -c - \
    && chmod 755 /usr/local/bin/biome
COPY requirements-dev.txt /tmp/
RUN pip install --no-cache-dir --only-binary :all: -r /tmp/requirements-dev.txt \
    && useradd --create-home --uid 1000 --shell /bin/bash dev \
    && install -d -o dev -g dev /data /home/dev/.claude /workspace
USER dev
WORKDIR /workspace

# The deployed image. It is the default target, so it stays last.
FROM base AS app
WORKDIR /srv
COPY app ./app
RUN install -d -o 99 -g 100 /data
# Shown at the bottom of every page. The pipeline sets both, such as 0.1 and 29 Dec 2026.
ARG VERSION="" BUILD_DATE=""
ENV BUILD_VERSION=$VERSION BUILD_DATE=$BUILD_DATE
# Starts as root to prepare /data, then runs the app as 99:100.
ENTRYPOINT ["sh", "/srv/app/start.sh"]
EXPOSE 8000
HEALTHCHECK --interval=60s --timeout=10s --start-period=60s --start-interval=2s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=8)"]
CMD ["python", "-m", "app"]
