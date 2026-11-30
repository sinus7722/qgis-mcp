# -*- coding: utf-8 -*-
"""qgis-mcp doctor — environment self-check for fresh machines.

Run BEFORE wiring the MCP server into a client:
    cmd /c qgis_env.bat doctor.py    (checks inside the QGIS python env)
    python doctor.py --no-net        (offline mode; skips Overpass probes)

Exit codes: 0 = all good, 1 = warnings only, 2 = blocking failures.
Stdlib only; ASCII-only output (Windows console GBK safe).
"""
import glob
import os
import platform
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from osm_fetch import MIRRORS  # single source of truth for mirror list

OK, WARN, FAIL = "[OK]  ", "[WARN]", "[FAIL]"
_results = []


def _rec(level, msg, hint=""):
    print(f"{level}  {msg}")
    if hint and level != OK:
        print(f"      -> {hint}")
    _results.append(level)


def main() -> int:
    print("qgis-mcp doctor")
    print("=" * 62)

    # 1) OS ------------------------------------------------------------
    if sys.platform == "win32":
        _rec(OK, f"OS: Windows {platform.release()}")
    else:
        _rec(WARN, f"OS: {platform.system()} {platform.release()}",
             "OSGeo4W paths below are Windows-specific; on Linux install QGIS "
             "from distro packages and run server.py with its python.")

    # 2) QGIS / OSGeo4W ------------------------------------------------
    qroot, qver = None, None
    roots = []
    for pat in (r"C:\Program Files\QGIS*", r"C:\OSGeo4W*",
                r"D:\Program Files\QGIS*", r"D:\OSGeo4W*"):
        roots += glob.glob(pat)
    for r in sorted(roots, reverse=True):
        if os.path.isfile(os.path.join(r, "bin", "o4w_env.bat")):
            qroot = r
            m = re.search(r"(\d+)\.(\d+)", os.path.basename(r))
            if m:
                qver = (int(m.group(1)), int(m.group(2)))
            break
    if not qroot:
        _rec(FAIL, "QGIS (OSGeo4W) not found",
             "Install QGIS LTR from https://qgis.org (OSGeo4W installer), "
             "e.g. C:\\Program Files\\QGIS 3.44.x. Server runs on QGIS's own python.")
    else:
        if qver and qver >= (3, 34):
            _rec(OK, f"QGIS root: {qroot} ({qver[0]}.{qver[1]})")
        elif qver:
            _rec(WARN, f"QGIS root: {qroot} ({qver[0]}.{qver[1]})",
                 "Tested on 3.34+; LTR 3.44 recommended.")
        else:
            _rec(OK, f"QGIS root: {qroot} (version not parseable from folder name)")

    # 3) PyQGIS importable in THIS interpreter --------------------------
    in_env = "QGIS_PREFIX_PATH" in os.environ
    try:
        import qgis.core  # noqa: F401
        _rec(OK, "PyQGIS importable in this interpreter")
    except Exception as e:
        if in_env:
            _rec(FAIL, "PyQGIS import failed inside QGIS env", repr(e))
        else:
            _rec(FAIL, "This interpreter cannot import qgis.core",
                 "Run via the launcher instead:  cmd /c qgis_env.bat doctor.py")

    # 4) MCP python SDK -------------------------------------------------
    try:
        import fastmcp  # noqa: F401
        _rec(OK, f"fastmcp {getattr(fastmcp, '__version__', '')} importable")
    except Exception:
        try:
            import mcp  # noqa: F401
            _rec(OK, "mcp importable (fastmcp missing, mcp present)")
        except Exception:
            _rec(FAIL, "Neither fastmcp nor mcp importable",
                 "Install into QGIS's python: "
                 "\"<QGIS>\\bin\\python-qgis-ltr.bat\" -m pip install fastmcp")

    # 5) out dir writable -----------------------------------------------
    outd = os.environ.get("QGIS_MCP_OUT") or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "out")
    try:
        os.makedirs(outd, exist_ok=True)
        probe = os.path.join(outd, ".doctor_probe")
        with open(probe, "w") as f:
            f.write("x")
        os.remove(probe)
        _rec(OK, f"out dir writable: {outd}")
    except Exception as e:
        _rec(FAIL, f"out dir not writable: {outd}", repr(e))

    # 6) Overpass mirrors ------------------------------------------------
    if "--no-net" in sys.argv:
        print("[SKIP]  Overpass probes (--no-net)")
    else:
        data = urllib.parse.urlencode({"data":
            "[out:json][timeout:5];node(50.7,7.1,50.8,7.2)[amenity=hospital];out center 1;"
        }).encode()
        good = 0
        for url in MIRRORS:
            name = urllib.parse.urlsplit(url).netloc
            try:
                req = urllib.request.Request(
                    url, data=data, headers={"User-Agent": "qgis-mcp-doctor/0.1"})
                t0 = time.time()
                with urllib.request.urlopen(req, timeout=10) as resp:
                    resp.read(64)
                _rec(OK, f"Overpass mirror {name}: {int((time.time()-t0)*1000)} ms")
                good += 1
            except urllib.error.HTTPError as e:
                _rec(WARN, f"Overpass mirror {name}: HTTP {e.code}",
                     "Mirror down or WAF-blocked; fetch tries mirrors in order, "
                     "one reachable is enough.")
            except Exception as e:
                _rec(WARN, f"Overpass mirror {name}: {type(e).__name__}",
                     "Network/firewall issue; qgis_fetch_osm needs >=1 reachable mirror.")
        if good == 0:
            _rec(FAIL, "No Overpass mirror reachable",
                 "Check proxy/firewall. VPN users: allow overpass domains.")

    # summary -------------------------------------------------------------
    n_ok = _results.count(OK)
    n_w, n_f = _results.count(WARN), _results.count(FAIL)
    print("-" * 62)
    print(f"summary: {n_ok} ok, {n_w} warn, {n_f} fail")
    if n_f:
        print("Fix [FAIL] items above, then re-run.")
        return 2
    if n_w:
        print("Usable with warnings (see hints above).")
        return 1
    print("Environment looks good. Next:  cmd /c qgis_env.bat   (starts the MCP server)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
