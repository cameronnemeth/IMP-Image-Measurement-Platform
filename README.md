<img src="imp_app/resources/icon.png" width="140" align="right" alt="IMP logo">

# IMP: Image Measurement Platform

Measure length, body condition (widths) and areas of whales in drone images. Called whale_morphology before version 0.13.

## First time only (Windows)

1. Open this folder in Positron (File → Open Folder).
2. In Positron's Terminal, paste these two lines, one at a time:

   ```
   py -m venv .venv
   .venv\Scripts\python -m pip install -e .
   ```

3. Choose the `.venv` Python in Positron's interpreter menu (top right).

## Running it

Open `imp_app/main.py` in Positron and press Run. In the app, ⚙ → How to use lists every step, mouse action and key.

Mac: use `python3 -m venv .venv` and `.venv/bin/python -m pip install -e .`

## What it saves

For `NAME.png`, next to the image:

| File | What it is |
|---|---|
| `NAME.m.csv` | Measurements, in the same layout as MorphoMetriX 2 |
| `NAME.m-measurements.png` | The full-size image with the lines drawn on it |
| `NAME.imp` | Every point (`NAME.whale_morphology` before 0.13: those still open). Double-click it to reopen the photo and change them (start the app once first, so Windows knows the file) |

It always asks before replacing an existing `.csv`. Files from MorphoMetriX are moved to `replaced_measurements`, never deleted.

In the points file, each width handle is `guess` (placed by the app), `placed` (by you) or `hidden` (edge not visible, so estimated).

## Measuring automatically

Choose **Body condition** (or **Length**): the app finds the whale and places the body line and the widths. If it sees two or more whales, click the one you want. Wrong whale? Click the right one before changing anything. Press Esc to draw it by hand. Then check the points, drag any that are off, and save.

The app uses the newest model for the species in `D:\whale_morphology\models` (folders such as `humpback_1`, made by `train.bat`). Models are too large for GitHub, so they are not in this repository. Without a model, you measure by hand.

If the app says a library is missing, close it and double-click `update.bat`.

## Measuring a whole folder

⚙ → **Measure a whole folder**. The model measures every photo not measured yet. A ring with a red dot in the list means nobody has checked it: open it, check every point, save. Photos where it wasn't sure which whale to take are left for you to click.

## Checking that it works

Double-click `check_results.bat` whenever you like. It reads your hand measurements in `D:\whale_morphology\model_performance\manual_measurements` and writes:

- `Morphometrix_comparison\morphometrix_vs_app_summary.txt`: this app against MorphoMetriX, on the same photos
- `model_performance\summary_humpback_N.txt`: the newest model against you, with no help. `all_models.csv` has one line per model

## Training data

Files belong together when they have the same name (`photo.jpg`, `photo.imp`, `photo.m.csv`). They can be in different folders.

- **Add to training...** (under the list of photos) shows on the computer that has `D:\whale_morphology\training_data`. Choose a folder; everything inside it is searched. Nothing in it is changed. Then run `train.bat` whenever you want a new model.
- **Export for training...** is for everyone else. It makes one folder to send, with a folder for each species in it. **Add to training** can read that folder as it is.

**Never trained on:** every photo in `D:\whale_morphology\model_performance`. Add a photo there, and the model can't learn from it.

Where foam, spray or a fin hides the edge: first place all the points where you can see the edge, then make a smooth, streamlined shape through the rest.

## Camera settings

Focal length and pixel size are looked up for each image, in its folder and the folders above it:

1. `..._photogrammetry_sheet.csv`: the row with this image's `filename`
2. `video_metadata_<date>.csv`: the row of the video the image came from (image name starting with `YYYYMMDD_FF_VV`)
3. `<video>_video_log.xlsx`: a Mavic video, so 19.35 mm and 0.0023 mm (3x camera) are used

If none is found, the usual drone in the Drone menu is assumed (Astro with APS-C on, to start with) and the bar under the photo says so in red until you confirm it or choose another. The points file records where the settings came from. Altitude stays at 0, as in the lab protocol.

## How the first guesses work

`resources/average_shape.json` holds the average of width ÷ length along the body, and how widths vary together, for calves and for all other whales. When you place a handle, the others move to their most likely position given the ones you placed. Whales where you placed at least 6 handles also update the average used on your computer.

## Tests

```
.venv\Scripts\python -m pip install -e .[test]
.venv\Scripts\python -m pytest
```

## Making the app to share

Once: `.venv\Scripts\python -m pip install -e .[build]`. Then double-click `build_windows.bat`. It makes `dist\IMP-<version>-Windows.zip`: unzip it anywhere and double-click `IMP.exe`.

For a release, change the version in `imp_app/__init__.py` and `pyproject.toml`, add to `CHANGELOG.md`, commit and push, then publish a release on GitHub. It builds the Windows and Mac downloads itself.

## Making a new version

1. Change the code and test it as usual.
2. Change the version number in BOTH `imp_app/__init__.py` and `pyproject.toml` (e.g. 0.15.0 -> 0.15.1 for a fix,
   0.16.0 for a new feature), and add what changed to `CHANGELOG.md`.
3. Commit and push (GitHub Desktop).
4. On github.com: Releases -> Draft a new release -> tag `v<version>` (e.g. `v0.15.0`) -> Publish release.
   "Check for updates" in the app compares its own version with the newest release. It can only see releases
   once the repository is public.
