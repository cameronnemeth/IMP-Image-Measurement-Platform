# =============================================================================
# check_results.py: the two checks that show how well the app works
# =============================================================================
# Run it with check_results.bat, whenever you like. It only reads your hand
# measurements; it never changes them.
#
# 1. Morphometrix_comparison: does the app measure the same as MorphoMetriX?
#    Copies the app's four files of each whale from
#    model_performance\manual_measurements into Morphometrix_comparison\
#    IMP, and compares the pixels with the MorphoMetriX .csv.
#    Writes morphometrix_vs_app_summary.txt, _by_whale.csv and _every_measurement.csv
#
# 2. model_performance: how good is the model without any help?
#    The model measures the same photos into automated_measurements_<model>,
#    and is compared with the hand measurements. Writes summary_<model>.txt,
#    results_<model>.csv, and one line per model in all_models.csv
#
#    Two things are scored apart:
#      choosing the whale   right, wrong, or left for a person (as "Measure a
#                           whole folder" does it, from the sheet's role)
#      placing the points   on the right whale, always: it is started on the
#                           whale you measured, so a wrong choice can't spoil it
#
# Only photos you measured and checked are used. Run it again after measuring
# more: it starts again from what is there.
# =============================================================================

import argparse
import csv
import json
import os
import re
import shutil
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from imp_app import batch  # noqa: E402
from imp_app.core import collect, compare, files, model, quality, species  # noqa: E402
from imp_app.core import measurements as ms  # noqa: E402

HOME = r"D:\IMP"
CHECKS = "checks"                # both checks live in D:\IMP\checks
GOOD = 3.0                       # widths this close (average %, per whale) count as "within 3%"
BODY_TO = 85                     # widths from 5% to this % of the length: further back is the tail


def checked(folder):
    """Every photo measured and checked by hand: name -> (photo, data, TL)."""
    found = {}
    for photo in files.list_images(folder):
        points = files.find_points(photo)
        if not points:
            continue
        data = files.read_points(points)
        tl = next((m for m in data["measurements"] if m["kind"] == "length" and m["name"].strip().upper() == "TL"), None)
        if tl and tl.get("widths") and not ms.unchecked(data):
            found[os.path.basename(files.stem(photo))] = (photo, data, tl)
    return found


COLUMNS = """What the columns mean (each whale; widths are 5% to 85% of the length):
  TL_diff_percent                how much longer (+) or shorter (-) the total length is
  widths_mean_abs_diff_percent   the SIZE of the disagreement: ignores whether each width is wider or narrower,
                                 and averages how far apart they are
  widths_mean_diff_percent       the DIRECTION: keeps + and -, so widths that are too wide and too narrow cancel
                                 out. + = wider overall. Close to the size above: steadily wider or narrower.
                                 Near 0 while the size is large: off both ways, no overall bias
  widths_max_abs_diff_percent    the one width that is furthest apart
  model_confidence               how sure the model was, 0 to 1 (results only)
  quality_...                    your quality scores, 1 (good) to 3 (poor). quality_total adds them up (7 = all good,
                                 21 = all poor; blank if one is missing). quality_worst is the highest one
Median: the middle whale (half are closer, half further). Mean: the average, which a few bad whales pull up."""


def quality_columns(data):
    """Each quality score, the total and the worst."""
    scores = quality.clean(data.get("quality"))          # in the species' order: quality_focus, quality_straightness...
    out = {name: ("" if v is None else v) for name, v in scores.items()}
    given = [v for v in scores.values() if v]
    out["quality_total"] = sum(given) if len(given) == len(scores) else ""          # only when all are scored
    out["quality_worst"] = max(given) if given else ""
    return out


def body_percents(tl):
    return np.array(tl["results"]["width_percent"]) <= BODY_TO + 1e-6


def stats(values):
    v = np.abs(np.asarray(values, float))
    return (f"median {np.median(v):.1f}% apart, mean {v.mean():.1f}%, worst whale {v.max():.1f}%" if len(v) else "none yet")


def write(path, rows):
    if rows:
        columns = list(dict.fromkeys(k for r in rows for k in r))
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, columns, extrasaction="ignore", restval="")
            w.writeheader()
            w.writerows(rows)


