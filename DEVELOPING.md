# Developing IMP

For running IMP from the code, training models, checking them and making new versions. To just use IMP, see the
[README](README.md).

## Where things are

| Where | What |
|---|---|
| this repository | the code (`imp_app`), the training scripts (`training`), the tests and the `.bat` helpers |
| `D:\IMP` (not on GitHub) | the data: `models`, `training_data`, `checks` (the two checks), `training_python` (PyTorch), `archive` |

Photos, measurements and models never go to GitHub (see `.gitignore`).

## Running from the code (Windows)

Once:

1. Open this folder in Positron (File → Open Folder).
2. In Positron's Terminal, one line at a time:

   ```
   py -m venv .venv
   .venv\Scripts\python -m pip install -e .
   ```

3. Choose the `.venv` Python in Positron's interpreter menu (top right).

Then open `imp_app/main.py` and press Run. If the changelog says so, or the app says a library is missing, close it
and double-click `update.bat`.

Mac: `python3 -m venv .venv` and `.venv/bin/python -m pip install -e .`

Run from the code, the app uses the newest model in `D:\IMP\models` (folders such as `humpback_2`). The downloaded app
carries its own model inside.

## Training data and models

Files belong together when they have the same name (`photo.jpg`, `photo.imp`, `photo.m.csv`), even in different folders.

- **Add to training...** (under the list of photos) shows on the computer that has `D:\IMP\training_data`. Choose a
  folder; everything inside it is searched and nothing in it is changed.
- **Export for training...** is for everyone else: it makes one folder to send. **Add to training** reads it as it is.
- `train.bat` trains a new model on the graphics card and saves `D:\IMP\models\humpback_N`.

**Never trained on:** every photo in `D:\IMP\checks\model_performance`. Put a photo there and the model can't learn from it.

## Checking a model

`check_results.bat` reads the hand measurements in `D:\IMP\checks\model_performance\manual_measurements` and writes:

- `checks\Morphometrix_comparison\morphometrix_vs_app_summary.txt`: IMP against MorphoMetriX on the same photos
- `checks\model_performance\summary_humpback_N.txt`: the newest model against the hand measurements, with no help.
  `all_models.csv` has one line per model

`make_checks.bat` set up those two folders once; it doesn't need running again.

## How the points are placed

**With a model (the usual way):** the model looks at the photo. `find.onnx` finds the whale; `points.onnx` then looks
closely at it and places the body line and the edge of the body at each width (5–95% of the length), from what it sees
in the photo. These points stay where the model put them until you move them.

**By hand (Esc, or no model for the species):** you click the line, and the widths start from the average whale shape
(`imp_app/resources/average_shape.json`: the average width ÷ length along the body, and how widths vary together, for
calves and for other whales). Each handle you place moves the handles you haven't placed yet to their most likely
position. Every computer uses the same average.

## Tests

```
.venv\Scripts\python -m pip install -e .[test]
.venv\Scripts\python -m pytest
```

## Making a new version

1. Change the code and run the tests.
2. Change the version in BOTH `imp_app/__init__.py` and `pyproject.toml` (1.0.3 → 1.0.4 for a fix, 1.1.0 for a new
   feature) and add what changed to `CHANGELOG.md`.
3. Commit and push (GitHub Desktop).
4. On github.com: **Releases → Draft a new release**, tag `v<version>` (e.g. `v1.0.3`), **Publish release**.
   A few minutes later GitHub has tested the code, built the Windows and Mac apps with the model inside, and added
   the zips to the release (see the **Actions** tab if they don't appear).

"Check for updates" in the app compares its version with the newest release.

## The model inside the app

Models are not in the repository. The build takes them from the pre-release **models** (tag `models`): each
`humpback_N.zip` holds a folder `humpback_N` with `find.onnx`, `points.onnx` and `model.json`. The newest is packed
into the app. **To ship a new model:** zip those three files from `D:\IMP\models\humpback_N` (inside a `humpback_N`
folder), upload the zip to the `models` pre-release, then publish a new version.

## Building the app on this computer

Once: `.venv\Scripts\python -m pip install -e .[build]`. Then double-click `build_windows.bat`. It packs the newest
model from `D:\IMP\models` and makes `dist\IMP-<version>-Windows.zip`: unzip it anywhere and double-click `IMP.exe`.
