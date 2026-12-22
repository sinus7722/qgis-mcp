# qgis-mcp

[中文文档](README.md) | **English**

[![MCP server](https://glama.ai/mcp/servers/sinus7722/qgis-mcp/badges/score.svg)](https://glama.ai/mcp/servers/sinus7722/qgis-mcp)
[![Agensi](https://img.shields.io/badge/Agensi-Skill_Listing_(Free)-4f46e5)](https://www.agensi.io/skills/qgis-mcp)
[![MCP Registry](https://img.shields.io/badge/MCP_Registry-Listed-6d28d9)](https://registry.modelcontextprotocol.io/#/io.github.sinus7722%2Fqgis-mcp)

MCP server that turns QGIS into an AI-usable cartography backend: 4 tools for map
inspection, rendering, print-layout composition, and OSM data fetching — with
semantic cartography (gov stars, hospital crosses, school triangles, double
railways) and GB/T 20257-style map furniture built in.

**Positioning**: unlike existing QGIS MCP servers (which are screen-automation
wrappers around the GUI), this one drives PyQGIS headless (`QT_QPA_PLATFORM=offscreen`)
— no GUI, no screenshots-of-screenshots, safe to run on a server.

![Demo](examples/demo.gif)

*Progressive render: parks -> hospital crosses -> school triangles -> labels -> print-layout composition (title/legend/scale bar/attribution).*

## Tools

| Tool | What it does |
|---|---|
| `qgis_info` | Layer/file inspection: CRS, feature count, extent, fields |
| `qgis_render` | Quick snapshot PNG of stacked layers (no legend) |
| `qgis_compose` | Print-layout composition: title, legend, scale bar (auto-calibrated), north arrow, km grid, double map frame, **auto data-attribution footer** |
| `qgis_fetch_osm` | Fetch POIs/features from Overpass API (free, no key): 15 presets (hospital/school/park/road/building…), mirror fallback, auto file-splitting per kind |

Semantic symbol layers trigger automatically from file names/fields: five-pointed
stars for government, cross_fill for hospitals, triangles for schools, double-line
railways, hatched risk zones.

## Quick start

**Requirements**: Windows 10+, [QGIS 3.34+ (LTR 3.44 recommended)](https://qgis.org/download/),
and one reachable Overpass mirror.

**Install (recommended)** — one command puts the server (with its MCP SDK
dependencies) into QGIS's own python; since v0.2.1 there is no manual fastmcp
step:

```bash
"<QGIS>\bin\python-qgis-ltr.bat" -m pip install qgis-mcp
```

Then install the probe (any python; it's just an install helper) — it locates
your QGIS and prints a ready-to-paste client config:

```bash
pip install qgis-mcp
qgis-mcp --check
```

```json
{
  "mcpServers": {
    "qgis": {
      "command": "C:\\Program Files\\QGIS 3.44.12\\bin\\python-qgis-ltr.bat",
      "args": ["-m", "server"]
    }
  }
}
```

Rendered maps default to `~\qgis-mcp-out` (override with `QGIS_MCP_OUT`).
Offline install: grab `qgis-mcp-<ver>-offline.zip` or the `.whl` from
[Releases](https://github.com/sinus7722/qgis-mcp/releases), or a plain
`pip install qgis-mcp` from PyPI (published automatically via Trusted
Publishing).

**Step 1 — run the doctor first:**

```bash
cmd /c qgis_env.bat doctor.py     # full check inside the QGIS python env
python doctor.py --no-net         # offline mode (skips mirror probes)
```

It checks OSGeo4W location/version, PyQGIS & SDK imports, out-dir writability and
Overpass reachability — and tells you in plain words how to fix what's missing.
Exit codes: 0 all good / 1 warnings / 2 blocking.

**Step 2 — start the server** (stdio MCP):

```bash
cmd /c qgis_env.bat
```

**Step 3 — fetch real data and render it:**

```json
{"tool": "qgis_fetch_osm",
 "args": {"bbox": [23.10, 113.25, 23.16, 113.33],
          "kinds": ["hospital", "school", "park"],
          "out_path": "D:/.../out/gz_poi.geojson"}}
```

bbox order is **[south, west, north, east]** (Overpass convention) — validated
upfront with an actionable error if you get it wrong.

Then `qgis_compose` the resulting GeoJSON files into an A4 landscape PNG with
title/legend/scale bar/north arrow. See [README.md](README.md) for the full
tool reference, semantic symbol details, and QA pipeline.

**Docker (Linux containers, no QGIS install needed):** the official image is
published on GHCR (public, free, anonymous pull):

```bash
docker pull ghcr.io/sinus7722/qgis-mcp:latest
docker run -i --rm ghcr.io/sinus7722/qgis-mcp:latest   # stdio MCP, same JSON-RPC flow
```

## Data license (ODbL)

Code is MIT. Data fetched via `qgis_fetch_osm` is **OpenStreetMap data under
ODbL 1.0** (© OpenStreetMap contributors) — the MIT license does **not** cover
it. Redistribution of fetched results or derived maps requires attribution.
The pipeline handles this automatically: attribution is embedded in every
GeoJSON `_meta`, returned by `qgis_fetch_osm`, and rendered as a footer on
`qgis_compose` output (opt out with `attribution: "none"`).

## Known limitations

- OSM POI coverage outside large Chinese cities is sparse (measured: a
  prefecture-level county with ~1M population has 0 hospitals, 2 schools in
  OSM). Fine for road skeletons and large-city work; for public-service
  mapping in counties/townships bring your own data (an AMap adapter is planned).
- PNG/JPG rasters have no embedded CRS. Since v0.2.2 the server reads a
  sidecar `.prj` when present; otherwise it infers the CRS from the extent
  magnitude (pixel-kilometre scale → EPSG:3857, degrees → EPSG:4326) and
  reports the guess in `crs_notes` on every render/compose result instead of
  failing silently. If the note shows a guess, prefer converting to GeoTIFF
  (`gdal_translate -a_srs EPSG:4326 in.png out.tif`).
- QGIS 3.34+ required; tested on 3.44.12 LTR (OSGeo4W, offscreen).
- Chinese map-output conventions (GB/T 20257) are baked in; the layout is
  A4 landscape with kilometre grids — themable but opinionated.
