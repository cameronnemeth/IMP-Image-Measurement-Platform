# Changelog

## 1.0.4: Intel Macs, and a README for everyone

- A download for older Macs with an Intel chip, besides Windows and Apple Silicon Macs
- The README is now for anyone measuring whales: download, set up your drone, measure, what is saved, and how to
  send whales to help the model learn
- The GitHub build no longer runs for the models pre-release, and a few window tests that depend on the speed and
  screen of GitHub's machines no longer stop it

## 1.0.3: ready to share

- The downloaded app has the model inside, so it measures automatically on any computer (the build takes the newest
  model from the `models` pre-release on GitHub; `build_windows.bat` takes it from `D:\IMP\models`)
- Every computer starts from the same average whale shape: the app no longer learns shapes on each computer, so
  everyone's first guesses are the same. Shapes learned before are left on the computer but no longer used
- A new README for people who download the app; running from the code, training and releases are now in DEVELOPING.md
- The build workflow is back in the repository (`.github/workflows/build.yml`): publishing a release builds the
  Windows and Mac zips and adds them to it

## 1.0.2: a black dark mode

- Dark mode is now near-black, as light mode is white, with the dark green for what is chosen (rows, the tool in use) and
  the dark red for warnings; teal and red stay as accents. Light mode is unchanged

## 1.0.1: the data folder is now D:\IMP

- The data folder is `D:\IMP` (was `D:\whale_morphology`). Inside it, both checks are in `checks`
  (`checks\model_performance` and `checks\Morphometrix_comparison`), and old folders no longer used are in `archive`
- A training or models folder chosen in the app before this is found in its new place
- Training still keeps the test photos out, whether they are in `checks\model_performance` or the old place

## 1.0.0: first release

- The first version for others to download. Same as 0.15.0 inside: only the version number changed

## 0.15.0: version and Check for updates

- The top bar shows the version, and "Check for updates" looks on GitHub for a newer release (like BEAT). IMP goes
  online only when you click it, and never installs anything itself. While the repository is private, it says it
  can't see the releases and offers the releases page in your browser

## 0.14.0: choosing the whale, and your name

- Choosing among two or more whales, in the window and when measuring a whole folder, from the day's photogrammetry sheet:
  the calf is the smallest whale (calves are born at about a third of their mother's length; now also late in the season, up
  to 85% of the next whale), the mother is the whale closest to the calf, and "left"/"right" in "which whale to measure" are
  the whales' own sides, from the way they face. Also front/back, top/bottom and middle. When it isn't clear, you click, as
  before. Wrong whale? Click the right one
- Calves beside their mothers: after finding a whale, it also looks just beside her body, where a calf would be
- Your name: asked the first time IMP opens, shown in the top bar (click to change), and saved as "Processed by" in the
  first row of every .m.csv
- Quality check: Up and Down arrows move between the checks
- check_results.bat: works with photos saved before 0.13, and uses "which whale" from the sheet

## 0.13.0: the app is now IMP

- New name and logo: IMP, Image Measurement Platform. The code folder is now `imp_app` (was `whale_morphology`), and the
  app saves `NAME.imp` (was `NAME.whale_morphology`). Old `.whale_morphology` files still open and still count for training
  and the checks; saving one again replaces it with `.imp`. Your settings are copied over the first time
- After updating: run update.bat once, then delete the old `whale_morphology` folder inside the GitHub folder
  (not D:\whale_morphology, where the data is: that keeps its name)
- Choosing a whale: nothing covers the whales any more, so you can see which one lies best. Brackets just past each end
  and a number beside each whale

## 0.12.6

Only check_results.bat changed:
- Clearer names: TL_diff_percent, widths_mean_abs_diff_percent, widths_mean_diff_percent, widths_max_abs_diff_percent,
  model_confidence. Each summary explains the columns
- The model's results list each quality score, their total and the worst
- all_models.csv: median and mean instead of "typical" and "average"
- Morphometrix_comparison: the files start with morphometrix_vs_app_

## 0.12.5

- One whale found: it is measured, whatever the sheet says (in the app and in "Measure a whole folder"). Check it when you review

## 0.12.4

- Turning by itself happens again when another whale is measured (it only turned for the first one)

## 0.12.3

- "Measure: calf" is only on the photo now, not also above it

## 0.12.2

- The model's points use your line type (Smooth, Bezier or Straight): the last one you chose stays for every photo
- Preferences → "Turn the whale flat": Head left or Head right turns the view by itself once the whale's line is there.
  R still turns it by hand, and back
- Points and handles can be grabbed anywhere on their circle, and a little around it

## 0.12.1

- R turns the view so the whale lies flat, head to the left; R again turns it back. [ and ] turn it 5° (with Shift: 1°).
  Only the view turns: the photo and the saved files stay as they are
- The role from the day's sheet ("Measure: calf") is also on the photo, in the corner furthest from the whales, so it
  goes out of view as you zoom in on the whale
