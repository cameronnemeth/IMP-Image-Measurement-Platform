# IMP: Image Measurement Platform

<img src="imp_app/resources/icon.png" width="180" align="right" alt="IMP logo">

IMP measures whales in drone photos: **total length**, **body condition** (widths along the body) and **areas**.
A trained model places the points for you; you check them, fix any that are off, and save. It was built so that
whales are quick to measure and easy to check and correct afterwards, by you or by someone else.

In brief, IMP: (1) opens a folder of drone photos; (2) finds the whale and places the length line and the widths;
(3) lets you check and correct every point and score the photo's quality; and (4) saves the measurements in metres
and pixels, next to each photo.

## 1. Download and open

1. Go to **[Releases](../../releases/latest)** and download the zip for your computer:
   - **Windows:** `IMP-<version>-Windows.zip`
   - **Mac with an M1, M2, M3 or newer chip:** `IMP-<version>-Mac-AppleSilicon.zip`
   - **Older Mac with an Intel chip:** `IMP-<version>-Mac-Intel.zip`
   (Not sure which Mac you have? Apple menu → **About This Mac**: it says *Chip* or *Processor*.)
2. **Unzip it** (Windows: right-click → *Extract All…*). Put the `IMP` folder anywhere, for example in Documents.
3. Double-click **`IMP.exe`** (Windows) or **IMP** (Mac). Tip on Windows: right-click it → *Send to* →
   *Desktop (create shortcut)*.

**"Windows protected your PC"?** IMP isn't signed by Microsoft, so Windows warns the first time. Click
**More info** → **Run anyway**. On a Mac: right-click IMP → **Open** → **Open**.

The first time, IMP asks for your name. It is saved with every measurement as *Processed by*. Click your name in the
top bar to change it.

**Updating:** click **Check for updates** in the top bar. If there is a new version, download it and replace the old
folder. Your settings are kept.

---

## 2. Set up your drone (once)

To turn pixels into metres, IMP needs your camera's **focal length** (mm) and **pixel size** (mm), and the
**altitude** (m) of each photo. These go in the bar under the photo.

- Type them in for each photo, or
- **save your drone once:** type its focal length and pixel size, then in the **Drone** menu choose
  **Save these settings as a new drone**. From then on, pick it from the menu with one click. The drone marked
  *usual* is filled in for every new photo.

The altitude changes from photo to photo, so enter it each time. Every measurement is also saved in **pixels**, so if
you'd rather work out metres later (for example with altitudes corrected in your own analysis), leave the altitude at
0: the metre values are then 0 and the pixel values are what you use.

---

## 3. Measuring a photo

1. **Open folder** (top left) and choose the folder with your photos. They are listed on the left.
   Check that the **species** (top left) is right: each measurement remembers it.
2. Choose **Body condition** (or **Length** for length only, or **Area**).
3. The model finds the whale and places the line and the widths.
   - Two or more whales? Click the one to measure. Wrong whale? Click the right one before changing anything.
   - **Esc** places the points by hand instead.
4. **Check every point.** Drag any that are off. Zoom with the mouse wheel.
5. Fill in the **Quality check** tab (right side): seven scores from 1 (good) to 3 (poor). Click a score or use the
   Up/Down arrow keys to move between checks.
6. **Save and next** (top right).

⚙ (top right) → **How to use** lists every mouse action and key.

**Where the edge is hidden** by foam, spray or a fin: first place the points where you can see the edge, then make a
smooth, streamlined shape through the rest.

### Measuring a whole folder at once

⚙ → **Measure a whole folder**. The model measures every photo not measured yet. In the list:

| Mark | Meaning |
|---|---|
| empty circle | not measured |
| ring with a red dot | measured by the model, **nobody has checked it yet**: open it, check every point, save |
| filled teal circle | measured and checked |
| teal ring | measured somewhere else (a `.csv` is already there) |

Photos where it wasn't sure which whale to take are left for you to click.

---

## 4. What it saves

For a photo `NAME.png`, next to the photo:

| File | What it is |
|---|---|
| `NAME.m.csv` | The measurements, one row each (name, value, unit): first your name and the camera details, then every measurement in metres, then in pixels, then the quality scores. Widths are named by their place along the body, e.g. `TL_w45.0` is the width at 45% of the total length |
| `NAME.m-measurements.png` | The photo with the lines drawn on it |
| `NAME.imp` | Every point. Double-click it to reopen the photo exactly as you left it |

IMP always asks before replacing a `.csv`.

---

## 5. How good is the model?

The model in this version learned from 292 humpback whales. On 100 photos it had never seen, with no help at all,
compared with careful hand measurements:

- **Length:** median difference 0.2%
- **Widths:** median difference 1.5%; 94 of 100 whales within 3% on average
- Widths near the tail (85–95% of the length) are the least sure: check those most

That is why every photo still needs a person to check it.

---

## 6. Help make the model better

The model gets better with every whale it learns from, and other species need whales of their own. If you have
measured whales in IMP, you can send them:

1. Measure and **check** your whales in IMP (only checked whales are used).
   Please **double-check the species** was set right (top left) while measuring: IMP sorts the whales you send by
   that, so a pilot whale measured with *Humpback whale* selected would be taught to the humpback model.
2. ⚙ → **Export for training…** and choose the folder with your photos (folders inside it are included).
   IMP copies the photos and their measurements into **one new folder**. Your own files are not changed.
3. Zip that folder and share it with **Cameron Nemeth, ncnemeth@hawaii.edu**: a Google Drive, Dropbox or
   OneDrive link works best (photos are large).

**Other species:** the species menu (top left) → **New species** copies the humpback settings; change what is
different. Until there is a model for that species, IMP uses the humpback model and says so. It still finds the whale
and places the outline, but on a differently shaped animal expect to move more points. Whales of other species are
especially welcome, so it can learn their shape too.

---

## Quality check

The seven quality scores, their definitions and the example photos are from Christiansen et al. (2018), Supplement 1:

> Christiansen F, Vivier F, Charlton C, Ward R, Amerson A, Burnell S, Bejder L (2018). Maternal body size and condition
> determine calf growth rates in southern right whales. *Marine Ecology Progress Series* 592: 267–281.
> https://doi.org/10.3354/meps12522

## Problems or ideas

Open an [issue](../../issues) on GitHub, or email ncnemeth@hawaii.edu.
