# =============================================================================
# train_body_condition.py: trains the model that places the body points
# =============================================================================
# Learns from training_data/<species>/2_train and is tested on 3_test, which it
# never trains on. Needs PyTorch, torchvision, opencv-python and a graphics
# card (it also runs without one, but far too slowly).
#
#   python train_body_condition.py                 trains the next version
#   python train_body_condition.py --hold 20260130 tries settings: that day is
#                                                  left out and tested on, and
#                                                  3_test is not touched
#
# There are two networks, one after the other:
#   find     looks at the whole photo, and where you clicked on the whale.
#            Finds the rostrum and the fluke notch
#   points   looks at that whale close up, turned so the rostrum is on the
#            left. Finds the body line at every 5% (21 points, so it can follow
#            a curved whale) and both edges of the 19 widths
# Both start from a network that already knows shapes and textures from a
# million everyday photos (ResNet34, ImageNet), so fewer whales are needed.
#
# In models/<species>_<n>: model.pt, report.txt, report.csv (every test whale)
# and pictures of the test whales.
# =============================================================================

import argparse
import copy
import csv
import glob
import json
import math
import os
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
import torchvision

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
from held import Held, seen_as  # noqa: E402
from read_morphometrix import open_image  # noqa: E402
from whale_morphology.core import edges  # noqa: E402

FIND = (768, 448)                  # width and height of what each network sees
POINTS = (1024, 448)
NOSE, NOTCH = 0.10, 0.90           # where the ends of the whale go in the close-up (share of its width)
ROOM = 1.35                        # close-ups are kept a little larger, to turn and shift them
PERCENT = np.arange(5, 100, 5)
BODY = PERCENT <= 85               # widths past this cross the tail fin

cv2.setNumThreads(1)


# ---- The whales ------------------------------------------------------------------
def smooth(line):
    """The 21 points of a body line without the small wobbles of reading them
    off a picture. The ends stay where they are."""
    t = np.linspace(-1, 1, 21)
    w = np.ones(21)
    w[[0, -1]] = 50
    return np.stack([np.polyval(np.polyfit(t, line[:, k], 5, w=w), t) for k in (0, 1)], 1)


def curve_length(line):
    t, fine = np.linspace(-1, 1, 21), np.linspace(-1, 1, 400)
    p = np.stack([np.polyval(np.polyfit(t, line[:, k], 5), fine) for k in (0, 1)], 1)
    return np.hypot(*np.diff(p, axis=0).T).sum()


def exact_widths(line, sides, sure):
    """Moves each edge point to exactly its 5% step, square to the body line,
    and leaves out strays (the app does the same: whale_morphology/core/edges.py)."""
    t, fine = np.linspace(-1, 1, 21), np.linspace(-1, 1, 2001)
    p = np.stack([np.polyval(np.polyfit(t, line[:, k], 5), fine) for k in (0, 1)], 1)
    far = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    i = np.searchsorted(far / far[-1], PERCENT / 100)
    way = np.gradient(p, axis=0)[i]
    way /= np.hypot(*way.T)[:, None]
    square = np.c_[way[:, 1], -way[:, 0]]
    return [p[i] + edges.out_at(p, side, s)[0][:, None] * square for side, s in zip(sides, sure)]


def to_closeup(nose, notch, size=POINTS):
    """The 2x3 matrix from photo pixels to the close-up."""
    (w, h), d = size, np.subtract(notch, nose)
    s = (NOTCH - NOSE) * w / max(np.hypot(*d), 1e-6)
    c, n = d / max(np.hypot(*d), 1e-6)
    R = s * np.array([[c, n], [-n, c]])
    return np.hstack([R, (np.array([NOSE * w, h / 2]) - R @ nose)[:, None]])


def move(M, p):
    return np.asarray(p) @ M[:, :2].T + M[:, 2]


def back(M):
    return cv2.invertAffineTransform(M)


def after(B, A):
    """First A, then B."""
    return (np.vstack([B, [0, 0, 1]]) @ np.vstack([A, [0, 0, 1]]))[:2]


