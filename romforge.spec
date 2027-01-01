# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec para empaquetar ROMForge en dist/ROMForge/ROMForge.exe."""

from PyInstaller.utils.hooks import collect_all

datas = [("ui", "ui")]
binaries = []
hiddenimports = [
    "clr",
    "bottle",
    "proxy_tools",
    "webview.platforms.winforms",
    "webview.platforms.edgechromium",
]

for pkg in ("webview", "pythonnet", "clr_loader"):
    p_datas, p_bins, p_hidden = collect_all(pkg)
    datas += p_datas
    binaries += p_bins
    hiddenimports += p_hidden

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tests", "pytest"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ROMForge",
    icon="ui/icon.ico",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="ROMForge",
)
