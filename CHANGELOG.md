# Changelog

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
