import os
import sys
from nuitka.__main__ import main

def build():
    os.environ["PYTHONIOENCODING"] = "utf-8"

    args = [
        "--standalone",
        "--onefile",
        "--enable-plugin=pyside6",
        "--include-qt-plugins=multimedia",

        "--include-data-dir=assets=assets",

        "--include-package=kaname_pet.constants",
        "--include-package=kaname_pet.utils",
        "--include-package=kaname_pet.gif_player",
        "--include-package=kaname_pet.ui_common",
        "--include-package=kaname_pet.todo_window",
        "--include-package=kaname_pet.settings_window",
        "--include-package=kaname_pet.bilibili",
        "--include-package=kaname_pet.cloud_tape",
        "--include-package=kaname_pet.pet_window",
        "--include-package=kaname_pet.app",
        "--include-package=selenium.webdriver.edge.webdriver",
        "--include-package=selenium.webdriver.edge.service",
        "--include-package=selenium.webdriver.edge.options",
        "--include-package=selenium.webdriver.chromium.webdriver",
        "--include-package=selenium.webdriver.chromium.service",
        "--include-package=selenium.webdriver.chromium.options",
        "--include-package=selenium.webdriver.remote.webdriver",
        "--include-package=selenium.webdriver.support.ui",
        "--include-package=selenium.webdriver.support",
        "--include-package=webdriver_manager.microsoft",

        "--nofollow-import-to=PySide6.QtQml",
        "--nofollow-import-to=PySide6.QtQuick",
        "--nofollow-import-to=PySide6.QtQuickWidgets",
        "--nofollow-import-to=PySide6.QtQuickControls2",
        "--nofollow-import-to=PySide6.QtVirtualKeyboard",
        "--nofollow-import-to=PySide6.QtPdf",
        "--nofollow-import-to=PySide6.QtPdfWidgets",
        "--nofollow-import-to=PySide6.QtOpenGL",
        "--nofollow-import-to=PySide6.QtOpenGLWidgets",
        "--nofollow-import-to=PySide6.QtSpatialAudio",
        "--nofollow-import-to=PySide6.QtWebEngineCore",
        "--nofollow-import-to=PySide6.QtWebEngineWidgets",
        "--nofollow-import-to=PySide6.QtWebChannel",
        "--nofollow-import-to=PySide6.QtWebSockets",
        "--nofollow-import-to=PySide6.Qt3DCore",
        "--nofollow-import-to=PySide6.Qt3DRender",
        "--nofollow-import-to=PySide6.Qt3DAnimation",
        "--nofollow-import-to=PySide6.Qt3DInput",
        "--nofollow-import-to=PySide6.Qt3DLogic",
        "--nofollow-import-to=PySide6.Qt3DExtras",
        "--nofollow-import-to=PySide6.Qt3DQuick",
        "--nofollow-import-to=PySide6.QtCharts",
        "--nofollow-import-to=PySide6.QtDataVisualization",
        "--nofollow-import-to=PySide6.QtGraphs",
        "--nofollow-import-to=PySide6.QtBluetooth",
        "--nofollow-import-to=PySide6.QtNfc",
        "--nofollow-import-to=PySide6.QtPositioning",
        "--nofollow-import-to=PySide6.QtLocation",
        "--nofollow-import-to=PySide6.QtSensors",
        "--nofollow-import-to=PySide6.QtSerialPort",
        "--nofollow-import-to=PySide6.QtSerialBus",
        "--nofollow-import-to=PySide6.QtSql",
        "--nofollow-import-to=PySide6.QtScxml",
        "--nofollow-import-to=PySide6.QtStateMachine",
        "--nofollow-import-to=PySide6.QtRemoteObjects",
        "--nofollow-import-to=PySide6.QtTextToSpeech",
        "--nofollow-import-to=PySide6.QtDesigner",
        "--nofollow-import-to=PySide6.QtHelp",
        "--nofollow-import-to=PySide6.QtTest",
        "--nofollow-import-to=PySide6.QtUiTools",
        "--nofollow-import-to=PySide6.QtConcurrent",
        "--nofollow-import-to=PySide6.QtPrintSupport",
        "--nofollow-import-to=PySide6.QtDBus",
        "--nofollow-import-to=PySide6.QtHttpServer",
        "--nofollow-import-to=darkdetect._mac_detect",
    ]

    if sys.platform.startswith("win"):
        args.extend([
            "--zig",
            "--windows-console-mode=disable",
            "--windows-icon-from-ico=assets/app.ico",
            "--noinclude-dlls=qt6qml.dll",
            "--noinclude-dlls=qt6qmlmeta.dll",
            "--noinclude-dlls=qt6qmlmodels.dll",
            "--noinclude-dlls=qt6qmlworkerscript.dll",
            "--noinclude-dlls=qt6quick.dll",
            "--noinclude-dlls=qt6virtualkeyboard.dll",
            "--noinclude-dlls=qtvirtualkeyboardplugin.dll",
            "--noinclude-dlls=qt6pdf.dll",
            "--noinclude-dlls=qpdf.dll",
            "--noinclude-dlls=qt6opengl.dll",
            "--noinclude-dlls=opengl32sw.dll",

            "--output-filename=KanamePet.exe",
        ])
    elif sys.platform.startswith("linux"):
        args.extend([
            "--clang",
            "--linux-icon=assets/app.png",
            "--noinclude-dlls=libQt6VirtualKeyboard.so*",
            "--noinclude-dlls=libQtVirtualKeyboardPlugin.so*",
            "--noinclude-dlls=libQt6Pdf.so*",
            "--noinclude-dlls=libqpdf.so*",
            "--noinclude-dlls=libOpenGL.so*",
            "--output-filename=KanamePet",
        ])
    elif sys.platform.startswith("darwin"):
        args.extend([
            "--report=build-report.xml",
            "--macos-app-mode=gui",
            "--macos-create-app-bundle",
            "--macos-app-name=KanamePet",
            "--macos-app-icon=assets/app.icns",
            "--macos-prohibit-multiple-instances",
            "--macos-signed-app-name=com.github.kanamepet",
            "--noinclude-dlls=libQt6Qml.*.dylib",
            "--noinclude-dlls=libQt6QmlMeta.*.dylib",
            "--noinclude-dlls=libQt6QmlModels.*.dylib",
            "--noinclude-dlls=libQt6QmlWorkerScript.*.dylib",
            "--noinclude-dlls=libQt6Quick.*.dylib",
            "--noinclude-dlls=libQt6VirtualKeyboard.*.dylib",
            "--noinclude-dlls=libQtVirtualKeyboardPlugin.*.dylib",
            "--noinclude-dlls=libQt6Pdf.*.dylib",
            "--noinclude-dlls=libqpdf.*.dylib",
            "--noinclude-dlls=libQt6Opengl.*.dylib",
            "--output-filename=KanamePet",
        ])
    args.append("main.py")

    sys.argv = ["nuitka"] + args
    main()

if __name__ == "__main__":
    build()