- Points and handles grow a little as you zoom in, up to twice their size (Preferences → Grow when zoomed in)
- Preferences: "Center mark opacity", for the line points and the width handles

## 0.12.0

- ⚙ → "Measure a whole folder": the model measures every photo of the folder that is not measured yet, and saves the four files
  beside each. With two or more whales, the sheet's role picks the calf (clearly the smallest) or the mother (the large whale
  beside the calf). Otherwise, and for a calf when only one whale is found (usually the mother), it leaves the photo for you
- A ring with a red dot in the list: measured by the model, not checked yet. "Only what is left to do" shows those and the
  photos still to measure. Saving it after checking makes it a normal measured photo
- Saving a photo again only replaces its own files from this app without asking. MorphoMetriX files still ask
- `check_results.bat`: compares the app with MorphoMetriX (Morphometrix_comparison\summary.txt), and the newest model with your
  hand measurements (model_performance\summary_humpback_N.txt, and all_models.csv for every model)

## 0.11.1

Only the training scripts changed:
- Photos in `D:\whale_morphology\model_performance` are never trained on, under any name, size or file type. "Add to training"
  doesn't add them, and training checks for them once more before it starts
- Other photos of the same flights, and all of January 19, can only be used for testing
- `make_checks.bat` sets up the folders model_performance and Morphometrix_comparison

## 0.11.0

- "Add to training..." under the list of photos, on the computer with the training data: choose a folder, and its measured
  whales are copied into the training data. Photos can be in another folder. It shows what was added and what was left out, and why
- "Export for training..." on every other computer (and in the settings wheel): puts the measured whales of a folder into one new
  folder to send, with a folder for each species. Whales with unchecked points are left out
- A whale that was measured again in the app replaces its older points in the training data
- Two different photos with the same name, such as from two labs, can both be in the training data
- Two whales in one photo can both be used for training
- Help: what to do where foam, spray or a fin hides the edge

## 0.10.0

- Age class (calf or adult) is under Species, on a colored background, and says where it came from
- No Edit tab any more: points can be changed in every tool. Once a whale is measured, clicking empty water draws nothing.
  To draw another line, choose Length
- Settings wheel: "Open photos in" sets the tool photos open in. Body condition is the usual one
- "Hide markings (H)". "Others follow" only shows for whales drawn by hand, because the model's points stay put
- Whales measured from tail to head in MorphoMetriX are recognized, and turned around for training
- MorphoMetriX whales that were left out because left and right were swapped at a few widths can be used

## 0.9.1

Only the training scripts changed:
- A photo that is already in the training data is recognized under any name, size or file type, and left out
- MorphoMetriX results without a name for the length, and files with names such as `m (1).csv`, can be used
- Calf or adult is taken from any photogrammetry sheet in the folder you choose
- 17 flights were picked at random for testing, beside January 28
- The rostrum was read slightly wrong from a few MorphoMetriX pictures. Whales added before are read again by themselves

## 0.9.0

- Whales are measured automatically: choose Body condition (or Length), and the trained model finds the whale and places the
  line and the widths for you to check. With two or more whales, you click the one you want. Esc: draw it by hand
- Wrong whale? Click the right one, as long as nothing was changed yet
- The points are white until you have checked them, and moving one doesn't move the others
- The newest model in `D:\whale_morphology\models` is used. `humpback_1` learned from 147 whales and was tested on 48 others:
  length typically 0.2% off, widths 2.2%
- One stray edge point no longer bends the widths around it (the app and the training script now share this step)
- `update.bat` installs the libraries the app needs (now also onnxruntime)

## 0.8.2

- Species made before 0.8.0 still showed the old draft quality check. They now use Table S1 and its photos too

Training (not part of the app):

- `training/add_to_training.py` collects whales measured in this app or in MorphoMetriX into the training folder, and
  checks every one
- `add_to_training.bat` runs it with a double-click
- `train.bat` trains the model that places the body points (`training/train_body_condition.py`), and tests it on whales
  it has never seen
- `training/read_morphometrix.py` gets the points back from a MorphoMetriX picture

## 0.8.1

Only where a day has a photogrammetry sheet:

- Asks before saving if the camera settings are not the ones in the sheet, or if the photo is not in it
- Warns when the aerial_ID folder is opened, and offers to open measurement_files instead
- Settings are also found for photos that still have their first names (20260113_01_01_00_34_00001)

## 0.8.0

- Quality check: the definitions are now Table S1 of Christiansen et al. (2018), Supplement 1, word for word, with the
  example photos of its Fig. S2
- New score: body straightness (`quality_straightness`), so there are seven. They follow the order of the table
- One check is open at a time, with its photos and definitions. Click the photos to see them larger

## 0.7.1

- Species are chosen, added and changed at the top of the left panel, not in the gear menu
- Drone menu under the photo: choose Astro, Mavic or your own and its focal length and pixel size are filled in. Still set
  by itself when the day's sheet is found
