# =============================================================================
# make_checks.py: sets up the two folders that show how well the app works
# =============================================================================
# Run once, with make_checks.bat. In D:\whale_morphology it makes:
#
#   model_performance          how good is the model without any help?
#     manual_measurements      100 photos, for a person to measure in the app
#     photos.csv               where each photo came from
#     photogrammetry_sheet.csv their rows from the sheets of each day
#     (automated_measurements_<model> comes later, for each model)
#
#   Morphometrix_comparison    does the app measure the same as MorphoMetriX?
#     Morphometrix             photo, measured photo and .csv
#     whale_morphology         the app's four files, copied from
#                              manual_measurements once they are measured
#
# The photos are all the test whales from the random flights, all of January
# 19, and random ones from January 28, 100 together. None was ever trained on.
# Photos are copied. If the folders are there already, nothing is changed.
# =============================================================================

import argparse
import json
import os
import random
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from whale_morphology.core import collect  # noqa: E402

HOW_MANY = 100
TEST_DAY, NEW_DAY = "20260128", "2026.01.19."


def sheet_rows(folders):
    """Every row of every photogrammetry sheet: NAME -> row."""
    rows = {}
    for folder in folders:
        for here, _, names in os.walk(folder):
            for n in sorted(names):
                if re.search(r"photogrammetry_sheet.*\.csv$", n, re.I):
                    for r in collect.read_table(os.path.join(here, n)):
                        name = re.sub(r"\.(png|jpe?g|tiff?)$", "", r.get("filename") or "", flags=re.I)
                        if name and len([v for v in r.values() if v]) > len([v for v in rows.get(name, {}).values() if v]):
                            rows[name] = r                 # the fullest one, if there are more
    return rows


def make(home, extra, say=print):
    check, compare = os.path.join(home, "model_performance"), os.path.join(home, "Morphometrix_comparison")
    if os.path.exists(os.path.join(check, "photos.csv")):
        say("The folders are already set up. Nothing was changed.")
        return None
    data = os.path.join(home, "training_data", "humpback")
    listed = collect.read_table(os.path.join(data, "whale_list.csv"))
    tests = sorted((r for r in listed if r["use"] == "test" and r["measured_in"] == "MorphoMetriX"), key=lambda r: r["name"])
    flights = [r for r in tests if r["day"] != TEST_DAY]
    found = collect.find_files(extra)[0]
    new = {n: collect.nearest(p, "") for n, p in sorted(found.items()) if n.startswith(NEW_DAY)}
    if trained := [n for n in new if any(r["name"] == n and r["use"] == "train" for r in listed)]:
        raise SystemExit(f"These were already used for training: {', '.join(trained)}")
    old = [r for r in tests if r["day"] == TEST_DAY]
    more = random.Random(2026).sample(old, min(len(old), max(HOW_MANY - len(flights) - len(new), 0)))
    say(f"{len(flights)} test whales from the random flights, {len(new)} photos from January 19, {len(more)} test whales from January 28")

    manual, morpho = os.path.join(check, "manual_measurements"), os.path.join(compare, "Morphometrix")
    for folder in (manual, morpho, os.path.join(compare, "whale_morphology")):
        os.makedirs(folder, exist_ok=True)
    sheets = sheet_rows([extra] + sorted({os.path.dirname(os.path.dirname(r["photo_from"])) for r in more + flights}))
    rows, problems = [], []
    for r in flights + more:
        with open(os.path.join(data, "3_test", r["name"] + ".json"), encoding="utf-8") as f:
            points = json.load(f)
        photo = os.path.join(data, "3_test", points["photo"])
        shutil.copy2(photo, manual)
        files = {".m.csv": r["points_from"], ".m-measurements.png": r["picture_from"] or r["points_from"][:-4] + "-measurements.png"}
        use = not points.get("turned")
        if not use:
            problems.append(f"{r['name']}: not in Morphometrix_comparison, because it was measured from tail to head")
        elif missing := [p for p in files.values() if not os.path.isfile(p)]:
            use = False
            problems.append(f"{r['name']}: not in Morphometrix_comparison, because {missing[0]} is gone")
        else:
            shutil.copy2(photo, morpho)
            for ending, path in files.items():
                shutil.copy2(path, os.path.join(morpho, r["name"] + ending))
        rows.append({"name": r["name"], "day": r["day"], "role": r["role"], "in_comparison": "yes" if use else "", "photo_from": r["photo_from"]})
    for name, photo in new.items():
        shutil.copy2(photo, manual)
        rows.append({"name": name, "day": "20260119", "role": (sheets.get(name, {}).get("role") or "").strip().lower(), "photo_from": photo})
    mine = [sheets[r["name"]] for r in rows if r["name"] in sheets]
    if mine:
        collect.write_table(os.path.join(check, "photogrammetry_sheet.csv"), list(dict.fromkeys(k for r in mine for k in r if k)), mine)
    if gone := [r["name"] for r in rows if r["name"] not in sheets]:
        problems.append(f"Not in any photogrammetry sheet ({len(gone)}): {', '.join(gone)}")
    collect.write_table(os.path.join(check, "photos.csv"), ["name", "day", "role", "in_comparison", "photo_from"], sorted(rows, key=lambda r: r["name"]))
    say(f"{len(rows)} photos to measure, {sum(r.get('in_comparison') == 'yes' for r in rows)} of them also in Morphometrix_comparison")
    for p in problems:
        say("  " + p)
    return rows


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--home", default=r"D:\whale_morphology")
    a.add_argument("--extra", default=r"D:\whale_morphology\extratrainingdata", help="where the photos of January 19 are")
    a = a.parse_args()
    make(a.home, a.extra)
