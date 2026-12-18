# =============================================================================
# whale_morphology.spec: the recipe PyInstaller uses to package whale_morphology as an app
# =============================================================================
# You do not run this file yourself: build_windows.bat (on your PC) or the
# GitHub build (.github/workflows/build.yml, Windows and Mac) runs it.
# It tells PyInstaller:
#   - start from whale_morphology/main.py (the same file you press Run on in Positron)
#   - call the program whale_morphology, with the whale_morphology logo as its icon
#   - no black console window behind the app
#   - copy whale_morphology/resources (the logo) into the app
#   - Windows: make ONE FOLDER (dist/whale_morphology) holding whale_morphology.exe and everything it
#     needs (a single .exe would unpack itself at every start: slow)
#   - Mac: also wrap that folder into whale_morphology.app (dist/whale_morphology.app), the usual
#     Mac app that goes in the Applications folder
# (A .spec file is written in Python; PyInstaller provides Analysis, PYZ,
# EXE, COLLECT and BUNDLE itself.)
# =============================================================================

import sys

sys.path.insert(0, ".")
from whale_morphology import __version__                            # e.g. 0.1.0

MAC = sys.platform == "darwin"
# Windows uses the .ico; on a Mac PyInstaller turns the big PNG into a Mac
# icon itself (needs the Pillow library, installed with the build extras)
ICON = "whale_morphology/resources/icon_1024.png" if MAC else "whale_morphology/resources/icon.ico"

a = Analysis(
    ["whale_morphology/main.py"],
    pathex=["."],
    datas=[("whale_morphology/resources", "whale_morphology/resources")],       # the logo files
    hiddenimports=["whale_morphology.main_window"],                 # imported inside main.py
    excludes=["tkinter", "matplotlib", "IPython", "pytest"],   # not used: smaller app
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="whale_morphology",
    icon=ICON,
    console=False,                # no console window
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="whale_morphology", upx=False)

if MAC:
    app = BUNDLE(
        coll,
        name="whale_morphology.app",
        icon=ICON,
        bundle_identifier="io.github.cameronnemeth.whale-morphology",
        info_plist={
            "CFBundleName": "whale_morphology",
            "CFBundleDisplayName": "whale_morphology",
            "CFBundleShortVersionString": __version__,
            "CFBundleVersion": __version__,
            "NSHighResolutionCapable": True,        # sharp on Retina screens
        },
    )
