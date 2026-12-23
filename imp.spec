# =============================================================================
# imp.spec: the recipe PyInstaller uses to package IMP as an app
# =============================================================================
# You do not run this file yourself: build_windows.bat (on your PC) or the
# GitHub build (.github/workflows/build.yml, Windows and Mac) runs it.
# It tells PyInstaller:
#   - start from imp_app/main.py (the same file you press Run on in Positron)
#   - call the program IMP, with the IMP logo as its icon
#   - no black console window behind the app
#   - copy imp_app/resources (the logo) into the app
#   - Windows: make ONE FOLDER (dist/IMP) holding IMP.exe and everything it
#     needs (a single .exe would unpack itself at every start: slow)
#   - Mac: also wrap that folder into IMP.app (dist/IMP.app), the usual
#     Mac app that goes in the Applications folder
# (A .spec file is written in Python; PyInstaller provides Analysis, PYZ,
# EXE, COLLECT and BUNDLE itself.)
# =============================================================================

import sys

sys.path.insert(0, ".")
from imp_app import __version__                            # e.g. 0.1.0

MAC = sys.platform == "darwin"
# Windows uses the .ico; on a Mac PyInstaller turns the big PNG into a Mac
# icon itself (needs the Pillow library, installed with the build extras)
ICON = "imp_app/resources/icon_1024.png" if MAC else "imp_app/resources/icon.ico"

a = Analysis(
    ["imp_app/main.py"],
    pathex=["."],
    datas=[("imp_app/resources", "imp_app/resources")],       # the logo files
    hiddenimports=["imp_app.main_window"],                 # imported inside main.py
    excludes=["tkinter", "matplotlib", "IPython", "pytest",       # not used: smaller app
              "torch", "torchvision", "triton", "cv2"],       # training only, never in the app
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="IMP",
    icon=ICON,
    console=False,                # no console window
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="IMP", upx=False)

if MAC:
    app = BUNDLE(
        coll,
        name="IMP.app",
        icon=ICON,
        bundle_identifier="io.github.cameronnemeth.whale-morphology",
        info_plist={
            "CFBundleName": "IMP",
            "CFBundleDisplayName": "IMP",
            "CFBundleShortVersionString": __version__,
            "CFBundleVersion": __version__,
            "NSHighResolutionCapable": True,        # sharp on Retina screens
        },
    )
