# Bellek servisi (mcp-memory-service) icin tasinabilir imaj.
# Hedef: Hetzner AMD EPYC (linux/amd64); Mac'te linux/arm64 da derlenir.
# Derleme: docker buildx build --platform linux/amd64,linux/arm64 -t metaops/memory:13.1.0 .
FROM python:3.12.12-slim-bookworm

ARG MEMORY_VERSION=13.1.0
ENV PIP_NO_CACHE_DIR=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    MEMORY_DATA_DIR=/data \
    MEMORY_HOST=0.0.0.0 \
    MEMORY_PORT=8766

RUN pip install "mcp-memory-service==${MEMORY_VERSION}" \
        "onnxruntime==1.23.2" "tokenizers==0.22.2" "huggingface-hub" \
 && useradd --create-home --uid 10001 memory \
 && mkdir -p /data && chown memory:memory /data

COPY run.sh /usr/local/bin/memory-run
RUN chmod 0755 /usr/local/bin/memory-run

USER memory
VOLUME ["/data"]
EXPOSE 8766
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import socket;s=socket.create_connection(('127.0.0.1',8766),3)" || exit 1
ENTRYPOINT ["/usr/local/bin/memory-run"]
