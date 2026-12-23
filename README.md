<img src="imp_app/resources/icon.png" width="140" align="right" alt="IMP logo">

# IMP: Image Measurement Platform

IMP measures whales in drone photos: **total length**, **body condition** (widths along the body) and **areas**.
A trained model places the points for you; you check them, fix any that are off, and save. The results are saved in
the same format as MorphoMetriX, so existing analysis scripts keep working.

Made by the Marine Mammal Research Program (University of Hawaiʻi) for humpback whales in Maui. Other species can be
added (see [Other species](#other-species)).

---

## 1. Download and open

1. Go to **[Releases](../../releases/latest)** and download **`IMP-<version>-Windows.zip`** (or `-Mac-AppleSilicon.zip`).
2. **Unzip it** (right-click → *Extract All…*). Put the `IMP` folder anywhere, for example in Documents.
3. Open the folder and double-click **`IMP.exe`**. Tip: right-click it → *Send to* → *Desktop (create shortcut)*.

**"Windows protected your PC"?** IMP isn't signed by Microsoft (that costs money each year), so Windows warns
the first time. Click **More info** → **Run anyway**. On a Mac: right-click IMP → **Open** → **Open**.

The first time, IMP asks for your name. It is saved with every measurement as *Processed by*.
Click your name in the top bar to change it.

**Updating:** click **Check for updates** in the top bar. If there is a new version, download it and replace the old
folder. Your settings are kept.

---

## 2. Measuring a photo

1. **Open folder** (top left) and choose the folder with your photos. They are listed on the left.
2. Choose **Body condition** (or **Length** for length only).
3. The model finds the whale and places the line and the widths.
   - Two or more whales? Click the one to measure. (With a photogrammetry sheet, IMP often picks it for you:
     the calf is the smallest, the mother is closest to the calf, and "left/right" means the whales' own left/right.)
   - Wrong whale? Click the right one before changing anything.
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
| filled teal circle | measured and checked in IMP |
| teal ring | measured somewhere else (a `.csv` from MorphoMetriX is there) |

Photos where it wasn't sure which whale to take are left for you to click.

---

## 3. What it saves

For a photo `NAME.png`, next to the photo:

| File | What it is |
|---|---|
| `NAME.m.csv` | The measurements, in the same layout as MorphoMetriX 2. The first row is *Processed by* |
| `NAME.m-measurements.png` | The photo with the lines drawn on it |
| `NAME.imp` | Every point. Double-click it to reopen the photo exactly as you left it |

IMP always asks before replacing a `.csv`. Files from MorphoMetriX are moved to `replaced_measurements`, never deleted.

---

## 4. Camera settings

To turn pixels into metres, IMP needs the focal length and pixel size. It looks for them in the photo's folder and
the folders above it:

1. a `..._photogrammetry_sheet.csv` with this photo's `filename`
2. a `video_metadata_<date>.csv`, for photos taken from video (names starting `YYYYMMDD_FF_VV`)
3. a `<video>_video_log.xlsx` (Mavic)

If nothing is found, the usual drone in the **Drone** menu (under the photo) is assumed, and a red note says so until
you confirm it. To add a drone, type its settings and choose **Save these settings as a new drone**.

---

## 5. How good is the model?

The model in this version (`humpback_2`) learned from 292 humpback whales. On 100 photos it had never seen, with no
help at all, compared with careful hand measurements:

- **Length:** median difference 0.2%
- **Widths:** median difference 1.5%; 94 of 100 whales within 3% on average
- Widths near the tail (85–95% of the length) are the least sure: check those most

That is why every photo still needs a person to check it.

---

## 6. Other species

The species menu (top left) → **New species** copies the humpback settings; change what is different. Without a model
for that species, you place the points by hand and the widths start from the humpback shape. Training a model for a
new species: see [DEVELOPING.md](DEVELOPING.md).

---

## Quality check

The seven quality scores, their definitions and the example photos are from Christiansen et al. (2018), Supplement 1,
used with permission:

> Christiansen F, Vivier F, Charlton C, Ward R, Amerson A, Burnell S, Bejder L (2018). Maternal body size and condition
> determine calf growth rates in southern right whales. *Marine Ecology Progress Series* 592: 267–281. https://doi.org/10.3354/meps12522

## Problems or ideas

Open an [issue](../../issues) on GitHub, or contact Cameron Nemeth (ncnemeth@hawaii.edu).

For running IMP from the code, training models, the checks and making new versions, see [DEVELOPING.md](DEVELOPING.md).
