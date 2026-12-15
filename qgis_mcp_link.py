# -*- coding: utf-8 -*-
"""qgis-mcp install helper / config printer.

Runs on ANY python (pip/uvx/pipx). Locates the local QGIS (OSGeo4W) install
and either injects this package into QGIS's own python, or prints the
ready-to-paste MCP client config.

Usage:
    qgis-mcp                 print found QGIS + MCP config JSON
    qgis-mcp --check         same, verbose
    qgis-mcp --install       pip install qgis-mcp INTO the QGIS python
    qgis-mcp --install PATH  install a local wheel/sdist instead

Exit codes: 0 ok, 1 QGIS not found, 2 install failed.
Stdlib only; ASCII-only output (Windows console GBK safe).
"""
import argparse
import glob
import os
import re
import subprocess
import sys

__version__ = "0.2.1"


def find_qgis():
    """Return (root, bat_path) for the newest local QGIS/OSGeo4W install."""
    pats = [os.environ.get("OSGEO4W_ROOT") or "",
            os.path.expandvars(r"%ProgramFiles%\QGIS*"),
            os.path.expandvars(r"%ProgramFiles(x86)%\QGIS*"),
            r"C:\OSGeo4W*",
            os.path.expandvars(r"%LocalAppData%\Programs\QGIS*")]
    roots = []
    for p in pats:
        if p:
            roots += glob.glob(p)
    for r in sorted(set(roots), reverse=True):
        if os.path.isfile(os.path.join(r, "bin", "o4w_env.bat")):
            bat = None
            for name in ("python-qgis-ltr.bat", "python-qgis.bat", "python.bat"):
                cand = os.path.join(r, "bin", name)
                if os.path.isfile(cand):
                    bat = cand
                    break
            if bat:
                return r, bat
    return None, None


def print_config(root, bat):
    out_dir = os.path.join(os.path.expanduser("~"), "qgis-mcp-out")
    print()
    print("MCP client config (stdio) - paste into your client:")
    print(json_cfg(root, bat))
    print()
    print("Notes:")
    print("  * rendered maps go to: " + out_dir)
    print("    (override with env QGIS_MCP_OUT)")
    print("  * DSH/Hermes yaml variant:")
    print("      command: " + bat.replace("\\", "/"))
    print("      args: ['-m', 'server']")
    print("  * full environment self-check:")
    print("      cmd /c \"<repo>\\qgis_env.bat\" doctor.py")


def json_cfg(root, bat):
    import json
    return json.dumps({
        "mcpServers": {
            "qgis": {
                "command": bat,
                "args": ["-m", "server"],
            }
        }
    }, indent=2)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="qgis-mcp",
                                 description="qgis-mcp install helper")
    ap.add_argument("--install", nargs="?", const="qgis-mcp", default=None,
                    metavar="SPEC", help="pip install SPEC into the QGIS python")
    ap.add_argument("--check", action="store_true", help="only print status")
    ap.add_argument("--version", action="store_true")
    args = ap.parse_args(argv)

    if args.version:
        print(__version__)
        return 0

    root, bat = find_qgis()
    if not root:
        print("[FAIL] QGIS (OSGeo4W) not found.")
        print("  looked in: %%ProgramFiles%%\\QGIS*, C:\\OSGeo4W*, OSGEO4W_ROOT,")
        print("             %%LocalAppData%%\\Programs\\QGIS*")
        print("  install QGIS 3.34+ from https://qgis.org/download/ (OSGeo4W),")
        print("  or set OSGEO4W_ROOT to your install root and retry.")
        return 1

    m = re.search(r"(\d+)\.(\d+)", os.path.basename(root))
    ver = ".".join(m.groups()) if m else "?"
    print("[OK]   QGIS root : " + root)
    print("[OK]   version  : " + ver)
    print("[OK]   launcher : " + bat)

    if args.install:
        cmd = [bat, "-m", "pip", "install", "--upgrade", args.install]
        print("[..]   running: " + " ".join(cmd))
        rc = subprocess.call(cmd)
        if rc != 0:
            print("[FAIL] pip install into QGIS python failed (exit %d)." % rc)
            return 2
        print("[OK]   qgis-mcp installed into QGIS python.")
        print_config(root, bat)
        return 0

    print_config(root, bat)
    return 0


if __name__ == "__main__":
    sys.exit(main())
