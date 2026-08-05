# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('assets', 'assets')],
    hiddenimports=[
        'kaname_pet.constants',
        'kaname_pet.utils',
        'kaname_pet.gif_player',
        'kaname_pet.ui_common',
        'kaname_pet.todo_window',
        'kaname_pet.settings_window',
        'kaname_pet.bilibili',
        'kaname_pet.cloud_tape',
        'kaname_pet.pet_window',
        'kaname_pet.app',
        'selenium.webdriver.edge.webdriver',
        'selenium.webdriver.edge.service',
        'selenium.webdriver.edge.options',
        'selenium.webdriver.chromium.webdriver',
        'selenium.webdriver.chromium.service',
        'selenium.webdriver.chromium.options',
        'selenium.webdriver.remote.webdriver',
        'selenium.webdriver.support.ui',
        'selenium.webdriver.support',
        'webdriver_manager.microsoft',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.QtQuickWidgets', 'PySide6.QtQuickControls2',
        'PySide6.QtVirtualKeyboard', 'PySide6.QtPdf', 'PySide6.QtPdfWidgets', 'PySide6.QtOpenGL',
        'PySide6.QtOpenGLWidgets', 'PySide6.QtSpatialAudio', 'PySide6.QtWebEngineCore',
        'PySide6.QtWebEngineWidgets', 'PySide6.QtWebChannel', 'PySide6.QtWebSockets',
        'PySide6.Qt3DCore', 'PySide6.Qt3DRender', 'PySide6.Qt3DAnimation', 'PySide6.Qt3DInput',
        'PySide6.Qt3DLogic', 'PySide6.Qt3DExtras', 'PySide6.Qt3DQuick', 'PySide6.QtCharts',
        'PySide6.QtDataVisualization', 'PySide6.QtGraphs', 'PySide6.QtBluetooth', 'PySide6.QtNfc',
        'PySide6.QtPositioning', 'PySide6.QtLocation', 'PySide6.QtSensors', 'PySide6.QtSerialPort',
        'PySide6.QtSerialBus', 'PySide6.QtSql', 'PySide6.QtScxml', 'PySide6.QtStateMachine',
        'PySide6.QtRemoteObjects', 'PySide6.QtTextToSpeech', 'PySide6.QtDesigner', 'PySide6.QtHelp',
        'PySide6.QtTest', 'PySide6.QtUiTools', 'PySide6.QtConcurrent', 'PySide6.QtPrintSupport',
        'PySide6.QtDBus', 'PySide6.QtHttpServer',
        # 剔除 darkdetect 的 macOS 检测模块，避免 PyInstaller 发出 AppKit 警告
        'darkdetect._mac_detect',
    ],
    noarchive=False,
    optimize=0,
)
# 纯 QWidget 应用用不到的 Qt 组件：QML/Quick 栈（由虚拟键盘插件连带引入）、
# PDF 图像插件、软件 OpenGL 回退等，直接从二进制中剔除以减小体积。
# 注意：QtSvg / QtSvgWidgets / qsvg 图标引擎与 QtXml 必须保留，
# Fluent-Widgets 的图标全部走 SVG 渲染（依赖 QtXml 解析）。
# 注意：QtNetwork / Qt6Network.dll 必须保留，雲磁带（QtMultimedia）
# 播放网络音频依赖 QtNetwork。
import os

DROP_DLLS = {
    "qt6qml.dll", "qt6qmlmeta.dll", "qt6qmlmodels.dll", "qt6qmlworkerscript.dll",
    "qt6quick.dll", "qt6virtualkeyboard.dll", "qtvirtualkeyboardplugin.dll",
    "qt6pdf.dll", "qpdf.dll",
    "qt6opengl.dll", "opengl32sw.dll",
}
a.binaries = [
    b for b in a.binaries
    if os.path.basename(b[0]).lower() not in DROP_DLLS
]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='KanamePet',
    icon='assets/app.ico',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
