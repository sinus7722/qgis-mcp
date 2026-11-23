@echo off
rem ==== QGIS MCP launcher: reuse OSGeo4W env, then run server.py or a given .py ====
rem NOTE: NO Chinese comments in this file - cmd parses bat as ANSI/GBK
rem NOTE: no pipes here! pipes spawn child cmd via COMSPEC, absent in clean envs
rem       (MCP client spawn) => script dies silently. Use if /i instead.
rem NOTE: do NOT call python-qgis-ltr.bat (last line `python %*` = REPL trap)
call "C:\Program Files\QGIS 3.44.12\bin\o4w_env.bat"

rem --- env vars from python-qgis-ltr.bat (minus its final `python %*`) ---
path %OSGEO4W_ROOT%\apps\qgis-ltr\bin;%PATH%
set QGIS_PREFIX_PATH=%OSGEO4W_ROOT:\=/%/apps/qgis-ltr
set GDAL_FILENAME_IS_UTF8=YES
set VSI_CACHE=TRUE
set VSI_CACHE_SIZE=1000000
set QT_PLUGIN_PATH=%OSGEO4W_ROOT%\apps\qgis-ltr\qtplugins;%OSGEO4W_ROOT%\apps\qt5\plugins
rem --- reset PYTHONPATH: inherited venv site-packages (cp311) breaks QGIS py312 ---
set PYTHONPATH=%OSGEO4W_ROOT%\apps\qgis-ltr\python

rem --- headless + MCP compat (NO_PROXY: fastmcp/httpx crash, see cad-mcp) ---
set QT_QPA_PLATFORM=offscreen
set NO_PROXY=127.0.0.1,localhost
set no_proxy=127.0.0.1,localhost
set QGIS_MCP_OUT=%~dp0out

rem --- first arg ending in .py => run that script; else run MCP server ---
set ARGEXT=%~x1
if /i "%ARGEXT%"==".py" (
    python %*
) else (
    python "%~dp0server.py" %*
)