def warp(image, M, size):
    """cv2.warpAffine that stays sharp when shrinking."""
    s = math.sqrt(abs(np.linalg.det(M[:, :2])))
    if s < 0.6:
        k = min(int(1 / s), 8)
        image = cv2.resize(image, (image.shape[1] // k, image.shape[0] // k), interpolation=cv2.INTER_AREA)
        M = after(M, np.array([[k, 0, 0], [0, k, 0]], float))
    return cv2.warpAffine(image, M, size, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)


class Whale:
    def __init__(self, path):
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        self.name, self.group, self.length, self.widths = d["name"], d["group"], d["length"], np.array(d["widths"])
        self.day = "".join(self.name.split(".")[:3])
        self.photo = os.path.join(os.path.dirname(path), d["photo"])
        line, a, b = smooth(np.array(d["line"])), np.array(d["side_a"]), np.array(d["side_b"])
        M = to_closeup(line[0], line[-1])
        if np.median(move(M, a)[:, 1] - move(M, b)[:, 1]) > 0:          # side a is always the upper one, close up
            a, b = b, a
        self.p = np.vstack([line, a, b])                                  # 21 + 19 + 19 points
        hidden = np.array(d.get("hidden") or np.zeros((2, 19)), bool)
        self.weight = np.ones(59)
        self.weight[21:] = np.where(hidden.any(0).repeat(2).reshape(19, 2).T.ravel(), 0.3, 1)

    def load(self, keep_photo=False):
        image = open_image(self.photo)
        h, w = image.shape[:2]
        s = 1.5 * min(FIND[0] / w, FIND[1] / h)
        self.small_M = np.array([[s, 0, 0], [0, s, 0]], float)
        self.small = warp(image, self.small_M, (round(w * s), round(h * s)))
        size = round(POINTS[0] * ROOM), round(POINTS[1] * ROOM)
        shift = np.array([[1, 0, (ROOM - 1) / 2 * POINTS[0]], [0, 1, (ROOM - 1) / 2 * POINTS[1]]])
        self.close_M = after(shift, to_closeup(self.p[0], self.p[20]))
        self.close = warp(image, self.close_M, size)
        self.image = image if keep_photo else None
        return self


# ---- Making each photo look a little different every time ----------------------
def recolor(x, rng):
    x = x.astype(np.float32)
    if rng.random() < 0.9:
        x *= rng.uniform(0.85, 1.15, 3).astype(np.float32) * rng.uniform(0.65, 1.4)
        x = (x - x.mean()) * rng.uniform(0.7, 1.35) + x.mean() + rng.uniform(-15, 15)
        gray = x.mean(2, keepdims=True)
        x = gray + (x - gray) * rng.uniform(0.4, 1.5)
    if rng.random() < 0.25:
        x = cv2.GaussianBlur(x, (0, 0), rng.uniform(0.5, 2.0))
    if rng.random() < 0.3:
        x += rng.normal(0, rng.uniform(2, 10), x.shape).astype(np.float32)
    return np.clip(x, 0, 255)


def turn(angle, scale, flip, middle, to):
    c, s = scale * math.cos(angle), scale * math.sin(angle)
    R = np.array([[c, -s], [s, c]]) @ np.diag([1, -1 if flip else 1])
    return np.hstack([R, (np.asarray(to) - R @ middle)[:, None]])


def blob(size, p, r=8):
    """A soft spot where you clicked."""
    x, y = np.arange(size[0]) - p[0], np.arange(size[1]) - p[1]
    return np.exp(-(x[None] ** 2 + y[:, None] ** 2) / (2 * r * r)).astype(np.float32)


def example_find(whale, rng):
    """The whole photo, turned any way, and a click somewhere on the whale."""
    p = move(whale.small_M, whale.p)
    long = np.hypot(*(p[20] - p[0]))
    size = np.array(FIND, float)
    scale = math.exp(rng.uniform(math.log(0.5), math.log(1.5)))
    scale = min(scale, 0.85 * FIND[0] / long)
    to = size / 2 + rng.uniform(-1, 1, 2) * np.maximum(size / 2 - 0.35 * long * scale, 20)
    M = turn(rng.uniform(-math.pi, math.pi), scale, rng.random() < 0.5, p[:21].mean(0), to)
    x, q = recolor(warp(whale.small, M, FIND), rng), move(M, p)
    k, u = rng.integers(4, 16), rng.uniform(0.2, 0.8)
    return x, blob(FIND, q[21 + k] * u + q[40 + k] * (1 - u)), q[[0, 20]], np.ones(2)


def example_points(whale, rng):
    """Close up, with the ends a little off, as the first network may leave them."""
    p = move(whale.close_M, whale.p)
    long = np.hypot(*(p[20] - p[0]))
    nose, notch = p[0] + rng.normal(0, 0.02 * long, 2), p[20] + rng.normal(0, 0.02 * long, 2)
    M = to_closeup(nose, notch)
    flip = rng.random() < 0.5
    middle = np.array(POINTS) / 2
    M = after(turn(rng.normal(0, 0.04), rng.uniform(0.92, 1.06), flip, middle, middle + rng.normal(0, 8, 2)), M)
    q, w = move(M, p), whale.weight
    if flip:                                                  # upper and lower change places
        order = np.r_[0:21, 40:59, 21:40]
        q, w = q[order], w[order]
    return recolor(warp(whale.close, M, POINTS), rng), None, q, w


# ---- The networks -----------------------------------------------------------------
class Net(nn.Module):
    """ResNet34 that shrinks the photo in steps, and back up again, with one
    map per point that shows where that point is."""
    def __init__(self, out, click=False, start=True):
        super().__init__()
        r = torchvision.models.resnet34(weights="IMAGENET1K_V1" if start else None)
        if click:                                             # a fourth channel, next to red, green and blue
            first = nn.Conv2d(4, 64, 7, 2, 3, bias=False)
            with torch.no_grad():
                first.weight[:, :3] = r.conv1.weight
                first.weight[:, 3:] = r.conv1.weight.mean(1, keepdim=True)
            r.conv1 = first
        self.first = nn.Sequential(r.conv1, r.bn1, r.relu)
        self.down = nn.ModuleList([nn.Sequential(r.maxpool, r.layer1), r.layer2, r.layer3, r.layer4])
        widths, ins = [256, 128, 96, 64], [512 + 256, 256 + 128, 128 + 64, 96 + 64]
        self.up = nn.ModuleList([nn.Sequential(
            nn.Conv2d(i, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(True),
            nn.Conv2d(o, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(True)) for i, o in zip(ins, widths)])
        self.last = nn.Conv2d(64, out, 1)
        self.click, self.out = click, out

    def forward(self, x):
        seen = [self.first(x)]
        for step in self.down:
            seen.append(step(seen[-1]))
        x = seen.pop()
        for step in self.up:
            side = seen.pop()
            x = step(torch.cat([F.interpolate(x, size=side.shape[2:], mode="bilinear", align_corners=False), side], 1))
        return self.last(x)                                   # half the size of the photo


def as_input(images, clicks, device):
    x = torch.from_numpy(np.stack(images)).to(device, non_blocking=True).float().permute(0, 3, 1, 2)[:, [2, 1, 0]] / 255
    x = (x - torch.tensor([0.485, 0.456, 0.406], device=device)[:, None, None]) / \
        torch.tensor([0.229, 0.224, 0.225], device=device)[:, None, None]
    if clicks[0] is not None:
        x = torch.cat([x, torch.from_numpy(np.stack(clicks)).to(device)[:, None] * 4 - 0.5], 1)
    return x


def loss_of(maps, points, weight, spread=2.0):
    """How far each map is from a small spot at the right place, plus how far
    its middle is from there."""
    n, k, h, w = maps.shape
    at = (points - 0.5) / 2                                   # photo pixels to map cells
    ys, xs = torch.arange(h, device=maps.device).float(), torch.arange(w, device=maps.device).float()
    gx = torch.exp(-((xs - at[..., :1]) ** 2) / (2 * spread ** 2))
    gy = torch.exp(-((ys - at[..., 1:]) ** 2) / (2 * spread ** 2))
    goal = (gy[..., None] * gx[..., None, :]).flatten(2)
    total = goal.sum(-1)
    weight = weight * (total > 0.5)                           # outside the picture: can't be learned here
    goal = goal / total.clamp(min=1e-6)[..., None]
    flat = maps.flatten(2).float()
    far = -(goal * flat.log_softmax(-1)).sum(-1)
    share = flat.softmax(-1).view(n, k, h, w)
    middle = torch.stack([(share.sum(2) * xs).sum(-1), (share.sum(3) * ys).sum(-1)], -1)
    off = F.smooth_l1_loss(middle, at, reduction="none", beta=2.0).mean(-1)
    return ((far + 0.05 * off) * weight).sum() / weight.sum().clamp(min=1)


@torch.no_grad()
def places(maps, r=5):
    """The middle of the highest spot in every map, in photo pixels, and how
    sure it is (0 to 1)."""
    n, k, h, w = maps.shape
    share = maps.flatten(2).float().softmax(-1).view(n, k, h, w)
    near = F.avg_pool2d(share, 5, 1, 2)
    top = near.flatten(2).argmax(-1)
    y, x = top // w, top % w
    ys, xs = torch.arange(h, device=maps.device), torch.arange(w, device=maps.device)
    window = ((ys - y[..., None]).abs() <= r)[..., None] & ((xs - x[..., None]).abs() <= r)[..., None, :]
    part = share * window
    sure = part.sum((2, 3))
    part = part / sure.clamp(min=1e-9)[..., None, None]
    p = torch.stack([(part.sum(2) * xs).sum(-1), (part.sum(3) * ys).sum(-1)], -1)
    return (p * 2 + 0.5).cpu().numpy(), sure.cpu().numpy()


def train(net, whales, example, epochs, batch, device, say, seed=0):
    """Trains one network. Returns a smoothed copy, which does better than the last step alone."""
    net = net.to(device)
    old = [p for part in (net.first, net.down) for p in part.parameters()]
    new = [p for part in (net.up, net.last) for p in part.parameters()]
    best = torch.optim.AdamW([{"params": old, "lr": 2e-4}, {"params": new, "lr": 1e-3}], weight_decay=1e-2)
    steps = max(len(whales) // batch, 1) * epochs
    pace = torch.optim.lr_scheduler.LambdaLR(best, lambda i: min((i + 1) / min(200, steps / 10 + 1), 1) *
                                             (0.02 + 0.98 * 0.5 * (1 + math.cos(math.pi * min(i / steps, 1)))))
    gpu = device == "cuda"
    scaler = torch.amp.GradScaler("cuda", enabled=gpu)
    average = copy.deepcopy(net).eval()
    rng, done, start = random.Random(seed), 0, time.time()
    with ThreadPoolExecutor(min(12, os.cpu_count() or 2)) as pool:
        def ready():
            for epoch in range(epochs):
                order = rng.sample(whales, len(whales))
                for i in range(0, max(len(order) - batch + 1, 1), batch):
                    yield epoch, [pool.submit(example, w, np.random.default_rng(rng.getrandbits(32))) for w in order[i:i + batch]]
        waiting, source, total, seen, shown = [], ready(), 0.0, 0, 0
        while True:
            while len(waiting) < 4:
                item = next(source, None)
                if item is None:
                    break
                waiting.append(item)
            if not waiting:
                break
            epoch, jobs = waiting.pop(0)
            x, click, p, w = zip(*[j.result() for j in jobs])
            net.train()
            with torch.autocast(device, dtype=torch.float16 if gpu else torch.bfloat16, enabled=gpu):
                maps = net(as_input(x, click, device))
            loss = loss_of(maps, torch.tensor(np.stack(p), device=device, dtype=torch.float32),
                           torch.tensor(np.stack(w), device=device, dtype=torch.float32))
            best.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.unscale_(best)
            nn.utils.clip_grad_norm_(net.parameters(), 5.0)
            scaler.step(best)
            scaler.update()
            pace.step()
            done += 1
            keep = min(0.998, (1 + done) / (10 + done))
            with torch.no_grad():
                for a, b in zip(average.state_dict().values(), net.state_dict().values()):
                    a.copy_(a * keep + b * (1 - keep) if a.is_floating_point() else b)
            total, seen = total + loss.item(), seen + 1
            if epoch >= shown and (epoch + 1) % max(epochs // 12, 1) == 0 and seen:
                say(f"  round {epoch + 1:4} of {epochs}   error {total / seen:.3f}   {(time.time() - start) / 60:.1f} min")
                total, seen, shown = 0.0, 0, epoch + 1
    return average


# ---- Using them ---------------------------------------------------------------------
@torch.no_grad()
def measure(find, points, image, click, device):
    """From one click on the whale to all its points, in photo pixels."""
    h, w = image.shape[:2]
    s = min(FIND[0] / w, FIND[1] / h)
    M = np.array([[s, 0, (FIND[0] - w * s) / 2], [0, s, (FIND[1] - h * s) / 2]])
    maps = find(as_input([warp(image, M, FIND)], [blob(FIND, move(M, click))], device))
    ends, sure_ends = places(maps)
    nose, notch = move(back(M), ends[0])
    for _ in range(2):                                        # the second look starts from the better ends
        M = to_closeup(nose, notch)
        x = warp(image, M, POINTS)
        # Also upside down, and the average of both
        maps = points(as_input([x, x[::-1].copy()], [None, None], device))
        p, sure = places(maps)
        p[1, :, 1] = POINTS[1] - 1 - p[1, :, 1]
        p[1], sure[1] = p[1][np.r_[0:21, 40:59, 21:40]], sure[1][np.r_[0:21, 40:59, 21:40]]
        q, together = edges.join(p, sure, (NOTCH - NOSE) * POINTS[0])
        q = move(back(M), q)
        nose, notch = q[0], q[20]
    line = smooth(q[:21])
    a, b = exact_widths(line, (q[21:40], q[40:]), (together[21:40], together[40:]))
    return {"line": line, "a": a, "b": b, "sure": sure.mean(0), "sure_ends": sure_ends[0],
            "first_ends": move(back(np.array([[s, 0, (FIND[0] - w * s) / 2], [0, s, (FIND[1] - h * s) / 2]])), ends[0])}


def compare(whale, got):
    """How far off it is, in % of the whale's own length and widths."""
    L = whale.length
    d = lambda p, q: np.hypot(*(np.asarray(p) - q).T)
    width = d(got["a"], got["b"])
    off = (width - whale.widths) / whale.widths * 100
    return {"name": whale.name, "group": whale.group, "length_pixels": L,
            "length_error": (curve_length(got["line"]) / L - 1) * 100, "width_error": np.abs(off[BODY]).mean(),
            "width_bias": off[BODY].mean(), "tail_width_error": np.abs(off[~BODY]).mean(),
            "rostrum_off": d(got["line"][:1], whale.p[0])[0] / L * 100, "notch_off": d(got["line"][20:], whale.p[20])[0] / L * 100,
            "line_off": d(got["line"], whale.p[:21]).mean() / L * 100, "sure": got["sure"].mean(),
            **{f"w{k}": e for k, e in zip(PERCENT, off)}}


def average_shape(train, whale):
    """Today's way: the average whale's widths, with the right length. How far off?"""
    same = [w for w in train if w.group == whale.group] or train
    guess = np.mean([w.widths / w.length for w in same], 0) * whale.length
    return np.abs(guess - whale.widths)[BODY].mean() / whale.widths[BODY].mean() * 100, \
        np.abs((guess - whale.widths) / whale.widths)[BODY].mean() * 100


def picture(whale, got, path):
    """What it placed (red), over what the person placed (white)."""
    M = after(np.array([[1, 0, 0], [0, 1, 0]], float), to_closeup(whale.p[0], whale.p[20], (1200, 525)))
    x = warp(whale.image, M, (1200, 525))
    at = lambda p: [tuple(int(round(v)) for v in q) for q in move(M, p)]
    for pts, color in ((at(whale.p[:21]), (255, 255, 255)), (at(got["line"]), (29, 1, 208))):
        for p, q in zip(pts[:-1], pts[1:]):
            cv2.line(x, p, q, color, 1, cv2.LINE_AA)
    for p in at(whale.p[21:]):
        cv2.circle(x, p, 5, (255, 255, 255), 1, cv2.LINE_AA)
    for p in at(np.vstack([got["a"], got["b"]])):
        cv2.circle(x, p, 3, (29, 1, 208), -1, cv2.LINE_AA)
    r = compare(whale, got)
    cv2.putText(x, f"{whale.name}  {whale.group}   length {r['length_error']:+.1f}%   widths {r['width_error']:.1f}%", (12, 24),
                cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.imencode(".jpg", x, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tofile(path)


def report(rows, whales, tests, say):
    for title, part in (("All", rows), ("Adults and juveniles", [r for r in rows if r["group"] != "calf"]),
                        ("Calves", [r for r in rows if r["group"] == "calf"])):
        if not part:
            continue
        v = lambda key: np.abs([r[key] for r in part])
        plain = [average_shape(whales, w)[1] for w in tests if w.name in {r["name"] for r in part}]
        say(f"\n{title}: {len(part)} test whales")
        say(f"  length    typical error {np.median(v('length_error')):.2f}%, average {v('length_error').mean():.2f}%, "
            f"worst {v('length_error').max():.1f}%   within 1%: {(v('length_error') <= 1).sum()}, within 3%: {(v('length_error') <= 3).sum()}")
        say(f"  widths    typical error {np.median(v('width_error')):.2f}%, average {v('width_error').mean():.2f}%, "
            f"worst {v('width_error').max():.1f}%   (5% to 85% of the body; average whale shape: {np.mean(plain):.1f}%)")
        say(f"  ends      rostrum {np.median(v('rostrum_off')):.2f}%, fluke notch {np.median(v('notch_off')):.2f}% of the length off")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--home", default=r"D:\whale_morphology")
    a.add_argument("--species", default="humpback")
    a.add_argument("--hold", default="", help="try settings: leave this day out, test on it, and don't touch 3_test")
    a.add_argument("--rounds", type=int, nargs=2, default=(150, 150), help="for find and for points")
    a.add_argument("--batch", type=int, nargs=2, default=(8, 6))
    a.add_argument("--no-start", action="store_true", help="don't download the ImageNet start (only for testing the script)")
    a = a.parse_args()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    torch.manual_seed(0)
    torch.backends.cudnn.benchmark = True
    data, models = os.path.join(a.home, "training_data", a.species), os.path.join(a.home, "models")
    read = lambda part: [Whale(p) for p in sorted(glob.glob(os.path.join(data, part, "*.json")))]
    whales, held = read("2_train"), Held(os.path.join(a.home, "training_data"))
    kept = [w for w in whales if (w.name, seen_as(open_image(w.photo))) in held] if held.names else []
    whales = [w for w in whales if w not in kept]
    if a.hold:
        tests, whales = [w for w in whales if w.day == a.hold], [w for w in whales if w.day != a.hold]
        out = os.path.join(models, f"trial_{a.species}_{time.strftime('%Y%m%d_%H%M')}")
    else:
        tests, n = read("3_test"), 1
        while os.path.exists(os.path.join(models, f"{a.species}_{n}")):
            n += 1
        out = os.path.join(models, f"{a.species}_{n}")
    os.makedirs(os.path.join(out, "test_pictures"))
    log = open(os.path.join(out, "report.txt"), "w", encoding="utf-8")

    def say(text):
        print(text, flush=True)
        log.write(text + "\n")
        log.flush()
    count = lambda ws: f"{len(ws)} whales ({sum(w.group == 'calf' for w in ws)} calves)"
    say(f"{os.path.basename(out)}   {time.strftime('%Y-%m-%d %H:%M')}   PyTorch {torch.__version__} on "
        f"{torch.cuda.get_device_name() if device == 'cuda' else 'the processor: this will be very slow'}")
    say(f"Training on {count(whales)}, testing on {count(tests)}" + (f": day {a.hold}, a trial" if a.hold else ""))
    say(f"{len(held.names)} photos in model_performance: " + (f"NOT trained on {', '.join(w.name for w in kept)}" if kept else
                                                              "none of them is in the training photos"))
    with ThreadPoolExecutor(min(8, os.cpu_count() or 2)) as pool:
        list(pool.map(lambda w: w.load(), whales))
    say("\nFinding the rostrum and fluke notch")
    find = train(Net(2, click=True, start=not a.no_start), whales, example_find, a.rounds[0], a.batch[0], device, say)
    say("\nPlacing the body line and widths")
    points = train(Net(59, start=not a.no_start), whales, example_points, a.rounds[1], a.batch[1], device, say)
    half = lambda net: {k: (v.half() if v.is_floating_point() else v).cpu() for k, v in net.state_dict().items()}
    torch.save({"find": half(find), "points": half(points), "species": a.species, "sizes": [FIND, POINTS],
                "trained_on": [w.name for w in whales], "made": time.strftime("%Y-%m-%d")}, os.path.join(out, "model.pt"))
    rows = []
    for w in tests:
        w.load(keep_photo=True)
        rng = np.random.default_rng(int(w.length))
        k, u = rng.integers(6, 13), rng.uniform(0.3, 0.7)                  # a click near the middle of the whale
        got = measure(find, points, w.image, w.p[21 + k] * u + w.p[40 + k] * (1 - u), device)
        rows.append(compare(w, got))
        picture(w, got, os.path.join(out, "test_pictures", w.name + ".jpg"))
        w.image = w.small = w.close = None
    with open(os.path.join(out, "report.csv"), "w", newline="", encoding="utf-8-sig") as f:
        c = csv.DictWriter(f, list(rows[0]))
        c.writeheader()
        c.writerows({k: (round(float(v), 3) if isinstance(v, (float, np.floating)) else v) for k, v in r.items()} for r in rows)
    report(rows, whales, tests, say)
    try:
        from export_model import export
        export(out)
    except Exception as error:                                # the model itself is saved: this can be done again
        say(f"The files for the app could not be made ({error}). Run export_model.py on this folder.")
    say(f"\nSaved in {out}")


if __name__ == "__main__":
    main()
