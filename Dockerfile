# Keep the Node version in step with .node-version
FROM node:26.15.1-slim AS frontend
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM debian:testing-20261218-slim
# The certificates are for reaching OctoPrint over HTTPS. PrusaSlicer comes from a dated snapshot, so that every build has the same version. To upgrade, change
# the date and the version together, see docs/prusaslicer-docker.md
RUN rm -f /etc/apt/sources.list.d/* /etc/apt/sources.list \
 && printf 'Types: deb\nURIs: http://snapshot.debian.org/archive/debian/20261220T000000Z\nSuites: testing\nComponents: main\nSigned-By: /usr/share/keyrings/debian-archive-keyring.gpg\nCheck-Valid-Until: no\n' > /etc/apt/sources.list.d/snapshot.sources \
 && apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates prusa-slicer=2.9.6+dfsg-2+b1 \
 && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home --uid 1000 app && install -d -o app -g app /data /app
COPY --from=ghcr.io/astral-sh/uv:0.13.17 /uv /usr/local/bin/uv
USER app
WORKDIR /app
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_NO_DEV=1 UV_NO_CACHE=1
COPY --chown=app backend/pyproject.toml backend/uv.lock backend/.python-version ./
RUN uv sync --locked --no-install-project
COPY --chown=app backend/src ./src
RUN uv sync --locked
COPY --from=frontend /app/dist ./static

ENV PATH=/app/.venv/bin:$PATH DATA_DIR=/data STATIC_DIR=/app/static
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/status', timeout=4)"]
# One process only: it owns the background jobs. Open event streams would otherwise block stopping.
CMD ["uvicorn", "cutter_slicer.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "3"]
