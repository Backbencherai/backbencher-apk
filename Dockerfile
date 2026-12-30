FROM node:22-slim AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.8 /uv /usr/local/bin/uv
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
# Locked versions throughout. PyTorch comes from the CPU index, which avoids several GB of CUDA libraries.
ARG TORCH_INDEX=https://download.pytorch.org/whl/cpu
RUN uv venv /venv && export VIRTUAL_ENV=/venv \
 && uv export --frozen --no-dev --no-emit-project --prune torch -o /tmp/req.txt \
 && uv pip install --no-cache --index-url "$TORCH_INDEX" "torch==$(python -c 'import tomllib;print(next(p["version"] for p in tomllib.load(open("uv.lock","rb"))["package"] if p["name"]=="torch"))')" \
 && uv pip install --no-cache --require-hashes -r /tmp/req.txt
COPY backend/terminal ./terminal
COPY --from=ui /ui/dist /ui
RUN useradd -r -u 10001 -d /data app && mkdir /data && chown app /data
ENV PATH=/venv/bin:$PATH PYTHONUNBUFFERED=1 TERMINAL_DATA_DIR=/data TERMINAL_STATIC_DIR=/ui HF_HOME=/data/hf MPLCONFIGDIR=/data/mpl NUMBA_CACHE_DIR=/data/numba
USER app
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --start-period=40s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/health', timeout=5)"]
ENTRYPOINT ["python", "-m", "terminal.cli"]
CMD ["serve", "--host", "0.0.0.0"]
