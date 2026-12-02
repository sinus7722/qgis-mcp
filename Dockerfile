# qgis-mcp — headless QGIS MCP server (stdio)
# Build:  docker build -t qgis-mcp .
# Smoke:  echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"ci","version":"0"}}}' | docker run -i --rm qgis-mcp
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    QT_QPA_PLATFORM=offscreen \
    QGIS_MCP_OUT=/data/out \
    PYTHONUNBUFFERED=1

# QGIS official repo (LTR) + python3-qgis for PyQGIS bindings
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates curl gnupg python3 python3-pip \
    && mkdir -p /etc/apt/keyrings \
    && curl -fsSL https://qgis.org/downloads/qgis-2024.gpg.key \
       | gpg --dearmor -o /etc/apt/keyrings/qgis-archive-keyring.gpg \
    && echo "deb [signed-by=/etc/apt/keyrings/qgis-archive-keyring.gpg] https://qgis.org/ubuntu-ltr noble main" \
       > /etc/apt/sources.list.d/qgis.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends python3-qgis \
    && rm -rf /var/lib/apt/lists/*

# FastMCP (mcp package) — pip with --break-system-packages on Ubuntu 24.04
RUN pip3 install --break-system-packages --no-cache-dir "mcp>=1.2,<2"

WORKDIR /app
COPY server.py doctor.py osm_fetch.py /app/

# writable output root + QGIS profile dir (QGIS needs a HOME)
RUN mkdir -p /data/out /home/qgis/.local/share/qgis \
    && useradd -m -u 1000 qgis \
    && chown -R qgis:qgis /data /home/qgis /app
USER qgis
ENV HOME=/home/qgis

EXPOSE 8000
ENTRYPOINT ["python3", "/app/server.py"]