- The camera is no longer part of a species
- New species: clearer words for where the body ends

## 0.7.0

- Species: everything specific to humpbacks is now in one profile (resources/species_humpback.json). Nothing changes for
  humpbacks
- New species (gear menu, Species): starts as a copy of humpback, with its own landmarks, groups, tail and camera. Its
  widths start from the humpback shape, which only counts as 10 animals, so its own soon take over
- Each points file records its species, and opening one switches the app to it

## 0.6.2

- Each photo starts as adult or juvenile unless the day's sheet or the file name says calf. It is no longer carried over

## 0.6.1

- Removed the list of width values from the Measure tab (they are still in the .m.csv)

## 0.6.0

- New Quality check tab: focus, roll, pitch, arch, length and width measurability, each scored 1 to 3
- The raw scores go at the bottom of the .m.csv (quality_focus, quality_roll, quality_pitch, quality_arch,
  quality_length, quality_width), NA if not scored, and in the points file
- Asks when you save a whale's length without finishing the quality check
- No more yellow. Red and dark green lead, teal and dark red are accents. Placed handles are red, hidden ones teal

## 0.5.2

- The comparison with MorphoMetriX shows average absolute differences, for length and widths separately. Its saved .csv
  lists every width of every whale

## 0.5.1

- The camera settings, image ID and notes are now in a bar under the photo, always in view (no more Image tab)
- If a photo's camera settings can't be found, the usual Astro ones are used and the bar says so in yellow
- Instructions are centered above the photo
- Settings are never carried over from the photo before

## 0.5.0

- Saving makes a file ending in .whale_morphology. Double-click it to open the app at that photo, with its points
- The other two files are now named as in the lab protocol: NAME.m.csv and NAME.m-measurements.png
- Asks when you save widths that are still guesses, and can mark them as checked
- Compare with another folder: the MorphoMetriX files no longer have to be next to the photos
- Files saved by earlier versions still open. Saving them again moves the old ones to replaced_measurements

## 0.4.5

- H hides only the selected measurement, so the others stay visible. Shift+H hides everything
- Removed the "Back to halfway" button

## 0.4.4

- Fixed: a blowhole could not be filled when the bright rim around it had a darker gap, often at its inner tip
- Fixed: clicking near the thin end of a blowhole often found nothing
- Widening the edge no longer makes it jump out over the skin at such a gap

## 0.4.3

- The right panel shows only the settings of the tool in use; the list of measurements stays
- Length, Body condition, Area and Fill blowhole only move their own kind of points. Edit moves any of them
- "Draw across dents" is on to start with

## 0.4.2

- The mouse shows the shape of the next point instead of a crosshair
- The line type called MorphoMetriX is now called Bezier (the lengths are the same)

## 0.4.1

- Click an outline to add a point with the Fill blowhole and Area tools too, not only with Edit
- Clicking a blowhole that is already filled selects it instead of filling it twice

## 0.4.0

- Style is now called Preferences, and the most useful ones are also in the Measure tab, for whatever is selected
- Show or hide the outline, points and shading separately, or everything at once (H)
- Blowhole edges can be smoothed without changing the area
- Fixed: the Measure panel did not update when an image was opened
- Compare with old MorphoMetriX measurements, one image at a time or a whole folder

## 0.3.0

- Focal length and pixel size are filled in for each image from the photogrammetry sheet, video metadata or Mavic
  video log, and the app says so when none is found
- Shows which whale to measure, and picks calf or adult, from the photogrammetry sheet
- Clicking a white handle locks it in; clicking a yellow one has it guessed again
- Asks before replacing NAME.m.csv files too (the protocol's names)
- Enlarged photos: shows the factor to correct the pixel size by

## 0.2.0

- Click the line to add a point (a + shows where); Delete removes the point under the mouse
- Click a yellow handle to have it guessed again from the other yellow ones
- The fluke handles (95%) no longer affect the others, or follow them
- New look: red top bar with teal trim, dark green bottom bar and tool in use
- Theme colors offered first when choosing a color; hidden handles are red
- The photo is sharper on screens with Windows scaling above 100%

## 0.1.1

- Shift + drag moves the photo without placing or moving a point (marking several handles as hidden is now Ctrl + drag)
- The photo can no longer drift to the side: zooming all the way out always shows it whole and centered
- Handles and points are open circles with nothing inside; Style has an optional center mark (dot or cross)
- The settings wheel looks right on Windows

## 0.1.0

First version.

- Length, with a live line and three line types compared from the same points
- Body condition: width handles start at the average body shape (1,459 whales from 2026) and follow your corrections
- Hidden edges (foam, spray) are estimated and recorded as estimated
- Areas by hand, or by clicking a dark blowhole
- Saves a MorphoMetriX-format .csv, a full-size picture, and a points file for changing it later
- Folder list, undo and redo, light and dark modes, adjustable colors, shapes and sizes
