# -*- mode: python ; coding: utf-8 -*-
# XiaoEr Oracle Docker DB Tool - PyInstaller spec (run from the project root)
# Windows: builds dist/XiaoEr-Oracle-DB-Tool.exe
# macOS:   builds dist/XiaoEr-Oracle-DB-Tool.app (arm64, Apple Silicon); needs assets/icon.icns
import sys
IS_MAC = sys.platform == 'darwin'
APP_ICON = 'assets/icon.icns' if IS_MAC else 'assets/icon.ico'

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('config/default_config.json', 'config'),
        ('assets/icon.ico', 'assets'),
        ('assets/logo.png', 'assets'),
        ('assets/background.png', 'assets'),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='XiaoEr-Oracle-DB-Tool',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch='arm64' if IS_MAC else None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[APP_ICON],
    version=None,
)

if IS_MAC:
    app = BUNDLE(
        exe,
        name='XiaoEr-Oracle-DB-Tool.app',
        icon=APP_ICON,
        bundle_identifier='com.nekofly.xiaoer.oracledbtool',
        info_plist={
            'CFBundleName': 'XiaoEr Oracle DB Tool',
            'CFBundleDisplayName': 'XiaoEr Oracle DB Tool',
            'CFBundleShortVersionString': '2.0.0',
            'CFBundleVersion': '2.0.0',
            'NSHighResolutionCapable': True,
            'LSMinimumSystemVersion': '11.0',
        },
    )