# ---- 1. The app against MorphoMetriX --------------------------------------------------
def against_morphometrix(home, mine, say=print):
    place = os.path.join(home, CHECKS, "Morphometrix_comparison")
    theirs, ours = os.path.join(place, "Morphometrix"), os.path.join(place, "IMP")
    if os.path.isdir(os.path.join(place, "whale_morphology")) and not os.path.exists(ours):
        os.rename(os.path.join(place, "whale_morphology"), ours)            # its name before 0.13
    if not os.path.isdir(theirs):
        return say("Morphometrix_comparison is not set up (make_checks.bat).")
    os.makedirs(ours, exist_ok=True)
    rows, every, waiting = [], [], 0
    for path in sorted(os.listdir(theirs)):
        if not path.endswith(".m.csv"):
            continue
        name = path[:-len(".m.csv")]
        if name not in mine:
            waiting += 1
            continue
        photo, data, tl = mine[name]
        base = files.points_base(files.find_points(photo))
        for f in [photo, *files.own_files(base)]:      # points files saved before 0.13 end in .whale_morphology
            if os.path.exists(f):
                shutil.copy2(f, ours)
        old, new = compare.read_csv(os.path.join(theirs, path)), compare.read_csv(base + ".m.csv")
        length = next((k[:-len("_w50.0")] for k in old if k.endswith("_w50.0")), "tl")
        if length not in old:
            continue
        pairs = [("TL", old[length], new["tl"])] + [
            (f"w{p:g}", old.get(f"{length}_w{p:.1f}"), new.get(f"tl_w{p:.1f}")) for p in np.array(tl["results"]["width_percent"])[body_percents(tl)]]
        pairs = [(k, a, b) for k, a, b in pairs if a and b]
        diff = {k: 100 * (b / a - 1) for k, a, b in pairs}
        widths = [v for k, v in diff.items() if k != "TL"]
        rows.append({"photo": name, "TL_morphometrix_px": round(old[length], 2), "TL_app_px": round(new["tl"], 2),
                     "TL_diff_percent": round(diff["TL"], 2), "widths_mean_abs_diff_percent": round(np.mean(np.abs(widths)), 2),
                     "widths_mean_diff_percent": round(np.mean(widths), 2), "widths_max_abs_diff_percent": round(np.max(np.abs(widths)), 2)})
        every += [{"photo": name, "measurement": k, "morphometrix_px": round(a, 2), "app_px": round(b, 2),
                   "diff_percent": round(diff[k], 2)} for k, a, b in pairs]
    for old in ("by_whale.csv", "every_measurement.csv", "summary.txt"):        # names before 0.12.6
        if os.path.isfile(os.path.join(place, old)):
            os.remove(os.path.join(place, old))
    write(os.path.join(place, "morphometrix_vs_app_by_whale.csv"), rows)
    write(os.path.join(place, "morphometrix_vs_app_every_measurement.csv"), every)
    if not rows:
        return say(f"Morphometrix_comparison: no whale measured yet ({waiting} to go).")
    t = np.array([r["TL_diff_percent"] for r in rows])
    w = np.array([r["widths_mean_diff_percent"] for r in rows])
    a = np.array([r["widths_mean_abs_diff_percent"] for r in rows])
    text = [f"This app against MorphoMetriX, the same photos measured in both   ({time.strftime('%Y-%m-%d')})",
            f"{len(rows)} whales" + (f", {waiting} not measured in the app yet" if waiting else ""), "",
            "Total length (TL)",
            f"  {stats(t)}",
            f"  On average the app is {t.mean():+.2f}% (+ = longer in the app)", "",
            f"Widths, 5% to {BODY_TO}% of the length (each whale's average)",
            f"  {stats(a)}",
            f"  On average the app is {w.mean():+.2f}% (+ = wider in the app)", "",
            "Two people (or one person twice) never place the edges exactly alike, so small differences are expected.",
            "By whale: morphometrix_vs_app_by_whale.csv. Every length and width: morphometrix_vs_app_every_measurement.csv.", "",
            COLUMNS]
    with open(os.path.join(place, "morphometrix_vs_app_summary.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(text) + "\n")
    say("\n".join(text))


# ---- 2. The model against the hand measurements --------------------------------------------
def model_check(home, mine, about, say=print):
    place = os.path.join(home, CHECKS, "model_performance")
    name, out = about["name"], os.path.join(place, f"automated_measurements_{about['name']}")
    os.makedirs(out, exist_ok=True)
    rows, roles, whiches = [], collect.sheet_roles(place), collect.sheet_which(place)
    for i, (photo_name, (photo, data, tl)) in enumerate(sorted(mine.items()), 1):
        say(f"  {i} of {len(mine)}  {photo_name}")
        copy = batch.copy_photo(photo, out)
        ends = np.array([tl["points"][0], tl["points"][-1]], float)
        length = tl["results"]["size_pixels"]
        same = lambda e: min(np.hypot(*(np.asarray(e) - ends).T).max(), np.hypot(*(np.asarray(e)[::-1] - ends).T).max()) < 0.1 * length
        # Choosing the whale, with no help
        image = batch.read_image(copy)
        photo_rgb = batch.colors(image)
        sheet = batch.flight.find(copy) or {}
        role = sheet.get("role", "") or roles.get(photo_name, "")
        said = sheet.get("which", "") or whiches.get(photo_name, "")
        found = model.whales(photo_rgb, about, calf=batch.wants_calf(role, said))
        which, why = batch.choose(found, role, said)
        choice = "left for a person" if which is None else ("right" if same(found[which]) else "WRONG")
        # Placing the points, on the whale you measured
        middle = np.mean(np.array(tl["results"]["centers"]), 0)
        got = batch.measure(copy, about, click=middle)
        row = {"photo": photo_name, "group": tl["widths"]["group"], "role": role, "choosing_the_whale": choice,
               "why": why if which is None else "", "whales_found": len(found), **quality_columns(data)}
        if got["status"] != "measured" or not same(np.array(got["m"]["points"])[[0, -1]]):
            rows.append({**row, "points": "measured another whale or none"})
            continue
        m = got["m"]
        mine_w, model_w = np.array(tl["results"]["width_pixels"]), ms.widths(m)
        body = body_percents(tl)
        off = (model_w - mine_w) / mine_w * 100
        rows.append({**row, "points": "on the right whale", "TL_hand_px": round(length, 2), "TL_model_px": round(ms.value(m), 2),
                     "TL_diff_percent": round((ms.value(m) / length - 1) * 100, 2),
                     "widths_mean_abs_diff_percent": round(np.abs(off[body]).mean(), 2), "widths_mean_diff_percent": round(off[body].mean(), 2),
                     "widths_max_abs_diff_percent": round(np.abs(off[body]).max(), 2),
                     "model_confidence": m["model"]["sure"], **{f"w{p:g}_diff_percent": round(v, 2) for p, v in zip(tl["results"]["width_percent"], off)}})
    write(os.path.join(place, f"results_{name}.csv"), rows)
    text = summary_text(rows, name, len(mine))
    with open(os.path.join(place, f"summary_{name}.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(text) + "\n")
    all_models(place, name, rows)
    say("\n".join(text))


def summary_text(rows, name, n):
    on = [r for r in rows if r["points"] == "on the right whale"]
    ch = [r["choosing_the_whale"] for r in rows]
    w = np.array([r["widths_mean_abs_diff_percent"] for r in on])
    t = np.array([r["TL_diff_percent"] for r in on])
    text = [f"{name} against the hand measurements, with no help   ({time.strftime('%Y-%m-%d')})",
            f"{n} photos measured and checked by hand", "",
            "1. Choosing the whale (from the role in the photogrammetry sheet)",
            f"  right whale:        {ch.count('right')}",
            f"  left for a person:  {ch.count('left for a person')}   (not sure which whale, so it asks)",
            f"  WRONG whale:        {ch.count('WRONG')}", "",
            "2. Placing the points, on the right whale",
            f"  Total length:  {stats(t)}"]
    if len(w):
        text += [f"  Widths (5% to {BODY_TO}% of the length, each whale's average):  {stats(w)}",
                 f"  Within {GOOD:g}%: {np.sum(w <= GOOD)} of {len(w)} whales ({100 * np.mean(w <= GOOD):.0f}%)",
                 f"  On average the model is {np.mean([r['widths_mean_diff_percent'] for r in on]):+.1f}% (+ = wider than by hand)", ""]
        for title, keep in (("Calves", lambda r: r["group"] == "calf"), ("Adults and juveniles", lambda r: r["group"] != "calf"),
                            ("January 19 (a new day)", lambda r: r["photo"].startswith("2026.01.19")),
                            ("Any quality score of 3 (poor)", lambda r: str(r["quality_worst"]) == "3")):
            part = [r["widths_mean_abs_diff_percent"] for r in on if keep(r)]
            if part:
                text.append(f"  {title}: {len(part)} whales, widths {stats(part)}")
        worst = sorted(on, key=lambda r: -r["widths_mean_abs_diff_percent"])[:5]
        text += ["", "  Furthest off: " + ", ".join(f"{r['photo']} ({r['widths_mean_abs_diff_percent']:.1f}%)" for r in worst)]
    if missed := [r["photo"] for r in rows if r["points"] != "on the right whale"]:
        text.append(f"  Couldn't measure the right whale even when started on it: {', '.join(missed)}")
    text += ["", COLUMNS, "", "Every whale: results_" + name + ".csv. The model's own files: automated_measurements_" + name + ".",
             "All models side by side: all_models.csv."]
    return text


def all_models(place, name, rows):
    path = os.path.join(place, "all_models.csv")
    old = []
    if os.path.isfile(path):
        with open(path, encoding="utf-8-sig", newline="") as f:
            old = [r for r in csv.DictReader(f) if r["model"] != name and "widths_median_percent" in r]     # not rows from before 0.12.6
    on = [r for r in rows if r["points"] == "on the right whale"]
    w = np.array([r["widths_mean_abs_diff_percent"] for r in on] or [np.nan])
    ch = [r["choosing_the_whale"] for r in rows]
    old.append({"model": name, "checked": time.strftime("%Y-%m-%d"), "photos": len(rows), "right_whale": ch.count("right"),
                "left_for_a_person": ch.count("left for a person"), "wrong_whale": ch.count("WRONG"),
                "TL_median_abs_diff_percent": round(float(np.median(np.abs([r["TL_diff_percent"] for r in on] or [np.nan]))), 2),
                "widths_median_percent": round(float(np.median(w)), 2), "widths_mean_percent": round(float(np.mean(w)), 2),
                "widths_worst_whale_percent": round(float(np.max(w)), 2), f"whales_within_{GOOD:g}_percent": int(np.sum(w <= GOOD))})
    write(path, sorted(old, key=lambda r: [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", r["model"])]))


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--home", default=HOME)
    a.add_argument("--model", default="", help="a model's folder name, such as humpback_2. Usually the newest")
    a = a.parse_args()
    QApplication.instance() or QApplication([])
    species.use(species.HUMPBACK)
    mine = checked(os.path.join(a.home, CHECKS, "model_performance", "manual_measurements"))
    print(f"{len(mine)} photos measured and checked by hand so far\n")
    against_morphometrix(a.home, mine)
    folders = [os.path.join(a.home, "models")]
    path = os.path.join(folders[0], a.model) if a.model else model.newest(folders, species.HUMPBACK)
    if not path or not os.path.isdir(path):
        return print("\nNo model found in " + folders[0])
    about = _load(path) if a.model else model.load(folders)
    print(f"\nThe model ({about['name']}) is measuring them again. This takes a while...")
    model_check(a.home, mine, about)


def _load(path):
    """A model by its folder, not only the newest."""
    import onnxruntime
    with open(os.path.join(path, "model.json"), encoding="utf-8") as f:
        about = json.load(f)
    run = [onnxruntime.InferenceSession(os.path.join(path, p + ".onnx"), providers=["CPUExecutionProvider"]) for p in ("find", "points")]
    return {**about, "path": path, "run": run}


if __name__ == "__main__":
    main()
