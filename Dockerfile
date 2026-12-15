# qgis-mcp — headless QGIS MCP server (stdio)
# Build:  docker build -t qgis-mcp .
# Smoke:  echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"ci","version":"0"}}}' | docker run -i --rm qgis-mcp
FROM ubuntu:24.04

# MCP Registry ownership annotation (required for OCI package verification)
LABEL io.modelcontextprotocol.server.name="io.github.sinus7722/qgis-mcp"

ENV DEBIAN_FRONTEND=noninteractive \
    QT_QPA_PLATFORM=offscreen \
    QGIS_MCP_OUT=/data/out \
    PYTHONUNBUFFERED=1

# Install QGIS 4.4 from qgis.org repository (Ubuntu 24.04 noble)
# Key workaround: use keyserver.ubuntu.com instead of qgis.org redirect
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates gnupg software-properties-common \
    && apt-key adv --keyserver keyserver.ubuntu.com --recv-keys D155B8E6A419C5BE \
    && add-apt-repository "deb https://qgis.org/ubuntu noble main" \
    && apt-get update && apt-get install -y --no-install-recommends \
        python3 python3-pip python3-qgis \
    && rm -rf /var/lib/apt/lists/*

# FastMCP. --ignore-installed: debian's jsonschema has no RECORD and pip
# refuses to overwrite it; --break-system-packages: PEP 668 on 24.04.
RUN pip3 install --break-system-packages --ignore-installed --no-cache-dir "mcp>=1.2,<2"

WORKDIR /app
COPY server.py doctor.py osm_fetch.py /app/

# writable output root + QGIS profile dir (QGIS needs a HOME).
# No fixed UID: python3-qgis deps already claim 1000.
RUN mkdir -p /data/out /home/qgis/.local/share/qgis \
    && useradd -m qgis \
    && chown -R qgis:qgis /data /home/qgis /app
USER qgis
ENV HOME=/home/qgis \n    QGIS_MCP_OUT=/app/out

EXPOSE 8000
ENTRYPOINT ["python3", "/app/server.py"]
