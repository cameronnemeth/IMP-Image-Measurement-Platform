# =============================================================================
# imp_app/__init__.py: IMP, Image Measurement Platform
# =============================================================================
# Tells Python this folder is a package (code files that belong together).
#   main.py          start here
#   main_window.py   the window: top bar, image list, saving
#   panels.py        the panel on the right, and the bar under the photo
#   canvas.py        the image: zooming, clicking, dragging points
#   auto_measure.py  finds the whale and measures it by itself
#   drawing.py       draws lines, handles and shading (screen and saved picture)
#   theme.py         colors, light / dark mode
#   preferences.py   what the app remembers on your computer
#   species_dialog.py New species, and changing one
#   quality_panel.py the Quality check tab
#   open_files.py    opening a saved measurement with a double-click
#   core/            the maths and files (no window needed)
# =============================================================================

__version__ = "0.15.0"          # keep the same as "version" in pyproject.toml
APP_NAME = "IMP"                 # Image Measurement Platform
OLD_NAME = "whale_morphology"    # its name before 0.13: old settings and files still work
